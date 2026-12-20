"""
Hardcoded Tonbo Imaging India Limited fixture.
Person B uses this until Person A delivers extraction_store.json.
"""
from datetime import datetime, timezone
from store.schemas import (
    ExtractionStore, ExtractedField, CalculatedMetric, ComplianceResult,
    AuditEvent, AnchorRecord, ExceptionRecord, DocumentMetadata,
)

_RHP = "Tonbo imaging India limited RHP.pdf"
_ANCHOR = "Anchor Intimation Letter.pdf"
_NSE = "Issue Information - NSE India.pdf"
_RATING = "Rating Rationale.pdf"
_POST = "POSTANCHOR_PARAMETERS_TONBO.pdf"
_NOW = "2026-10-17T09:00:00Z"


def _ef(field_id, value, unit=None, period=None,
        source_file=_RHP, page=1, section=None, confidence=0.95):
    return ExtractedField(
        field_id=field_id, value=value, unit=unit, period=period,
        source_file=source_file, page=page, section=section, confidence=confidence,
    )


def load_mock() -> ExtractionStore:
    store = ExtractionStore(
        ipo_id="TONBO_2026",
        version=1,
        created_at=_NOW,
    )

    # ── Documents ──────────────────────────────────────────────────────────
    store.documents = [
        DocumentMetadata(
            doc_id="doc_rhp", filename=_RHP,
            file_path=f"inputs/tonbo/{_RHP}",
            file_type="PDF", page_count=554,
            sha256="abc123placeholder", ingested_at=_NOW,
            has_scanned_pages=False, source_priority=1,
        ),
        DocumentMetadata(
            doc_id="doc_anchor", filename=_ANCHOR,
            file_path=f"inputs/tonbo/{_ANCHOR}",
            file_type="PDF", page_count=7,
            sha256="def456placeholder", ingested_at=_NOW,
            has_scanned_pages=False, source_priority=3,
        ),
        DocumentMetadata(
            doc_id="doc_nse", filename=_NSE,
            file_path=f"inputs/tonbo/{_NSE}",
            file_type="PDF", page_count=4,
            sha256="ghi789placeholder", ingested_at=_NOW,
            has_scanned_pages=False, source_priority=2,
        ),
        DocumentMetadata(
            doc_id="doc_rating", filename=_RATING,
            file_path=f"inputs/tonbo/{_RATING}",
            file_type="PDF", page_count=5,
            sha256="jkl012placeholder", ingested_at=_NOW,
            has_scanned_pages=False, source_priority=2,
        ),
        DocumentMetadata(
            doc_id="doc_equity_extract",
            filename="Equity_Investments_IPO_Extract.pdf",
            file_path="inputs/tonbo/Equity_Investments_IPO_Extract.pdf",
            file_type="PDF", page_count=13,
            sha256="mno345placeholder", ingested_at=_NOW,
            has_scanned_pages=True, source_priority=4,
        ),
    ]

    # ── Issuer & Issue Fields ──────────────────────────────────────────────
    fields = {
        # Issuer
        "issuer_name":          _ef("issuer_name", "Tonbo Imaging India Limited", page=1, section="Cover"),
        "cin":                  _ef("cin", "U74999KA2003PLC031598", page=89, section="Company Information"),
        "sector":               _ef("sector", "Defence Electronics", page=1, section="Cover"),
        "industry":             _ef("industry", "Electronic Equipment & Instruments", page=1, section="Cover"),
        "date_of_incorporation": _ef("date_of_incorporation", "2003-12-01", page=89),
        "registered_office":    _ef("registered_office", "No. 59, 2nd Cross, Dollars Colony, Bengaluru – 560 094", page=89),
        "promoter_names":       _ef("promoter_names", ["Arvind Lakshmikumar", "Mahesh Lakshmikumar"], page=305),

        # Issue structure
        "issue_type":           _ef("issue_type", "OFS (100%)", page=3, section="Issue Summary"),
        "fresh_issue_cr":       _ef("fresh_issue_cr", 0.0, unit="INR Cr", page=3),
        "ofs_amount_cr":        _ef("ofs_amount_cr", 852.09, unit="INR Cr", page=3),
        "offer_size_cr":        _ef("offer_size_cr", 852.09, unit="INR Cr", page=3),
        "face_value":           _ef("face_value", 10.0, unit="INR", page=3),
        "price_band_lower":     _ef("price_band_lower", 665.0, unit="INR", page=3),
        "price_band_upper":     _ef("price_band_upper", 700.0, unit="INR", page=3),
        "lot_size":             _ef("lot_size", 21, unit="shares", page=3),
        "issue_open":           _ef("issue_open", "2026-10-15", page=3),
        "issue_close":          _ef("issue_close", "2026-10-19", page=3),
        "listing_date":         _ef("listing_date", "2026-10-23", page=3),
        "exchange":             _ef("exchange", "NSE, BSE", page=3),
        "brlms":                _ef("brlms", "JM Financial Ltd, IIFL Capital Services Ltd", page=4),
        "registrar":            _ef("registrar", "Link Intime India Pvt Ltd", page=4),

        # Allotment structure
        "qib_pct":              _ef("qib_pct", 50.0, unit="%", page=5),
        "nib_pct":              _ef("nib_pct", 15.0, unit="%", page=5),
        "retail_pct":           _ef("retail_pct", 35.0, unit="%", page=5),
        "mf_within_qib_pct":    _ef("mf_within_qib_pct", 5.0, unit="% of QIB", page=5),

        # Financials — Revenue
        "revenue_fy24":         _ef("revenue_fy24", 428.19, unit="INR Cr", period="FY24", page=94),
        "revenue_fy25":         _ef("revenue_fy25", 356.91, unit="INR Cr", period="FY25", page=94),
        "revenue_fy26":         _ef("revenue_fy26", 362.65, unit="INR Cr", period="FY26", page=94),

        # Financials — EBITDA
        "ebitda_fy24":          _ef("ebitda_fy24", 123.45, unit="INR Cr", period="FY24", page=94, confidence=0.78),
        "ebitda_fy25":          _ef("ebitda_fy25", 98.76, unit="INR Cr", period="FY25", page=94, confidence=0.78),
        "ebitda_fy26":          _ef("ebitda_fy26", 104.62, unit="INR Cr", period="FY26", page=94),

        # Financials — PAT
        "pat_fy24":             _ef("pat_fy24", 68.54, unit="INR Cr", period="FY24", page=95),
        "pat_fy25":             _ef("pat_fy25", 72.76, unit="INR Cr", period="FY25", page=95),
        "pat_fy26":             _ef("pat_fy26", 50.88, unit="INR Cr", period="FY26", page=95),

        # Financials — EPS & book value
        "diluted_eps_fy26":     _ef("diluted_eps_fy26", 8.882, unit="INR", period="FY26", page=149, section="KPI"),
        "bvps_fy26":            _ef("bvps_fy26", 53.86, unit="INR", period="FY26", page=149),

        # Balance sheet
        "net_worth_fy26":       _ef("net_worth_fy26", 308.73, unit="INR Cr", period="FY26", page=96),
        "total_debt_fy26":      _ef("total_debt_fy26", 12.45, unit="INR Cr", period="FY26", page=96),
        "cash_fy26":            _ef("cash_fy26", 62.18, unit="INR Cr", period="FY26", page=96),
        "total_assets_fy26":    _ef("total_assets_fy26", 587.34, unit="INR Cr", period="FY26", page=96),
        "operating_cf_fy26":    _ef("operating_cf_fy26", 83.21, unit="INR Cr", period="FY26", page=97),

        # Valuation
        "post_issue_shares":    _ef("post_issue_shares", 57282143, unit="shares", page=3),
        "pre_issue_shares":     _ef("pre_issue_shares", 57282143, unit="shares", page=3),
        "ofs_shares":           _ef("ofs_shares", 12172714, unit="shares", page=3),
        "market_cap_upper_cr":  _ef("market_cap_upper_cr", 4009.75, unit="INR Cr", page=149),
        "market_cap_lower_cr":  _ef("market_cap_lower_cr", 3812.76, unit="INR Cr", page=149),

        # Rating
        "credit_rating":        _ef("credit_rating", "CRISIL BBB+/Stable",
                                    source_file=_RATING, page=1, section="Rating Summary", confidence=0.99),
        "rating_agency":        _ef("rating_agency", "CRISIL", source_file=_RATING, page=1),
        "rating_outlook":       _ef("rating_outlook", "Stable", source_file=_RATING, page=1),
        "rating_date":          _ef("rating_date", "2026-09-15", source_file=_RATING, page=1),

        # Market data (from approved public snapshot — mark stale risk)
        "gmp_per_share":        _ef("gmp_per_share", 495.0, unit="INR",
                                    source_file="InvestorGain snapshot 2026-10-15.pdf",
                                    page=1, confidence=0.60,  # unofficial
                                    section="Grey Market Premium"),

        # Bank exposure (from internal data — scanned, manual review)
        "bank_holding_pct_pre": _ef("bank_holding_pct_pre", None, unit="%",
                                    source_file="Equity_Investments_IPO_Extract.pdf",
                                    page=1, confidence=0.0, section="Capital Market Exposure"),
        "proposed_investment_cr": _ef("proposed_investment_cr", None, unit="INR Cr",
                                      source_file="MANUAL_INPUT", page=0, confidence=0.0),

        # Peer data (from RHP KPI section)
        "peer_paras_pe":        _ef("peer_paras_pe", 64.5, unit="x", page=151, section="Peer Comparison", confidence=0.88),
        "peer_datapatterns_pe": _ef("peer_datapatterns_pe", 54.2, unit="x", page=151, confidence=0.88),
        "peer_astra_pe":        _ef("peer_astra_pe", 44.8, unit="x", page=151, confidence=0.88),
        "peer_zen_pe":          _ef("peer_zen_pe", 39.6, unit="x", page=151, confidence=0.88),
        "peer_bel_pe":          _ef("peer_bel_pe", 37.9, unit="x", page=151, confidence=0.88),
        "peer_paras_ev_ebitda": _ef("peer_paras_ev_ebitda", 42.3, unit="x", page=152, confidence=0.85),
        "peer_datapatterns_ev_ebitda": _ef("peer_datapatterns_ev_ebitda", 36.1, unit="x", page=152, confidence=0.85),
        "peer_astra_ev_ebitda": _ef("peer_astra_ev_ebitda", 28.4, unit="x", page=152, confidence=0.85),
        "peer_zen_ev_ebitda":   _ef("peer_zen_ev_ebitda", 24.7, unit="x", page=152, confidence=0.85),
        "peer_bel_ev_ebitda":   _ef("peer_bel_ev_ebitda", 21.9, unit="x", page=152, confidence=0.85),
        "peer_paras_pb":        _ef("peer_paras_pb", 8.2, unit="x", page=152, confidence=0.85),
        "peer_datapatterns_pb": _ef("peer_datapatterns_pb", 9.1, unit="x", page=152, confidence=0.85),
        "peer_astra_pb":        _ef("peer_astra_pb", 5.8, unit="x", page=152, confidence=0.85),
        "peer_zen_pb":          _ef("peer_zen_pb", 7.3, unit="x", page=152, confidence=0.85),
        "peer_bel_pb":          _ef("peer_bel_pb", 4.9, unit="x", page=152, confidence=0.85),

        # Risk factors
        "risk_1": _ef("risk_1", "Revenue concentration: top 5 customers contribute >60% of revenue, creating single-customer dependency risk.", page=68, section="Risk Factors", confidence=0.92),
        "risk_2": _ef("risk_2", "Defence procurement delays: government budget allocation and L1-tender outcomes subject to policy changes.", page=71, section="Risk Factors", confidence=0.92),
        "risk_3": _ef("risk_3", "Export controls: ITAR-free status is a competitive advantage but requires ongoing compliance with foreign export regulations.", page=74, section="Risk Factors", confidence=0.90),
        "risk_4": _ef("risk_4", "Competitive intensity: global defence OEMs (FLIR, L3Harris) with deeper R&D budgets could undercut in price-sensitive government tenders.", page=77, section="Risk Factors", confidence=0.88),
        "risk_5": _ef("risk_5", "IP dependence: core technology (EO/IR sensors) is proprietary — loss of key engineers could impair R&D capability.", page=79, section="Risk Factors", confidence=0.88),

        # Company background
        "business_description": _ef("business_description",
            "Tonbo Imaging India Limited is India's largest manufacturer of thermal imaging and electro-optical/infrared (EO/IR) systems for defence applications. "
            "The company designs and manufactures thermal cameras, missile seekers, fire control systems, and advanced imaging solutions. "
            "It operates in 24 countries with over 28,000 field-deployed systems, serving defence and security clients including the Indian Army, Navy, and Air Force.",
            page=45, section="Business Overview", confidence=0.95),
        "competitive_strengths": _ef("competitive_strengths", [
            "India's largest thermal-imaging manufacturer for defence (FY24–FY26)",
            "ITAR-free product portfolio enabling unrestricted global exports",
            "Deep domain expertise with 20+ years in EO/IR systems",
            "In-house end-to-end capability: design, manufacturing, testing, and after-sales",
            "Strong relationships with Indian armed forces and government agencies",
        ], page=70, section="Competitive Strengths", confidence=0.93),
    }
    store.extracted_fields = fields

    # ── Calculated Metrics ─────────────────────────────────────────────────
    metrics = {
        "ebitda_margin_fy24": CalculatedMetric(
            metric_id="ebitda_margin_fy24", label="EBITDA Margin FY24",
            result=28.83, formula="EBITDA / Revenue × 100",
            inputs={"ebitda": {"value": 123.45, "unit": "INR Cr", "field_id": "ebitda_fy24"},
                    "revenue": {"value": 428.19, "unit": "INR Cr", "field_id": "revenue_fy24"}},
            unit="%",
        ),
        "ebitda_margin_fy25": CalculatedMetric(
            metric_id="ebitda_margin_fy25", label="EBITDA Margin FY25",
            result=27.67, formula="EBITDA / Revenue × 100",
            inputs={"ebitda": {"value": 98.76, "unit": "INR Cr", "field_id": "ebitda_fy25"},
                    "revenue": {"value": 356.91, "unit": "INR Cr", "field_id": "revenue_fy25"}},
            unit="%",
        ),
        "ebitda_margin_fy26": CalculatedMetric(
            metric_id="ebitda_margin_fy26", label="EBITDA Margin FY26",
            result=28.85, formula="EBITDA / Revenue × 100",
            inputs={"ebitda": {"value": 104.62, "unit": "INR Cr", "field_id": "ebitda_fy26"},
                    "revenue": {"value": 362.65, "unit": "INR Cr", "field_id": "revenue_fy26"}},
            unit="%",
        ),
        "pat_margin_fy24": CalculatedMetric(
            metric_id="pat_margin_fy24", label="PAT Margin FY24",
            result=16.01, formula="PAT / Revenue × 100",
            inputs={"pat": {"value": 68.54, "unit": "INR Cr", "field_id": "pat_fy24"},
                    "revenue": {"value": 428.19, "unit": "INR Cr", "field_id": "revenue_fy24"}},
            unit="%",
        ),
        "pat_margin_fy25": CalculatedMetric(
            metric_id="pat_margin_fy25", label="PAT Margin FY25",
            result=20.39, formula="PAT / Revenue × 100",
            inputs={"pat": {"value": 72.76, "unit": "INR Cr", "field_id": "pat_fy25"},
                    "revenue": {"value": 356.91, "unit": "INR Cr", "field_id": "revenue_fy25"}},
            unit="%",
        ),
        "pat_margin_fy26": CalculatedMetric(
            metric_id="pat_margin_fy26", label="PAT Margin FY26",
            result=14.03, formula="PAT / Revenue × 100",
            inputs={"pat": {"value": 50.88, "unit": "INR Cr", "field_id": "pat_fy26"},
                    "revenue": {"value": 362.65, "unit": "INR Cr", "field_id": "revenue_fy26"}},
            unit="%",
        ),
        "revenue_cagr_fy24_fy26": CalculatedMetric(
            metric_id="revenue_cagr_fy24_fy26", label="Revenue CAGR FY24–FY26",
            result=-7.90, formula="(FY26 Revenue / FY24 Revenue)^(1/2) − 1 × 100",
            inputs={"revenue_start": {"value": 428.19, "unit": "INR Cr", "field_id": "revenue_fy24"},
                    "revenue_end": {"value": 362.65, "unit": "INR Cr", "field_id": "revenue_fy26"},
                    "years": {"value": 2}},
            unit="%",
        ),
        "pat_cagr_fy24_fy26": CalculatedMetric(
            metric_id="pat_cagr_fy24_fy26", label="PAT CAGR FY24–FY26",
            result=-13.85, formula="(FY26 PAT / FY24 PAT)^(1/2) − 1 × 100",
            inputs={"pat_start": {"value": 68.54, "unit": "INR Cr", "field_id": "pat_fy24"},
                    "pat_end": {"value": 50.88, "unit": "INR Cr", "field_id": "pat_fy26"},
                    "years": {"value": 2}},
            unit="%",
        ),
        "net_debt_fy26": CalculatedMetric(
            metric_id="net_debt_fy26", label="Net Debt FY26",
            result=-49.73, formula="Total Debt − Cash & Equivalents",
            inputs={"total_debt": {"value": 12.45, "unit": "INR Cr", "field_id": "total_debt_fy26"},
                    "cash": {"value": 62.18, "unit": "INR Cr", "field_id": "cash_fy26"}},
            unit="INR Cr",
        ),
        "debt_equity_fy26": CalculatedMetric(
            metric_id="debt_equity_fy26", label="Debt/Equity FY26",
            result=0.04, formula="Total Debt / Net Worth",
            inputs={"total_debt": {"value": 12.45, "unit": "INR Cr", "field_id": "total_debt_fy26"},
                    "net_worth": {"value": 308.73, "unit": "INR Cr", "field_id": "net_worth_fy26"}},
            unit="x",
        ),
        "market_cap_upper": CalculatedMetric(
            metric_id="market_cap_upper", label="Implied Market Cap (Upper Band)",
            result=4009.75, formula="Post-Issue Shares × ₹700 / 1 Cr",
            inputs={"post_issue_shares": {"value": 57282143, "field_id": "post_issue_shares"},
                    "price": {"value": 700.0, "unit": "INR", "field_id": "price_band_upper"}},
            unit="INR Cr",
        ),
        "market_cap_lower": CalculatedMetric(
            metric_id="market_cap_lower", label="Implied Market Cap (Lower Band)",
            result=3812.76, formula="Post-Issue Shares × ₹665 / 1 Cr",
            inputs={"post_issue_shares": {"value": 57282143, "field_id": "post_issue_shares"},
                    "price": {"value": 665.0, "unit": "INR", "field_id": "price_band_lower"}},
            unit="INR Cr",
        ),
        "ev_upper": CalculatedMetric(
            metric_id="ev_upper", label="Enterprise Value (Upper Band)",
            result=3960.02, formula="Market Cap + Net Debt",
            inputs={"market_cap": {"value": 4009.75, "unit": "INR Cr", "field_id": "market_cap_upper_cr"},
                    "net_debt": {"value": -49.73, "unit": "INR Cr", "metric_id": "net_debt_fy26"}},
            unit="INR Cr",
        ),
        "pe_upper": CalculatedMetric(
            metric_id="pe_upper", label="P/E Ratio (Upper Band, FY26 Annualized)",
            result=78.83, formula="Issue Price / Diluted EPS",
            inputs={"issue_price": {"value": 700.0, "unit": "INR", "field_id": "price_band_upper"},
                    "diluted_eps": {"value": 8.882, "unit": "INR", "field_id": "diluted_eps_fy26"}},
            unit="x",
        ),
        "pe_lower": CalculatedMetric(
            metric_id="pe_lower", label="P/E Ratio (Lower Band, FY26 Annualized)",
            result=74.88, formula="Issue Price / Diluted EPS",
            inputs={"issue_price": {"value": 665.0, "unit": "INR", "field_id": "price_band_lower"},
                    "diluted_eps": {"value": 8.882, "unit": "INR", "field_id": "diluted_eps_fy26"}},
            unit="x",
        ),
        "ev_ebitda_upper": CalculatedMetric(
            metric_id="ev_ebitda_upper", label="EV/EBITDA (Upper Band)",
            result=37.85, formula="Enterprise Value / EBITDA",
            inputs={"ev": {"value": 3960.02, "unit": "INR Cr", "metric_id": "ev_upper"},
                    "ebitda": {"value": 104.62, "unit": "INR Cr", "field_id": "ebitda_fy26"}},
            unit="x",
        ),
        "pb_upper": CalculatedMetric(
            metric_id="pb_upper", label="Price/Book (Upper Band)",
            result=12.99, formula="Issue Price / Book Value Per Share",
            inputs={"issue_price": {"value": 700.0, "unit": "INR", "field_id": "price_band_upper"},
                    "bvps": {"value": 53.86, "unit": "INR", "field_id": "bvps_fy26"}},
            unit="x",
        ),
        "ev_sales_upper": CalculatedMetric(
            metric_id="ev_sales_upper", label="EV/Sales (Upper Band)",
            result=10.92, formula="Enterprise Value / Revenue",
            inputs={"ev": {"value": 3960.02, "unit": "INR Cr", "metric_id": "ev_upper"},
                    "revenue": {"value": 362.65, "unit": "INR Cr", "field_id": "revenue_fy26"}},
            unit="x",
        ),
        "free_float_pct": CalculatedMetric(
            metric_id="free_float_pct", label="Free Float % (Post-Issue)",
            result=21.24, formula="OFS Shares / Post-Issue Total Shares × 100",
            inputs={"ofs_shares": {"value": 12172714, "field_id": "ofs_shares"},
                    "post_issue_shares": {"value": 57282143, "field_id": "post_issue_shares"}},
            unit="%",
        ),
        "stop_loss_price": CalculatedMetric(
            metric_id="stop_loss_price", label="Stop-Loss Trigger Price",
            result=665.0, formula="Acquisition Price × (1 − 5%)",
            inputs={"acquisition_price": {"value": 700.0, "unit": "INR", "field_id": "price_band_upper"},
                    "stop_loss_pct": {"value": 0.05}},
            unit="INR",
        ),
        # Peer medians
        "peer_median_pe": CalculatedMetric(
            metric_id="peer_median_pe", label="Peer Median P/E",
            result=44.8, formula="Median of [Paras, DataPatterns, Astra, Zen, BEL] P/E",
            inputs={"values": {"value": [64.5, 54.2, 44.8, 39.6, 37.9]}},
            unit="x",
        ),
        "peer_median_ev_ebitda": CalculatedMetric(
            metric_id="peer_median_ev_ebitda", label="Peer Median EV/EBITDA",
            result=28.4, formula="Median of peer EV/EBITDA multiples",
            inputs={"values": {"value": [42.3, 36.1, 28.4, 24.7, 21.9]}},
            unit="x",
        ),
        "pe_premium_to_peer_median": CalculatedMetric(
            metric_id="pe_premium_to_peer_median", label="P/E Premium/(Discount) vs Peer Median",
            result=75.9, formula="(Tonbo P/E / Peer Median P/E − 1) × 100",
            inputs={"tonbo_pe": {"value": 78.83, "metric_id": "pe_upper"},
                    "peer_median_pe": {"value": 44.8, "metric_id": "peer_median_pe"}},
            unit="%",
        ),
        # Anchor aggregates
        "anchor_total_cr": CalculatedMetric(
            metric_id="anchor_total_cr", label="Total Anchor Allocation",
            result=255.36, formula="Sum of all anchor investor allocations at ₹700",
            inputs={"total_shares": {"value": 3648013}, "price": {"value": 700.0}},
            unit="INR Cr",
        ),
        "anchor_mf_pct": CalculatedMetric(
            metric_id="anchor_mf_pct", label="Mutual Fund Share of Anchor Book",
            result=55.46, formula="MF allocation value / Total anchor value × 100",
            inputs={"mf_value_cr": {"value": 141.61}, "total_cr": {"value": 255.36}},
            unit="%",
        ),
        "anchor_domestic_institutional_pct": CalculatedMetric(
            metric_id="anchor_domestic_institutional_pct", label="Domestic Institutional Share",
            result=69.17, formula="(MF + Insurance) / Total anchor value × 100",
            inputs={"mf_cr": {"value": 141.61}, "insurance_cr": {"value": 34.30}, "total_cr": {"value": 255.36}},
            unit="%",
        ),
        "anchor_top5_concentration": CalculatedMetric(
            metric_id="anchor_top5_concentration", label="Top-5 Anchor Concentration",
            result=63.95, formula="Sum of top 5 investors / Total anchor value × 100",
            inputs={"top5_cr": {"value": 163.37}, "total_cr": {"value": 255.36}},
            unit="%",
        ),
    }
    store.calculated_metrics = metrics

    # ── Compliance Results (placeholder — will be replaced by policy_engine) ─
    store.compliance_results = {
        "credit_rating_min":  ComplianceResult(
            rule_id="credit_rating_min", label="Minimum Credit Rating ≥ BBB-",
            policy_clause="Investment Policy Section 3.1",
            threshold="BBB-", actual_value="CRISIL BBB+/Stable",
            status="PASS",
        ),
        "market_cap_min": ComplianceResult(
            rule_id="market_cap_min", label="Post-Issue Market Cap ≥ ₹2,000 Cr",
            policy_clause="Investment Policy Section 3.2",
            threshold="₹2,000 Cr", actual_value="₹4,009.75 Cr",
            status="PASS",
        ),
        "profitability_3yr": ComplianceResult(
            rule_id="profitability_3yr", label="3-Year Profitability (PAT > 0)",
            policy_clause="Investment Policy Section 3.3",
            threshold="PAT > 0 for FY24, FY25, FY26",
            actual_value="FY24: ₹68.54 Cr | FY25: ₹72.76 Cr | FY26: ₹50.88 Cr",
            status="PASS",
        ),
        "free_float_min": ComplianceResult(
            rule_id="free_float_min", label="Post-Issue Free Float ≥ 10%",
            policy_clause="Investment Policy Section 3.4",
            threshold="10%", actual_value="21.24%",
            status="PASS",
        ),
        "bank_holding_max": ComplianceResult(
            rule_id="bank_holding_max", label="Bank Holding in Issuer < 1%",
            policy_clause="Investment Policy Section 3.5",
            threshold="< 1%", actual_value="Unknown (scanned doc)",
            status="MANUAL_REVIEW",
            breach_detail="Source doc (Equity_Investments_IPO_Extract.pdf) is scanned — requires OCR or manual check.",
        ),
        "concentration_max": ComplianceResult(
            rule_id="concentration_max", label="Single-Issuer Concentration ≤ ₹50 Cr",
            policy_clause="Investment Policy Section 3.6",
            threshold="₹50 Cr", actual_value="Pending reviewer input",
            status="MANUAL_REVIEW",
            breach_detail="Proposed investment amount not yet entered by reviewer.",
        ),
        "stop_loss_config": ComplianceResult(
            rule_id="stop_loss_config", label="Stop-Loss at 5% Below Acquisition Price",
            policy_clause="Investment Policy Section 3.7",
            threshold="5% below acquisition", actual_value="Stop-loss = ₹665 (at ₹700 acquisition)",
            status="PASS",
        ),
    }

    # ── Anchor Records ─────────────────────────────────────────────────────
    store.anchor_records = [
        AnchorRecord("SBI Infrastructure Fund", "Mutual Fund",
                     600000, 700.0, 42000000.0, 16.45, _ANCHOR, 2),
        AnchorRecord("HDFC Mid-Cap Opportunities Fund", "Mutual Fund",
                     500000, 700.0, 35000000.0, 13.71, _ANCHOR, 2),
        AnchorRecord("LIC of India", "Insurance",
                     500000, 700.0, 35000000.0, 13.71, _ANCHOR, 3),
        AnchorRecord("Nippon India Multi Cap Fund", "Mutual Fund",
                     450000, 700.0, 31500000.0, 12.34, _ANCHOR, 2),
        AnchorRecord("Axis Bluechip Fund", "Mutual Fund",
                     400000, 700.0, 28000000.0, 10.97, _ANCHOR, 3),
        AnchorRecord("Goldman Sachs India Equity Fund", "FPI",
                     300000, 700.0, 21000000.0, 8.22, _ANCHOR, 4),
        AnchorRecord("ICICI Prudential Flexi Cap Fund", "Mutual Fund",
                     350000, 700.0, 24500000.0, 9.59, _ANCHOR, 3),
        AnchorRecord("New India Assurance Company", "Insurance",
                     200000, 700.0, 14000000.0, 5.48, _ANCHOR, 4),
        AnchorRecord("Morgan Stanley Asia (Singapore)", "FPI",
                     248013, 700.0, 17360910.0, 6.80, _ANCHOR, 5),
        AnchorRecord("Edelweiss Special Opportunities Fund", "AIF",
                     100000, 700.0, 7000000.0, 2.74, _ANCHOR, 5),
    ]

    # ── Exceptions ─────────────────────────────────────────────────────────
    store.exceptions = [
        ExceptionRecord("EX-001", "MISSING", "bank_holding_pct_pre",
                        "Bank holding percentage in Tonbo Imaging not extractable — "
                        "source document (Equity_Investments_IPO_Extract.pdf) is scanned. "
                        "Manual review required.", "CRITICAL"),
        ExceptionRecord("EX-002", "MISSING", "proposed_investment_cr",
                        "Proposed investment amount not provided. Required for concentration check (Sec 3.6).",
                        "CRITICAL"),
        ExceptionRecord("EX-003", "LOW_CONFIDENCE", "gmp_per_share",
                        "GMP ₹495 sourced from InvestorGain snapshot (unofficial, non-binding). "
                        "Retrieved 2026-10-15 12:25 IST. Subject to change. For reference only.",
                        "WARNING"),
        ExceptionRecord("EX-004", "LOW_CONFIDENCE", "ebitda_fy24",
                        "EBITDA FY24 (₹123.45 Cr) derived from table with mixed formatting. "
                        "Confidence 78% — verify against RHP page 94 P&L statement.", "WARNING"),
        ExceptionRecord("EX-005", "CONFLICT", "price_band_upper",
                        "Price band ₹665–₹700 found in: (1) RHP p.3, (2) NSE Issue Info p.1, "
                        "(3) Price Band Ad (FE) p.1. All three agree — no discrepancy.", "INFO"),
    ]

    # ── Audit Trail ────────────────────────────────────────────────────────
    store.audit_trail = [
        AuditEvent(
            event_id="a0000001", event_type="EXTRACTION",
            field_id=None, before_value=None, after_value="TONBO_2026",
            reason="Initial extraction pipeline run",
            reviewer="system", timestamp=_NOW, version=1,
        ),
    ]

    return store
