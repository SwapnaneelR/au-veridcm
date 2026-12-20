"""Deterministic calculations used by the IPO data engine."""
from __future__ import annotations

import math
from typing import Any, Callable

from store.schemas import (
    AnchorRecord,
    CalculatedMetric,
    ExceptionRecord,
    ExtractionStore,
)
from store.store import add_audit_event


def _input(value: Any, unit: str = "", field_id: str | None = None) -> dict[str, Any]:
    return {"value": value, "unit": unit, "field_id": field_id}


def _number(value: Any, name: str) -> float:
    if value is None or isinstance(value, bool):
        raise ValueError(f"{name} is missing")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} is not numeric") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} is not finite")
    return number


def _metric(
    metric_id: str,
    label: str,
    formula: str,
    inputs: dict[str, dict[str, Any]],
    unit: str,
    operation: Callable[[], float],
) -> CalculatedMetric:
    try:
        result = operation()
        if not math.isfinite(result):
            raise ValueError("calculation produced a non-finite result")
        return CalculatedMetric(metric_id, label, result, formula, inputs, unit)
    except (ValueError, ZeroDivisionError, OverflowError) as exc:
        return CalculatedMetric(metric_id, label, None, formula, inputs, unit, str(exc))


def _ratio_metric(
    metric_id: str,
    label: str,
    numerator: Any,
    denominator: Any,
    formula: str,
    unit: str,
    scale: float = 1.0,
    numerator_name: str = "numerator",
    denominator_name: str = "denominator",
    numerator_unit: str = "",
    denominator_unit: str = "",
) -> CalculatedMetric:
    inputs = {
        numerator_name: _input(numerator, numerator_unit),
        denominator_name: _input(denominator, denominator_unit),
    }

    def calculate() -> float:
        top = _number(numerator, numerator_name)
        bottom = _number(denominator, denominator_name)
        if bottom <= 0:
            raise ValueError(f"{denominator_name} must be greater than zero")
        return top / bottom * scale

    return _metric(metric_id, label, formula, inputs, unit, calculate)


def ebitda_margin(ebitda: float | None, revenue: float | None) -> CalculatedMetric:
    return _ratio_metric("ebitda_margin", "EBITDA Margin", ebitda, revenue, "EBITDA / Revenue × 100", "%", 100, "ebitda", "revenue", "INR Cr", "INR Cr")


def pat_margin(pat: float | None, revenue: float | None) -> CalculatedMetric:
    return _ratio_metric("pat_margin", "PAT Margin", pat, revenue, "PAT / Revenue × 100", "%", 100, "pat", "revenue", "INR Cr", "INR Cr")


def cagr(start_val: float | None, end_val: float | None, years: float | None) -> CalculatedMetric:
    inputs = {"start_val": _input(start_val), "end_val": _input(end_val), "years": _input(years, "years")}

    def calculate() -> float:
        start = _number(start_val, "start_val")
        end = _number(end_val, "end_val")
        term = _number(years, "years")
        if start <= 0:
            raise ValueError("start_val must be greater than zero")
        if end < 0:
            raise ValueError("end_val cannot be negative")
        if term <= 0:
            raise ValueError("years must be greater than zero")
        return (end / start) ** (1 / term) - 1

    return _metric("cagr", "CAGR", "(End Value / Start Value) ** (1 / Years) - 1", inputs, "", calculate)


def net_debt(total_debt: float | None, cash: float | None) -> CalculatedMetric:
    inputs = {"total_debt": _input(total_debt, "INR Cr"), "cash": _input(cash, "INR Cr")}

    def calculate() -> float:
        return _number(total_debt, "total_debt") - _number(cash, "cash")

    return _metric("net_debt", "Net Debt", "Total Debt - Cash & Equivalents", inputs, "INR Cr", calculate)


def debt_equity(total_debt: float | None, net_worth: float | None) -> CalculatedMetric:
    return _ratio_metric("debt_equity", "Debt / Equity", total_debt, net_worth, "Total Debt / Net Worth", "x", 1, "total_debt", "net_worth", "INR Cr", "INR Cr")


def roe(pat: float | None, avg_net_worth: float | None) -> CalculatedMetric:
    return _ratio_metric("roe", "Return on Equity", pat, avg_net_worth, "PAT / Average Net Worth × 100", "%", 100, "pat", "avg_net_worth", "INR Cr", "INR Cr")


def implied_market_cap(post_issue_shares: float | None, price: float | None) -> CalculatedMetric:
    inputs = {"post_issue_shares": _input(post_issue_shares, "shares"), "price": _input(price, "INR/share")}

    def calculate() -> float:
        shares = _number(post_issue_shares, "post_issue_shares")
        issue_price = _number(price, "price")
        if shares < 0 or issue_price < 0:
            raise ValueError("shares and price cannot be negative")
        return shares * issue_price / 1e7

    return _metric("implied_market_cap", "Implied Market Capitalisation", "Shares × Price / 10,000,000", inputs, "INR Cr", calculate)


def enterprise_value(market_cap_cr: float | None, net_debt_cr: float | None) -> CalculatedMetric:
    inputs = {"market_cap_cr": _input(market_cap_cr, "INR Cr"), "net_debt_cr": _input(net_debt_cr, "INR Cr")}

    def calculate() -> float:
        return _number(market_cap_cr, "market_cap_cr") + _number(net_debt_cr, "net_debt_cr")

    return _metric("enterprise_value", "Enterprise Value", "Market Capitalisation + Net Debt", inputs, "INR Cr", calculate)


def pe_ratio(issue_price: float | None, diluted_eps: float | None) -> CalculatedMetric:
    return _ratio_metric("pe_ratio", "Price / Earnings", issue_price, diluted_eps, "Issue Price / Diluted EPS", "x", 1, "issue_price", "diluted_eps", "INR/share", "INR/share")


def ev_ebitda(ev_cr: float | None, ebitda_cr: float | None) -> CalculatedMetric:
    return _ratio_metric("ev_ebitda", "EV / EBITDA", ev_cr, ebitda_cr, "Enterprise Value / EBITDA", "x", 1, "ev_cr", "ebitda_cr", "INR Cr", "INR Cr")


def price_to_book(issue_price: float | None, bvps: float | None) -> CalculatedMetric:
    return _ratio_metric("price_to_book", "Price / Book", issue_price, bvps, "Issue Price / Book Value per Share", "x", 1, "issue_price", "bvps", "INR/share", "INR/share")


def ev_sales(ev_cr: float | None, revenue_cr: float | None) -> CalculatedMetric:
    return _ratio_metric("ev_sales", "EV / Sales", ev_cr, revenue_cr, "Enterprise Value / Revenue", "x", 1, "ev_cr", "revenue_cr", "INR Cr", "INR Cr")


def free_float_pct(public_shares: float | None, total_post_issue_shares: float | None) -> CalculatedMetric:
    return _ratio_metric("free_float_pct", "Free Float", public_shares, total_post_issue_shares, "Public Shares / Total Post-Issue Shares × 100", "%", 100, "public_shares", "total_post_issue_shares", "shares", "shares")


def anchor_portion_pct(anchor_shares: float | None, total_qib_shares: float | None) -> CalculatedMetric:
    return _ratio_metric("anchor_portion_pct", "Anchor Portion of QIB", anchor_shares, total_qib_shares, "Anchor Shares / Total QIB Shares × 100", "%", 100, "anchor_shares", "total_qib_shares", "shares", "shares")


def stop_loss_price(acquisition_price: float | None, pct: float = 0.05) -> CalculatedMetric:
    inputs = {"acquisition_price": _input(acquisition_price, "INR/share"), "pct": _input(pct, "%")}

    def calculate() -> float:
        price = _number(acquisition_price, "acquisition_price")
        fraction = _number(pct, "pct")
        if price < 0:
            raise ValueError("acquisition_price cannot be negative")
        if not 0 <= fraction <= 1:
            raise ValueError("pct must be between zero and one")
        return price * (1 - fraction)

    return _metric("stop_loss_price", "Stop-Loss Price", "Acquisition Price × (1 - Percentage)" , inputs, "INR/share", calculate)


def annualised_eps(quarterly_eps: float | None) -> CalculatedMetric:
    inputs = {"quarterly_eps": _input(quarterly_eps, "INR/share")}

    def calculate() -> float:
        return _number(quarterly_eps, "quarterly_eps") * 4

    return _metric("annualised_eps", "Annualised EPS", "Quarterly EPS × 4", inputs, "INR/share", calculate)


def total_outlay(shares_applied: float | None, price: float | None) -> CalculatedMetric:
    inputs = {"shares_applied": _input(shares_applied, "shares"), "price": _input(price, "INR/share")}

    def calculate() -> float:
        shares = _number(shares_applied, "shares_applied")
        issue_price = _number(price, "price")
        if shares < 0 or issue_price < 0:
            raise ValueError("shares_applied and price cannot be negative")
        return shares * issue_price / 1e7

    return _metric("total_outlay", "Total Outlay", "Shares Applied × Price / 10,000,000", inputs, "INR Cr", calculate)


def expected_allotment(qib_times_subscribed: float | None, applied_shares: float | None) -> CalculatedMetric:
    return _ratio_metric("expected_allotment", "Expected Allotment", applied_shares, qib_times_subscribed, "Applied Shares / QIB Subscription Multiple", "shares", 1, "applied_shares", "qib_times_subscribed", "shares", "x")


def acquisition_price(total_cost: float | None, shares_allotted: float | None) -> CalculatedMetric:
    return _ratio_metric("acquisition_price", "Acquisition Price", total_cost, shares_allotted, "Total Cost / Shares Allotted", "INR/share", 1, "total_cost", "shares_allotted", "INR", "shares")


def anchor_category_breakdown(records: list[AnchorRecord]) -> dict[str, dict[str, float | int]]:
    totals: dict[str, dict[str, float | int]] = {}
    total_value = sum(max(0.0, float(item.allocation_value_inr)) for item in records)
    for item in records:
        category = item.category or "Other"
        bucket = totals.setdefault(category, {"shares": 0, "value_cr": 0.0, "pct": 0.0})
        bucket["shares"] = int(bucket["shares"]) + int(item.shares_allocated)
        bucket["value_cr"] = float(bucket["value_cr"]) + float(item.allocation_value_inr) / 1e7
    for bucket in totals.values():
        value_inr = float(bucket["value_cr"]) * 1e7
        bucket["pct"] = value_inr / total_value * 100 if total_value > 0 else 0.0
    return totals


def top_n_concentration(records: list[AnchorRecord], n: int) -> list[dict[str, Any]]:
    if n < 0:
        raise ValueError("n cannot be negative")
    total_value = sum(float(item.allocation_value_inr) for item in records)
    ordered = sorted(records, key=lambda item: item.allocation_value_inr, reverse=True)[:n]
    return [{
        "name": item.investor_name,
        "shares": item.shares_allocated,
        "value_cr": item.allocation_value_inr / 1e7,
        "pct": item.allocation_value_inr / total_value * 100 if total_value > 0 else 0.0,
    } for item in ordered]


def domestic_institutional_share(records: list[AnchorRecord]) -> float:
    total_value = sum(float(item.allocation_value_inr) for item in records)
    if total_value <= 0:
        return 0.0
    domestic_value = sum(
        float(item.allocation_value_inr)
        for item in records
        if item.category.casefold() in {"mutual fund", "insurance"}
    )
    return domestic_value / total_value * 100


class FormulaEngine:
    """Calculate metrics and persist metric/calculation exceptions to a store."""

    def __init__(self, store: ExtractionStore):
        self.store = store

    def add(self, metric: CalculatedMetric) -> CalculatedMetric:
        self.store.calculated_metrics[metric.metric_id] = metric
        add_audit_event(
            self.store,
            event_type="EXTRACTION",
            field_id=metric.metric_id,
            before=None,
            after=metric.result,
            reason=f"Deterministic formula: {metric.formula}",
            reviewer="system",
        )
        if metric.exception:
            numbers = []
            for item in self.store.exceptions:
                try:
                    numbers.append(int(item.exception_id.removeprefix("EX-")))
                except (TypeError, ValueError):
                    continue
            self.store.exceptions.append(ExceptionRecord(
                exception_id=f"EX-{max(numbers, default=0) + 1:03d}",
                type="CALC_ERROR",
                field_id=metric.metric_id,
                detail=metric.exception,
                severity="WARNING",
            ))
        return metric

    def from_fields(self) -> dict[str, CalculatedMetric]:
        """Calculate every standard metric for which source inputs are present."""
        values = {
            key: field.value for key, field in self.store.extracted_fields.items()
            if "@" not in key
        }
        results: dict[str, CalculatedMetric] = {}

        def persist(metric: CalculatedMetric, field_ids: tuple[str, ...], metric_id: str | None = None) -> CalculatedMetric:
            if metric_id:
                metric.metric_id = metric_id
            for input_name, source_field_id in zip(metric.inputs, field_ids):
                metric.inputs[input_name]["field_id"] = source_field_id
            results[metric.metric_id] = self.add(metric)
            return metric

        def has(*field_ids: str) -> bool:
            return all(field_id in values for field_id in field_ids)

        for period in ("fy24", "fy25", "fy26"):
            revenue_id, ebitda_id, pat_id = f"revenue_{period}", f"ebitda_{period}", f"pat_{period}"
            if has(ebitda_id, revenue_id):
                persist(ebitda_margin(values[ebitda_id], values[revenue_id]), (ebitda_id, revenue_id), f"ebitda_margin_{period}")
            if has(pat_id, revenue_id):
                persist(pat_margin(values[pat_id], values[revenue_id]), (pat_id, revenue_id), f"pat_margin_{period}")

        if has("revenue_fy24", "revenue_fy26"):
            persist(cagr(values["revenue_fy24"], values["revenue_fy26"], 2), ("revenue_fy24", "revenue_fy26", "years"), "revenue_cagr_fy24_fy26")
        computed_net_debt: CalculatedMetric | None = None
        if has("total_debt", "cash_equivalents"):
            computed_net_debt = persist(net_debt(values["total_debt"], values["cash_equivalents"]), ("total_debt", "cash_equivalents"), "net_debt")
        if has("total_debt", "net_worth"):
            persist(debt_equity(values["total_debt"], values["net_worth"]), ("total_debt", "net_worth"))
        average_equity = values.get("average_net_worth")
        if average_equity is None and has("net_worth_fy26", "net_worth_fy25"):
            average_equity = (float(values["net_worth_fy26"]) + float(values["net_worth_fy25"])) / 2
            average_metric = CalculatedMetric(
                metric_id="average_net_worth",
                label="Average Net Worth",
                result=average_equity,
                formula="(FY26 Net Worth + FY25 Net Worth) / 2",
                inputs={
                    "net_worth_fy26": _input(values["net_worth_fy26"], "INR Cr", "net_worth_fy26"),
                    "net_worth_fy25": _input(values["net_worth_fy25"], "INR Cr", "net_worth_fy25"),
                },
                unit="INR Cr",
            )
            results[average_metric.metric_id] = self.add(average_metric)
        if has("pat_fy26", "net_worth_fy26", "net_worth_fy25"):
            persist(roe(values["pat_fy26"], average_equity), ("pat_fy26", "average_net_worth"))

        market_caps: dict[str, CalculatedMetric] = {}
        if has("post_issue_shares"):
            for label, band_field in (("lower", "price_band_lower"), ("upper", "price_band_upper")):
                if has(band_field):
                    market_caps[label] = persist(
                        implied_market_cap(values["post_issue_shares"], values[band_field]),
                        ("post_issue_shares", band_field),
                        f"market_cap_{label}",
                    )
        if "upper" in market_caps and computed_net_debt is not None:
            ev = persist(enterprise_value(market_caps["upper"].result, computed_net_debt.result), ("market_cap_upper", "net_debt"))
            if has("price_band_lower", "eps_diluted_fy26"):
                persist(pe_ratio(values["price_band_lower"], values["eps_diluted_fy26"]), ("price_band_lower", "eps_diluted_fy26"), "pe_lower")
            if has("price_band_upper", "eps_diluted_fy26"):
                persist(pe_ratio(values["price_band_upper"], values["eps_diluted_fy26"]), ("price_band_upper", "eps_diluted_fy26"), "pe_upper")
            if has("ebitda_fy26"):
                persist(ev_ebitda(ev.result, values["ebitda_fy26"]), ("enterprise_value", "ebitda_fy26"))
            if has("price_band_upper", "book_value_per_share"):
                persist(price_to_book(values["price_band_upper"], values["book_value_per_share"]), ("price_band_upper", "book_value_per_share"))
            if has("revenue_fy26"):
                persist(ev_sales(ev.result, values["revenue_fy26"]), ("enterprise_value", "revenue_fy26"))
        if has("public_shares", "post_issue_shares"):
            persist(free_float_pct(values["public_shares"], values["post_issue_shares"]), ("public_shares", "post_issue_shares"))
        if has("anchor_shares", "total_qib_shares"):
            persist(anchor_portion_pct(values["anchor_shares"], values["total_qib_shares"]), ("anchor_shares", "total_qib_shares"))

        working_specs: list[tuple[Callable[..., CalculatedMetric], tuple[str, ...]]] = [
            (total_outlay, ("shares_applied", "application_price")),
            (expected_allotment, ("qib_subscription_multiple", "shares_applied")),
            (acquisition_price, ("total_cost", "shares_allotted")),
            (stop_loss_price, ("acquisition_price",)),
            (annualised_eps, ("quarterly_eps",)),
        ]
        for function, field_ids in working_specs:
            if has(*field_ids):
                metric = function(*(values[field_id] for field_id in field_ids))
                input_field_ids = ("shares_applied", "qib_subscription_multiple") if function is expected_allotment else field_ids
                persist(metric, input_field_ids)
        return results
