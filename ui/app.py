"""
Streamlit reviewer UI — 6 tabs for the full review workflow.
Run: streamlit run ui/app.py
"""
import os
import sys
import subprocess
import tempfile
import pandas as pd
import streamlit as st

# Allow importing from project root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from store import store_reader
from store.schemas import ExtractionStore
from compliance.policy_engine import run_all_checks
from outputs.excel_generator import generate_excel
from outputs.word_generator import generate_word
from outputs.exception_report import generate_exception_report

STORE_PATH = os.path.join(os.path.dirname(__file__), "..", "store", "extraction_store.json")
OUT_DIR = os.path.join(os.path.dirname(__file__), "..", "outputs", "generated")
os.makedirs(OUT_DIR, exist_ok=True)


# ── Session state helpers ──────────────────────────────────────────────────

def _load_store() -> ExtractionStore:
    if os.path.exists(STORE_PATH):
        return store_reader.load(STORE_PATH)
    return store_reader.load_mock()


def _save_store(s: ExtractionStore):
    store_reader.save(s, STORE_PATH)


def _get_store() -> ExtractionStore:
    if "store" not in st.session_state:
        st.session_state["store"] = _load_store()
    return st.session_state["store"]


def _refresh_store():
    st.session_state["store"] = _load_store()


# ── Status badge helper ────────────────────────────────────────────────────

def _status_color(status: str) -> str:
    return {"PASS": "🟢", "FAIL": "🔴", "MANUAL_REVIEW": "🟡"}.get(status, "⚪")


def _conf_color(conf: float) -> str:
    if conf >= 0.85: return "🟢"
    if conf >= 0.60: return "🟡"
    return "🔴"


# ── Main app ───────────────────────────────────────────────────────────────

def main():
    st.set_page_config(
        page_title="AU VeriDCM — IPO Note Automation",
        page_icon="📊",
        layout="wide",
    )

    st.markdown(
        "<h1 style='color:#E8601C'>📊 AU VeriDCM — IPO Note & Investment Working Automation</h1>"
        "<p style='color:#888;font-size:12px'>"
        "FOR INTERNAL USE ONLY | CONFIDENTIAL | Human validation required before IC submission"
        "</p>",
        unsafe_allow_html=True,
    )

    # Inject secrets into env so extraction pipeline can read them
    for _key in ("GEMINI_API_KEY",):
        if _key in st.secrets and not os.environ.get(_key):
            os.environ[_key] = st.secrets[_key]

    store = _get_store()
    issuer = store.extracted_fields.get("issuer_name")
    issuer_name = issuer.value if issuer else store.ipo_id

    st.markdown(f"**IPO:** `{issuer_name}` &nbsp;|&nbsp; **Store Version:** `{store.version}` &nbsp;|&nbsp; "
                f"**Fields:** `{len(store.extracted_fields)}` &nbsp;|&nbsp; "
                f"**Metrics:** `{len(store.calculated_metrics)}` &nbsp;|&nbsp; "
                f"**Exceptions:** `{len(store.exceptions)}`")

    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
        "⚙️ Pipeline",
        "🔍 Review Fields",
        "✅ Compliance",
        "⚠️ Exceptions",
        "📁 Generate Outputs",
        "📋 Audit Trail",
    ])

    # ── Tab 1: Pipeline Status ─────────────────────────────────────────────
    with tab1:
        st.subheader("Pipeline Status & Document Inventory")

        col1, col2 = st.columns([2, 1])
        with col1:
            ipo_dir = st.text_input(
                "IPO Input Directory",
                value="inputs/tonbo",
                help="Path to folder containing RHP, Anchor Letter, NSE docs, etc."
            )
        with col2:
            reviewer_name = st.text_input("Reviewer Email / Name", value="analyst@bank.com")

        col_a, col_b, col_c = st.columns(3)
        with col_a:
            if st.button("▶ Run Extraction Pipeline", type="primary"):
                main_path = os.path.join(os.path.dirname(__file__), "..", "main.py")
                abs_ipo_dir = os.path.join(os.path.dirname(__file__), "..", ipo_dir)
                if not os.path.isdir(abs_ipo_dir):
                    st.warning(
                        f"Input directory `{ipo_dir}` not found. "
                        "Upload documents to that folder, or use **Load Mock Store** below to run the demo."
                    )
                elif not os.path.exists(main_path):
                    st.warning("main.py not found — using mock store (Tonbo fixture).")
                else:
                    with st.spinner("Running extraction pipeline…"):
                        result = subprocess.run(
                            [sys.executable, main_path, "--ipo-dir", ipo_dir],
                            capture_output=True, text=True,
                            cwd=os.path.join(os.path.dirname(__file__), "..")
                        )
                    if result.returncode == 0:
                        st.success("Extraction complete!")
                        st.code(result.stdout)
                        _refresh_store()
                        st.rerun()
                    else:
                        st.error("Pipeline failed")
                        st.code(result.stderr)

        with col_b:
            if st.button("🔄 Load Mock Store (Tonbo Fixture)"):
                st.session_state["store"] = store_reader.load_mock()
                store_reader.save(st.session_state["store"], STORE_PATH)
                _refresh_store()
                st.success("Mock store loaded.")
                st.rerun()

        with col_c:
            if st.button("🔃 Refresh from Disk"):
                _refresh_store()
                st.rerun()

        # Document inventory
        if store.documents:
            st.subheader("Document Inventory")
            docs_data = []
            for d in store.documents:
                docs_data.append({
                    "Filename": d.filename,
                    "Type": d.file_type,
                    "Pages": d.page_count or "—",
                    "Scanned": "⚠️ Yes" if d.has_scanned_pages else "✅ No",
                    "Priority": d.source_priority,
                    "SHA-256 (short)": d.sha256[:12] + "…" if d.sha256 else "—",
                    "Ingested At": d.ingested_at,
                })
            st.dataframe(pd.DataFrame(docs_data), use_container_width=True, hide_index=True)
        else:
            st.info("No documents ingested yet. Run the extraction pipeline or load the mock store.")

        # Compliance quick run
        st.subheader("Quick Actions")
        if st.button("🔧 Run Compliance Checks"):
            run_all_checks(store)
            _save_store(store)
            st.success(f"Compliance checks complete — {len(store.compliance_results)} rules evaluated.")
            st.rerun()

    # ── Tab 2: Review Fields ───────────────────────────────────────────────
    with tab2:
        st.subheader("Extracted Fields Review")

        # Build dataframe
        rows = []
        for fid, f in store.extracted_fields.items():
            rows.append({
                "field_id": fid,
                "Value": str(f.value) if f.value is not None else "—",
                "Unit": f.unit or "",
                "Period": f.period or "",
                "Source File": f.source_file,
                "Page": f.page,
                "Confidence": f.confidence,
                "Conf.": _conf_color(f.confidence),
                "Conflict": "⚠️" if f.conflict_flag else "",
                "Section": f.section or "",
            })

        df = pd.DataFrame(rows)

        # Filters
        col_f1, col_f2 = st.columns(2)
        with col_f1:
            period_filter = st.selectbox("Filter by Period", ["All", "FY24", "FY25", "FY26", "Q1FY27", "None"])
        with col_f2:
            conf_filter = st.selectbox("Filter by Confidence", ["All", "High (≥85%)", "Medium (60–84%)", "Low (<60%)"])

        filtered = df.copy()
        if period_filter != "All":
            if period_filter == "None":
                filtered = filtered[filtered["Period"] == ""]
            else:
                filtered = filtered[filtered["Period"] == period_filter]

        if conf_filter == "High (≥85%)":
            filtered = filtered[filtered["Confidence"] >= 0.85]
        elif conf_filter == "Medium (60–84%)":
            filtered = filtered[(filtered["Confidence"] >= 0.60) & (filtered["Confidence"] < 0.85)]
        elif conf_filter == "Low (<60%)":
            filtered = filtered[filtered["Confidence"] < 0.60]

        display_cols = ["field_id", "Value", "Unit", "Period", "Source File", "Page", "Conf.", "Conflict"]
        st.dataframe(filtered[display_cols], use_container_width=True, hide_index=True,
                     column_config={"Confidence": st.column_config.ProgressColumn(
                         "Conf", min_value=0, max_value=1, format="%.0%")})

        # Edit panel
        st.divider()
        st.subheader("Override a Field Value")

        field_ids = list(store.extracted_fields.keys())
        selected_field = st.selectbox("Select field to override", field_ids)

        if selected_field:
            current = store.extracted_fields.get(selected_field)
            if current:
                st.info(f"**Current value:** `{current.value}` | **Source:** {current.source_file}, p.{current.page} | "
                        f"**Confidence:** {current.confidence:.0%}")

            new_val_str = st.text_input("New value (enter as string — numbers will be auto-converted)")
            reason = st.text_area("Reason for override (required)", height=80)
            reviewer_tab2 = st.text_input("Your name / email", value="analyst@bank.com", key="reviewer_tab2")

            if st.button("💾 Save Override", type="primary"):
                if not reason.strip():
                    st.error("Reason is required.")
                elif not new_val_str.strip():
                    st.error("New value cannot be empty.")
                else:
                    # Try to parse as number
                    try:
                        new_val: object = float(new_val_str)
                        if new_val == int(new_val):
                            new_val = int(new_val)
                    except ValueError:
                        new_val = new_val_str

                    store_reader.update_field(store, STORE_PATH, selected_field,
                                              new_val, reviewer_tab2, reason)
                    st.success(f"Field `{selected_field}` updated to `{new_val}`. Audit event logged.")
                    st.rerun()

    # ── Tab 3: Compliance ──────────────────────────────────────────────────
    with tab3:
        st.subheader("Policy Compliance Checks")

        if not store.compliance_results:
            st.warning("No compliance results yet. Run checks from the Pipeline tab.")
        else:
            # Summary badges
            statuses = [cr.status for cr in store.compliance_results.values()]
            pass_n   = statuses.count("PASS")
            fail_n   = statuses.count("FAIL")
            manual_n = statuses.count("MANUAL_REVIEW")
            col_s1, col_s2, col_s3 = st.columns(3)
            col_s1.metric("PASS", pass_n, delta=None)
            col_s2.metric("FAIL", fail_n, delta=None)
            col_s3.metric("MANUAL REVIEW", manual_n, delta=None)

            st.divider()

            for rule_id, cr in store.compliance_results.items():
                badge = _status_color(cr.status)
                with st.expander(f"{badge} {cr.label} — **{cr.status}**", expanded=(cr.status != "PASS")):
                    col_c1, col_c2 = st.columns(2)
                    col_c1.markdown(f"**Policy Clause:** {cr.policy_clause}")
                    col_c1.markdown(f"**Threshold:** {cr.threshold}")
                    col_c2.markdown(f"**Actual Value:** {cr.actual_value}")
                    if cr.breach_detail:
                        st.warning(f"Detail: {cr.breach_detail}")
                    if cr.reviewer_note:
                        st.info(f"Reviewer note: {cr.reviewer_note}")

                    # Override
                    new_note = st.text_area(f"Add/update reviewer note for `{rule_id}`",
                                            value=cr.reviewer_note or "", key=f"note_{rule_id}")
                    new_status = st.selectbox("Override status",
                                              ["(no change)", "PASS", "FAIL", "MANUAL_REVIEW"],
                                              key=f"status_{rule_id}")
                    reviewer_tab3 = st.text_input("Reviewer", value="analyst@bank.com",
                                                  key=f"reviewer_{rule_id}")

                    if st.button(f"Save reviewer note — {rule_id}", key=f"save_{rule_id}"):
                        actual_new_status = None if new_status == "(no change)" else new_status
                        store_reader.update_compliance(store, STORE_PATH, rule_id,
                                                       new_note, actual_new_status, reviewer_tab3)
                        st.success("Saved.")
                        st.rerun()

    # ── Tab 4: Exceptions ──────────────────────────────────────────────────
    with tab4:
        st.subheader("Exception Log")

        if not store.exceptions:
            st.success("No exceptions recorded.")
        else:
            # Summary
            crits  = [e for e in store.exceptions if e.severity == "CRITICAL"]
            warns  = [e for e in store.exceptions if e.severity == "WARNING"]
            infos  = [e for e in store.exceptions if e.severity == "INFO"]
            col_e1, col_e2, col_e3 = st.columns(3)
            col_e1.metric("🔴 Critical", len(crits))
            col_e2.metric("🟡 Warning",  len(warns))
            col_e3.metric("🟢 Info",     len(infos))

            # Type filter
            type_filter = st.multiselect(
                "Filter by type",
                ["MISSING", "CONFLICT", "LOW_CONFIDENCE", "CALC_ERROR", "POLICY_BREACH", "STALE"],
                default=["MISSING", "CONFLICT", "LOW_CONFIDENCE", "CALC_ERROR", "POLICY_BREACH", "STALE"],
            )

            exc_data = []
            for e in store.exceptions:
                if e.type in type_filter:
                    exc_data.append({
                        "Ref": e.exception_id,
                        "Type": e.type,
                        "Severity": e.severity,
                        "Field": e.field_id or "—",
                        "Detail": e.detail,
                    })

            if exc_data:
                st.dataframe(pd.DataFrame(exc_data), use_container_width=True, hide_index=True,
                             column_config={"Detail": st.column_config.TextColumn(width="large")})
            else:
                st.info("No exceptions match the selected filters.")

    # ── Tab 5: Generate Outputs ────────────────────────────────────────────
    with tab5:
        st.subheader("Generate Output Documents")

        st.info("Outputs are generated from the current store state (including all reviewer overrides). "
                "Each generation is logged in the Audit Trail.")

        reviewer_tab5 = st.text_input("Reviewer name for audit log", value="analyst@bank.com", key="reviewer_tab5")

        col_g1, col_g2, col_g3 = st.columns(3)

        with col_g1:
            st.markdown("### 📊 Excel IPO Working")
            st.markdown("3 sheets: IPO Working | Financial Summary | Anchor Analysis")
            if st.button("Generate Excel", type="primary", key="gen_excel"):
                with st.spinner("Generating Excel…"):
                    path = os.path.join(OUT_DIR, f"{store.ipo_id}_IPO_Working_v{store.version}.xlsx")
                    try:
                        generate_excel(store, path)
                        store_reader.log_output_generated(store, STORE_PATH, "Excel", path, reviewer_tab5)
                        with open(path, "rb") as f:
                            st.download_button(
                                label="📥 Download Excel",
                                data=f.read(),
                                file_name=os.path.basename(path),
                                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            )
                        st.success(f"Generated: {os.path.basename(path)}")
                    except Exception as ex:
                        st.error(f"Excel generation failed: {ex}")

        with col_g2:
            st.markdown("### 📄 Word IC Note")
            st.markdown("12 sections: Issuer → Compliance → Approval → Annexure")
            if st.button("Generate Word IC Note", type="primary", key="gen_word"):
                with st.spinner("Generating Word document…"):
                    path = os.path.join(OUT_DIR, f"{store.ipo_id}_IC_Note_v{store.version}.docx")
                    try:
                        generate_word(store, path)
                        store_reader.log_output_generated(store, STORE_PATH, "Word IC Note", path, reviewer_tab5)
                        with open(path, "rb") as f:
                            st.download_button(
                                label="📥 Download Word",
                                data=f.read(),
                                file_name=os.path.basename(path),
                                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                            )
                        st.success(f"Generated: {os.path.basename(path)}")
                    except Exception as ex:
                        st.error(f"Word generation failed: {ex}")

        with col_g3:
            st.markdown("### ⚠️ Exception Report")
            st.markdown("HTML report with all EX-NNN entries and reviewer actions")
            if st.button("Generate Exception Report", type="primary", key="gen_exc"):
                with st.spinner("Generating exception report…"):
                    path = os.path.join(OUT_DIR, f"{store.ipo_id}_Exception_Report_v{store.version}.html")
                    try:
                        generate_exception_report(store, path)
                        store_reader.log_output_generated(store, STORE_PATH, "Exception Report", path, reviewer_tab5)
                        with open(path, "rb") as f:
                            st.download_button(
                                label="📥 Download HTML",
                                data=f.read(),
                                file_name=os.path.basename(path),
                                mime="text/html",
                            )
                        st.success(f"Generated: {os.path.basename(path)}")
                    except Exception as ex:
                        st.error(f"Exception report failed: {ex}")

        # Regenerate all
        st.divider()
        if st.button("🔁 Regenerate All Outputs", key="gen_all"):
            errors = []
            generated = []
            for name, fn, ext, mime in [
                ("Excel", generate_excel, "xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
                ("Word",  generate_word,  "docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
                ("Exceptions", generate_exception_report, "html", "text/html"),
            ]:
                path = os.path.join(OUT_DIR, f"{store.ipo_id}_{name}_v{store.version}.{ext}")
                try:
                    fn(store, path)
                    store_reader.log_output_generated(store, STORE_PATH, name, path, reviewer_tab5)
                    generated.append(path)
                except Exception as ex:
                    errors.append(f"{name}: {ex}")

            if generated:
                st.success(f"Generated {len(generated)} output(s).")
            if errors:
                st.error("\n".join(errors))

    # ── Tab 6: Audit Trail ─────────────────────────────────────────────────
    with tab6:
        st.subheader("Audit Trail")

        if not store.audit_trail:
            st.info("No audit events yet.")
        else:
            trail_data = []
            for ev in store.audit_trail:
                trail_data.append({
                    "Event ID": ev.event_id[:8],
                    "Timestamp": ev.timestamp,
                    "Type": ev.event_type,
                    "Field / Area": ev.field_id or "—",
                    "Before": str(ev.before_value)[:60] if ev.before_value is not None else "—",
                    "After": str(ev.after_value)[:60] if ev.after_value is not None else "—",
                    "Reviewer": ev.reviewer,
                    "Reason": ev.reason[:80],
                    "Version": ev.version,
                })

            df_trail = pd.DataFrame(trail_data)
            st.dataframe(df_trail, use_container_width=True, hide_index=True,
                         column_config={"Reason": st.column_config.TextColumn(width="large")})

            # CSV export
            csv = df_trail.to_csv(index=False)
            st.download_button(
                label="📥 Export Audit Trail CSV",
                data=csv,
                file_name=f"{store.ipo_id}_Audit_Trail_v{store.version}.csv",
                mime="text/csv",
            )

            st.caption(f"Total events: {len(store.audit_trail)} | "
                       f"Reviewer overrides: {sum(1 for e in store.audit_trail if e.event_type == 'REVIEWER_OVERRIDE')} | "
                       f"Compliance overrides: {sum(1 for e in store.audit_trail if e.event_type == 'COMPLIANCE_OVERRIDE')}")


if __name__ == "__main__":
    main()
