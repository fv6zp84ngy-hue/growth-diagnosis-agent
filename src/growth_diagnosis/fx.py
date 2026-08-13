"""Explicit-input FX conversion only; no network access."""

from __future__ import annotations

from decimal import Decimal


def convert(value: Decimal, rate: Decimal) -> Decimal:
    return value * rate
