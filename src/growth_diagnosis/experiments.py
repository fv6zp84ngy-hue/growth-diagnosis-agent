"""Experiment completeness gate and fixed deterministic ranking."""

from __future__ import annotations

from typing import Any

from .scenarios import scenario_payload


REQUIRED = ("experiment_id", "constraint_id", "hypothesis_id", "owner", "action", "design", "budget_cap", "duration_days", "primary_metric", "guardrails", "minimum_sample", "stop_conditions", "scenario", "risk", "reversibility", "approval")


def _score(experiment: dict[str, Any]) -> dict[str, float]:
    return {"cm3_impact": min(100, max(0, float(experiment.get("cm3_impact", 0)))), "evidence_confidence": min(100, max(0, float(experiment.get("evidence_confidence", 0)))), "speed_to_signal": min(100, max(0, float(experiment.get("speed_to_signal", 0)))), "cost_efficiency": min(100, max(0, float(experiment.get("cost_efficiency", 0)))), "risk_reversibility": min(100, max(0, float(experiment.get("risk_reversibility", 0)))), "learning_value": min(100, max(0, float(experiment.get("learning_value", 0))))}


def rank_experiments(*, candidates: list[dict[str, Any]], diagnosis_status: str, cm3_available: bool, reconciliation_confidence: float) -> dict[str, Any]:
    ranked = []
    for candidate in candidates:
        candidate = dict(candidate)
        candidate["approval"] = {"status": "pending_review", "approved_by": None, "approved_at": None, "report_fingerprint": None}
        missing = [field for field in REQUIRED if field not in candidate or candidate[field] in (None, "", [], {})]
        if not cm3_available:
            candidate["cm3_impact"] = min(float(candidate.get("cm3_impact", 0)), 40)
        parts = _score(candidate)
        total = round(0.35 * parts["cm3_impact"] + 0.25 * parts["evidence_confidence"] + 0.15 * parts["speed_to_signal"] + 0.10 * parts["cost_efficiency"] + 0.10 * parts["risk_reversibility"] + 0.05 * parts["learning_value"], 2)
        candidate["score_breakdown"] = parts
        candidate["priority_score"] = total
        candidate["completeness"] = {"missing_fields": missing, "eligible_for_top3": not missing}
        is_scale = candidate.get("experiment_type") == "campaign_budget_scale"
        candidate["is_budget_scale_experiment"] = is_scale
        candidate["budget_scale_eligible"] = bool(is_scale and reconciliation_confidence >= 50 and cm3_available)
        candidate["execution_allowed"] = False
        ranked.append(candidate)
    ranked.sort(key=lambda item: (-item["priority_score"], item["experiment_id"]))
    eligible = [item for item in ranked if item["completeness"]["eligible_for_top3"] and (not item["is_budget_scale_experiment"] or item["budget_scale_eligible"])]
    if diagnosis_status == "insufficient_evidence":
        eligible = [item for item in eligible if item.get("experiment_type") == "information_acquisition"] or eligible[:1]
    return {"experiment_version": "0.2", "ranking_formula": "0.35*cm3_impact + 0.25*evidence_confidence + 0.15*speed_to_signal + 0.10*cost_efficiency + 0.10*risk_reversibility + 0.05*learning_value", "experiments": ranked, "recommended_top3": [item["experiment_id"] for item in eligible[:3]], "manual_overrides": []}
