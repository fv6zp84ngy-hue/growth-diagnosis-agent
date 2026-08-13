"""Conservative/base/upside scenario helpers; never invent missing economics."""

from __future__ import annotations

from decimal import Decimal
from typing import Any


def scenario_payload(*, eligible_volume: Decimal | None, expected_change: Decimal | None, unit_contribution: Decimal | None, incremental_cost: Decimal | None) -> dict[str, Any]:
    missing = [name for name, value in (("eligible_volume", eligible_volume), ("expected_change", expected_change), ("unit_contribution", unit_contribution), ("incremental_cost", incremental_cost)) if value is None]
    if missing:
        return {"status": "not_monetized", "missing_variables": missing, "formula": "eligible_volume * expected_change * unit_contribution - incremental_cost", "conservative": None, "base": None, "upside": None, "reason": "缺少可追溯的业务量、变化区间、单位贡献或增量成本。", "no_uplift_claim": True}
    gross = eligible_volume * expected_change * unit_contribution - incremental_cost
    return {"status": "monetized", "missing_variables": [], "formula": "eligible_volume * expected_change * unit_contribution - incremental_cost", "conservative": gross * Decimal("0.5"), "base": gross, "upside": gross * Decimal("1.5"), "assumptions": {"eligible_volume": eligible_volume, "expected_change": expected_change, "unit_contribution": unit_contribution, "incremental_cost": incremental_cost}, "assumption_status": "explicit_assumed_range", "no_uplift_claim": False}
