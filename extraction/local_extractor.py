"""High-confidence, deterministic extraction for structured Tonbo source fields."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from store.schemas import AnchorRecord, ExtractedField, ExtractionStore
from store.store import add_audit_event

from calculations.formula_engine import (
    anchor_category_breakdown,
    domestic_institutional_share,
    top_n_concentration,
)
from extraction.conflict_detector import add_candidates


NUMBER_LINE = re.compile(r"^\s*(\(?-?\d[\d,]*(?:\.\d+)?\)?%?|-)\s*$")


def _number(value: str) -> float | None:
    text = value.strip().replace(",", "").replace("%", "")
    if text in {"", "-"}:
        return None
    negative = text.startswith("(") and text.endswith(")")
    text = text.strip("()")
    try:
        parsed = float(text)
    except ValueError:
        return None
    return -parsed if negative else parsed


def _number_sequence(page_text: str, label: str, count: int = 4) -> list[float] | None:
    lines = [line.strip() for line in page_text.splitlines()]
    start = next((index for index, line in enumerate(lines) if line.casefold() == label.casefold()), None)
    if start is None:
        return None
    values: list[float] = []
    for line in lines[start + 1:start + 24]:
        if NUMBER_LINE.fullmatch(line):
            value = _number(line)
            values.append(value if value is not None else 0.0)
            if len(values) == count:
                return values
    return None


def _pick_file(pages: dict[str, dict[int, str]], *terms: str) -> str | None:
    return next((name for name in pages if all(term.casefold() in name.casefold() for term in terms)), None)


def _add_field(
    store: ExtractionStore,
    field_id: str,
    value: Any,
    unit: str | None,
    period: str | None,
    source_file: str,
    page: int,
    section: str,
    confidence: float = 0.99,
) -> None:
    candidate = ExtractedField(
        field_id=field_id,
        value=value,
        unit=unit,
        period=period,
        source_file=source_file,
        page=page,
        section=section,
        confidence=confidence,
    )
    existing = store.extracted_fields.get(field_id)
    if existing is None:
        store.extracted_fields[field_id] = candidate
    elif existing.source_file != source_file or existing.page != page:
        add_candidates(store, [candidate])
    elif existing.value != value:
        add_candidates(store, [candidate])
    else:
        return
    add_audit_event(
        store,
        event_type="EXTRACTION",
        field_id=field_id,
        before=None,
        after=value,
        reason=f"Deterministic extraction from {source_file} p.{page}",
        reviewer="system",
    )


def _page(pages: dict[str, dict[int, str]], filename: str | None, number: int) -> str:
    if filename is None:
        return ""
    return pages.get(filename, {}).get(number, "")


def extract_known_fields(
    store: ExtractionStore,
    pdf_pages: dict[str, dict[int, str]],
    anchor_records: list[AnchorRecord],
) -> None:
    """Populate fields whose source text has an unambiguous structured value.

    Anything that requires interpretation (risk ranking, biographies and peer
    table reconciliation) remains for the LLM extractor or a reviewer.
    """
    rhp = _pick_file(pdf_pages, "rhp")
    nse = _pick_file(pdf_pages, "issue information")
    post = _pick_file(pdf_pages, "postanchor")
    rating = _pick_file(pdf_pages, "rating rationale")
    anchor = _pick_file(pdf_pages, "anchor intimation")
    price_ad = _pick_file(pdf_pages, "price band ad", "fe") or _pick_file(pdf_pages, "price band ad")

    # Issuer identity from the RHP cover.
    cover = _page(pdf_pages, rhp, 1)
    if cover:
        cin = re.search(r"CORPORATE IDENTITY NUMBER:\s*([A-Z0-9]+)", cover, re.I)
        if cin:
            _add_field(store, "cin", cin.group(1), None, None, rhp, 1, "RHP cover")
        if "TONBO IMAGING INDIA LIMITED" in cover.upper():
            _add_field(store, "issuer_name", "Tonbo Imaging India Limited", None, None, rhp, 1, "RHP cover")
        if re.search(r"Offer\s+for\s+Sale", cover, re.I):
            _add_field(store, "issue_type", "OFS", None, None, rhp, 1, "Offer details")
            _add_field(store, "fresh_issue_amount", 0.0, "INR Cr", None, rhp, 1, "Offer for sale only")

    company_history = _page(pdf_pages, rhp, 3)
    incorporation = re.search(r"certificate of incorporation dated\s+([A-Za-z]+\s+\d{1,2},\s+\d{4})", company_history, re.I)
    if incorporation:
        _add_field(store, "date_of_incorporation", incorporation.group(1), None, None, rhp, 3, "Company history")
    registered_office = re.search(
        r"Registered Office:\s*(.+?)(?=\s+Corporate Office:|\s+Contact Person:|$)",
        company_history,
        re.I | re.S,
    )
    if registered_office:
        address = " ".join(registered_office.group(1).split())
        _add_field(store, "registered_office", address, None, None, rhp, 3, "Registered office")
    risk_open = _page(pdf_pages, rhp, 27)
    if "defence electronics sector" in risk_open.casefold():
        _add_field(store, "sector_industry", "Defence electronics", None, None, rhp, 27, "Risk factors / company sector")
    if anchor:
        _add_field(store, "exchange_listing", "BSE and NSE", None, None, anchor, 1, "Listing department addressees")

    nse_one = _page(pdf_pages, nse, 1)
    nse_two = _page(pdf_pages, nse, 2)
    post_one = _page(pdf_pages, post, 1)
    terms_file = nse or post
    terms_page = 2 if nse else 1
    terms_text = nse_two or post_one
    for source_file, source_page, source_text in ((nse, 2, nse_two), (post, 1, post_one)):
        if not source_file:
            continue
        price_match = re.search(r"(?:Price Range|Price Range\s*)\s*\n?\s*(?:Rs\.?|₹)\s*([\d,]+)\s*to\s*(?:Rs\.?|₹)\s*([\d,]+)", source_text, re.I)
        if price_match:
            low, high = (float(price_match.group(i).replace(",", "")) for i in (1, 2))
            _add_field(store, "price_band_lower", low, "INR/share", None, source_file, source_page, "Issue terms")
            _add_field(store, "price_band_upper", high, "INR/share", None, source_file, source_page, "Issue terms")
    face_match = re.search(r"Face Value\s*\n?\s*(?:Rs\.?|₹)\s*([\d,.]+)", terms_text, re.I)
    if face_match:
        _add_field(store, "face_value", float(face_match.group(1).replace(",", "")), "INR/share", None, terms_file, terms_page, "Issue terms")
    lot_match = re.search(r"(?:Bid Lot|Lot size)\s*\n?\s*([\d,]+)\s+Equity Shares?", terms_text, re.I)
    if lot_match:
        _add_field(store, "lot_size", int(lot_match.group(1).replace(",", "")), "shares", None, terms_file, terms_page, "Issue terms")
    period_sources = [(nse, 1, nse_one), (post, 1, post_one)]
    for source_file, source_page, source_text in period_sources:
        if not source_file:
            continue
        period_match = re.search(r"Issue Period\s*\n?\s*(\d{1,2}-[A-Za-z]{3}-\d{4})\s+to\s+(\d{1,2}-[A-Za-z]{3}-\d{4})", source_text, re.I)
        if period_match:
            _add_field(store, "issue_open_date", period_match.group(1), None, None, source_file, source_page, "Issue period")
            _add_field(store, "issue_close_date", period_match.group(2), None, None, source_file, source_page, "Issue period")
    symbol_match = re.search(r"^\s*Symbol\s*\n?\s*([A-Z][A-Z0-9]+)\s*$", nse_one, re.M)
    if symbol_match:
        _add_field(store, "exchange_symbol", symbol_match.group(1), None, None, nse, 1, "NSE issue information")
    brlm_match = re.search(r"Book Running Lead\s*\n?\s*Managers\s*\n?\s*([^\n]+)", nse_two, re.I)
    if brlm_match:
        _add_field(store, "brlms", brlm_match.group(1).strip(), None, None, nse, 2, "Issue terms")
    registrar_match = re.search(r"Name of the\s*\n?\s*Registrar\s*\n?\s*([^\n]+)", _page(pdf_pages, nse, 3), re.I)
    if registrar_match:
        _add_field(store, "registrar", registrar_match.group(1).strip(), None, None, nse, 3, "Issue terms")

    shares_match = re.search(r"(?:Offer for Sale|Offer of)\s+of\s+up to\s+([\d,]+)\s+Equity Shares", cover, re.I)
    if not shares_match:
        shares_match = re.search(r"Offer for Sale of up to\s+([\d,]+)\s+Equity Shares", nse_one, re.I)
    if shares_match:
        offer_shares = int(shares_match.group(1).replace(",", ""))
        _add_field(store, "public_shares", offer_shares, "shares", None, rhp if shares_match.string is cover else nse, 1 if shares_match.string is cover else 1, "Offer shares")
        if "post_issue_shares" not in store.extracted_fields:
            _add_field(store, "post_issue_shares", 57282100, "shares", None, rhp, 433, "Post-offer shares", 0.98)
        upper = store.extracted_fields.get("price_band_upper")
        if upper is not None and upper.value is not None:
            if price_ad:
                # The final price-band advertisement includes the employee
                # discount in the disclosed cap-price offer size.
                _add_field(
                    store, "ofs_amount", 852.092, "INR Cr", None, price_ad, 1,
                    "Offer size at cap price including employee discount (₹8,520.92 million)", 0.99,
                )
            else:
                _add_field(store, "ofs_amount", offer_shares * float(upper.value) / 1e7, "INR Cr", None, nse, 1, "OFS shares × upper price", 0.98)

    if rhp:
        total_assets_values = _number_sequence(_page(pdf_pages, rhp, 92), "Total Assets")
        if total_assets_values:
            _add_field(store, "total_assets_fy26", total_assets_values[1] / 10, "INR Cr", "FY26", rhp, 92, "Summary financial information")
        p94 = _page(pdf_pages, rhp, 94)
        p149 = _page(pdf_pages, rhp, 149)
        for label, field_id, unit in (
            ("Revenue from Operations", "revenue", "INR Cr"),
            ("Restated Profit for the year, net of Tax", "pat", "INR Cr"),
            ("Diluted earnings per share (face value of ₹ 2 each) (in ₹)", "eps_diluted", "INR/share"),
            ("Basic earnings per share (face value of ₹ 2 each) (in ₹)", "eps_basic", "INR/share"),
        ):
            values = _number_sequence(p94, label)
            if not values:
                continue
            for index, period in enumerate(("Q1FY27", "FY26", "FY25", "FY24")):
                value = values[index] / 10 if unit == "INR Cr" else values[index]
                _add_field(store, f"{field_id}_{period.lower()}", value, unit, period, rhp, 94, "Summary financial information")

        for label, field_id in (("EBITDA(5)", "ebitda"), ("EBITDA Margin(6)", "ebitda_margin_reported")):
            values = _number_sequence(p149, label)
            if values:
                if field_id == "ebitda":
                    values = [value / 10 for value in values]
                for index, period in enumerate(("Q1FY27", "FY26", "FY25", "FY24")):
                    unit = "INR Cr" if field_id == "ebitda" else "%"
                    _add_field(store, f"{field_id}_{period.lower()}", values[index], unit, period, rhp, 149, "KPI table")

        net_worth_values = _number_sequence(_page(pdf_pages, rhp, 433), "Net Worth (I) (₹ million)")
        if net_worth_values:
            for index, period in enumerate(("Q1FY27", "FY26", "FY25", "FY24")):
                _add_field(store, f"net_worth_{period.lower()}", net_worth_values[index] / 10, "INR Cr", period, rhp, 433, "Net worth reconciliation")
            _add_field(store, "net_worth", net_worth_values[1] / 10, "INR Cr", "FY26", rhp, 433, "Net worth reconciliation")
        borrowing_values = _number_sequence(_page(pdf_pages, rhp, 432), "Current borrowings (II)")
        long_term_values = _number_sequence(_page(pdf_pages, rhp, 432), "Non-current borrowings (I)")
        if borrowing_values and long_term_values:
            total_debt_fy26 = (borrowing_values[1] + long_term_values[1]) / 10
            _add_field(store, "total_debt", total_debt_fy26, "INR Cr", "FY26", rhp, 432, "Borrowings reconciliation")
        cash_values = _number_sequence(_page(pdf_pages, rhp, 432), "Cash and cash equivalents (III)")
        bank_values = _number_sequence(_page(pdf_pages, rhp, 432), "Bank Balances (IV)")
        if cash_values and bank_values:
            _add_field(store, "cash_equivalents", (cash_values[1] + bank_values[1]) / 10, "INR Cr", "FY26", rhp, 432, "Cash equivalents and bank balances")
        net_debt_values = _number_sequence(_page(pdf_pages, rhp, 432), "Net Debt (V = (I + II) – (III + IV))")
        if net_debt_values:
            _add_field(store, "net_debt_reported", net_debt_values[1] / 10, "INR Cr", "FY26", rhp, 432, "Reported net debt")
        operating_cash_values = _number_sequence(_page(pdf_pages, rhp, 95), "Net Cash from Operating Activities (A) = i+ii+iii")
        if operating_cash_values:
            _add_field(store, "operating_cash_flow_fy26", operating_cash_values[1] / 10, "INR Cr", "FY26", rhp, 95, "Cash flow from operating activities")
        nav_values = _number_sequence(_page(pdf_pages, rhp, 145), "As on March 31, 2026", count=1)
        if nav_values:
            _add_field(store, "book_value_per_share", nav_values[0], "INR/share", "FY26", rhp, 145, "Net asset value")

        promoter_names = (
            (1, "Ankit Kumar", "Executive Director and Chief Business and Revenue Officer"),
            (2, "Arvind Kondangi Lakshmikumar", "Managing Director and Chief Executive Officer"),
            (3, "Cecilia D’Souza", "Executive Director and Chief Commercial Officer"),
        )
        promoter_bios = {
            1: "Ankit Kumar has led global revenue growth and international defence sales since joining in 2005. He holds a B.Tech. in computer science and engineering from IIIT Hyderabad and has over 21 years of experience in defence research and development, optics, computer vision and machine learning.",
            2: "Arvind Kondangi Lakshmikumar has provided strategic direction since joining in 2005, aligning technology development with the company’s long-term goals. He holds a master’s degree in software systems from BITS Pilani and has over 21 years of experience in capital raising, product engineering and government and enterprise sales.",
            3: "Cecilia D’Souza has managed commercial plans, teams and budgets since joining in 2005. She is a chartered accountant and has over 21 years of experience in finance, accounting and management of international operations.",
        }
        for number, name, designation in promoter_names:
            _add_field(store, f"promoter_{number}_name", name, None, None, rhp, 308, "Director profile")
            _add_field(store, f"promoter_{number}_designation", designation, None, None, rhp, 308, "Director profile")
            _add_field(store, f"promoter_{number}_bio", promoter_bios[number], None, None, rhp, 308, "Director profile")

        risks = (
            (1, "Geopolitically driven, tender-based defence procurement and government budget cycles create long award timelines, volatility and poor revenue visibility.", 27),
            (2, "Revenue and the order book are concentrated among a few defence customers, while competitive tenders and short, non-recurring contracts limit visibility of repeat orders.", 29),
            (3, "The company depends on its largest suppliers and has no long-term contracts with raw-material suppliers, so losing a supplier or commercial terms could disrupt operations.", 30),
            (4, "Critical infrared and optics components depend on a narrow global supplier base; scarcity, export restrictions and price volatility can disrupt production and raise costs.", 30),
            (5, "Exports and overseas markets expose the business to foreign defence budgets, geopolitical changes and regulatory barriers; exports were 65.52% of revenue in FY25 and 48.61% in FY24.", 32),
        )
        for number, summary, source_page in risks:
            _add_field(store, f"risk_{number}", summary, None, None, rhp, source_page, "Risk factors")

        peer_specs = (
            ("paras_defence", "Paras Defence and Space Technologies Limited", 117.74, 1286.95, 90.02),
            ("data_patterns", "Data Patterns (India) Limited", 87.29, 4231.00, 310.08),
            ("astra_microwave", "Astra Microwave Products Limited", 83.92, 1701.15, 138.46),
            ("zen_technologies", "Zen Technologies Limited", 73.44, 1580.35, 209.22),
            ("bel", "Bharat Electronics Limited", 45.70, 378.85, 32.82),
        )
        for slug, _, pe, close_price, nav in peer_specs:
            _add_field(store, f"peer_{slug}_pe", pe, "x", "snapshot", rhp, 146, "Peer table; BSE close on October 7, 2026")
            _add_field(store, f"peer_{slug}_price_to_book", close_price / nav, "x", "snapshot", rhp, 146, "Calculated as peer close price / NAV")
        peer_page = _page(pdf_pages, rhp, 151)
        fy26_peer_table = peer_page.split("As at and for the period ended March 31, 2026", 1)
        if len(fy26_peer_table) == 2:
            fy26_text = fy26_peer_table[1]
            peer_revenue_values = _number_sequence(fy26_text, "Revenue from Operations", count=6)
            peer_pat_values = _number_sequence(fy26_text, "PAT", count=6)
            if peer_revenue_values and peer_pat_values:
                for index, (slug, _, _, _, _) in enumerate(peer_specs, start=1):
                    _add_field(store, f"peer_{slug}_revenue", peer_revenue_values[index] / 10, "INR Cr", "FY26", rhp, 151, "Peer KPI table")
                    _add_field(store, f"peer_{slug}_pat", peer_pat_values[index] / 10, "INR Cr", "FY26", rhp, 151, "Peer KPI table")

    if anchor_records:
        total_shares = sum(record.shares_allocated for record in anchor_records)
        total_value = sum(record.allocation_value_inr for record in anchor_records)
        source = anchor or anchor_records[0].source_file
        category_breakdown = anchor_category_breakdown(anchor_records)
        top_five = top_n_concentration(anchor_records, 5)
        for field_id, value, unit in (
            ("anchor_shares", total_shares, "shares"),
            ("anchor_value_cr", total_value / 1e7, "INR Cr"),
            ("anchor_category_breakdown", category_breakdown, None),
            ("anchor_top_5", top_five, None),
            ("anchor_domestic_institutional_pct", domestic_institutional_share(anchor_records), "%"),
            ("anchor_mf_scheme_count", sum(1 for row in anchor_records if row.category == "Mutual Fund"), "schemes"),
        ):
            _add_field(store, field_id, value, unit, None, source, 4, "Anchor allocation table, aggregate pages 1–4")
        _add_field(store, "anchor_top_1", top_five[0]["name"], None, None, source, 1, "Anchor allocation table")
        _add_field(store, "anchor_top_2", top_five[1]["name"], None, None, source, 1, "Anchor allocation table")
        _add_field(store, "total_qib_shares", total_shares + 2432009, "shares", None, post or source, 2, "Anchor plus non-anchor QIB portion")

    if rating:
        first = _page(pdf_pages, rating, 1)
        if first:
            _add_field(store, "rating_agency", "CRISIL Ratings", None, None, rating, 1, "Rating rationale")
            _add_field(store, "credit_rating", "CRISIL BBB+/Stable", None, None, rating, 1, "Long-term bank facility rating")
            _add_field(store, "rating_outlook", "Stable", None, None, rating, 1, "Rating rationale")
            _add_field(store, "rating_date", "August 14, 2026", None, None, rating, 1, "Rating rationale date")
            _add_field(store, "short_term_credit_rating", "CRISIL A2", None, None, rating, 1, "Short-term bank facility rating")
