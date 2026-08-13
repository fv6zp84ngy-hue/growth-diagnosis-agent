"""Versioned deterministic metric registry for phase 3."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class MetricDefinition:
    metric_id: str
    label: str
    formula_text: str
    unit: str
    required_measures: tuple[str, ...]
    numerator_measure: str | None
    denominator_measure: str | None
    aggregation_rule: str
    null_policy: str
    desired_direction: str
    formula_version: str
    ledger: str


FORMULA_VERSION = "0.1"


def _metric(metric_id: str, label: str, formula: str, unit: str, required: tuple[str, ...], numerator: str | None, denominator: str | None, aggregation: str, null_policy: str, direction: str, ledger: str) -> MetricDefinition:
    return MetricDefinition(metric_id, label, formula, unit, required, numerator, denominator, aggregation, null_policy, direction, FORMULA_VERSION, ledger)


REGISTRY: tuple[MetricDefinition, ...] = (
    _metric("spend", "Spend", "sum(spend)", "currency", ("spend",), "spend", None, "sum", "missing_required_field", "lower_is_better", "platform"),
    _metric("platform_conversions", "Platform-attributed conversions", "sum(platform_conversions)", "count", ("platform_conversions",), "platform_conversions", None, "sum", "missing_required_field", "higher_is_better", "platform"),
    _metric("platform_revenue", "Platform-attributed revenue", "sum(platform_revenue)", "currency", ("platform_revenue",), "platform_revenue", None, "sum", "missing_required_field", "higher_is_better", "platform"),
    _metric("impressions", "Impressions", "sum(impressions)", "count", ("impressions",), "impressions", None, "sum", "missing_required_field", "higher_is_better", "platform"),
    _metric("link_clicks", "Link clicks", "sum(link_clicks)", "count", ("link_clicks",), "link_clicks", None, "sum", "missing_required_field", "higher_is_better", "platform"),
    _metric("cpm", "CPM", "spend / impressions × 1000", "currency", ("spend", "impressions"), "spend", "impressions", "ratio", "zero_denominator", "lower_is_better", "platform"),
    _metric("link_ctr", "Link CTR", "link_clicks / impressions", "ratio", ("link_clicks", "impressions"), "link_clicks", "impressions", "ratio", "zero_denominator", "higher_is_better", "platform"),
    _metric("cpc", "CPC", "spend / link_clicks", "currency", ("spend", "link_clicks"), "spend", "link_clicks", "ratio", "zero_denominator", "lower_is_better", "platform"),
    _metric("frequency", "Frequency", "impressions / reach", "ratio", ("impressions", "reach"), "impressions", "reach", "ratio", "zero_denominator", "lower_is_better", "platform"),
    _metric("platform_cpa", "Platform CPA", "spend / platform_conversions", "currency", ("spend", "platform_conversions"), "spend", "platform_conversions", "ratio", "zero_denominator", "lower_is_better", "platform"),
    _metric("platform_roas", "Platform ROAS", "platform_revenue / spend", "ratio", ("platform_revenue", "spend"), "platform_revenue", "spend", "ratio", "zero_denominator", "higher_is_better", "platform"),
    _metric("click_to_lpv_rate", "Click to LPV rate", "landing_page_views / link_clicks", "ratio", ("landing_page_views", "link_clicks"), "landing_page_views", "link_clicks", "ratio", "zero_denominator", "higher_is_better", "web"),
    _metric("lpv_to_session_rate", "LPV to session rate", "sessions / landing_page_views", "ratio", ("sessions", "landing_page_views"), "sessions", "landing_page_views", "ratio", "zero_denominator", "higher_is_better", "web"),
    _metric("add_to_cart_rate", "Add to cart rate", "add_to_carts / sessions", "ratio", ("add_to_carts", "sessions"), "add_to_carts", "sessions", "ratio", "zero_denominator", "higher_is_better", "web"),
    _metric("checkout_start_rate", "Checkout start rate", "checkout_starts / add_to_carts", "ratio", ("checkout_starts", "add_to_carts"), "checkout_starts", "add_to_carts", "ratio", "zero_denominator", "higher_is_better", "web"),
    _metric("payment_attempt_rate", "Payment attempt rate", "payment_attempts / checkout_starts", "ratio", ("payment_attempts", "checkout_starts"), "payment_attempts", "checkout_starts", "ratio", "zero_denominator", "higher_is_better", "web"),
    _metric("payment_success_rate", "Payment success rate", "web_purchases / payment_attempts", "ratio", ("web_purchases", "payment_attempts"), "web_purchases", "payment_attempts", "ratio", "zero_denominator", "higher_is_better", "web"),
    _metric("session_purchase_cvr", "Session purchase CVR", "web_purchases / sessions", "ratio", ("web_purchases", "sessions"), "web_purchases", "sessions", "ratio", "zero_denominator", "higher_is_better", "web"),
    _metric("realized_orders", "Realized orders", "sum(orders)", "count", ("orders",), "orders", None, "sum", "missing_required_field", "higher_is_better", "business"),
    _metric("realized_cpa", "Realized CPA", "paid ad spend / attributed paid orders", "currency", ("marketing_spend", "orders"), "marketing_spend", "orders", "ratio", "join_coverage_insufficient", "lower_is_better", "business"),
    _metric("realized_roas", "Realized ROAS", "attributed paid net revenue / paid ad spend", "ratio", ("net_revenue", "marketing_spend"), "net_revenue", "marketing_spend", "ratio", "join_coverage_insufficient", "higher_is_better", "business"),
    _metric("net_revenue", "Net revenue", "gross_item_revenue - discounts - refunds + configured_shipping_revenue", "currency", ("gross_item_revenue", "discounts", "refunds"), None, None, "bridge", "missing_required_field", "higher_is_better", "business"),
    _metric("aov", "AOV", "net_revenue / orders", "currency", ("net_revenue", "orders"), "net_revenue", "orders", "ratio", "zero_denominator", "higher_is_better", "business"),
    _metric("refund_rate_value", "Refund rate by value", "refunds / (gross_item_revenue - discounts)", "ratio", ("refunds", "gross_item_revenue", "discounts"), "refunds", "gross_item_revenue", "bridge_ratio", "zero_denominator", "lower_is_better", "business"),
    _metric("gross_profit", "Gross profit", "net_revenue - cogs", "currency", ("net_revenue", "cogs"), None, None, "bridge", "missing_required_field", "higher_is_better", "business"),
    _metric("gross_margin", "Gross margin", "gross_profit / net_revenue", "ratio", ("gross_profit", "net_revenue"), "gross_profit", "net_revenue", "ratio", "zero_denominator", "higher_is_better", "business"),
    _metric("pre_ad_contribution", "Pre-ad contribution", "gross_profit - payment_fees - fulfillment_cost - shipping_subsidy - other_variable_cost", "currency", ("gross_profit", "payment_fees", "fulfillment_cost", "shipping_subsidy", "other_variable_cost"), None, None, "bridge", "missing_required_field", "higher_is_better", "business"),
    _metric("cm3", "CM3", "pre_ad_contribution - ad_spend", "currency", ("pre_ad_contribution", "ad_spend"), None, None, "bridge", "missing_required_field", "higher_is_better", "business"),
    _metric("cm3_margin", "CM3 margin", "cm3 / net_revenue", "ratio", ("cm3", "net_revenue"), "cm3", "net_revenue", "ratio", "zero_denominator", "higher_is_better", "business"),
    _metric("mer", "MER", "total net revenue / total marketing spend", "ratio", ("net_revenue", "marketing_spend"), "net_revenue", "marketing_spend", "ratio", "zero_denominator", "higher_is_better", "business"),
)

KNOWN_MEASURES = {
    "spend", "impressions", "link_clicks", "platform_conversions", "platform_revenue", "reach",
    "landing_page_views", "sessions", "add_to_carts", "checkout_starts", "payment_attempts", "web_purchases",
    "gross_item_revenue", "discounts", "refunds", "shipping_revenue", "cogs", "payment_fees", "fulfillment_cost",
    "shipping_subsidy", "other_variable_cost", "orders", "net_revenue", "gross_profit", "pre_ad_contribution", "cm3",
    "marketing_spend", "ad_spend",
}


def validate_registry(registry: tuple[MetricDefinition, ...] = REGISTRY) -> None:
    ids = [item.metric_id for item in registry]
    if len(ids) != len(set(ids)):
        raise ValueError("Metric registry contains duplicate metric_id.")
    for item in registry:
        if not item.desired_direction or not item.formula_version or not item.ledger:
            raise ValueError(f"Metric definition is incomplete: {item.metric_id}")
        unknown = (set(item.required_measures) | ({item.numerator_measure} if item.numerator_measure else set()) | ({item.denominator_measure} if item.denominator_measure else set())) - KNOWN_MEASURES
        if unknown:
            raise ValueError(f"Metric definition {item.metric_id} refers to unknown measure(s): {sorted(unknown)}")


def registry_payload(registry: tuple[MetricDefinition, ...] = REGISTRY) -> dict[str, object]:
    validate_registry(registry)
    return {"registry_version": FORMULA_VERSION, "metrics": [asdict(item) for item in registry]}


validate_registry()
