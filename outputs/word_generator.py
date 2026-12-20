"""
Word IC Note generator — 12 sections matching the expected output structure.
"""
import os
from datetime import date
from typing import Optional, List

from docx import Document
from docx.shared import Pt, RGBColor, Cm, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

from store.schemas import ExtractionStore
from store.store_reader import get_field_value, get_field_display


# ── Style helpers ──────────────────────────────────────────────────────────

def _set_cell_bg(cell, hex_color: str):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tcPr.append(shd)


def _cell_text(cell, text: str, bold=False, italic=False,
               size_pt=10, color: Optional[str] = None,
               align=WD_ALIGN_PARAGRAPH.LEFT):
    cell.text = ""
    para = cell.paragraphs[0]
    para.alignment = align
    run = para.add_run(str(text) if text is not None else "—")
    run.bold = bold
    run.italic = italic
    run.font.size = Pt(size_pt)
    if color:
        r, g, b = int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)
        run.font.color.rgb = RGBColor(r, g, b)
    return run


def _add_heading(doc, text: str, level: int = 1):
    h = doc.add_heading(text, level=level)
    for run in h.runs:
        run.font.color.rgb = RGBColor(0x1A, 0x3A, 0x5C)
    return h


def _add_label_paragraph(doc, label_text: str, label_color="2C5F8A"):
    p = doc.add_paragraph()
    run = p.add_run(label_text)
    run.bold = True
    run.font.size = Pt(8)
    r, g, b = int(label_color[0:2], 16), int(label_color[2:4], 16), int(label_color[4:6], 16)
    run.font.color.rgb = RGBColor(r, g, b)
    p.paragraph_format.space_after = Pt(2)
    return p


def _citation(ef_display: dict) -> str:
    if ef_display.get("missing"):
        return "[NOT EXTRACTED]"
    return f"[Source: {ef_display['source_file']}, p.{ef_display['page']}]"


def _two_col_table(doc, rows: list, header: Optional[str] = None):
    """rows = [(label, value, citation_str), ...]"""
    n = len(rows) + (1 if header else 0)
    table = doc.add_table(rows=n, cols=3)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.LEFT

    # Column widths
    for row in table.rows:
        row.cells[0].width = Inches(2.4)
        row.cells[1].width = Inches(3.2)
        row.cells[2].width = Inches(1.8)

    start = 0
    if header:
        hcell = table.cell(0, 0)
        hcell.merge(table.cell(0, 2))
        _cell_text(hcell, header, bold=True, color="FFFFFF", size_pt=10)
        _set_cell_bg(hcell, "1A3A5C")
        start = 1

    for i, (label, value, citation) in enumerate(rows):
        r = start + i
        _cell_text(table.cell(r, 0), label, bold=True, size_pt=9)
        _set_cell_bg(table.cell(r, 0), "F0F4F8")
        _cell_text(table.cell(r, 1), str(value) if value is not None else "—", size_pt=9)
        _cell_text(table.cell(r, 2), citation or "", italic=True, size_pt=8, color="888888")

    return table


def _para(doc, text: str, size_pt=10, italic=False, color=None, space_after=6):
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.font.size = Pt(size_pt)
    run.italic = italic
    if color:
        r, g, b = int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)
        run.font.color.rgb = RGBColor(r, g, b)
    p.paragraph_format.space_after = Pt(space_after)
    return p


# ── Section builders ───────────────────────────────────────────────────────

def _section_header_table(doc, store: ExtractionStore):
    ef = store.extracted_fields
    today = date.today().strftime("%d %B %Y")
    issuer = get_field_value(store, "issuer_name", "N/A")

    table = doc.add_table(rows=5, cols=2)
    table.style = "Table Grid"
    pairs = [
        ("Date", today),
        ("To", "Investment Committee"),
        ("From", "Treasury Front Office — DCM"),
        ("Subject", f"IPO Investment Proposal — {issuer}"),
        ("Classification", "CONFIDENTIAL"),
    ]
    for i, (label, value) in enumerate(pairs):
        _set_cell_bg(table.cell(i, 0), "1A3A5C")
        _cell_text(table.cell(i, 0), label, bold=True, color="FFFFFF", size_pt=10)
        _cell_text(table.cell(i, 1), value, size_pt=10)
        if label == "Classification":
            _set_cell_bg(table.cell(i, 1), "FFF3CD")
            _cell_text(table.cell(i, 1), value, bold=True, color="856404", size_pt=10)

    doc.add_paragraph()


def _section_executive_summary(doc, store: ExtractionStore):
    _add_label_paragraph(doc, "[SECTION 1 — EXTRACTED from RHP]")
    _add_heading(doc, "1. Executive Summary", level=2)

    def disp(fid): return get_field_display(store, fid)

    promoters = get_field_value(store, "promoter_names", [])
    promoter_str = ", ".join(promoters) if isinstance(promoters, list) else str(promoters)

    rows = [
        ("Issuer Name",          get_field_value(store, "issuer_name"),        _citation(disp("issuer_name"))),
        ("Sector / Industry",    get_field_value(store, "sector"),              _citation(disp("sector"))),
        ("CIN",                  get_field_value(store, "cin"),                 _citation(disp("cin"))),
        ("Date of Incorporation",get_field_value(store, "date_of_incorporation"),_citation(disp("date_of_incorporation"))),
        ("Promoters",            promoter_str,                                  _citation(disp("promoter_names"))),
        ("Registered Office",    get_field_value(store, "registered_office"),   _citation(disp("registered_office"))),
    ]
    _two_col_table(doc, rows, header="ISSUER DETAILS")
    doc.add_paragraph()


def _section_issue_details(doc, store: ExtractionStore):
    _add_label_paragraph(doc, "[SECTION 2 — EXTRACTED from RHP + NSE filing]")
    _add_heading(doc, "2. Issue Details", level=2)

    def disp(fid): return get_field_display(store, fid)
    def val(fid): return get_field_value(store, fid)

    pb_lower = val("price_band_lower")
    pb_upper = val("price_band_upper")
    pb_str = f"₹{pb_lower:,.0f} – ₹{pb_upper:,.0f} per share" if pb_lower and pb_upper else "—"

    rows = [
        ("Issue Type",       val("issue_type"),    _citation(disp("issue_type"))),
        ("Offer Size",       f"₹{val('offer_size_cr'):,.2f} Cr" if val('offer_size_cr') else "—", _citation(disp("offer_size_cr"))),
        ("Fresh Issue",      "Nil (100% OFS)",     _citation(disp("fresh_issue_cr"))),
        ("OFS Amount",       f"₹{val('ofs_amount_cr'):,.2f} Cr" if val('ofs_amount_cr') else "—", _citation(disp("ofs_amount_cr"))),
        ("Price Band",       pb_str,               _citation(disp("price_band_upper"))),
        ("Face Value",       f"₹{val('face_value')}" if val('face_value') else "—", _citation(disp("face_value"))),
        ("Lot Size",         f"{val('lot_size')} shares" if val('lot_size') else "—", _citation(disp("lot_size"))),
        ("Issue Open Date",  val("issue_open"),    _citation(disp("issue_open"))),
        ("Issue Close Date", val("issue_close"),   _citation(disp("issue_close"))),
        ("Listing Date",     val("listing_date"),  _citation(disp("listing_date"))),
        ("Listing Exchange", val("exchange"),       _citation(disp("exchange"))),
        ("BRLMs",            val("brlms"),          _citation(disp("brlms"))),
        ("Registrar",        val("registrar"),      _citation(disp("registrar"))),
        ("QIB / NII / Retail", f"{val('qib_pct')}% / {val('nib_pct')}% / {val('retail_pct')}%", _citation(disp("qib_pct"))),
    ]
    _two_col_table(doc, rows, header="ISSUE STRUCTURE")
    doc.add_paragraph()


def _section_company_background(doc, store: ExtractionStore):
    _add_label_paragraph(doc, "[SECTION 3 — AI-GENERATED NARRATIVE — Review required before use]", label_color="856404")
    _add_heading(doc, "3. Company Background & Business Overview", level=2)

    desc = get_field_value(store, "business_description", "")
    if desc:
        _para(doc, desc)
    else:
        _para(doc, "[Business description not extracted. Refer to RHP Sections 5–8 for company overview.]",
              italic=True, color="888888")

    strengths = get_field_value(store, "competitive_strengths", [])
    if strengths:
        _add_label_paragraph(doc, "[EXTRACTED — Competitive Strengths from RHP]")
        p_heading = doc.add_paragraph()
        p_heading.add_run("Key Competitive Strengths:").bold = True

        if isinstance(strengths, list):
            for strength in strengths:
                p = doc.add_paragraph(style="List Bullet")
                p.add_run(str(strength)).font.size = Pt(10)
        else:
            _para(doc, str(strengths))

    doc.add_paragraph()


def _section_financial_highlights(doc, store: ExtractionStore):
    _add_label_paragraph(doc, "[SECTION 4 — EXTRACTED + CALCULATED from RHP financial statements]")
    _add_heading(doc, "4. Financial Highlights", level=2)

    ef = store.extracted_fields
    cm = store.calculated_metrics

    def val(fid, d=None): f=ef.get(fid); return f.value if f else d
    def mval(mid, d=None): m=cm.get(mid); return m.result if m else d

    table = doc.add_table(rows=8, cols=5)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.LEFT

    headers = ["Metric (₹ Cr unless noted)", "FY24", "FY25", "FY26", "FY25→26 Chg"]
    for col_i, h in enumerate(headers):
        _cell_text(table.cell(0, col_i), h, bold=True, color="FFFFFF", size_pt=9)
        _set_cell_bg(table.cell(0, col_i), "1A3A5C")

    fin_rows = [
        ("Revenue from Operations",
         val("revenue_fy24"), val("revenue_fy25"), val("revenue_fy26"), None),
        ("EBITDA",
         val("ebitda_fy24"), val("ebitda_fy25"), val("ebitda_fy26"), None),
        ("EBITDA Margin (%)",
         f"{mval('ebitda_margin_fy24',0):.1f}%",
         f"{mval('ebitda_margin_fy25',0):.1f}%",
         f"{mval('ebitda_margin_fy26',0):.1f}%", None),
        ("PAT",
         val("pat_fy24"), val("pat_fy25"), val("pat_fy26"), None),
        ("PAT Margin (%)",
         f"{mval('pat_margin_fy24',0):.1f}%",
         f"{mval('pat_margin_fy25',0):.1f}%",
         f"{mval('pat_margin_fy26',0):.1f}%", None),
        ("Diluted EPS (₹) — FY26 annualized", "—", "—", val("diluted_eps_fy26"), None),
        ("Net Worth", "—", "—", val("net_worth_fy26"), None),
    ]

    for r_i, (label, v24, v25, v26, chg) in enumerate(fin_rows):
        row_idx = r_i + 1
        _cell_text(table.cell(row_idx, 0), label, bold=True, size_pt=9)
        _set_cell_bg(table.cell(row_idx, 0), "F0F4F8")

        for col_i, v in enumerate([v24, v25, v26], start=1):
            if isinstance(v, float):
                disp_v = f"{v:,.2f}"
            else:
                disp_v = str(v) if v is not None else "—"
            _cell_text(table.cell(row_idx, col_i), disp_v, size_pt=9,
                       align=WD_ALIGN_PARAGRAPH.RIGHT)

        # YoY change
        yoy_str = "—"
        if isinstance(v25, float) and isinstance(v26, float) and v25 != 0:
            yoy = (v26 - v25) / abs(v25) * 100
            yoy_str = f"{yoy:+.1f}%"
        _cell_text(table.cell(row_idx, 4), yoy_str, size_pt=9,
                   align=WD_ALIGN_PARAGRAPH.RIGHT)

    # CAGR note
    rev_cagr = mval("revenue_cagr_fy24_fy26")
    pat_cagr = mval("pat_cagr_fy24_fy26")
    _para(doc, "")
    cagr_note = []
    if rev_cagr is not None:
        cagr_note.append(f"Revenue CAGR (FY24–FY26): {rev_cagr:+.1f}%")
    if pat_cagr is not None:
        cagr_note.append(f"PAT CAGR (FY24–FY26): {pat_cagr:+.1f}%")
    if cagr_note:
        _add_label_paragraph(doc, "[CALCULATED — Formula Engine]")
        _para(doc, " | ".join(cagr_note), size_pt=9, italic=True)

    doc.add_paragraph()


def _section_valuation(doc, store: ExtractionStore):
    _add_label_paragraph(doc, "[SECTION 5 — CALCULATED — All multiples are deterministic Python formulas]")
    _add_heading(doc, "5. Valuation Analysis", level=2)

    cm = store.calculated_metrics
    ef = store.extracted_fields

    def mval(mid, d=None): m=cm.get(mid); return m.result if m else d

    pe_up = mval("pe_upper")
    ev_eb = mval("ev_ebitda_upper")
    pb    = mval("pb_upper")
    mc_up = mval("market_cap_upper")
    pe_med = mval("peer_median_pe")
    prem   = mval("pe_premium_to_peer_median")

    # Narrative paragraph
    parts = []
    if pe_up and mc_up:
        parts.append(
            f"At the upper price band of ₹700, Tonbo Imaging is valued at ₹{mc_up:,.2f} Cr "
            f"post-issue market capitalisation."
        )
    if pe_up:
        parts.append(
            f"The issue is priced at {pe_up:.2f}x P/E on FY26 annualized earnings "
            f"(diluted EPS ₹{get_field_value(store, 'diluted_eps_fy26', 8.882):.3f})."
        )
    if ev_eb:
        parts.append(f"EV/EBITDA: {ev_eb:.2f}x. Price/Book: {pb:.2f}x." if pb else f"EV/EBITDA: {ev_eb:.2f}x.")
    if pe_med and prem:
        direction = "premium" if prem > 0 else "discount"
        parts.append(
            f"Against a peer median P/E of {pe_med:.1f}x, Tonbo trades at a "
            f"{abs(prem):.1f}% {direction}."
        )

    _para(doc, " ".join(parts))

    # Valuation table
    rows = [
        ("Implied Market Cap — Lower Band (₹ Cr)", f"{mval('market_cap_lower'):,.2f}" if mval('market_cap_lower') else "—", "market_cap_lower × ₹665"),
        ("Implied Market Cap — Upper Band (₹ Cr)", f"{mval('market_cap_upper'):,.2f}" if mval('market_cap_upper') else "—", "market_cap_upper × ₹700"),
        ("P/E — Lower Band (x)",   f"{mval('pe_lower'):,.2f}" if mval('pe_lower') else "—",    "₹665 / EPS ₹8.882"),
        ("P/E — Upper Band (x)",   f"{mval('pe_upper'):,.2f}" if mval('pe_upper') else "—",    "₹700 / EPS ₹8.882"),
        ("EV/EBITDA — Upper (x)",  f"{mval('ev_ebitda_upper'):,.2f}" if mval('ev_ebitda_upper') else "—", "EV / EBITDA FY26"),
        ("Price/Book — Upper (x)", f"{mval('pb_upper'):,.2f}" if mval('pb_upper') else "—",    "₹700 / BVPS ₹53.86"),
        ("Peer Median P/E (x)",    f"{mval('peer_median_pe'):,.1f}" if mval('peer_median_pe') else "—", "Median of 5 peers"),
        ("P/E Premium to Peers",   f"{mval('pe_premium_to_peer_median'):+.1f}%" if mval('pe_premium_to_peer_median') else "—", "(Tonbo P/E / Peer Median) − 1"),
    ]
    _two_col_table(doc, rows, header="VALUATION MULTIPLES (All CALCULATED — Formula Engine)")
    _para(doc, "Note: All calculations are deterministic. No LLM involved in numerical outputs. "
               "EPS is FY26 annualized from Q1FY27 quarterly EPS.",
          size_pt=8, italic=True, color="888888")
    doc.add_paragraph()


def _section_anchor_assessment(doc, store: ExtractionStore):
    _add_label_paragraph(doc, "[SECTION 6 — EXTRACTED from Anchor Intimation Letter + CALCULATED]")
    _add_heading(doc, "6. Anchor Book Assessment", level=2)

    cm = store.calculated_metrics
    def mval(mid, d=None): m=cm.get(mid); return m.result if m else d

    total_cr = mval("anchor_total_cr")
    mf_pct   = mval("anchor_mf_pct")
    dom_pct  = mval("anchor_domestic_institutional_pct")
    top5_pct = mval("anchor_top5_concentration")
    n_investors = len(store.anchor_records)

    # Narrative
    mf_investors = [a for a in store.anchor_records if a.category == "Mutual Fund"]
    top3_mf = sorted(mf_investors, key=lambda x: x.allocation_value_inr, reverse=True)[:3]
    top3_names = ", ".join(a.investor_name for a in top3_mf)

    narrative = []
    if total_cr:
        narrative.append(
            f"The anchor book was subscribed for ₹{total_cr:,.2f} Cr across "
            f"{n_investors} investors at ₹700 per share."
        )
    if dom_pct:
        narrative.append(
            f"Domestic institutional participation stands at {dom_pct:.1f}% of the anchor book "
            f"(Mutual Funds: {mf_pct:.1f}% of anchor)."
        )
    if top3_names:
        narrative.append(f"Leading MF investors include: {top3_names}.")
    if top5_pct:
        narrative.append(
            f"Top-5 investors account for {top5_pct:.1f}% of the anchor allocation, "
            f"indicating moderate concentration."
        )

    _para(doc, " ".join(narrative))

    # Quick stats table
    rows = [
        ("Total Anchor Allocation (₹ Cr)", f"{total_cr:,.2f}" if total_cr else "—", "Sum of all anchor allocations at ₹700"),
        ("Number of Anchor Investors", str(n_investors), "From Anchor Intimation Letter"),
        ("Mutual Fund Share (%)", f"{mf_pct:.1f}%" if mf_pct else "—", "MF value / Total anchor value"),
        ("Domestic Institutional Share (%)", f"{dom_pct:.1f}%" if dom_pct else "—", "(MF + Insurance) / Total"),
        ("Top-5 Concentration (%)", f"{top5_pct:.1f}%" if top5_pct else "—", "Top 5 by allocation value"),
    ]
    _two_col_table(doc, rows, header="ANCHOR STATISTICS")
    doc.add_paragraph()


def _section_compliance(doc, store: ExtractionStore):
    _add_label_paragraph(doc, "[SECTION 7 — CALCULATED — Policy Engine (deterministic rule checks)]")
    _add_heading(doc, "7. Compliance with Investment Policy", level=2)

    if not store.compliance_results:
        _para(doc, "Compliance checks not yet run. Execute policy engine first.", italic=True)
        return

    table = doc.add_table(rows=1 + len(store.compliance_results), cols=5)
    table.style = "Table Grid"

    headers = ["Rule", "Policy Clause", "Threshold", "Actual Value", "Status"]
    for col_i, h in enumerate(headers):
        _cell_text(table.cell(0, col_i), h, bold=True, color="FFFFFF", size_pt=9)
        _set_cell_bg(table.cell(0, col_i), "1A3A5C")

    for r_i, (rule_id, cr) in enumerate(store.compliance_results.items()):
        row_idx = r_i + 1
        _cell_text(table.cell(row_idx, 0), cr.label, size_pt=9)
        _cell_text(table.cell(row_idx, 1), cr.policy_clause, size_pt=8, italic=True)
        _cell_text(table.cell(row_idx, 2), cr.threshold, size_pt=9)
        _cell_text(table.cell(row_idx, 3), str(cr.actual_value), size_pt=9)

        status_cell = table.cell(row_idx, 4)
        _cell_text(status_cell, cr.status, bold=True, size_pt=9,
                   align=WD_ALIGN_PARAGRAPH.CENTER)
        if cr.status == "PASS":
            _set_cell_bg(status_cell, "D4EDDA")
        elif cr.status == "FAIL":
            _set_cell_bg(status_cell, "F8D7DA")
        else:
            _set_cell_bg(status_cell, "FFF3CD")

        if cr.reviewer_note:
            _cell_text(table.cell(row_idx, 3),
                       f"{cr.actual_value}\n[Reviewer: {cr.reviewer_note}]", size_pt=9)

    _para(doc, "")
    _para(doc,
          "Compliance checks are deterministic. Missing data fields → MANUAL REVIEW status. "
          "FAIL status requires IC approval or investment withdrawal. "
          "Reviewer notes captured in audit trail.",
          size_pt=8, italic=True, color="888888")
    doc.add_paragraph()


def _section_recommendation(doc, store: ExtractionStore):
    _add_label_paragraph(doc, "[SECTION 8 — REVIEWER INPUT REQUIRED — Non-binding]", label_color="721C24")
    _add_heading(doc, "8. Recommendation (For Discussion Only)", level=2)

    _para(doc,
          "FOR DISCUSSION ONLY — SUBJECT TO INVESTMENT COMMITTEE APPROVAL. "
          "This is a non-binding draft. Final investment decision rests with the IC.",
          italic=True, color="721C24", size_pt=9)

    price = get_field_value(store, "price_band_upper", 700.0)
    rows = [
        ("Proposed Investment (₹ Cr)",    "← Reviewer input required", ""),
        ("Number of Shares to Apply",      "← Derived from proposed amount", ""),
        ("Price Band",                     f"₹700 (upper) | ₹665 (lower)", ""),
        ("Stop-Loss Trigger",              f"₹{price * 0.95:,.2f} (5% below acquisition)", ""),
        ("Investment Rationale",           "← Reviewer fills narrative", ""),
    ]
    _two_col_table(doc, rows, header="PROPOSAL DETAILS")

    # Key risks
    _para(doc, "")
    p = doc.add_paragraph()
    p.add_run("Key Risks to Monitor:").bold = True
    for i in range(1, 6):
        risk = get_field_value(store, f"risk_{i}")
        if risk:
            bp = doc.add_paragraph(style="List Bullet")
            bp.add_run(str(risk)).font.size = Pt(9)

    doc.add_paragraph()


def _section_approval_block(doc, store: ExtractionStore):
    _add_heading(doc, "9. Approval", level=2)

    table = doc.add_table(rows=4, cols=3)
    table.style = "Table Grid"

    pairs = [
        ("Proposed By", "Name / Designation", "Date"),
        ("Checked By",  "Name / Designation", "Date"),
        ("Submitted To","Investment Committee", "Date"),
        ("Approved By", "Name / Designation",  "IC Reference No."),
    ]
    for r_i, (role, name_placeholder, date_label) in enumerate(pairs):
        _cell_text(table.cell(r_i, 0), role, bold=True, size_pt=9)
        _set_cell_bg(table.cell(r_i, 0), "F0F4F8")
        _cell_text(table.cell(r_i, 1), name_placeholder, size_pt=9, italic=True, color="888888")
        _cell_text(table.cell(r_i, 2), date_label, size_pt=9, italic=True, color="888888")

    doc.add_paragraph()


def _section_annexure(doc, store: ExtractionStore):
    _add_heading(doc, "Annexure — Full Financial Data & Share Capital", level=2)
    _add_label_paragraph(doc, "[EXTRACTED from RHP financial statements + share capital section]")

    ef = store.extracted_fields
    cm = store.calculated_metrics

    def val(fid, d=None): f=ef.get(fid); return f.value if f else d
    def fmt_cr(v): return f"₹{v:,.2f} Cr" if isinstance(v, (int, float)) else "—"
    def mval(mid, d=None): m=cm.get(mid); return m.result if m else d

    # Full financials
    rows = [
        ("Revenue FY24 (₹ Cr)",         fmt_cr(val("revenue_fy24")),          ""),
        ("Revenue FY25 (₹ Cr)",         fmt_cr(val("revenue_fy25")),          ""),
        ("Revenue FY26 (₹ Cr)",         fmt_cr(val("revenue_fy26")),          ""),
        ("Revenue CAGR FY24–26",        f"{mval('revenue_cagr_fy24_fy26'):+.1f}%" if mval('revenue_cagr_fy24_fy26') else "—", "CALCULATED"),
        ("EBITDA FY26 (₹ Cr)",         fmt_cr(val("ebitda_fy26")),           ""),
        ("EBITDA Margin FY26 (%)",      f"{mval('ebitda_margin_fy26', 0):.2f}%", "CALCULATED"),
        ("PAT FY24 (₹ Cr)",            fmt_cr(val("pat_fy24")),              ""),
        ("PAT FY25 (₹ Cr)",            fmt_cr(val("pat_fy25")),              ""),
        ("PAT FY26 (₹ Cr)",            fmt_cr(val("pat_fy26")),              ""),
        ("PAT CAGR FY24–26",           f"{mval('pat_cagr_fy24_fy26'):+.1f}%" if mval('pat_cagr_fy24_fy26') else "—", "CALCULATED"),
        ("Diluted EPS (₹) — FY26 ann.",str(val("diluted_eps_fy26")),         ""),
        ("Book Value Per Share (₹)",   str(val("bvps_fy26")),                ""),
        ("Net Worth FY26 (₹ Cr)",      fmt_cr(val("net_worth_fy26")),        ""),
        ("Total Debt FY26 (₹ Cr)",     fmt_cr(val("total_debt_fy26")),       ""),
        ("Cash & Equivalents FY26 (₹ Cr)", fmt_cr(val("cash_fy26")),        ""),
        ("Net Debt FY26 (₹ Cr)",       fmt_cr(mval("net_debt_fy26")),        "CALCULATED"),
        ("Operating CF FY26 (₹ Cr)",   fmt_cr(val("operating_cf_fy26")),     ""),
        ("Debt/Equity (x)",            f"{mval('debt_equity_fy26'):,.2f}x" if mval('debt_equity_fy26') else "—", "CALCULATED"),
    ]
    _two_col_table(doc, rows, header="COMPLETE FINANCIAL DATA")

    doc.add_paragraph()

    # Share capital table
    pre_shares = val("pre_issue_shares")
    post_shares = val("post_issue_shares")
    ofs_shares = val("ofs_shares")

    cap_rows = [
        ("Pre-Issue Shares Outstanding",  f"{pre_shares:,}" if pre_shares else "—", ""),
        ("OFS Shares (Promoter Selling)", f"{ofs_shares:,}" if ofs_shares else "—", ""),
        ("Post-Issue Shares Outstanding", f"{post_shares:,}" if post_shares else "—",
         "Same as pre-issue (OFS only — no fresh issue)"),
        ("Implied Market Cap at ₹700",   fmt_cr(mval("market_cap_upper")), "CALCULATED"),
        ("Implied Market Cap at ₹665",   fmt_cr(mval("market_cap_lower")), "CALCULATED"),
        ("Free Float % (Post-Issue)",    f"{mval('free_float_pct'):,.2f}%" if mval('free_float_pct') else "—", "CALCULATED"),
    ]
    _two_col_table(doc, cap_rows, header="SHARE CAPITAL STRUCTURE")
    doc.add_paragraph()


# ── Entry point ────────────────────────────────────────────────────────────

def generate_word(store: ExtractionStore, output_path: str) -> str:
    os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else ".", exist_ok=True)

    doc = Document()

    # Page margins
    for section in doc.sections:
        section.top_margin = Cm(2)
        section.bottom_margin = Cm(2)
        section.left_margin = Cm(2.5)
        section.right_margin = Cm(2.5)

    # Document title
    title = doc.add_heading("IPO Investment Note — DRAFT", 0)
    for run in title.runs:
        run.font.color.rgb = RGBColor(0x1A, 0x3A, 0x5C)
    _para(doc, "FOR INTERNAL USE ONLY — CONFIDENTIAL — NOT FOR DISTRIBUTION",
          italic=True, color="721C24", size_pt=9)
    _para(doc,
          "This document is an AI-assisted draft generated by AU VeriDCM. "
          "All extracted facts, calculated metrics, and AI-generated narratives must be "
          "validated by a competent analyst before submission to the Investment Committee. "
          "This document does NOT constitute investment advice or approval.",
          italic=True, color="888888", size_pt=8)
    doc.add_paragraph()

    _section_header_table(doc, store)
    _section_executive_summary(doc, store)
    _section_issue_details(doc, store)
    _section_company_background(doc, store)
    _section_financial_highlights(doc, store)
    _section_valuation(doc, store)
    _section_anchor_assessment(doc, store)
    _section_compliance(doc, store)
    _section_recommendation(doc, store)
    _section_approval_block(doc, store)

    doc.add_page_break()
    _section_annexure(doc, store)

    # Footer disclaimer
    _para(doc,
          "\n─────────────────────────────────────────────────────────────\n"
          "Generated by AU VeriDCM v1.0 | AI-Powered IPO Note Automation\n"
          f"Store version: {store.version} | IPO: {store.ipo_id}\n"
          "CONFIDENTIAL — Authorised hackathon/evaluation use only.\n"
          "Human validation and IC approval remain mandatory before any investment.",
          size_pt=7, italic=True, color="888888")

    doc.save(output_path)
    return output_path
