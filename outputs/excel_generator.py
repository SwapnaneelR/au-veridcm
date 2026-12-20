"""
Excel IPO Working generator — 3 sheets with citations, color-coding, and formulas.
"""
import os
import statistics
from typing import Optional
from openpyxl import Workbook
from openpyxl.styles import (
    Font, PatternFill, Alignment, Border, Side, NamedStyle,
)
from openpyxl.comments import Comment
from openpyxl.utils import get_column_letter

from store.schemas import ExtractionStore, ExtractedField, CalculatedMetric
from store.store_reader import get_field_value, get_field_display


# ── Colors ─────────────────────────────────────────────────────────────────
C_HEADER_DARK  = "1A3A5C"
C_HEADER_MID   = "2C5F8A"
C_HEADER_LIGHT = "D6E4F0"
C_SECTION      = "EBF2F8"
C_PASS         = "D4EDDA"
C_FAIL         = "F8D7DA"
C_MANUAL       = "FFF3CD"
C_LOW_CONF     = "FFF3CD"
C_WHITE        = "FFFFFF"
C_LABEL_COL    = "F0F4F8"

THIN = Side(style="thin", color="BBBBBB")
BORDER_THIN = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def _fill(hex_color: str) -> PatternFill:
    return PatternFill("solid", fgColor=hex_color)


def _font(bold=False, size=10, color="000000", italic=False) -> Font:
    return Font(bold=bold, size=size, color=color, italic=italic)


def _align(h="left", v="center", wrap=False) -> Alignment:
    return Alignment(horizontal=h, vertical=v, wrap_text=wrap)


def _comment_text(ef: Optional[ExtractedField]) -> str:
    if ef is None:
        return "NOT EXTRACTED"
    lines = [f"Source: {ef.source_file}, p.{ef.page}"]
    if ef.section:
        lines.append(f"Section: {ef.section}")
    if ef.period:
        lines.append(f"Period: {ef.period}")
    lines.append(f"Confidence: {ef.confidence:.0%}")
    if ef.conflict_flag:
        lines.append(f"⚠ CONFLICT: {ef.conflict_detail}")
    return "\n".join(lines)


def _write_header(ws, row, col, text, span=1, dark=True):
    cell = ws.cell(row=row, column=col, value=text)
    cell.font = _font(bold=True, size=10, color="FFFFFF" if dark else "1A3A5C")
    cell.fill = _fill(C_HEADER_DARK if dark else C_HEADER_LIGHT)
    cell.alignment = _align("center")
    cell.border = BORDER_THIN
    if span > 1:
        ws.merge_cells(
            start_row=row, start_column=col,
            end_row=row, end_column=col + span - 1
        )
    return cell


def _write_label(ws, row, col, text):
    cell = ws.cell(row=row, column=col, value=text)
    cell.font = _font(bold=True, size=10)
    cell.fill = _fill(C_LABEL_COL)
    cell.alignment = _align("left")
    cell.border = BORDER_THIN
    return cell


def _write_value(ws, row, col, value, ef: Optional[ExtractedField] = None,
                 number_format=None, italic=False):
    cell = ws.cell(row=row, column=col, value=value)
    cell.font = _font(italic=italic)
    cell.border = BORDER_THIN
    cell.alignment = _align("right" if isinstance(value, (int, float)) else "left")

    if number_format:
        cell.number_format = number_format

    # Color by confidence
    if ef is not None:
        if ef.confidence < 0.60 or ef.value is None:
            cell.fill = _fill(C_FAIL)
        elif ef.confidence < 0.70:
            cell.fill = _fill(C_LOW_CONF)
        elif ef.conflict_flag:
            cell.fill = _fill(C_MANUAL)
        # Add citation comment
        cmt = Comment(_comment_text(ef), "AU VeriDCM")
        cmt.width = 280
        cmt.height = 100
        cell.comment = cmt
    return cell


def _write_compliance_cell(ws, row, col, status: str):
    cell = ws.cell(row=row, column=col, value=status)
    cell.font = _font(bold=True, size=10)
    cell.alignment = _align("center")
    cell.border = BORDER_THIN
    if status == "PASS":
        cell.fill = _fill(C_PASS)
        cell.font = _font(bold=True, color="155724")
    elif status == "FAIL":
        cell.fill = _fill(C_FAIL)
        cell.font = _font(bold=True, color="721C24")
    else:
        cell.fill = _fill(C_MANUAL)
        cell.font = _font(bold=True, color="856404")
    return cell


# ── Sheet 1: IPO Working ───────────────────────────────────────────────────

def _build_ipo_working(ws, store: ExtractionStore):
    ws.column_dimensions["A"].width = 38
    ws.column_dimensions["B"].width = 42
    ws.column_dimensions["C"].width = 20
    ws.freeze_panes = "A2"

    ef = store.extracted_fields

    def fv(field_id):
        return ef.get(field_id)

    def val(field_id, default=""):
        f = ef.get(field_id)
        return f.value if f else default

    row = 1

    # Title
    ws.row_dimensions[row].height = 24
    cell = ws.cell(row=row, column=1,
                   value=f"IPO Working — {val('issuer_name', 'N/A')}")
    cell.font = _font(bold=True, size=14, color="FFFFFF")
    cell.fill = _fill(C_HEADER_DARK)
    cell.alignment = _align("left")
    ws.merge_cells(f"A{row}:C{row}")
    row += 1

    # ── SECTION A: Issue Mechanics ─────────────────────────────────────────
    _write_header(ws, row, 1, "SECTION A — ISSUE MECHANICS", span=3, dark=True)
    row += 1

    issue_rows = [
        ("Issuer Name",          "issuer_name"),
        ("Sector / Industry",    "sector"),
        ("CIN",                  "cin"),
        ("Date of Incorporation","date_of_incorporation"),
        ("Issue Type",           "issue_type"),
        ("Total Offer Size (₹ Cr)", "offer_size_cr"),
        ("Fresh Issue (₹ Cr)",   "fresh_issue_cr"),
        ("OFS Amount (₹ Cr)",    "ofs_amount_cr"),
        ("Face Value (₹)",       "face_value"),
        ("Price Band — Lower (₹)", "price_band_lower"),
        ("Price Band — Upper (₹)", "price_band_upper"),
        ("Lot Size (shares)",    "lot_size"),
        ("Issue Open Date",      "issue_open"),
        ("Issue Close Date",     "issue_close"),
        ("Listing Date",         "listing_date"),
        ("Listing Exchange",     "exchange"),
        ("BRLMs",                "brlms"),
        ("Registrar",            "registrar"),
        ("QIB %",                "qib_pct"),
        ("NII/HNI %",            "nib_pct"),
        ("Retail %",             "retail_pct"),
    ]

    for label, field_id in issue_rows:
        ws.row_dimensions[row].height = 16
        _write_label(ws, row, 1, label)
        f = fv(field_id)
        v = f.value if f else "— (Not Extracted)"
        num_fmt = "#,##0.00" if isinstance(v, float) and "pct" not in field_id else None
        if "pct" in field_id and isinstance(v, float):
            num_fmt = '0.00"%"'
        _write_value(ws, row, 2, v, ef=f, number_format=num_fmt)
        ws.cell(row=row, column=3,
                value=f.unit if f and f.unit else "").font = _font(italic=True, color="888888")
        row += 1

    row += 1  # blank row

    # ── SECTION B: Investment Calculations ─────────────────────────────────
    _write_header(ws, row, 1, "SECTION B — INVESTMENT CALCULATIONS", span=3, dark=True)
    row += 1

    price_upper = val("price_band_upper", 700.0)
    lot_size    = val("lot_size", 21)

    _write_label(ws, row, 1, "Proposed Bid Amount (₹ Cr)")
    _write_value(ws, row, 2, None, italic=True)
    ws.cell(row=row, column=3, value="← Reviewer input").font = _font(italic=True, color="888888")
    bid_cell = f"B{row}"
    row += 1

    _write_label(ws, row, 1, "Acquisition Price (₹/share)")
    _write_value(ws, row, 2, price_upper, number_format="#,##0.00")
    ws.cell(row=row, column=3, value="INR")
    row += 1

    _write_label(ws, row, 1, "TREPS Rate (% p.a.)")
    _write_value(ws, row, 2, 6.50, number_format='0.00"%"')
    ws.cell(row=row, column=3, value="← Reviewer input (default 6.50%)")
    treps_cell = f"B{row}"
    row += 1

    _write_label(ws, row, 1, "FD Rate (% p.a.)")
    _write_value(ws, row, 2, 7.00, number_format='0.00"%"')
    ws.cell(row=row, column=3, value="← Reviewer input (default 7.00%)")
    row += 1

    _write_label(ws, row, 1, "Est. Days to Listing")
    _write_value(ws, row, 2, 6)
    ws.cell(row=row, column=3, value="days (T+6 from close)")
    days_cell = f"B{row}"
    row += 1

    _write_label(ws, row, 1, "Cost of Funds — TREPS (₹ Lakh)")
    # Formula: bid_amount * treps_rate/100 * days/365 * 100 (convert Cr to Lakh)
    ws.cell(row=row, column=2,
            value=f"={bid_cell}*{treps_cell}/100*{days_cell}/365*100").number_format = "#,##0.00"
    ws.cell(row=row, column=2).fill = _fill(C_SECTION)
    ws.cell(row=row, column=3, value="INR Lakh")
    row += 1

    _write_label(ws, row, 1, "Stop-Loss Trigger Price (₹)")
    sl_val = round(price_upper * 0.95, 2)
    _write_value(ws, row, 2, sl_val, number_format="#,##0.00")
    ws.cell(row=row, column=3, value="= Acquisition × (1 − 5%)")
    row += 1

    _write_label(ws, row, 1, "P/E at Upper Band (x)")
    pe = store.calculated_metrics.get("pe_upper")
    _write_value(ws, row, 2, pe.result if pe else None, number_format="#,##0.00")
    ws.cell(row=row, column=3, value=pe.formula if pe else "")
    row += 1

    _write_label(ws, row, 1, "EV/EBITDA at Upper Band (x)")
    ev_eb = store.calculated_metrics.get("ev_ebitda_upper")
    _write_value(ws, row, 2, ev_eb.result if ev_eb else None, number_format="#,##0.00")
    row += 1

    row += 1  # blank

    # ── SECTION C: Subscription Data ──────────────────────────────────────
    _write_header(ws, row, 1, "SECTION C — SUBSCRIPTION DATA (Reviewer fills at allotment)", span=3, dark=True)
    row += 1

    sub_cats = ["QIB (incl. Anchor)", "MF (within QIB)", "Non-Institutional (HNI)", "Retail Individual", "Overall"]
    _write_header(ws, row, 1, "Category", dark=False)
    _write_header(ws, row, 2, "Times Subscribed", dark=False)
    _write_header(ws, row, 3, "Notes", dark=False)
    row += 1
    for cat in sub_cats:
        _write_label(ws, row, 1, cat)
        ws.cell(row=row, column=2, value=None).border = BORDER_THIN
        ws.cell(row=row, column=3, value="← Live data at allotment").font = _font(italic=True, color="888888")
        row += 1

    row += 1

    # ── SECTION D: Compliance Summary ─────────────────────────────────────
    _write_header(ws, row, 1, "SECTION D — POLICY COMPLIANCE SUMMARY", span=3, dark=True)
    row += 1

    _write_header(ws, row, 1, "Rule", dark=False)
    _write_header(ws, row, 2, "Threshold / Actual", dark=False)
    _write_header(ws, row, 3, "Status", dark=False)
    row += 1

    for rule_id, cr in store.compliance_results.items():
        _write_label(ws, row, 1, f"{cr.label}\n({cr.policy_clause})")
        ws.row_dimensions[row].height = 32
        ws.cell(row=row, column=1).alignment = _align(wrap=True)
        ws.cell(row=row, column=2,
                value=f"Threshold: {cr.threshold}\nActual: {cr.actual_value}").border = BORDER_THIN
        ws.cell(row=row, column=2).alignment = _align(wrap=True)
        ws.row_dimensions[row].height = 32
        _write_compliance_cell(ws, row, 3, cr.status)
        row += 1


# ── Sheet 2: Financial Summary ─────────────────────────────────────────────

def _build_financial_summary(ws, store: ExtractionStore):
    ws.column_dimensions["A"].width = 36
    ws.column_dimensions["B"].width = 16
    ws.column_dimensions["C"].width = 16
    ws.column_dimensions["D"].width = 16
    ws.column_dimensions["E"].width = 16
    ws.column_dimensions["F"].width = 20
    ws.freeze_panes = "B2"

    ef = store.extracted_fields
    cm = store.calculated_metrics

    def fv(fid): return ef.get(fid)
    def val(fid, d=None): f=ef.get(fid); return f.value if f else d
    def mval(mid, d=None): m=cm.get(mid); return m.result if m else d

    row = 1

    # Title
    cell = ws.cell(row=row, column=1, value=f"Financial Summary — {val('issuer_name','N/A')}")
    cell.font = _font(bold=True, size=14, color="FFFFFF")
    cell.fill = _fill(C_HEADER_DARK)
    ws.merge_cells(f"A{row}:F{row}")
    cell.alignment = _align()
    row += 1

    # ── P&L Table ──────────────────────────────────────────────────────────
    _write_header(ws, row, 1, "INCOME STATEMENT (₹ Cr)", span=6, dark=True)
    row += 1

    _write_header(ws, row, 1, "Metric", dark=False)
    for col_i, yr in enumerate(["FY24", "FY25", "FY26"], start=2):
        _write_header(ws, row, col_i, yr, dark=False)
    _write_header(ws, row, 5, "FY24–26 CAGR %", dark=False)
    _write_header(ws, row, 6, "YoY FY25→FY26 %", dark=False)
    row += 1

    pl_rows = [
        ("Revenue from Operations", "revenue_fy24", "revenue_fy25", "revenue_fy26", "revenue_cagr_fy24_fy26"),
        ("EBITDA",                  "ebitda_fy24",  "ebitda_fy25",  "ebitda_fy26",  None),
        ("EBITDA Margin (%)",       "ebitda_margin_fy24", "ebitda_margin_fy25", "ebitda_margin_fy26", None),
        ("PAT",                     "pat_fy24",     "pat_fy25",     "pat_fy26",     "pat_cagr_fy24_fy26"),
        ("PAT Margin (%)",          "pat_margin_fy24", "pat_margin_fy25", "pat_margin_fy26", None),
    ]

    for label, f24, f25, f26, cagr_id in pl_rows:
        ws.row_dimensions[row].height = 16
        _write_label(ws, row, 1, label)
        is_pct = "Margin" in label
        fmt = "0.00%" if is_pct else "#,##0.00"

        for col_i, fid in enumerate([f24, f25, f26], start=2):
            # These might be extracted fields or calculated metrics
            f_obj = ef.get(fid) or (None if cm.get(fid) is None else None)
            m_obj = cm.get(fid)
            v = None
            source_ef = None

            if m_obj:
                v = m_obj.result
            elif f_obj:
                v = f_obj.value
                source_ef = f_obj
            else:
                raw = ef.get(fid)
                if raw:
                    v = raw.value
                    source_ef = raw

            if is_pct and v is not None:
                v = v / 100  # format as percentage
            cell = ws.cell(row=row, column=col_i, value=v)
            cell.number_format = fmt
            cell.border = BORDER_THIN
            cell.alignment = _align("right")
            if source_ef and source_ef.confidence < 0.70:
                cell.fill = _fill(C_LOW_CONF)
            if source_ef:
                cmt = Comment(_comment_text(source_ef), "AU VeriDCM")
                cell.comment = cmt

        # CAGR column
        cagr_cell = ws.cell(row=row, column=5, value=mval(cagr_id))
        if mval(cagr_id) is not None:
            cagr_cell.value = mval(cagr_id) / 100
            cagr_cell.number_format = "0.00%"
        cagr_cell.border = BORDER_THIN
        cagr_cell.alignment = _align("right")

        # YoY
        v25 = val(f25) or mval(f25)
        v26 = val(f26) or mval(f26)
        yoy = None
        if v25 and v26 and v25 != 0:
            yoy = (v26 - v25) / abs(v25)
        yoy_cell = ws.cell(row=row, column=6, value=yoy)
        if yoy is not None:
            yoy_cell.number_format = "0.00%"
        yoy_cell.border = BORDER_THIN
        yoy_cell.alignment = _align("right")
        row += 1

    row += 1

    # ── Valuation Table ────────────────────────────────────────────────────
    _write_header(ws, row, 1, "VALUATION SUMMARY", span=6, dark=True)
    row += 1

    _write_header(ws, row, 1, "Metric", dark=False)
    _write_header(ws, row, 2, "Lower Band (₹665)", dark=False)
    _write_header(ws, row, 3, "Upper Band (₹700)", dark=False)
    _write_header(ws, row, 4, "Peer Median", dark=False)
    _write_header(ws, row, 5, "Premium/(Disc.) %", dark=False)
    ws.merge_cells(f"F{row}:F{row}")
    row += 1

    val_rows = [
        ("Implied Market Cap (₹ Cr)", "market_cap_lower", "market_cap_upper", None, None),
        ("P/E (x) — FY26 Annualised",  "pe_lower",         "pe_upper",         "peer_median_pe", "pe_premium_to_peer_median"),
        ("EV/EBITDA (x)",              None,               "ev_ebitda_upper",   "peer_median_ev_ebitda", None),
        ("Price/Book (x)",             None,               "pb_upper",          None, None),
        ("EV/Sales (x)",               None,               "ev_sales_upper",    None, None),
    ]

    for label, low_id, up_id, med_id, prem_id in val_rows:
        ws.row_dimensions[row].height = 16
        _write_label(ws, row, 1, label)
        fmt = "#,##0.00"
        for col_i, mid in enumerate([low_id, up_id], start=2):
            m = cm.get(mid) if mid else None
            cell = ws.cell(row=row, column=col_i, value=m.result if m else None)
            cell.number_format = fmt
            cell.border = BORDER_THIN
            cell.alignment = _align("right")
        med = cm.get(med_id) if med_id else None
        ws.cell(row=row, column=4, value=med.result if med else None).border = BORDER_THIN
        ws.cell(row=row, column=4).number_format = fmt
        ws.cell(row=row, column=4).alignment = _align("right")
        prem = cm.get(prem_id) if prem_id else None
        prem_cell = ws.cell(row=row, column=5, value=(prem.result / 100 if prem and prem.result else None))
        prem_cell.number_format = "0.00%"
        prem_cell.border = BORDER_THIN
        prem_cell.alignment = _align("right")
        if prem and prem.result and prem.result > 0:
            prem_cell.font = _font(color="721C24")
        row += 1

    row += 1

    # ── Peer Comparison ────────────────────────────────────────────────────
    _write_header(ws, row, 1, "PEER COMPARISON (from RHP KPI Section)", span=6, dark=True)
    row += 1

    _write_header(ws, row, 1, "Company", dark=False)
    _write_header(ws, row, 2, "P/E (x)", dark=False)
    _write_header(ws, row, 3, "EV/EBITDA (x)", dark=False)
    _write_header(ws, row, 4, "P/Book (x)", dark=False)
    ws.merge_cells(f"E{row}:F{row}")
    row += 1

    peers = [
        ("Paras Defence & Space Technologies",
         "peer_paras_pe", "peer_paras_ev_ebitda", "peer_paras_pb"),
        ("Data Patterns (India) Ltd",
         "peer_datapatterns_pe", "peer_datapatterns_ev_ebitda", "peer_datapatterns_pb"),
        ("Astra Microwave Products",
         "peer_astra_pe", "peer_astra_ev_ebitda", "peer_astra_pb"),
        ("Zen Technologies Ltd",
         "peer_zen_pe", "peer_zen_ev_ebitda", "peer_zen_pb"),
        ("Bharat Electronics Ltd (BEL)",
         "peer_bel_pe", "peer_bel_ev_ebitda", "peer_bel_pb"),
    ]

    pe_vals, ev_vals, pb_vals = [], [], []
    for peer_name, pe_id, ev_id, pb_id in peers:
        _write_label(ws, row, 1, peer_name)
        for col_i, fid in enumerate([pe_id, ev_id, pb_id], start=2):
            f_obj = ef.get(fid)
            v = f_obj.value if f_obj else None
            cell = ws.cell(row=row, column=col_i, value=v)
            cell.number_format = "#,##0.0"
            cell.border = BORDER_THIN
            cell.alignment = _align("right")
            if f_obj:
                cell.comment = Comment(_comment_text(f_obj), "AU VeriDCM")
            if v:
                if col_i == 2: pe_vals.append(v)
                elif col_i == 3: ev_vals.append(v)
                elif col_i == 4: pb_vals.append(v)
        ws.merge_cells(f"E{row}:F{row}")
        row += 1

    # Median row
    _write_header(ws, row, 1, "Peer Median", dark=False)
    for col_i, vals in enumerate([pe_vals, ev_vals, pb_vals], start=2):
        med = statistics.median(vals) if vals else None
        cell = ws.cell(row=row, column=col_i, value=med)
        cell.number_format = "#,##0.0"
        cell.font = _font(bold=True)
        cell.fill = _fill(C_HEADER_LIGHT)
        cell.border = BORDER_THIN
        cell.alignment = _align("right")
    row += 1

    # Tonbo row
    tonbo_pe = cm.get("pe_upper")
    tonbo_ev = cm.get("ev_ebitda_upper")
    tonbo_pb = cm.get("pb_upper")
    _write_header(ws, row, 1, "Tonbo Imaging (Upper Band ₹700)", dark=False)
    for col_i, m in enumerate([tonbo_pe, tonbo_ev, tonbo_pb], start=2):
        cell = ws.cell(row=row, column=col_i, value=m.result if m else None)
        cell.number_format = "#,##0.0"
        cell.font = _font(bold=True, color="1A3A5C")
        cell.fill = _fill(C_SECTION)
        cell.border = BORDER_THIN
        cell.alignment = _align("right")
    row += 1


# ── Sheet 3: Anchor Analysis ───────────────────────────────────────────────

def _build_anchor_analysis(ws, store: ExtractionStore):
    ws.column_dimensions["A"].width = 44
    ws.column_dimensions["B"].width = 18
    ws.column_dimensions["C"].width = 16
    ws.column_dimensions["D"].width = 20
    ws.column_dimensions["E"].width = 20
    ws.freeze_panes = "A2"

    cm = store.calculated_metrics

    row = 1
    cell = ws.cell(row=row, column=1, value="Anchor Book Analysis — Tonbo Imaging India Limited")
    cell.font = _font(bold=True, size=14, color="FFFFFF")
    cell.fill = _fill(C_HEADER_DARK)
    ws.merge_cells(f"A{row}:E{row}")
    cell.alignment = _align()
    row += 1

    # Summary box
    _write_header(ws, row, 1, "ANCHOR SUMMARY", span=5, dark=True)
    row += 1

    total_cr = cm.get("anchor_total_cr")
    mf_pct   = cm.get("anchor_mf_pct")
    dom_pct  = cm.get("anchor_domestic_institutional_pct")
    top5_pct = cm.get("anchor_top5_concentration")

    summary_items = [
        ("Total Anchor Allocation (₹ Cr)", total_cr.result if total_cr else None, "#,##0.00"),
        ("Total Anchor Shares", sum(a.shares_allocated for a in store.anchor_records), "#,##0"),
        ("Anchor Allotment Price (₹)", store.anchor_records[0].allocation_price if store.anchor_records else None, "#,##0.00"),
        ("Number of Anchor Investors", len(store.anchor_records), "0"),
        ("Mutual Fund Share of Anchor (%)", (mf_pct.result if mf_pct else None), "#,##0.00"),
        ("Domestic Institutional Share (%)", (dom_pct.result if dom_pct else None), "#,##0.00"),
        ("Top-5 Concentration (%)", (top5_pct.result if top5_pct else None), "#,##0.00"),
    ]

    for label, value, fmt in summary_items:
        _write_label(ws, row, 1, label)
        cell = ws.cell(row=row, column=2, value=value)
        cell.number_format = fmt
        cell.border = BORDER_THIN
        cell.alignment = _align("right")
        ws.merge_cells(f"C{row}:E{row}")
        row += 1

    row += 1

    # Category breakdown
    _write_header(ws, row, 1, "ALLOCATION BY INVESTOR CATEGORY", span=5, dark=True)
    row += 1

    _write_header(ws, row, 1, "Category", dark=False)
    _write_header(ws, row, 2, "No. of Investors", dark=False)
    _write_header(ws, row, 3, "Shares Allocated", dark=False)
    _write_header(ws, row, 4, "Value (₹ Cr)", dark=False)
    _write_header(ws, row, 5, "% of Anchor", dark=False)
    row += 1

    categories = {}
    total_anchor_val = sum(a.allocation_value_inr for a in store.anchor_records)
    for ar in store.anchor_records:
        cat = ar.category
        if cat not in categories:
            categories[cat] = {"count": 0, "shares": 0, "value": 0.0}
        categories[cat]["count"] += 1
        categories[cat]["shares"] += ar.shares_allocated
        categories[cat]["value"] += ar.allocation_value_inr

    for cat, data in sorted(categories.items()):
        _write_label(ws, row, 1, cat)
        ws.cell(row=row, column=2, value=data["count"]).border = BORDER_THIN
        ws.cell(row=row, column=3, value=data["shares"]).border = BORDER_THIN
        ws.cell(row=row, column=3).number_format = "#,##0"
        val_cr = data["value"] / 1e7
        ws.cell(row=row, column=4, value=val_cr).border = BORDER_THIN
        ws.cell(row=row, column=4).number_format = "#,##0.00"
        pct = (data["value"] / total_anchor_val * 100) if total_anchor_val else 0
        ws.cell(row=row, column=5, value=pct).border = BORDER_THIN
        ws.cell(row=row, column=5).number_format = "0.00%"
        ws.cell(row=row, column=5).value = pct / 100
        row += 1

    # Total row
    _write_header(ws, row, 1, "Total", dark=False)
    ws.cell(row=row, column=2, value=len(store.anchor_records)).border = BORDER_THIN
    ws.cell(row=row, column=2).font = _font(bold=True)
    ws.cell(row=row, column=3, value=sum(a.shares_allocated for a in store.anchor_records)).border = BORDER_THIN
    ws.cell(row=row, column=3).number_format = "#,##0"
    ws.cell(row=row, column=3).font = _font(bold=True)
    ws.cell(row=row, column=4, value=total_anchor_val / 1e7).border = BORDER_THIN
    ws.cell(row=row, column=4).number_format = "#,##0.00"
    ws.cell(row=row, column=4).font = _font(bold=True)
    ws.cell(row=row, column=5, value=1.0).border = BORDER_THIN
    ws.cell(row=row, column=5).number_format = "0.00%"
    ws.cell(row=row, column=5).font = _font(bold=True)
    row += 2

    # Individual investor table
    _write_header(ws, row, 1, "INDIVIDUAL ANCHOR INVESTORS", span=5, dark=True)
    row += 1

    _write_header(ws, row, 1, "Investor Name", dark=False)
    _write_header(ws, row, 2, "Category", dark=False)
    _write_header(ws, row, 3, "Shares", dark=False)
    _write_header(ws, row, 4, "Value (₹ Cr)", dark=False)
    _write_header(ws, row, 5, "% of Anchor", dark=False)
    row += 1

    sorted_anchors = sorted(store.anchor_records, key=lambda x: x.allocation_value_inr, reverse=True)
    for i, ar in enumerate(sorted_anchors):
        _write_label(ws, row, 1, ar.investor_name)
        ws.cell(row=row, column=2, value=ar.category).border = BORDER_THIN
        ws.cell(row=row, column=3, value=ar.shares_allocated).border = BORDER_THIN
        ws.cell(row=row, column=3).number_format = "#,##0"
        ws.cell(row=row, column=4, value=ar.allocation_value_inr / 1e7).border = BORDER_THIN
        ws.cell(row=row, column=4).number_format = "#,##0.00"
        ws.cell(row=row, column=5, value=ar.pct_of_anchor_portion / 100).border = BORDER_THIN
        ws.cell(row=row, column=5).number_format = "0.00%"
        # Highlight top 5
        if i < 5:
            for col_i in range(1, 6):
                ws.cell(row=row, column=col_i).fill = _fill(C_SECTION)
        row += 1

    # Source note
    ws.cell(row=row, column=1,
            value=f"Source: Anchor Intimation Letter — All investors allotted at ₹700/share").font = _font(italic=True, color="888888")
    ws.merge_cells(f"A{row}:E{row}")


# ── Entry point ────────────────────────────────────────────────────────────

def generate_excel(store: ExtractionStore, output_path: str) -> str:
    os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else ".", exist_ok=True)

    wb = Workbook()

    ws1 = wb.active
    ws1.title = "IPO Working"
    _build_ipo_working(ws1, store)

    ws2 = wb.create_sheet("Financial Summary")
    _build_financial_summary(ws2, store)

    ws3 = wb.create_sheet("Anchor Analysis")
    _build_anchor_analysis(ws3, store)

    wb.save(output_path)
    return output_path
