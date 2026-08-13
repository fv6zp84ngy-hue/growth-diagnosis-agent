"""Decimal business-ledger bridges for phase 3."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from .aggregation import decimal, sum_decimal


def _sum_measure(rows: list[dict[str, Any]], field: str) -> Decimal | None:
    values = [row.get("measures", {}).get(field) for row in rows]
    if any(value is None for value in values):
        return None
    return sum_decimal(values)


def business_bridge(rows: list[dict[str, Any]], *, shipping_revenue_included: bool, ad_spend: Decimal | None) -> dict[str, Decimal | None | str]:
    gross = _sum_measure(rows, "gross_item_revenue")
    discounts = _sum_measure(rows, "discounts")
    refunds = _sum_measure(rows, "refunds")
    shipping = _sum_measure(rows, "shipping_revenue") if shipping_revenue_included else Decimal("0")
    net_revenue = None if None in (gross, discounts, refunds, shipping) else gross - discounts - refunds + shipping
    cogs = _sum_measure(rows, "cogs")
    gross_profit = None if net_revenue is None or cogs is None else net_revenue - cogs
    payment = _sum_measure(rows, "payment_fees")
    fulfillment = _sum_measure(rows, "fulfillment_cost")
    subsidy = _sum_measure(rows, "shipping_subsidy")
    other = _sum_measure(rows, "other_variable_cost")
    pre_ad = None if None in (gross_profit, payment, fulfillment, subsidy, other) else gross_profit - payment - fulfillment - subsidy - other
    cm3 = None if pre_ad is None or ad_spend is None else pre_ad - ad_spend
    orders = _sum_measure(rows, "orders")
    return {"gross_item_revenue": gross, "discounts": discounts, "refunds": refunds, "shipping_revenue": shipping, "net_revenue": net_revenue, "cogs": cogs, "gross_profit": gross_profit, "payment_fees": payment, "fulfillment_cost": fulfillment, "shipping_subsidy": subsidy, "other_variable_cost": other, "pre_ad_contribution": pre_ad, "ad_spend": ad_spend, "cm3": cm3, "orders": orders}


def bridge_reason(bridge: dict[str, Decimal | None | str], field: str) -> str | None:
    if bridge.get(field) is not None:
        return None
    required = {
        "gross_profit": ("net_revenue", "cogs"),
        "pre_ad_contribution": ("gross_profit", "payment_fees", "fulfillment_cost", "shipping_subsidy", "other_variable_cost"),
        "cm3": ("pre_ad_contribution", "ad_spend"),
    }.get(field, ())
    return "missing_required_field" if any(bridge.get(item) is None for item in required) else "not_applicable"
