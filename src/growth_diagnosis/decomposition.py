"""Auditable CPA and CM3 change decompositions for phase 4."""

from __future__ import annotations

from decimal import Decimal
from math import log
from typing import Any

from .aggregation import decimal, sum_decimal
from .economics import business_bridge


def _delta(current: Decimal | None, comparison: Decimal | None) -> Decimal | None:
    return None if current is None or comparison is None else current - comparison


def _log_delta(current: Decimal | None, comparison: Decimal | None) -> Decimal | None:
    if current is None or comparison is None or current <= 0 or comparison <= 0:
        return None
    return Decimal(str(log(float(current / comparison))))


def _metric(observations: list[dict[str, Any]], metric_id: str, period: str) -> dict[str, Any] | None:
    return next((item for item in observations if item.get("metric_id") == metric_id and item.get("period") == period), None)


def cpa_decomposition(observations: list[dict[str, Any]]) -> dict[str, Any]:
    # The log bridge is a platform-funnel identity. Realized CPA is retained as
    # a separate observed business metric because attribution/join coverage can
    # make it diverge from the platform identity.
    cpa_metric = "platform_cpa"
    metric_ids = (cpa_metric, "realized_cpa", "cpm", "link_ctr", "session_purchase_cvr")
    current = {metric_id: _metric(observations, metric_id, "current") for metric_id in metric_ids}
    comparison = {metric_id: _metric(observations, metric_id, "comparison") for metric_id in metric_ids}
    values = {"current": {key: decimal(value.get("value")) if value else None for key, value in current.items()}, "comparison": {key: decimal(value.get("value")) if value else None for key, value in comparison.items()}}
    cpa_change = _log_delta(values["current"][cpa_metric], values["comparison"][cpa_metric])
    terms = {key: _log_delta(values["current"][key], values["comparison"][key]) for key in ("cpm", "link_ctr", "session_purchase_cvr")}
    complete_log = cpa_change is not None and all(value is not None for value in terms.values())
    if complete_log:
        contributions = {"cpm": terms["cpm"], "link_ctr": -terms["link_ctr"], "post_click_cvr": -terms["session_purchase_cvr"]}
        bridge_delta = sum(contributions.values(), Decimal("0"))
        reconciliation_delta = cpa_change - bridge_delta
        identity_ok = abs(reconciliation_delta) <= Decimal("0.000000000001")
        return {"method": "log_change", "status": "complete" if identity_ok else "identity_mismatch", "cpa_metric": cpa_metric, "metric_values": values, "delta_ln_cpa": cpa_change, "contributions": contributions, "unresolved_contribution": Decimal("0") if identity_ok else reconciliation_delta, "reconciliation_delta": reconciliation_delta}
    arithmetic = {key: _delta(values["current"][key], values["comparison"][key]) for key in values["current"]}
    return {"method": "arithmetic_bridge", "status": "incomplete", "cpa_metric": cpa_metric, "metric_values": values, "delta_cpa": arithmetic[cpa_metric], "contributions": {"cpm": arithmetic["cpm"], "link_ctr": arithmetic["link_ctr"], "post_click_cvr": arithmetic["session_purchase_cvr"]}, "unresolved_contribution": "unknown", "missing_terms": [key for key, value in terms.items() if value is None], "reconciliation_delta": None}


_WATERFALL_FIELDS: tuple[tuple[str, str, int], ...] = (
    ("gross_item_revenue", "Gross item revenue", 1), ("discounts", "Discounts", -1), ("refunds", "Refunds", -1),
    ("shipping_revenue", "Shipping revenue", 1), ("cogs", "COGS", -1), ("payment_fees", "Payment fees", -1),
    ("fulfillment_cost", "Fulfillment cost", -1), ("shipping_subsidy", "Shipping subsidy", -1),
    ("other_variable_cost", "Other variable cost", -1), ("ad_spend", "Ad spend", -1),
)


def _period_rows(facts: list[dict[str, Any]], period: tuple[str, str]) -> list[dict[str, Any]]:
    return [fact for fact in facts if period[0] <= str(fact.get("date", "")) <= period[1]]


def _period_totals(rows: list[dict[str, Any]], *, shipping_revenue_included: bool, ad_spend: Decimal | None) -> dict[str, Decimal | None]:
    orders = [row for row in rows if row.get("fact_type") == "order_economics_daily"]
    bridge = business_bridge(orders, shipping_revenue_included=shipping_revenue_included, ad_spend=ad_spend)
    return {key: decimal(bridge.get(key)) for key, _label, _sign in _WATERFALL_FIELDS}


def cm3_waterfall(*, facts: list[dict[str, Any]], current_period: tuple[str, str], comparison_period: tuple[str, str], shipping_revenue_included: bool) -> dict[str, Any]:
    current_rows = _period_rows(facts, current_period)
    comparison_rows = _period_rows(facts, comparison_period)
    spend_current = sum_decimal(row.get("measures", {}).get("spend") for row in current_rows if row.get("fact_type") == "ads_performance_daily")
    spend_comparison = sum_decimal(row.get("measures", {}).get("spend") for row in comparison_rows if row.get("fact_type") == "ads_performance_daily")
    current_orders = [row for row in current_rows if row.get("fact_type") == "order_economics_daily"]
    comparison_orders = [row for row in comparison_rows if row.get("fact_type") == "order_economics_daily"]
    if not current_orders or not comparison_orders:
        return {"status": "null", "reason_code": "missing_required_field", "waterfall": [], "cm3_delta": None, "reconciliation_delta": None}
    current_bridge = business_bridge(current_orders, shipping_revenue_included=shipping_revenue_included, ad_spend=spend_current)
    comparison_bridge = business_bridge(comparison_orders, shipping_revenue_included=shipping_revenue_included, ad_spend=spend_comparison)
    cm3_current = decimal(current_bridge.get("cm3")); cm3_comparison = decimal(comparison_bridge.get("cm3"))
    if cm3_current is None or cm3_comparison is None:
        return {"status": "null", "reason_code": "missing_required_field", "waterfall": [], "cm3_delta": None, "reconciliation_delta": None}
    current_totals = _period_totals(current_rows, shipping_revenue_included=shipping_revenue_included, ad_spend=spend_current)
    comparison_totals = _period_totals(comparison_rows, shipping_revenue_included=shipping_revenue_included, ad_spend=spend_comparison)
    waterfall = []
    for field, label, sign in _WATERFALL_FIELDS:
        delta = _delta(current_totals[field], comparison_totals[field])
        if delta is None:
            return {"status": "null", "reason_code": "missing_required_field", "waterfall": [], "cm3_delta": None, "reconciliation_delta": None}
        waterfall.append({"component": field, "label": label, "direction_sign": sign, "current": current_totals[field], "comparison": comparison_totals[field], "delta": delta * sign})
    waterfall_delta = sum((item["delta"] for item in waterfall), Decimal("0"))
    cm3_delta = cm3_current - cm3_comparison
    return {"status": "ok", "reason_code": None, "waterfall": waterfall, "cm3_delta": cm3_delta, "reconciliation_delta": waterfall_delta - cm3_delta}


def build_driver_decomposition(*, observations: list[dict[str, Any]], facts: list[dict[str, Any]], periods: dict[str, Any], config: Any) -> dict[str, Any]:
    current = (periods["current"]["start"], periods["current"]["end"])
    comparison = (periods["comparison"]["start"], periods["comparison"]["end"])
    return {"decomposition_version": "0.1", "cpa": cpa_decomposition(observations), "cm3_waterfall": cm3_waterfall(facts=facts, current_period=current, comparison_period=comparison, shipping_revenue_included=config.economics.shipping_revenue_included)}
