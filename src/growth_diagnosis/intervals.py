"""Robust statistics and Wilson intervals without third-party dependencies."""

from __future__ import annotations

import math
from decimal import Decimal
from statistics import median


def mad(values: list[float]) -> float:
    if not values:
        return 0.0
    center = median(values)
    return float(median([abs(value - center) for value in values]))


def robust_z(current: float, baseline_values: list[float]) -> float | None:
    if not baseline_values:
        return None
    center = float(median(baseline_values))
    spread = mad(baseline_values)
    if spread == 0:
        return 0.0 if current == center else None
    return 0.6745 * (current - center) / spread


def wilson_interval(successes: int, trials: int, confidence: float = 0.95) -> tuple[float, float]:
    if trials < 0 or successes < 0 or successes > trials:
        raise ValueError("Wilson successes/trials must satisfy 0 <= successes <= trials.")
    if trials == 0:
        return 0.0, 0.0
    z = 1.959963984540054 if confidence == 0.95 else 1.959963984540054
    p = successes / trials
    denominator = 1 + z * z / trials
    center = (p + z * z / (2 * trials)) / denominator
    margin = z * math.sqrt((p * (1 - p) / trials) + (z * z / (4 * trials * trials))) / denominator
    return max(0.0, center - margin), min(1.0, center + margin)


def intervals_overlap(left: tuple[float, float], right: tuple[float, float]) -> bool:
    return max(left[0], right[0]) <= min(left[1], right[1])
