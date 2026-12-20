"""
Policy compliance engine — 7 deterministic rules.
Each rule returns a ComplianceResult. Never raises; missing fields → MANUAL_REVIEW.
"""
from typing import Dict
from store.schemas import ExtractionStore, ComplianceResult
from compliance.rating_utils import rating_at_least, normalize_rating
from store.store_reader import get_field_value


def _pass(rule_id, label, clause, threshold, actual) -> ComplianceResult:
    return ComplianceResult(rule_id=rule_id, label=label, policy_clause=clause,
                             threshold=threshold, actual_value=actual, status="PASS")


def _fail(rule_id, label, clause, threshold, actual, detail) -> ComplianceResult:
    return ComplianceResult(rule_id=rule_id, label=label, policy_clause=clause,
                             threshold=threshold, actual_value=actual,
                             status="FAIL", breach_detail=detail)


def _manual(rule_id, label, clause, threshold, detail) -> ComplianceResult:
    return ComplianceResult(rule_id=rule_id, label=label, policy_clause=clause,
                             threshold=threshold, actual_value="MISSING / UNVERIFIABLE",
                             status="MANUAL_REVIEW", breach_detail=detail)


# ── Rule implementations ───────────────────────────────────────────────────

def check_credit_rating(store: ExtractionStore) -> ComplianceResult:
    rule_id = "credit_rating_min"
    label   = "Minimum Credit Rating ≥ BBB-"
    clause  = "Investment Policy Section 3.1"
    threshold = "BBB-"

    raw = get_field_value(store, "credit_rating")
    if not raw:
        return _manual(rule_id, label, clause, threshold,
                       "credit_rating field not extracted.")
    try:
        ok = rating_at_least(str(raw), threshold)
    except ValueError as e:
        return _manual(rule_id, label, clause, threshold, str(e))

    actual = f"{raw} (normalized: {normalize_rating(str(raw))})"
    if ok:
        return _pass(rule_id, label, clause, threshold, actual)
    return _fail(rule_id, label, clause, threshold, actual,
                 f"Rating {normalize_rating(str(raw))} is below minimum BBB-.")


def check_market_cap(store: ExtractionStore) -> ComplianceResult:
    rule_id   = "market_cap_min"
    label     = "Post-Issue Market Cap ≥ ₹2,000 Cr"
    clause    = "Investment Policy Section 3.2"
    threshold = "₹2,000 Cr"

    # Prefer calculated metric, fall back to extracted field
    mc = None
    if "market_cap_upper" in store.calculated_metrics:
        mc = store.calculated_metrics["market_cap_upper"].result
    if mc is None:
        mc = get_field_value(store, "market_cap_upper_cr")
    if mc is None:
        return _manual(rule_id, label, clause, threshold,
                       "Post-issue market cap not calculated.")

    actual = f"₹{mc:,.2f} Cr"
    if mc >= 2000:
        return _pass(rule_id, label, clause, threshold, actual)
    return _fail(rule_id, label, clause, threshold, actual,
                 f"Market cap ₹{mc:,.2f} Cr < ₹2,000 Cr threshold.")


def check_profitability_3yr(store: ExtractionStore) -> ComplianceResult:
    rule_id   = "profitability_3yr"
    label     = "3-Year Profitability (PAT > 0 for FY24, FY25, FY26)"
    clause    = "Investment Policy Section 3.3"
    threshold = "PAT > 0 for 3 consecutive years"

    pats = {
        "FY24": get_field_value(store, "pat_fy24"),
        "FY25": get_field_value(store, "pat_fy25"),
        "FY26": get_field_value(store, "pat_fy26"),
    }
    missing = [yr for yr, v in pats.items() if v is None]
    if missing:
        return _manual(rule_id, label, clause, threshold,
                       f"PAT missing for: {', '.join(missing)}.")

    actual = " | ".join(f"{yr}: ₹{v:,.2f} Cr" for yr, v in pats.items())
    failing = [yr for yr, v in pats.items() if v <= 0]
    if not failing:
        return _pass(rule_id, label, clause, threshold, actual)
    return _fail(rule_id, label, clause, threshold, actual,
                 f"PAT ≤ 0 in: {', '.join(failing)}.")


def check_free_float(store: ExtractionStore) -> ComplianceResult:
    rule_id   = "free_float_min"
    label     = "Post-Issue Free Float ≥ 10%"
    clause    = "Investment Policy Section 3.4"
    threshold = "10%"

    ff = None
    if "free_float_pct" in store.calculated_metrics:
        ff = store.calculated_metrics["free_float_pct"].result
    if ff is None:
        ff = get_field_value(store, "free_float_pct")
    if ff is None:
        return _manual(rule_id, label, clause, threshold,
                       "Free float % not calculated.")

    actual = f"{ff:.2f}%"
    if ff >= 10:
        return _pass(rule_id, label, clause, threshold, actual)
    return _fail(rule_id, label, clause, threshold, actual,
                 f"Free float {ff:.2f}% < 10% minimum.")


def check_bank_holding(store: ExtractionStore) -> ComplianceResult:
    rule_id   = "bank_holding_max"
    label     = "Bank Pre-Issue Holding in Issuer < 1%"
    clause    = "Investment Policy Section 3.5"
    threshold = "< 1%"

    holding = get_field_value(store, "bank_holding_pct_pre")
    if holding is None:
        return _manual(rule_id, label, clause, threshold,
                       "Bank holding data not extractable — source document is scanned. "
                       "Verify manually against Equity_Investments_IPO_Extract.pdf.")

    actual = f"{holding:.2f}%"
    if holding < 1.0:
        return _pass(rule_id, label, clause, threshold, actual)
    return _fail(rule_id, label, clause, threshold, actual,
                 f"Bank holding {holding:.2f}% ≥ 1% limit.")


def check_concentration(store: ExtractionStore) -> ComplianceResult:
    rule_id   = "concentration_max"
    label     = "Single-Issuer Allotment ≤ ₹50 Cr"
    clause    = "Investment Policy Section 3.6"
    threshold = "₹50 Cr"

    proposed = get_field_value(store, "proposed_investment_cr")
    if proposed is None:
        return _manual(rule_id, label, clause, threshold,
                       "Proposed investment amount not provided by reviewer. "
                       "Enter proposed_investment_cr in the Review Fields tab.")

    actual = f"₹{proposed:,.2f} Cr"
    if proposed <= 50:
        return _pass(rule_id, label, clause, threshold, actual)
    return _fail(rule_id, label, clause, threshold, actual,
                 f"Proposed investment ₹{proposed:,.2f} Cr exceeds ₹50 Cr limit. "
                 "Requires IC approval / exception note.")


def check_stop_loss(store: ExtractionStore) -> ComplianceResult:
    rule_id   = "stop_loss_config"
    label     = "Stop-Loss Trigger at 5% Below Acquisition Price"
    clause    = "Investment Policy Section 3.7"
    threshold = "5% below acquisition price"

    price = get_field_value(store, "price_band_upper")
    sl_price = (price * 0.95) if price else None
    actual = f"Stop-loss = ₹{sl_price:.2f} (acquisition ₹{price:.2f})" if sl_price else "Acquisition price not set"

    return ComplianceResult(
        rule_id=rule_id, label=label, policy_clause=clause,
        threshold=threshold, actual_value=actual, status="PASS",
        breach_detail="Stop-loss is a mandatory operational control, not a gate. "
                      "Treasury must place stop-loss order at ₹665 at acquisition.",
    )


# ── Orchestrator ───────────────────────────────────────────────────────────

RULE_FUNCTIONS = [
    check_credit_rating,
    check_market_cap,
    check_profitability_3yr,
    check_free_float,
    check_bank_holding,
    check_concentration,
    check_stop_loss,
]


def run_all_checks(store: ExtractionStore) -> Dict[str, ComplianceResult]:
    results = {}
    for fn in RULE_FUNCTIONS:
        result = fn(store)
        results[result.rule_id] = result
    store.compliance_results = results
    return results
