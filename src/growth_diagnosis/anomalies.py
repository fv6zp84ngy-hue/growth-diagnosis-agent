"""Triple-gated robust anomaly detector for phase 4."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from .aggregation import decimal
from .intervals import intervals_overlap, robust_z, wilson_interval
from .thresholds import ThresholdProfile


RATIO_METRICS = {"link_ctr", "click_to_lpv_rate", "lpv_to_session_rate", "add_to_cart_rate", "checkout_start_rate", "payment_attempt_rate", "payment_success_rate", "session_purchase_cvr"}


def detect_anomalies(*, metric_id: str, stage_id: str, current: dict[str, Any], comparison: dict[str, Any] | None, baseline_values: list[float], profile: ThresholdProfile, sample_denominator: int | None, sample_numerator: int | None, baseline: dict[str, Any] | None = None) -> dict[str, Any]:
    current_value = decimal(current.get("value"))
    comparison_value = decimal(comparison.get("value")) if comparison else None
    sample_gate = (sample_denominator or 0) >= profile.minimum_denominator and (sample_numerator or 0) >= profile.minimum_numerator
    if current_value is None or comparison_value is None:
        return {"anomaly_id": f"{metric_id}:{stage_id}:observation", "metric_id": metric_id, "stage": stage_id, "direction": "unknown", "current_value": current.get("value"), "comparison": comparison.get("value") if comparison else None, "weekday_baseline": baseline.get("value") if baseline else None, "baseline": comparison.get("value") if comparison else None, "relative_change": None, "robust_score": None, "sample_size": {"numerator": sample_numerator, "denominator": sample_denominator}, "gates": {"sample": False, "magnitude": False, "robust": False}, "status": "unknown", "trigger_rule": "missing_metric", "evidence_ids": []}
    relative_change = None if comparison_value == 0 else float((current_value - comparison_value) / comparison_value)
    magnitude_gate = abs(relative_change or 0.0) >= profile.minimum_relative_change if comparison_value != 0 else abs(float(current_value)) >= profile.minimum_relative_change
    if not sample_gate:
        return {"anomaly_id": f"{metric_id}:{stage_id}:small_sample", "metric_id": metric_id, "stage": stage_id, "direction": "up" if current_value > comparison_value else "down" if current_value < comparison_value else "flat", "current_value": current.get("value"), "comparison": comparison.get("value"), "weekday_baseline": baseline.get("value") if baseline else None, "baseline": comparison.get("value"), "relative_change": relative_change, "robust_score": None, "sample_size": {"numerator": sample_numerator, "denominator": sample_denominator}, "gates": {"sample": False, "magnitude": magnitude_gate, "robust": False}, "status": "observation_small_sample", "trigger_rule": "sample_gate_failed", "evidence_ids": []}
    robust_score = robust_z(float(current_value), baseline_values)
    if metric_id in RATIO_METRICS:
        current_interval = wilson_interval(int(sample_numerator or 0), int(sample_denominator or 0), profile.wilson_confidence)
        comparison_interval = wilson_interval(int(float(comparison.get("numerator") or 0)), int(float(comparison.get("denominator") or 0)), profile.wilson_confidence)
        robust_gate = not intervals_overlap(current_interval, comparison_interval)
        robust_detail: Any = {"current": current_interval, "comparison": comparison_interval}
    else:
        robust_gate = robust_score is not None and abs(robust_score) >= profile.robust_z_threshold
        if robust_score is None and baseline_values:
            center = sorted(baseline_values)[len(baseline_values) // 2]
            # MAD=0 is a real boundary, not an infinite z-score. When the
            # baseline is constant, a materially different current value may
            # pass the robust gate only through the explicit magnitude rule.
            robust_gate = float(current_value) != center and magnitude_gate
        robust_detail = robust_score
    status = "anomaly" if sample_gate and magnitude_gate and robust_gate else "observation"
    trigger = "sample_magnitude_robust" if status == "anomaly" else ("zero_baseline_variance" if robust_score is None and baseline_values else "gate_not_all_pass")
    return {"anomaly_id": f"{metric_id}:{stage_id}:{status}", "metric_id": metric_id, "stage": stage_id, "direction": "up" if current_value > comparison_value else "down" if current_value < comparison_value else "flat", "current_value": current.get("value"), "comparison": comparison.get("value"), "weekday_baseline": baseline.get("value") if baseline else None, "baseline": comparison.get("value"), "relative_change": relative_change, "robust_score": robust_detail, "sample_size": {"numerator": sample_numerator, "denominator": sample_denominator}, "gates": {"sample": sample_gate, "magnitude": magnitude_gate, "robust": robust_gate}, "status": status, "trigger_rule": trigger, "evidence_ids": []}
