"""Rule-first candidate constraints and primary-constraint scoring."""

from __future__ import annotations

from typing import Any

from .evidence import EvidenceItem, confidence_for_evidence, evidence_payload
from .rule_definitions import evaluate_rules


STAGE_ORDER = {"delivery": 1, "engagement": 2, "landing": 3, "commerce": 4, "payment": 5, "refund_fulfillment": 6, "economics": 7, None: 99}


def _evidence_for_candidate(candidate: str, stage: str | None, anomalies: list[dict[str, Any]], observations: list[dict[str, Any]], quality_issues: list[dict[str, Any]] | None = None, context: dict[str, Any] | None = None) -> list[EvidenceItem]:
    result: list[EvidenceItem] = []
    for item in anomalies:
        if item.get("stage") != stage or item.get("status") not in {"anomaly", "observation"}:
            continue
        evidence_id = f"EV-{item.get('anomaly_id')}"
        result.append(EvidenceItem(evidence_id, "derived", "B", f"{item.get('metric_id')} {item.get('direction')} with status {item.get('status')}", (candidate,), 85 if item.get("status") == "anomaly" else 55, f"metric:{item.get('metric_id')}", tuple({"observation_id": evidence_id, "metric_id": item.get("metric_id")} for _ in [0]), "current_period"))
    for item in observations:
        if item.get("period") == "current" and item.get("metric_id") in {"cm3", "realized_roas", "platform_roas", "refund_rate_value", "realized_orders"} and stage in {"economics", "refund_fulfillment"}:
            result.append(EvidenceItem(f"EV-{item.get('observation_id')}", "derived", "B", f"{item.get('metric_id')} observation", (candidate,), 70, f"metric:{item.get('metric_id')}", ({"observation_id": item.get("observation_id")},), "current_period"))
    if stage is None:
        allowed_boundary_rules = set((context or {}).get("boundary_rule_ids", set()))
        if candidate == "CC-R-DATA":
            allowed_boundary_rules -= {"DQ-CURRENCY-001", "DQ-COST-001", "DQ-TRACKING-001"}
        for issue in quality_issues or []:
            if issue.get("issue_id") in (context or {}).get("boundary_issue_ids", set()) and issue.get("rule_id") in allowed_boundary_rules:
                result.append(EvidenceItem(f"EV-{issue.get('issue_id')}", "observed", "B", str(issue.get("message", issue.get("rule_id"))), (candidate,), 90 if issue.get("severity") == "blocker" else 80, f"quality:{issue.get('rule_id')}", tuple(issue.get("lineage", [])), "current_period"))
        for item in (context or {}).get("decision_evidence", []):
            if item.get("candidate") == candidate:
                result.append(EvidenceItem(str(item["evidence_id"]), "derived", "B", str(item.get("observation")), (candidate,), int(item.get("strength", 75)), str(item.get("dependency_group", "reconciliation")), tuple(item.get("lineage", [])), "current_period"))
    return result


def _score(stage: str | None, evidence_confidence: float, context: dict[str, Any], domain: str = "growth_funnel") -> dict[str, float]:
    if stage is None:
        impact = {"reconciliation": 94, "economics_input": 96, "data_quality": 86}.get(domain, 70)
        leverage = {"reconciliation": 88, "economics_input": 90, "data_quality": 78}.get(domain, 65)
        controllability = {"reconciliation": 74, "economics_input": 84, "data_quality": 82}.get(domain, 60)
        urgency = {"reconciliation": 88, "economics_input": 92, "data_quality": 84}.get(domain, 60)
        return {"business_outcome_impact": impact, "causal_leverage": leverage, "evidence_strength": evidence_confidence, "controllability": controllability, "stage_urgency": urgency}
    impact = {"landing": 88, "commerce": 86, "payment": 84, "economics": 95, "refund_fulfillment": 90, "delivery": 60, "engagement": 68, "null": 92}.get(stage, 50)
    leverage = {"landing": 88, "commerce": 82, "payment": 80, "economics": 86, "refund_fulfillment": 78, "delivery": 55, "engagement": 58, "null": 72}.get(stage, 50)
    controllability = {"null": 92, "landing": 78, "commerce": 72, "payment": 68, "refund_fulfillment": 55, "economics": 52}.get(stage, 60)
    urgency = {"payment": 90, "economics": 88, "refund_fulfillment": 82, "commerce": 80, "landing": 78, "null": 86}.get(stage, 60)
    return {"business_outcome_impact": impact, "causal_leverage": leverage, "evidence_strength": evidence_confidence, "controllability": controllability, "stage_urgency": urgency}


def _weighted_score(parts: dict[str, float]) -> float:
    return round(0.30 * parts["business_outcome_impact"] + 0.25 * parts["causal_leverage"] + 0.20 * parts["evidence_strength"] + 0.15 * parts["controllability"] + 0.10 * parts["stage_urgency"], 2)


def build_diagnosis(*, quality: dict[str, Any], reconciliation: dict[str, Any], funnel: dict[str, Any], anomalies: dict[str, Any], observations: list[dict[str, Any]], decomposition: dict[str, Any], config: Any) -> dict[str, Any]:
    quality_issues = quality.get("issues", [])
    anomaly_unknowns = [item.get("metric_id") for item in anomalies.get("anomalies", []) if item.get("status") == "unknown"]
    optional_unknowns = sorted(set(item for item in anomaly_unknowns if item in {"frequency"}))
    critical_unknowns = sorted(set(item for item in anomaly_unknowns if item not in optional_unknowns and item not in {"cm3", "cm3_margin", "gross_margin"}))
    decision_limited_unknowns = sorted(set(item for item in anomaly_unknowns if item in {"cm3", "cm3_margin", "gross_margin"}))
    quality_blocked = quality.get("analysis_status") == "blocked"
    boundary_issue_ids = {item.get("issue_id") for item in quality_issues if item.get("rule_id") in {"DQ-CURRENCY-001", "DQ-COST-001", "DQ-TRACKING-001"}}
    boundary_rule_ids = {item.get("rule_id") for item in quality_issues if item.get("rule_id") in {"DQ-CURRENCY-001", "DQ-COST-001", "DQ-TRACKING-001"}}
    observations_by_metric = {(item.get("metric_id"), item.get("period")): item for item in observations}
    current_sessions = observations_by_metric.get(("session_purchase_cvr", "current"), {})
    comparison_sessions = observations_by_metric.get(("session_purchase_cvr", "comparison"), {})
    current_atc = observations_by_metric.get(("add_to_cart_rate", "current"), {})
    comparison_atc = observations_by_metric.get(("add_to_cart_rate", "comparison"), {})
    # Tracking/consent changes are decision metadata, not something to infer
    # from a conversion drop. They require an explicit configuration fact or
    # a source quality issue before this boundary can be enabled.
    tracking_boundary = bool(
        any("tracking" in str(item.get("message", "")).lower() or "consent" in str(item.get("message", "")).lower() for item in quality_issues)
        or getattr(config, "known_tracking_change", None)
    )
    currency_boundary = any(item.get("rule_id") == "DQ-CURRENCY-001" for item in quality_issues)
    economics_input_boundary = any(item.get("rule_id") == "DQ-COST-001" and item.get("field") == "cogs" for item in quality_issues)
    small_sample = any(item.get("status") == "observation_small_sample" for item in anomalies.get("anomalies", []))
    attribution_conflict = any(
        float(period.get("comparable_subset", {}).get("conversion_variance_rate") or 0) > 0.5
        and float(period.get("comparable_subset", {}).get("join_coverage") or 0) >= 80
        for period in reconciliation.get("periods", {}).values()
    ) and not currency_boundary and not small_sample
    decision_evidence = []
    if attribution_conflict:
        decision_evidence.append({"candidate": "CC-R-ATTRIBUTION", "evidence_id": "EV-reconciliation:attribution_conflict", "observation": "Platform/business conversion variance exceeds reconciliation threshold with adequate join coverage", "strength": 90, "dependency_group": "reconciliation"})
    if currency_boundary:
        decision_evidence.append({"candidate": "CC-R-CURRENCY-RECONCILIATION", "evidence_id": "EV-quality:currency_reconciliation", "observation": "Cross-source currencies are not comparable without FX", "strength": 95, "dependency_group": "quality:currency"})
    if economics_input_boundary:
        decision_evidence.append({"candidate": "CC-R-ECONOMICS-INPUT-GAP", "evidence_id": "EV-quality:missing_cogs", "observation": "COGS is missing from order facts; CM3 cannot be calculated safely", "strength": 95, "dependency_group": "quality:cogs"})
    if tracking_boundary:
        decision_evidence.append({"candidate": "CC-R-TRACKING-QUALITY", "evidence_id": "EV-quality:tracking_quality", "observation": "Current event behavior is not comparable with prior period tracking definition", "strength": 90, "dependency_group": "quality:tracking"})
    context = {"stages": funnel.get("diagnoses", []), "anomalies": anomalies.get("anomalies", []), "reconciliation_confidence": float(next(iter(reconciliation.get("periods", {}).values()), {}).get("reconciliation_confidence", {}).get("total", 0) or 0), "quality_blocked": quality_blocked, "unknowns": anomaly_unknowns, "optional_unknowns": optional_unknowns, "critical_unknowns": critical_unknowns, "decision_limited_unknowns": decision_limited_unknowns, "quality_issues": quality_issues, "tracking_boundary": tracking_boundary, "currency_boundary": currency_boundary, "economics_input_boundary": economics_input_boundary, "attribution_conflict": attribution_conflict, "small_sample": small_sample, "boundary_issue_ids": boundary_issue_ids, "boundary_rule_ids": boundary_rule_ids, "decision_evidence": decision_evidence}
    rule_results = evaluate_rules(context)
    candidates = []
    all_evidence: list[EvidenceItem] = []
    for result in rule_results:
        if not result["matched"]:
            continue
        candidate_id = f"CC-{result['rule_id']}"
        items = _evidence_for_candidate(candidate_id, result["stage"], anomalies.get("anomalies", []), observations, quality_issues, context)
        if result["constraint_code"] == "decision_evidence_completeness" and any((tracking_boundary, currency_boundary, economics_input_boundary, attribution_conflict)):
            continue
        if not items:
            continue
        all_evidence.extend(items)
        confidence = confidence_for_evidence(items)
        parts = _score(result["stage"], confidence["total"], context, result["constraint_domain"])
        score = _weighted_score(parts)
        boundary = (result["constraint_code"] in {"tracking_quality", "currency_reconciliation", "missing_cogs", "attribution_conflict"}) or (result["constraint_domain"] == "data_quality" and context["quality_blocked"])
        candidates.append({"constraint_id": candidate_id, "candidate_constraint": result["candidate_constraint"], "constraint_domain": result["constraint_domain"], "constraint_code": result["constraint_code"], "stage": result["stage"], "funnel_stage": result["stage"], "rule_id": result["rule_id"], "rule_version": result["version"], "score_breakdown": parts, "score": score, "evidence_confidence": confidence, "supporting_evidence_ids": [item.evidence_id for item in items], "counter_evidence_ids": [], "prohibited_claims": result["prohibited_claims"], "required_follow_up": result["required_follow_up"], "hard_boundary": boundary})
    candidates.sort(key=lambda item: (-item["score"], -item["score_breakdown"]["evidence_strength"], STAGE_ORDER.get(item["stage"], 99), item["constraint_id"]))
    top = candidates[0] if candidates else None
    second = candidates[1] if len(candidates) > 1 else None
    gap = top["score"] - second["score"] if top and second else 100
    if not top:
        degraded = any(item.get("status") == "degraded" for item in context["stages"])
        status = "stable" if not critical_unknowns and not decision_limited_unknowns and not degraded and not context["quality_blocked"] and not context["small_sample"] else "insufficient_evidence"
    elif top["score"] >= 70 and gap >= 8 and top["score_breakdown"]["evidence_strength"] >= 60:
        status = "provisional" if top["stage"] is None else "stable"
    elif top["score"] >= 55 and top["score_breakdown"]["evidence_strength"] >= 40:
        status = "provisional"
    else:
        status = "insufficient_evidence"
    for item in candidates:
        item["status"] = "primary" if top and item["constraint_id"] == top["constraint_id"] else "secondary"
        item["defer_reason"] = None if item["status"] == "primary" else "Lower score or insufficient separation from primary."
    disabled = []
    if not top and status != "stable":
        disabled.extend(["stable_primary_constraint", "strong_budget_action"])
    if economics_input_boundary:
        disabled.extend(["cm3", "gross_margin", "budget_margin_impact"])
    if currency_boundary:
        disabled.extend(["blended_roas", "mer", "cm3"])
    if tracking_boundary:
        disabled.append("stable_purchase_behavior_diagnosis")
    if attribution_conflict:
        disabled.append("campaign_budget_scale")
    return {"diagnosis_version": "0.2", "status": status, "candidate_constraints": candidates, "primary_constraint": top, "top_gap": gap, "rule_results": rule_results, "evidence_items": evidence_payload(all_evidence), "unknowns": context["unknowns"], "unknown_categories": {"critical_unknowns": critical_unknowns, "decision_limited_unknowns": decision_limited_unknowns, "optional_unknowns": optional_unknowns}, "disabled_capabilities": sorted(set(disabled)), "hard_boundaries": [item for item in candidates if item["hard_boundary"]], "deterministic_explanation": "规则只生成候选；主要约束状态由固定阈值、证据置信度和排序规则确定。"}
