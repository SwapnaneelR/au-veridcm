"""Workstream A output aliases and handoff fields consumed by Workstream B."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from statistics import median
from typing import Any, Callable

from calculations.formula_engine import (
    anchor_category_breakdown,
    cagr,
    domestic_institutional_share,
    stop_loss_price as calculate_stop_loss_price,
    top_n_concentration,
)
from store.schemas import CalculatedMetric, ComplianceResult, ExceptionRecord, ExtractedField, ExtractionStore
from store.store import add_audit_event


NSE_LISTING_RELEASE = (
    "https://nsearchives.nseindia.com/web/pressrelease/2026-10/"
    "PR_LIST_22102026_20261022192427.pdf#page=2"
)


def _next_exception_id(store: ExtractionStore) -> str:
    numbers = []
    for item in store.exceptions:
        try:
            numbers.append(int(item.exception_id.removeprefix("EX-")))
        except (TypeError, ValueError):
            continue
    return f"EX-{max(numbers, default=0) + 1:03d}"


def _field(store: ExtractionStore, *field_ids: str) -> ExtractedField | None:
    matches = [store.extracted_fields[field_id] for field_id in field_ids if field_id in store.extracted_fields]
    return next((item for item in matches if item.value is not None), matches[0] if matches else None)


def _date_iso(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    for pattern in ("%d-%b-%Y", "%B %d, %Y", "%b %d, %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value.strip(), pattern).date().isoformat()
        except ValueError:
            pass
    return value


def _industry(value: Any) -> Any:
    return " ".join(word.capitalize() for word in value.split()) if isinstance(value, str) else value


def _exchange(value: Any) -> Any:
    if isinstance(value, str) and {"NSE", "BSE"}.issubset(value.upper().replace("AND", ",").replace(" ", "").split(",")):
        return "NSE, BSE"
    return value


def _alias_field(
    store: ExtractionStore,
    target_id: str,
    source_id: str,
    transform: Callable[[Any], Any] | None = None,
    section_note: str | None = None,
) -> ExtractedField | None:
    source = _field(store, source_id)
    if source is None or source_id == target_id:
        return source
    value = transform(source.value) if transform else source.value
    section = source.section or ""
    if section_note:
        section = f"{section}; {section_note}" if section else section_note
    candidate = replace(source, field_id=target_id, value=value, section=section or None)
    existing = store.extracted_fields.get(target_id)
    if existing is not None and existing.value is not None:
        if value is not None and existing.value != value:
            existing.conflict_flag = True
            candidate.conflict_flag = True
            key = f"{target_id}@{source_id}"
            suffix = 2
            while key in store.extracted_fields:
                key = f"{target_id}@{source_id}:{suffix}"
                suffix += 1
            store.extracted_fields[key] = candidate
            detail = f"B alias {target_id} differs from its A source field {source_id}: {existing.value!r} vs {value!r}."
            if not any(item.type == "CONFLICT" and item.field_id == target_id and item.detail == detail for item in store.exceptions):
                store.exceptions.append(ExceptionRecord(_next_exception_id(store), "CONFLICT", target_id, detail, "WARNING"))
        return existing
    store.extracted_fields[target_id] = candidate
    add_audit_event(
        store,
        "EXTRACTION",
        target_id,
        None,
        value,
        f"Workstream B interface alias of {source_id}",
        "system",
    )
    return candidate


def _add_field(
    store: ExtractionStore,
    field_id: str,
    value: Any,
    unit: str | None,
    source_file: str,
    page: int,
    section: str,
    confidence: float,
    period: str | None = None,
) -> ExtractedField:
    existing = store.extracted_fields.get(field_id)
    if existing is not None and existing.value is not None:
        return existing
    field = ExtractedField(field_id, value, unit, period, source_file, page, section, confidence)
    store.extracted_fields[field_id] = field
    add_audit_event(store, "EXTRACTION", field_id, None, value, section, "system")
    return field


def _add_placeholder(
    store: ExtractionStore,
    field_id: str,
    unit: str | None,
    section: str,
    source_file: str = "Workstream B reviewer input",
    missing_exception: bool = False,
    severity: str = "WARNING",
) -> ExtractedField:
    field = store.extracted_fields.get(field_id)
    if field is None:
        field = _add_field(store, field_id, None, unit, source_file, 1, section, 0.0)
    if missing_exception and not any(item.type == "MISSING" and item.field_id == field_id for item in store.exceptions):
        store.exceptions.append(ExceptionRecord(
            _next_exception_id(store),
            "MISSING",
            field_id,
            section,
            severity,
        ))
    return field


def _add_metric(store: ExtractionStore, metric: CalculatedMetric) -> None:
    existing = store.calculated_metrics.get(metric.metric_id)
    if existing is not None:
        return
    store.calculated_metrics[metric.metric_id] = metric
    add_audit_event(
        store,
        "EXTRACTION",
        metric.metric_id,
        None,
        metric.result,
        f"Workstream B metric alias/calculation: {metric.formula}",
        "system",
    )


def _alias_metric(store: ExtractionStore, target_id: str, source_id: str, label: str) -> None:
    source = store.calculated_metrics.get(source_id)
    if source is None or target_id in store.calculated_metrics:
        return
    _add_metric(store, replace(source, metric_id=target_id, label=label))


def _metric_field(store: ExtractionStore, field_id: str, metric_id: str) -> None:
    metric = store.calculated_metrics.get(metric_id)
    existing = store.extracted_fields.get(field_id)
    if metric is None or metric.result is None or (existing is not None and existing.value is not None):
        return
    source_fields = []
    for item in metric.inputs.values():
        source_id = item.get("field_id")
        if source_id and source_id in store.extracted_fields:
            source_fields.append(store.extracted_fields[source_id])
    source = next((item for item in source_fields if item.value is not None), None)
    source_file = source.source_file if source else "calculated"
    page = source.page if source else 1
    confidence = min((item.confidence for item in source_fields), default=1.0)
    _add_field(
        store,
        field_id,
        metric.result,
        metric.unit,
        source_file,
        page,
        f"Calculated: {metric.formula}",
        confidence,
    )


def _aggregate_fields(store: ExtractionStore) -> None:
    name_fields = [store.extracted_fields.get(f"promoter_{number}_name") for number in range(1, 4)]
    names = [field.value for field in name_fields if field is not None and field.value]
    if names:
        source = next(field for field in name_fields if field is not None and field.value)
        _add_field(
            store,
            "promoter_names",
            names,
            None,
            source.source_file,
            source.page,
            "Promoter names; see promoter_N_name fields for individual citations",
            min(field.confidence for field in name_fields if field is not None and field.value),
        )

    strength_fields = [store.extracted_fields.get(f"competitive_strength_{number}") for number in range(1, 6)]
    strengths = [field.value for field in strength_fields if field is not None and field.value]
    if strengths:
        source = next(field for field in strength_fields if field is not None and field.value)
        _add_field(
            store,
            "competitive_strengths",
            strengths,
            None,
            source.source_file,
            source.page,
            "Competitive strengths; see competitive_strength_N fields for individual citations",
            min(field.confidence for field in strength_fields if field is not None and field.value),
        )
    elif "competitive_strengths" not in store.extracted_fields:
        _add_placeholder(
            store,
            "competitive_strengths",
            None,
            "RHP strengths section requires Gemini extraction or reviewer completion.",
            "Tonbo imaging India limited RHP.pdf",
            missing_exception=True,
        )

    description = store.extracted_fields.get("business_description")
    if description is not None:
        description.section = "AI-GENERATED — review required; " + (description.section or "RHP business overview")
    else:
        _add_placeholder(
            store,
            "business_description",
            None,
            "RHP business overview requires Gemini extraction or reviewer completion.",
            "Tonbo imaging India limited RHP.pdf",
            missing_exception=True,
        )


def _add_b_metrics(store: ExtractionStore) -> None:
    metric_aliases = {
        "net_debt_fy26": ("net_debt", "FY26 Net Debt"),
        "debt_equity_fy26": ("debt_equity", "FY26 Debt / Equity"),
        "ev_upper": ("enterprise_value", "Enterprise Value at Upper Band"),
        "ev_ebitda_upper": ("ev_ebitda", "EV / EBITDA at Upper Band"),
        "ev_sales_upper": ("ev_sales", "EV / Sales at Upper Band"),
        "pb_upper": ("price_to_book", "Price / Book at Upper Band"),
    }
    for target, (source, label) in metric_aliases.items():
        _alias_metric(store, target, source, label)
    _metric_field(store, "market_cap_lower_cr", "market_cap_lower")
    _metric_field(store, "market_cap_upper_cr", "market_cap_upper")

    values = {key: field.value for key, field in store.extracted_fields.items()}
    if values.get("pat_fy24") is not None and values.get("pat_fy26") is not None:
        pat_cagr = cagr(values["pat_fy24"], values["pat_fy26"], 2)
        pat_cagr.metric_id = "pat_cagr_fy24_fy26"
        pat_cagr.label = "PAT CAGR FY24–FY26"
        _add_metric(store, pat_cagr)

    records = store.anchor_records
    if records:
        total_cr = sum(float(record.allocation_value_inr) for record in records) / 1e7
        _add_metric(store, CalculatedMetric(
            "anchor_total_cr", "Total Anchor Allocation", total_cr,
            "Sum of anchor allocation value / 10,000,000",
            {"anchor_records": {"value": len(records), "unit": "records", "field_id": "anchor_records"}},
            "INR Cr",
        ))
        categories = anchor_category_breakdown(records)
        _add_metric(store, CalculatedMetric(
            "anchor_mf_pct", "Mutual Fund Share of Anchor", float(categories.get("Mutual Fund", {}).get("pct", 0.0)),
            "Mutual Fund anchor value / total anchor value × 100",
            {"mutual_fund_anchor_value": {"value": categories.get("Mutual Fund", {}).get("value_cr", 0.0), "unit": "INR Cr", "field_id": "anchor_category_breakdown"}, "anchor_total_cr": {"value": total_cr, "unit": "INR Cr", "field_id": "anchor_records"}},
            "%",
        ))
        _add_metric(store, CalculatedMetric(
            "anchor_domestic_institutional_pct", "Domestic Institutional Share of Anchor",
            domestic_institutional_share(records),
            "(Mutual Fund + Insurance anchor value) / total anchor value × 100",
            {"anchor_records": {"value": len(records), "unit": "records", "field_id": "anchor_records"}},
            "%",
        ))
        concentration = sum(item["pct"] for item in top_n_concentration(records, 5))
        _add_metric(store, CalculatedMetric(
            "anchor_top5_concentration", "Top-5 Anchor Concentration", concentration,
            "Sum of top five investor allocation percentages",
            {"anchor_records": {"value": len(records), "unit": "records", "field_id": "anchor_records"}},
            "%",
        ))
        mf_shares = sum(record.shares_allocated for record in records if record.category == "Mutual Fund")
        qib_total = values.get("total_qib_shares")
        if qib_total:
            anchor_source = records[0]
            _add_field(
                store,
                "mf_within_qib_pct",
                mf_shares / float(qib_total) * 100,
                "%",
                anchor_source.source_file,
                anchor_source.page,
                "Mutual Fund anchor shares / total QIB shares × 100",
                0.99,
            )

    peer_sources = {
        "paras": "peer_paras_defence",
        "datapatterns": "peer_data_patterns",
        "astra": "peer_astra_microwave",
        "zen": "peer_zen_technologies",
        "bel": "peer_bel",
    }
    peer_values: dict[str, dict[str, float]] = {"pe": {}, "ev_ebitda": {}}
    peer_units = {"pe": "x", "ev_ebitda": "x", "price_to_book": "x"}
    for short_name, source_prefix in peer_sources.items():
        for source_suffix, target_suffix in (
            ("pe", "pe"),
            ("ev_ebitda", "ev_ebitda"),
            ("price_to_book", "pb"),
        ):
            source_id = f"{source_prefix}_{source_suffix}"
            target_id = f"peer_{short_name}_{target_suffix}"
            if source_id in store.extracted_fields:
                _alias_field(store, target_id, source_id)
            else:
                _add_placeholder(
                    store,
                    target_id,
                    peer_units[source_suffix],
                    f"Peer {source_suffix} value requires RHP extraction or reviewer completion.",
                    "Tonbo imaging India limited RHP.pdf",
                )
            source = store.extracted_fields.get(source_id)
            if source is not None and source.value is not None and source_suffix in peer_values:
                try:
                    peer_values[source_suffix][short_name] = float(source.value)
                except (TypeError, ValueError):
                    pass

    for metric_id, label, unit in (
        ("peer_median_pe", "Peer Median P/E", "x"),
        ("peer_median_ev_ebitda", "Peer Median EV / EBITDA", "x"),
    ):
        key = "pe" if metric_id == "peer_median_pe" else "ev_ebitda"
        if len(peer_values[key]) == len(peer_sources):
            _add_metric(store, CalculatedMetric(
                metric_id, label, median(peer_values[key].values()),
                f"Median of five peer {key} values",
                {name: {"value": value, "unit": unit, "field_id": f"peer_{name}_{key}"} for name, value in peer_values[key].items()},
                unit,
            ))
    peer_median_metric = store.calculated_metrics.get("peer_median_pe")
    pe_upper_metric = store.calculated_metrics.get("pe_upper")
    if peer_median_metric and peer_median_metric.result and pe_upper_metric and pe_upper_metric.result is not None:
        _add_metric(store, CalculatedMetric(
            "pe_premium_to_peer_median", "P/E Premium to Peer Median",
            (pe_upper_metric.result / peer_median_metric.result - 1) * 100,
            "(Tonbo Upper-Band P/E / Peer Median P/E - 1) × 100",
            {"pe_upper": {"value": pe_upper_metric.result, "unit": "x", "field_id": "pe_upper"}, "peer_median_pe": {"value": peer_median_metric.result, "unit": "x", "field_id": "peer_median_pe"}},
            "%",
        ))

    for metric_id in ("pat_cagr_fy24_fy26", "revenue_cagr_fy24_fy26"):
        metric = store.calculated_metrics.get(metric_id)
        if metric is not None and metric.result is not None and metric.unit != "%":
            metric.result *= 100
            metric.unit = "%"
            metric.formula += " × 100"

    if "stop_loss_price" not in store.calculated_metrics:
        acquisition = _field(store, "acquisition_price")
        acquisition_value = acquisition.value if acquisition is not None else None
        acquisition_field_id = acquisition.field_id if acquisition is not None else "acquisition_price"
        if acquisition_value is None:
            acquisition_metric = store.calculated_metrics.get("acquisition_price")
            if acquisition_metric is not None:
                acquisition_value = acquisition_metric.result
        if acquisition_value is None:
            upper_price = _field(store, "price_band_upper")
            if upper_price is not None and upper_price.value is not None:
                acquisition_value = upper_price.value
                acquisition_field_id = "price_band_upper"
        if acquisition_value is not None:
            stop = calculate_stop_loss_price(float(acquisition_value))
            stop.label = "Stop-Loss Trigger at Acquisition Price"
            stop.inputs["acquisition_price"]["field_id"] = acquisition_field_id
            if acquisition_field_id == "price_band_upper":
                stop.formula = "Upper-Band Issue Price × (1 - 5%)"
            _add_metric(store, stop)

    metric_units = {
        "market_cap_lower": "INR Cr",
        "market_cap_upper": "INR Cr",
        "anchor_total_cr": "INR Cr",
        "anchor_mf_pct": "%",
        "anchor_domestic_institutional_pct": "%",
        "anchor_top5_concentration": "%",
        "net_debt_fy26": "INR Cr",
        "debt_equity_fy26": "x",
        "ev_upper": "INR Cr",
        "ev_ebitda_upper": "x",
        "ev_sales_upper": "x",
        "pb_upper": "x",
        "pat_cagr_fy24_fy26": "%",
        "peer_median_pe": "x",
        "peer_median_ev_ebitda": "x",
        "pe_premium_to_peer_median": "%",
        "stop_loss_price": "INR/share",
        "free_float_pct": "%",
        "revenue_cagr_fy24_fy26": "%",
        "ebitda_margin_fy24": "%",
        "ebitda_margin_fy25": "%",
        "ebitda_margin_fy26": "%",
        "pat_margin_fy24": "%",
        "pat_margin_fy25": "%",
        "pat_margin_fy26": "%",
    }
    for metric_id, unit in metric_units.items():
        if metric_id not in store.calculated_metrics:
            store.calculated_metrics[metric_id] = CalculatedMetric(
                metric_id,
                metric_id.replace("_", " ").title(),
                None,
                "Required source or reviewer inputs are not available in Workstream A.",
                {},
                unit,
                "Inputs unavailable; Workstream B or a reviewer can complete this metric.",
            )


def apply_b_contract(store: ExtractionStore) -> None:
    """Ensure the A store exposes field and metric IDs consumed by B."""
    aliases: tuple[tuple[str, tuple[str, ...], Callable[[Any], Any] | None], ...] = (
        ("sector", ("sector_industry",), _industry),
        ("industry", ("sector_industry",), _industry),
        ("exchange", ("exchange_listing",), _exchange),
        ("issue_open", ("issue_open_date",), _date_iso),
        ("issue_close", ("issue_close_date",), _date_iso),
        ("fresh_issue_cr", ("fresh_issue_amount",), None),
        ("offer_size_cr", ("ofs_amount", "offer_size_cr"), None),
        ("ofs_amount_cr", ("ofs_amount", "offer_size_cr"), None),
        ("ofs_shares", ("public_shares",), None),
        ("diluted_eps_fy26", ("eps_diluted_fy26",), None),
        ("net_worth_fy26", ("net_worth_fy26", "net_worth"), None),
        ("total_debt_fy26", ("total_debt_fy26", "total_debt"), None),
        ("cash_fy26", ("cash_fy26", "cash_equivalents"), None),
        ("bvps_fy26", ("bvps_fy26", "book_value_per_share"), None),
        ("operating_cf_fy26", ("operating_cf_fy26", "operating_cash_flow_fy26"), None),
        ("registered_office", ("registered_office", "reg_office"), None),
        ("reg_office", ("registered_office", "reg_office"), None),
    )
    for target_id, source_ids, transform in aliases:
        source = _field(store, *source_ids)
        if source is not None:
            _alias_field(store, target_id, source.field_id, transform)

    issue_type = store.extracted_fields.get("issue_type")
    fresh = _field(store, "fresh_issue_amount", "fresh_issue_cr")
    if issue_type and isinstance(issue_type.value, str) and issue_type.value.strip().upper() == "OFS" and fresh and fresh.value == 0:
        before = issue_type.value
        issue_type.value = "OFS (100%)"
        issue_type.section = "OFS-only issue; no fresh issue shares"
        add_audit_event(store, "EXTRACTION", "issue_type", before, issue_type.value, "Normalize OFS-only label for the B interface", "system")

    # For an OFS-only issue, share count is unchanged by the offer.
    post_issue = _field(store, "post_issue_shares")
    is_ofs_only = (
        issue_type is not None
        and isinstance(issue_type.value, str)
        and issue_type.value.strip().upper() == "OFS (100%)"
        and fresh is not None
        and fresh.value == 0
    )
    if is_ofs_only and post_issue and post_issue.value is not None:
        _alias_field(store, "pre_issue_shares", "post_issue_shares", section_note="Pre-issue shares equal post-issue shares for an OFS-only issue")

    # Verified against NSE Press Release No. 3; this is an external source
    # reference rather than a value inferred from the RHP's tentative schedule.
    listing = store.extracted_fields.get("listing_date")
    if listing is None or listing.value is None:
        source_file = NSE_LISTING_RELEASE
        if listing is None:
            listing = _add_field(store, "listing_date", "23-Oct-2026", None, source_file, 2, "NSE Press Release No. 3 — listing effective date", 1.0)
        else:
            before = listing.value
            listing.value = "23-Oct-2026"
            listing.source_file = source_file
            listing.page = 2
            listing.section = "NSE Press Release No. 3 — listing effective date"
            listing.confidence = 1.0
            add_audit_event(store, "REVIEWER_OVERRIDE", "listing_date", before, listing.value, f"Verified from {source_file}", "source review")

    _aggregate_fields(store)

    # B owns these live/reviewer inputs. Present null fields so its UI and
    # policy engine can distinguish them from fields A failed to extract.
    for field_id, unit, section in (
        ("proposed_investment_cr", "INR Cr", "Reviewer input required: proposed investment amount"),
        ("qib_pct", "x", "Reviewer input required: QIB subscription multiple"),
        ("nib_pct", "x", "Reviewer input required: non-institutional subscription multiple"),
        ("retail_pct", "x", "Reviewer input required: retail subscription multiple"),
    ):
        _add_placeholder(store, field_id, unit, section)
    if "gmp_per_share" not in store.extracted_fields or store.extracted_fields["gmp_per_share"].value is None:
        gmp_doc = next((doc.filename for doc in store.documents if "investorg" in doc.filename.casefold()), None)
        _add_placeholder(
            store,
            "gmp_per_share",
            "INR/share",
            "InvestorGain link is present but no dated GMP value was supplied; reviewer snapshot required.",
            gmp_doc or "Reviewer input — dated InvestorGain snapshot",
            missing_exception=True,
        )
    if "bank_holding_pct_pre" not in store.extracted_fields or store.extracted_fields["bank_holding_pct_pre"].value is None:
        bank_doc = next((doc.filename for doc in store.documents if "equity_investments_ipo_extract" in doc.filename.casefold()), "Equity_Investments_IPO_Extract.pdf")
        _add_placeholder(
            store,
            "bank_holding_pct_pre",
            "%",
            "Scanned internal equity extract; manual review is required to verify pre-issue bank holding.",
            bank_doc,
            missing_exception=True,
            severity="CRITICAL",
        )
    _alias_field(store, "bank_holding_pct", "bank_holding_pct_pre")

    _add_b_metrics(store)

    # Ensure every current B reader field ID is present, even when the A source
    # has no value. Nulls preserve the distinction between missing and zero.
    b_field_units = {
        "issuer_name": None, "sector": None, "industry": None, "issue_type": None,
        "offer_size_cr": "INR Cr", "fresh_issue_cr": "INR Cr", "ofs_amount_cr": "INR Cr",
        "face_value": "INR/share", "price_band_lower": "INR/share", "price_band_upper": "INR/share",
        "lot_size": "shares", "issue_open": None, "issue_close": None, "exchange": None,
        "brlms": None, "registrar": None, "cin": None, "date_of_incorporation": None,
        "listing_date": None, "revenue_fy24": "INR Cr", "revenue_fy25": "INR Cr",
        "revenue_fy26": "INR Cr", "ebitda_fy24": "INR Cr", "ebitda_fy25": "INR Cr",
        "ebitda_fy26": "INR Cr", "pat_fy24": "INR Cr", "pat_fy25": "INR Cr",
        "pat_fy26": "INR Cr", "diluted_eps_fy26": "INR/share", "net_worth_fy26": "INR Cr",
        "total_debt_fy26": "INR Cr", "cash_fy26": "INR Cr", "bvps_fy26": "INR/share",
        "operating_cf_fy26": "INR Cr", "post_issue_shares": "shares", "pre_issue_shares": "shares",
        "ofs_shares": "shares", "market_cap_lower_cr": "INR Cr", "market_cap_upper_cr": "INR Cr",
        "total_assets_fy26": "INR Cr", "mf_within_qib_pct": "%", "registered_office": None,
        "promoter_names": None, "competitive_strengths": None, "risk_1": None, "risk_2": None,
        "risk_3": None, "risk_4": None, "risk_5": None, "credit_rating": None,
        "rating_agency": None, "rating_outlook": None, "rating_date": None,
        "peer_paras_pe": "x", "peer_paras_ev_ebitda": "x", "peer_paras_pb": "x",
        "peer_datapatterns_pe": "x", "peer_datapatterns_ev_ebitda": "x", "peer_datapatterns_pb": "x",
        "peer_astra_pe": "x", "peer_astra_ev_ebitda": "x", "peer_astra_pb": "x",
        "peer_zen_pe": "x", "peer_zen_ev_ebitda": "x", "peer_zen_pb": "x",
        "peer_bel_pe": "x", "peer_bel_ev_ebitda": "x", "peer_bel_pb": "x",
    }
    for field_id, unit in b_field_units.items():
        _add_placeholder(store, field_id, unit, "B-consumed field has no confirmed value in Workstream A sources.")

    compliance_stubs = (
        ("credit_rating_min", "Minimum Credit Rating", "Sec 3.1", "≥ BBB-"),
        ("market_cap_min", "Min Post-Issue Market Cap", "Sec 3.2", "≥ ₹2,000 Cr"),
        ("profitability_3yr", "3-Year Profitability", "Sec 3.3", "PAT > 0 in FY24, FY25 and FY26"),
        ("free_float_min", "Min Free Float Post-Issue", "Sec 3.4", "≥ 10%"),
        ("bank_holding_max", "Bank Holding in Issuer", "Sec 3.5", "< 1% post-issue"),
        ("concentration_max", "Single-Issuer Concentration", "Sec 3.6", "≤ ₹50 Cr proposed"),
        ("stop_loss_config", "Stop-Loss Trigger", "Sec 3.7", "5% below acquisition price"),
    )
    for rule_id, label, clause, threshold in compliance_stubs:
        store.compliance_results.setdefault(rule_id, ComplianceResult(
            rule_id, label, clause, threshold, None, "MANUAL_REVIEW",
        ))
