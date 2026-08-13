"""Seven-stage funnel registry and period builder."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, timedelta
from typing import Any

from .anomalies import detect_anomalies
from .thresholds import ThresholdProfile


@dataclass(frozen=True)
class FunnelStage:
    stage_id: str
    primary_metrics: tuple[str, ...]
    supporting_metrics: tuple[str, ...]
    applicable_fact_types: tuple[str, ...]
    desired_direction: str


STAGES: tuple[FunnelStage, ...] = (
    FunnelStage("delivery", ("impressions", "spend"), ("cpm", "frequency"), ("ads_performance_daily",), "stable_efficiency"),
    FunnelStage("engagement", ("link_ctr", "cpc"), ("link_clicks",), ("ads_performance_daily",), "higher_ctr_lower_cpc"),
    FunnelStage("landing", ("click_to_lpv_rate", "lpv_to_session_rate"), (), ("ads_performance_daily", "web_funnel_daily"), "higher_is_better"),
    FunnelStage("commerce", ("add_to_cart_rate", "checkout_start_rate", "session_purchase_cvr"), (), ("web_funnel_daily",), "higher_is_better"),
    FunnelStage("payment", ("payment_attempt_rate", "payment_success_rate"), (), ("web_funnel_daily",), "higher_is_better"),
    FunnelStage("refund_fulfillment", ("refund_rate_value",), ("realized_orders",), ("order_economics_daily",), "lower_refund_rate"),
    FunnelStage("economics", ("net_revenue", "gross_margin", "cm3", "cm3_margin"), ("realized_roas", "mer"), ("order_economics_daily", "ads_performance_daily"), "higher_is_better"),
)


def stage_registry_payload() -> dict[str, object]:
    return {"funnel_version": "0.1", "stages": [asdict(stage) for stage in STAGES]}


def build_periods(config: Any) -> dict[str, Any]:
    current_start = config.analysis_period.start
    current_end = config.analysis_period.end
    current_dates = [current_start + timedelta(days=index) for index in range((current_end - current_start).days + 1)]
    comparison_start = config.comparison_period.start or current_start - timedelta(days=len(current_dates))
    comparison_end = config.comparison_period.end or current_start - timedelta(days=1)
    comparison_dates = [comparison_start + timedelta(days=index) for index in range((comparison_end - comparison_start).days + 1)]
    baseline_end = comparison_start - timedelta(days=1)
    baseline_start = baseline_end - timedelta(days=config.baseline.lookback_days - 1)
    baseline_dates = [baseline_start + timedelta(days=index) for index in range(config.baseline.lookback_days)]
    weekday_dates = [day for day in baseline_dates if day.weekday() in {item.weekday() for item in current_dates}]
    return {"current": {"start": current_start.isoformat(), "end": current_end.isoformat(), "dates": [day.isoformat() for day in current_dates], "included_dates": [day.isoformat() for day in current_dates], "excluded_dates": []}, "comparison": {"start": comparison_start.isoformat(), "end": comparison_end.isoformat(), "dates": [day.isoformat() for day in comparison_dates], "included_dates": [day.isoformat() for day in comparison_dates], "excluded_dates": []}, "baseline": {"start": baseline_start.isoformat(), "end": baseline_end.isoformat(), "dates": [day.isoformat() for day in baseline_dates], "included_dates": [day.isoformat() for day in weekday_dates] if config.baseline.weekday_aligned else [day.isoformat() for day in baseline_dates], "excluded_dates": [day.isoformat() for day in baseline_dates if day not in weekday_dates] if config.baseline.weekday_aligned else [], "weekday_aligned": config.baseline.weekday_aligned}}


def build_stage_diagnoses(*, observations: list[dict[str, Any]], baseline_by_metric: dict[str, list[float]], profile: ThresholdProfile) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    by_key = {(item.get("metric_id"), item.get("period")): item for item in observations}
    anomalies: list[dict[str, Any]] = []
    diagnoses: list[dict[str, Any]] = []
    for stage in STAGES:
        stage_anomalies: list[dict[str, Any]] = []
        unknowns: list[str] = []
        for metric_id in stage.primary_metrics + stage.supporting_metrics:
            current = by_key.get((metric_id, "current"))
            comparison = by_key.get((metric_id, "comparison"))
            if current is None:
                unknowns.append(f"missing_metric:{metric_id}")
                continue
            sample_numerator = current.get("numerator")
            sample_denominator = current.get("denominator")
            if sample_denominator is None:
                if metric_id in {"cm3", "cm3_margin", "gross_margin", "net_revenue", "gross_profit", "pre_ad_contribution", "realized_roas", "mer"}:
                    order_observation = by_key.get(("realized_orders", "current"))
                    sample_denominator = order_observation.get("numerator") if order_observation else None
                else:
                    sample_denominator = current.get("value")
            if sample_numerator is None:
                sample_numerator = sample_denominator if metric_id in {"cm3", "cm3_margin", "gross_margin", "net_revenue", "gross_profit", "pre_ad_contribution", "realized_roas", "mer"} else current.get("value")
            try:
                numerator = int(float(sample_numerator)) if sample_numerator is not None else None
                denominator = int(float(sample_denominator)) if sample_denominator is not None else None
            except (TypeError, ValueError):
                numerator = denominator = None
            # Downstream stage evidence is bounded by observed purchases. This
            # prevents a high-volume intermediate event from becoming a strong
            # anomaly when the terminal outcome is still below the profile's
            # minimum sample threshold (G06).
            purchase = by_key.get(("session_purchase_cvr", "current"))
            purchase_count = int(float(purchase.get("numerator"))) if purchase and purchase.get("numerator") is not None else None
            anomaly = detect_anomalies(metric_id=metric_id, stage_id=stage.stage_id, current=current, comparison=comparison, baseline_values=baseline_by_metric.get(metric_id, []), profile=profile, sample_denominator=denominator, sample_numerator=numerator)
            if stage.stage_id not in {"delivery", "engagement"} and purchase_count is not None and purchase_count < profile.minimum_numerator:
                anomaly["status"] = "observation_small_sample"
                anomaly["trigger_rule"] = "downstream_terminal_sample_gate"
                anomaly["gates"]["sample"] = False
            anomaly["evidence_ids"] = [current.get("observation_id")] if current.get("observation_id") else []
            anomalies.append(anomaly)
            stage_anomalies.append(anomaly)
        primary = [item for item in stage_anomalies if item["metric_id"] in stage.primary_metrics]
        lower_is_better = {"cpm", "cpc", "platform_cpa", "realized_cpa", "refund_rate_value"}
        bad = lambda item: item["direction"] == ("up" if item["metric_id"] in lower_is_better else "down")
        strong_down = [item for item in primary if item["status"] == "anomaly" and bad(item)]
        strong_up = [item for item in primary if item["status"] == "anomaly" and not bad(item)]
        if strong_down and strong_up:
            status = "conflicted"
        elif strong_down:
            status = "degraded"
        elif strong_up:
            status = "improved"
        elif any(item["status"] == "unknown" for item in primary):
            status = "unknown"
        else:
            status = "stable_observation"
        diagnoses.append({"stage_id": stage.stage_id, "status": status, "primary_metric_ids": list(stage.primary_metrics), "supporting_metric_ids": list(stage.supporting_metrics), "anomaly_ids": [item["anomaly_id"] for item in stage_anomalies], "metric_observation_ids": [item.get("observation_id") for item in stage_anomalies if item.get("observation_id")], "unknowns": unknowns, "conflicting_evidence": [item["metric_id"] for item in strong_up] if strong_down and strong_up else []})
    anomalies.sort(key=lambda item: (item["stage"], item["metric_id"], item["anomaly_id"]))
    return diagnoses, anomalies
