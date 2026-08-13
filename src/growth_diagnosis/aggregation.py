"""Decimal aggregation helpers used by deterministic metrics."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Iterable


NULL_REASONS = {"zero_denominator", "missing_required_field", "currency_not_comparable", "join_coverage_insufficient", "quality_gate_blocked", "not_applicable"}


def decimal(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return parsed if parsed.is_finite() else None


def sum_decimal(values: Iterable[object]) -> Decimal | None:
    parsed = [decimal(value) for value in values]
    if any(value is None for value in parsed):
        return None
    return sum(parsed, Decimal("0"))


def ratio(numerator: Decimal | None, denominator: Decimal | None, *, reason_if_missing: str = "missing_required_field") -> tuple[Decimal | None, str | None]:
    if numerator is None or denominator is None:
        return None, reason_if_missing
    if denominator == 0:
        return None, "zero_denominator"
    return numerator / denominator, None


def money(value: Decimal | None) -> str | None:
    return None if value is None else format(value, "f")
