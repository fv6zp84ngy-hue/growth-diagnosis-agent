"""Deterministic metric observations over phase-2 canonical facts."""

from __future__ import annotations

import hashlib
from collections import defaultdict
from decimal import Decimal
from typing import Any

from .aggregation import decimal, money, ratio, sum_decimal
from .economics import bridge_reason, business_bridge
from .metric_definitions import FORMULA_VERSION, REGISTRY, MetricDefinition


def _periods(config: Any) -> dict[str, tuple[str, str]]:
    current = (config.analysis_period.start.isoformat(), config.analysis_period.end.isoformat())
    if config.comparison_period.start and config.comparison_period.end:
        comparison = (config.comparison_period.start.isoformat(), config.comparison_period.end.isoformat())
    else:
        days = (config.analysis_period.end - config.analysis_period.start).days + 1
        end = config.analysis_period.start.fromordinal(config.analysis_period.start.toordinal() - 1)
        start = end.fromordinal(end.toordinal() - days + 1)
        comparison = (start.isoformat(), end.isoformat())
    return {"comparison": comparison, "current": current}


def _obs_id(metric_id: str, period: str, scope: str, grain: str) -> str:
    return hashlib.sha256(f"{metric_id}|{period}|{scope}|{grain}|{FORMULA_VERSION}".encode("utf-8")).hexdigest()


def _lineage(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for row in rows:
        result.append({"row_id": row.get("row_id"), "dataset_id": row.get("dataset_id"), "source_lineage": row.get("source_lineage", [])})
    return result


def _observation(definition: MetricDefinition, *, period: str, scope: str, rows: list[dict[str, Any]], value: Decimal | None, numerator: Decimal | None = None, denominator: Decimal | None = None, reason: str | None = None, status: str = "ok") -> dict[str, Any]:
    return {"observation_id": _obs_id(definition.metric_id, period, scope, "daily"), "metric_id": definition.metric_id, "label": definition.label, "period": period, "scope": scope, "grain": "daily", "value": money(value), "unit": definition.unit, "numerator": money(numerator), "denominator": money(denominator), "status": status if status != "ok" else ("ok" if value is not None else "null"), "reason_code": reason, "formula_text": definition.formula_text, "formula_version": definition.formula_version, "ledger": definition.ledger, "lineage": _lineage(rows)}


def _rows_for_period(facts: list[dict[str, Any]], period: tuple[str, str]) -> list[dict[str, Any]]:
    return [fact for fact in facts if fact.get("date") and period[0] <= fact["date"] <= period[1]]


def _sum_field(rows: list[dict[str, Any]], field: str) -> Decimal | None:
    values = [row.get("measures", {}).get(field) for row in rows]
    if not values or any(value is None for value in values):
        return None
    return sum_decimal(values)


def _calculate_one(definition: MetricDefinition, *, period: str, facts: list[dict[str, Any]], period_rows: list[dict[str, Any]], bridge: dict[str, Decimal | None | str] | None, quality_blocked: bool) -> dict[str, Any]:
    if quality_blocked:
        return _observation(definition, period=period, scope="total", rows=period_rows, value=None, reason="quality_gate_blocked", status="blocked")
    ads = [row for row in period_rows if row.get("fact_type") == "ads_performance_daily"]
    web = [row for row in period_rows if row.get("fact_type") == "web_funnel_daily"]
    orders = [row for row in period_rows if row.get("fact_type") == "order_economics_daily"]
    source_rows = ads if definition.ledger == "platform" else (web if definition.ledger == "web" else orders)
    if definition.metric_id == "cpm":
        numerator, denominator = _sum_field(ads, "spend"), _sum_field(ads, "impressions")
        value, reason = ratio(numerator, denominator)
        if value is not None:
            value *= Decimal("1000")
        return _observation(definition, period=period, scope="total", rows=ads, value=value, numerator=numerator, denominator=denominator, reason=reason)
    if definition.metric_id == "frequency":
        numerator, denominator = _sum_field(ads, "impressions"), _sum_field(ads, "reach")
    elif definition.metric_id in {"click_to_lpv_rate"}:
        numerator, denominator = _sum_field(web, "landing_page_views"), _sum_field(ads, "link_clicks")
    elif definition.metric_id == "lpv_to_session_rate":
        numerator, denominator = _sum_field(web, "sessions"), _sum_field(web, "landing_page_views")
    elif definition.metric_id == "add_to_cart_rate":
        numerator, denominator = _sum_field(web, "add_to_carts"), _sum_field(web, "sessions")
    elif definition.metric_id == "checkout_start_rate":
        numerator, denominator = _sum_field(web, "checkout_starts"), _sum_field(web, "add_to_carts")
    elif definition.metric_id == "payment_attempt_rate":
        numerator, denominator = _sum_field(web, "payment_attempts"), _sum_field(web, "checkout_starts")
    elif definition.metric_id == "payment_success_rate":
        numerator, denominator = _sum_field(web, "web_purchases"), _sum_field(web, "payment_attempts")
    elif definition.metric_id == "session_purchase_cvr":
        numerator, denominator = _sum_field(web, "web_purchases"), _sum_field(web, "sessions")
    elif definition.metric_id == "aov":
        numerator, denominator = decimal(bridge.get("net_revenue")) if bridge else None, _sum_field(orders, "orders")
    elif definition.metric_id == "refund_rate_value":
        numerator, denominator = _sum_field(orders, "refunds"), None if any(_sum_field(orders, field) is None for field in ("gross_item_revenue", "discounts")) else _sum_field(orders, "gross_item_revenue") - _sum_field(orders, "discounts")
    elif definition.metric_id in {"gross_margin", "cm3_margin"}:
        numerator, denominator = decimal(bridge.get("gross_profit" if definition.metric_id == "gross_margin" else "cm3")) if bridge else None, decimal(bridge.get("net_revenue")) if bridge else None
    elif definition.metric_id == "mer":
        numerator, denominator = decimal(bridge.get("net_revenue")) if bridge else None, _sum_field(ads, "spend")
    elif definition.metric_id in {"realized_cpa", "realized_roas"}:
        orders_value = _sum_field(orders, "orders")
        spend_value = _sum_field(ads, "spend")
        net_value = decimal(bridge.get("net_revenue")) if bridge else None
        ad_campaigns = {row.get("dimensions", {}).get("campaign_id") for row in ads if row.get("dimensions", {}).get("campaign_id")}
        business_campaigns = {row.get("dimensions", {}).get("campaign_key") for row in orders if row.get("dimensions", {}).get("campaign_key")}
        if not ad_campaigns.intersection(business_campaigns):
            return _observation(definition, period=period, scope="total", rows=orders, value=None, reason="join_coverage_insufficient")
        numerator, denominator = (spend_value, orders_value) if definition.metric_id == "realized_cpa" else (net_value, spend_value)
    elif definition.ledger == "business" and bridge is not None:
        if definition.metric_id == "realized_orders":
            return _observation(definition, period=period, scope="total", rows=orders, value=decimal(bridge.get("orders")), numerator=decimal(bridge.get("orders")))
        if definition.metric_id in bridge:
            value = decimal(bridge.get(definition.metric_id))
            return _observation(definition, period=period, scope="total", rows=orders, value=value, reason=bridge_reason(bridge, definition.metric_id))
        numerator = denominator = None
    else:
        numerator = _sum_field(source_rows, definition.numerator_measure) if definition.numerator_measure else None
        denominator = _sum_field(source_rows, definition.denominator_measure) if definition.denominator_measure else None
    if definition.aggregation_rule == "sum" and definition.metric_id not in {"realized_orders"}:
        value = _sum_field(source_rows, definition.numerator_measure) if definition.numerator_measure else None
        return _observation(definition, period=period, scope="total", rows=source_rows, value=value, numerator=value)
    value, reason = ratio(numerator, denominator)
    lineage_rows = ads + web if definition.metric_id == "click_to_lpv_rate" else source_rows
    return _observation(definition, period=period, scope="total", rows=lineage_rows, value=value, numerator=numerator, denominator=denominator, reason=reason)


def _ledger_blocked(definition: MetricDefinition, quality: dict[str, Any]) -> bool:
    capability = {"platform": "ads_performance_daily", "web": "web_funnel_daily", "business": "order_economics_daily"}.get(definition.ledger)
    return bool(capability and quality.get("capability_statuses", {}).get(capability) == "blocked")


def calculate_metrics(facts: list[dict[str, Any]], *, config: Any, quality: dict[str, Any]) -> dict[str, Any]:
    periods = _periods(config)
    observations: list[dict[str, Any]] = []
    ledgers: dict[str, dict[str, Any]] = {"platform": {}, "business": {}}
    for period_name, period_range in periods.items():
        period_rows = _rows_for_period(facts, period_range)
        ads = [row for row in period_rows if row.get("fact_type") == "ads_performance_daily"]
        orders = [row for row in period_rows if row.get("fact_type") == "order_economics_daily"]
        ad_spend = _sum_field(ads, "spend")
        bridge = business_bridge(orders, shipping_revenue_included=config.economics.shipping_revenue_included, ad_spend=ad_spend) if orders else None
        currencies = {row.get("currency") for row in period_rows if row.get("currency")}
        currency_mismatch = len(currencies) > 1 or (currencies and config.reporting_currency not in currencies)
        for definition in REGISTRY:
            blocked = _ledger_blocked(definition, quality) or (not facts and quality.get("analysis_status") == "blocked")
            if currency_mismatch and definition.ledger == "business":
                blocked = True
            observations.append(_calculate_one(definition, period=period_name, facts=facts, period_rows=period_rows, bridge=bridge, quality_blocked=blocked))
        ledgers["platform"][period_name] = {"scope": "platform_attributed", "spend": money(ad_spend), "platform_conversions": money(_sum_field(ads, "platform_conversions")), "platform_revenue": money(_sum_field(ads, "platform_revenue")), "currency": sorted({row.get("currency") for row in ads if row.get("currency")})}
        ledgers["business"][period_name] = {"scope": "realized_business", "orders": money(_sum_field(orders, "orders")), "net_revenue": money(bridge.get("net_revenue") if bridge else None), "gross_profit": money(bridge.get("gross_profit") if bridge else None), "cm3": money(bridge.get("cm3") if bridge else None), "currency": sorted({row.get("currency") for row in orders if row.get("currency")})}
    return {"metric_observations_version": "0.1", "formula_version": FORMULA_VERSION, "periods": periods, "observations": sorted(observations, key=lambda item: item["observation_id"]), "platform_ledger": ledgers["platform"], "business_ledger": ledgers["business"]}
