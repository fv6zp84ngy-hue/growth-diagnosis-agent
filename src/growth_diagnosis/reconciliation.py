"""Platform/business dual-ledger reconciliation for phase 3."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from .aggregation import decimal, money, ratio, sum_decimal


def _sum(rows: list[dict[str, Any]], field: str) -> Decimal | None:
    values = [row.get("measures", {}).get(field) for row in rows]
    if not values or any(value is None for value in values):
        return None
    return sum_decimal(values)


def _period_rows(facts: list[dict[str, Any]], period: tuple[str, str]) -> list[dict[str, Any]]:
    return [row for row in facts if row.get("date") and period[0] <= row["date"] <= period[1]]


def _level(score: Decimal) -> str:
    if score >= 85:
        return "high"
    if score >= 70:
        return "fairly_strong"
    if score >= 50:
        return "moderate"
    if score >= 30:
        return "weak"
    return "unsupported"


def _confidence(*, platform: list[dict[str, Any]], business: list[dict[str, Any]], quality: dict[str, Any], config: Any) -> dict[str, Any]:
    issues = quality.get("issues", [])
    data_completeness = Decimal("100")
    if any(issue.get("severity") == "error" for issue in issues):
        data_completeness = Decimal("60")
    if any(issue.get("severity") == "blocker" for issue in issues):
        data_completeness = Decimal("20")
    ad_keys = {(row.get("date"), row.get("dimensions", {}).get("campaign_id")) for row in platform}
    business_rows = [row for row in business if row.get("dimensions", {}).get("campaign_key")]
    joined = sum(1 for row in business_rows if (row.get("date"), row.get("dimensions", {}).get("campaign_key")) in ad_keys)
    join_coverage = Decimal("100") if not business_rows else Decimal(joined * 100) / Decimal(len(business_rows))
    settings = {row.get("dimensions", {}).get("attribution_setting") for row in platform if row.get("dimensions", {}).get("attribution_setting")}
    platform_names = {row.get("dimensions", {}).get("platform") for row in platform if row.get("dimensions", {}).get("platform")}
    attribution_compatibility = Decimal("40") if len(platform_names) > 1 else (Decimal("70") if any("view" in str(setting) for setting in settings) else Decimal("100"))
    currencies = {row.get("currency") for row in platform + business if row.get("currency")}
    time_currency_alignment = Decimal("100") if len(currencies) == 1 and config.reporting_currency in currencies else Decimal("0")
    if any(issue.get("rule_id") == "DQ-TZ-001" for issue in issues):
        time_currency_alignment = min(time_currency_alignment, Decimal("60"))
    data_freshness = Decimal("50") if any(not row.get("source_lineage") for row in platform + business) else Decimal("100")
    total = (Decimal("0.30") * data_completeness + Decimal("0.25") * join_coverage + Decimal("0.20") * attribution_compatibility + Decimal("0.15") * time_currency_alignment + Decimal("0.10") * data_freshness).quantize(Decimal("0.01"))
    total = max(Decimal("0"), min(Decimal("100"), total))
    return {"data_completeness": money(data_completeness), "join_coverage": money(join_coverage), "attribution_compatibility": money(attribution_compatibility), "time_currency_alignment": money(time_currency_alignment), "data_freshness": money(data_freshness), "total": money(total), "level": _level(total), "formula": "0.30*data_completeness + 0.25*join_coverage + 0.20*attribution_compatibility + 0.15*time_currency_alignment + 0.10*data_freshness", "formula_version": "0.1"}


def reconcile(facts: list[dict[str, Any]], *, periods: dict[str, tuple[str, str]], quality: dict[str, Any], config: Any) -> dict[str, Any]:
    period_results: dict[str, Any] = {}
    for period_name, period_range in periods.items():
        rows = _period_rows(facts, period_range)
        platform = [row for row in rows if row.get("fact_type") == "ads_performance_daily"]
        business = [row for row in rows if row.get("fact_type") == "order_economics_daily"]
        platform_conversions = _sum(platform, "platform_conversions")
        platform_revenue = _sum(platform, "platform_revenue")
        business_orders = _sum(business, "orders")
        gross = _sum(business, "gross_item_revenue")
        discounts = _sum(business, "discounts")
        refunds = _sum(business, "refunds")
        business_net = None if None in (gross, discounts, refunds) else gross - discounts - refunds
        currencies = {row.get("currency") for row in platform + business if row.get("currency")}
        comparable = len(currencies) == 1 and config.reporting_currency in currencies
        conversion_variance = platform_conversions - business_orders if comparable and platform_conversions is not None and business_orders is not None else None
        conversion_rate, conversion_reason = ratio(conversion_variance, business_orders, reason_if_missing="currency_not_comparable" if not comparable else "missing_required_field")
        revenue_variance = platform_revenue - business_net if comparable and platform_revenue is not None and business_net is not None else None
        revenue_rate, revenue_reason = ratio(revenue_variance, business_net, reason_if_missing="currency_not_comparable" if not comparable else "missing_required_field")
        confidence = _confidence(platform=platform, business=business, quality=quality, config=config)
        period_results[period_name] = {"platform_scope": {"platform_conversions": money(platform_conversions), "platform_revenue": money(platform_revenue), "currency": sorted({row.get("currency") for row in platform if row.get("currency")})}, "business_scope": {"realized_orders": money(business_orders), "realized_net_revenue": money(business_net), "currency": sorted({row.get("currency") for row in business if row.get("currency")})}, "comparable_subset": {"is_comparable": comparable, "conversion_variance": money(conversion_variance), "conversion_variance_rate": money(conversion_rate), "conversion_variance_reason": conversion_reason, "revenue_variance": money(revenue_variance), "revenue_variance_rate": money(revenue_rate), "revenue_variance_reason": revenue_reason, "join_coverage": confidence["join_coverage"]}, "reconciliation_confidence": confidence, "lineage": [{"row_id": row.get("row_id"), "dataset_id": row.get("dataset_id")} for row in platform + business]}
    return {"reconciliation_version": "0.1", "periods": period_results, "dual_ledger": True, "notes": ["Platform-attributed conversions/revenue are not added into realized business orders/revenue.", "No user-level reattribution or FX lookup is performed."]}
