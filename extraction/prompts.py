"""Field definitions and extraction instructions for the eight A field groups."""
from __future__ import annotations


# Each tuple is (field ID, human-readable definition, unit, period, mandatory).
FIELD_GROUPS: dict[int, list[tuple[str, str, str | None, str | None, bool]]] = {
    1: [
        ("issuer_name", "Legal issuer name", None, None, True),
        ("cin", "Corporate Identification Number", None, None, False),
        ("sector_industry", "Sector and industry", None, None, False),
        ("date_of_incorporation", "Date of incorporation", None, None, False),
        ("issue_type", "Issue type: Fresh, OFS, or combo", None, None, True),
        ("fresh_issue_amount", "Fresh issue amount", "INR Cr", None, False),
        ("ofs_amount", "Offer for sale amount", "INR Cr", None, False),
        ("face_value", "Face value per share", "INR/share", None, True),
        ("price_band_lower", "Lower price band", "INR/share", None, True),
        ("price_band_upper", "Upper price band", "INR/share", None, True),
        ("lot_size", "Minimum lot size", "shares", None, True),
        ("issue_open_date", "Issue opening date", None, None, True),
        ("issue_close_date", "Issue closing date", None, None, True),
        ("listing_date", "Listing date", None, None, False),
        ("brlms", "Book running lead managers", None, None, True),
        ("registrar", "Issue registrar", None, None, True),
        ("exchange_listing", "Stock exchange listing venues", None, None, True),
    ],
    2: [
        ("revenue_fy24", "Revenue from operations for FY24", "INR Cr", "FY24", True),
        ("revenue_fy25", "Revenue from operations for FY25", "INR Cr", "FY25", True),
        ("revenue_fy26", "Revenue from operations for FY26", "INR Cr", "FY26", True),
        ("revenue_q1fy27", "Revenue from operations for Q1FY27", "INR Cr", "Q1FY27", False),
        ("ebitda_fy24", "EBITDA for FY24", "INR Cr", "FY24", False),
        ("ebitda_fy25", "EBITDA for FY25", "INR Cr", "FY25", False),
        ("ebitda_fy26", "EBITDA for FY26", "INR Cr", "FY26", True),
        ("pat_fy24", "Profit after tax for FY24", "INR Cr", "FY24", True),
        ("pat_fy25", "Profit after tax for FY25", "INR Cr", "FY25", True),
        ("pat_fy26", "Profit after tax for FY26", "INR Cr", "FY26", True),
        ("eps_basic_fy26", "Basic EPS for FY26", "INR/share", "FY26", False),
        ("eps_diluted_fy26", "Diluted EPS for FY26", "INR/share", "FY26", True),
        ("eps_basic_q1fy27", "Basic EPS for Q1FY27", "INR/share", "Q1FY27", False),
        ("eps_diluted_q1fy27", "Diluted EPS for Q1FY27", "INR/share", "Q1FY27", False),
        ("book_value_per_share", "Book value per share", "INR/share", "FY26", False),
        ("net_worth", "Net worth", "INR Cr", "FY26", True),
        ("total_debt", "Total debt", "INR Cr", "FY26", False),
        ("cash_equivalents", "Cash and cash equivalents", "INR Cr", "FY26", False),
        ("net_debt_reported", "Reported net debt, if stated", "INR Cr", "FY26", False),
        ("operating_cash_flow_fy26", "Net cash from operating activities for FY26", "INR Cr", "FY26", False),
    ],
    3: [
        ("post_issue_shares", "Post-issue shares outstanding", "shares", None, True),
        ("market_cap_lower", "Implied market capitalization at lower band", "INR Cr", None, True),
        ("market_cap_upper", "Implied market capitalization at upper band", "INR Cr", None, True),
        ("enterprise_value_reported", "Enterprise value if reported", "INR Cr", None, False),
        ("pe_lower_reported", "P/E at lower band if reported", "x", None, False),
        ("pe_upper_reported", "P/E at upper band if reported", "x", None, False),
        ("ev_ebitda_reported", "EV/EBITDA if reported", "x", None, False),
        ("price_to_book_reported", "Price/book if reported", "x", None, False),
        ("ev_sales_reported", "EV/sales if reported", "x", None, False),
        ("free_float_pct", "Post-issue free float percentage", "%", None, False),
    ],
    4: [
        (f"peer_{peer.lower().replace(' ', '_')}_{metric}", f"{peer}: {label}", unit, "snapshot", False)
        for peer in ("Paras Defence", "Data Patterns", "Astra Microwave", "Zen Technologies", "BEL")
        for metric, label, unit in (
            ("pe", "P/E", "x"), ("ev_ebitda", "EV/EBITDA", "x"),
            ("price_to_book", "price/book", "x"), ("revenue", "revenue", "INR Cr"),
            ("pat", "PAT", "INR Cr"), ("market_cap", "market capitalization", "INR Cr"),
        )
    ],
    5: [
        (f"risk_{number}", f"Top key risk {number}, one-line summary", None, None, number <= 3)
        for number in range(1, 6)
    ],
    6: [
        (f"promoter_{number}_{part}", f"Promoter {number} {label}", None, None, number == 1 and part == "name")
        for number in range(1, 4)
        for part, label in (("name", "name"), ("designation", "designation"), ("bio", "brief biography"))
    ],
    7: [
        ("rating_agency", "Credit rating agency", None, None, True),
        ("credit_rating", "Credit rating", None, None, True),
        ("rating_outlook", "Rating outlook", None, None, True),
        ("rating_date", "Date of rating", None, None, False),
    ],
    # B handoff fields that need an RHP summary for the IC note.
    9: [
        ("business_description", "One-line business description for an IC note", None, None, False),
    ],
    10: [
        (f"competitive_strength_{number}", f"Competitive strength {number}, one-line summary", None, None, False)
        for number in range(1, 6)
    ],
}


GROUP_INSTRUCTIONS = {
    1: "Extract issuer identity and issue terms. Distinguish dates and amounts exactly as written.",
    2: "Extract audited financial information. Keep each value attached to its stated fiscal period and unit. Do not annualise quarterly EPS.",
    3: "Extract post-issue share count, valuation metrics and free float. Preserve the source's stated basis and do not derive a missing value.",
    4: "Extract peer-comparison table values exactly. Do not substitute current market data or infer blank cells.",
    5: "Summarise the five most material risk factors in one line each and cite the page where each risk is stated.",
    6: "Extract promoter names, designations and concise bios. Leave unused promoter slots null.",
    7: "Extract rating agency, rating, outlook and rating date from the rating rationale.",
    9: "Write one concise company business description from the RHP business overview. Mark the content as AI-generated for reviewer confirmation and cite the source page.",
    10: "Extract five distinct competitive strengths from the RHP strengths section. Keep each bullet factual, concise and source-cited; leave unused slots null.",
}


def group_prompt(group_id: int) -> str:
    if group_id not in FIELD_GROUPS:
        raise KeyError(f"Unknown LLM field group: {group_id}")
    fields = "\n".join(
        f"- {field_id}: {definition}; unit={unit or 'none'}; period={period or 'none'}; mandatory={mandatory}"
        for field_id, definition, unit, period, mandatory in FIELD_GROUPS[group_id]
    )
    return (
        "Extract only the listed fields from the supplied source pages. "
        "Return one record for every listed field. Use null and confidence below 0.5 when a value is not found. "
        "Do not calculate, guess, or use outside knowledge. Cite the source file and one-based source page for every value. "
        "Confidence must reflect how directly the source supports the value.\n\n"
        f"Group instruction: {GROUP_INSTRUCTIONS[group_id]}\n\nFields:\n{fields}"
    )
