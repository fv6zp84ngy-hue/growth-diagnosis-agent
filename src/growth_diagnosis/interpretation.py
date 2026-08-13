"""LLM context and a strict non-authoritative interpretation validator."""

from __future__ import annotations

import json
import re
from typing import Any


AUTO_ACTION_RE = re.compile(r"(立即|自动|直接).{0,12}(加预算|提高预算|执行|上线)", re.I)
NUMBER_RE = re.compile(r"(?<![A-Za-z])[-+]?\d+(?:\.\d+)?%?")


def build_llm_context(*, analysis_id: str, config: Any, quality: dict[str, Any], observations: list[dict[str, Any]], reconciliation: dict[str, Any], funnel: dict[str, Any], anomalies: dict[str, Any], decomposition: dict[str, Any], diagnosis: dict[str, Any]) -> dict[str, Any]:
    contributions = decomposition.get("cpa", {}).get("contributions", {})
    contribution_rows = [{"component": key, "value": value} for key, value in sorted(contributions.items())]
    return {"schema_version": "0.1", "analysis_id": analysis_id, "data_disclosure": {"classification": config.data_classification, "timezone": config.reporting_timezone, "currency": config.reporting_currency, "raw_csv_included": False, "expected_assertions_included": False}, "quality_issues": [item for item in quality.get("issues", []) if item.get("report_visible", True)], "metric_observations": observations, "reconciliation": reconciliation, "funnel_stages": funnel.get("diagnoses", []), "anomalies": anomalies.get("anomalies", []), "driver_contributions": contribution_rows, "candidate_constraints": diagnosis.get("candidate_constraints", []), "evidence_items": diagnosis.get("evidence_items", []), "unknowns": diagnosis.get("unknowns", []), "unknown_categories": diagnosis.get("unknown_categories", {}), "disabled_capabilities": diagnosis.get("disabled_capabilities", []), "allowed_outputs": ["bounded hypotheses", "alternative explanations", "disconfirmation conditions", "next information requests", "natural-language summary"], "forbidden_outputs": ["new calculations", "score changes", "budget execution", "causal certainty", "markup or script"]}


def deterministic_interpretation(diagnosis: dict[str, Any], *, analysis_id: str = "unknown") -> dict[str, Any]:
    primary = diagnosis.get("primary_constraint")
    if not primary:
        return {"schema_version": "0.1", "analysis_id": analysis_id, "executive_explanation": "当前证据不足以确定主要增长约束。", "hypothesis_drafts": [], "alternative_explanations": ["数据质量或样本不足"], "what_not_to_do_rationale": ["不要把观察性变化写成因果结论。"], "missing_evidence_questions": diagnosis.get("unknowns", [])}
    cid = primary["constraint_id"]
    return {"schema_version": "0.1", "analysis_id": analysis_id, "executive_explanation": f"当前最强候选约束为 {primary['candidate_constraint']}，状态为 {diagnosis.get('status')}；这只是规则与证据支持的候选解释。", "hypothesis_drafts": [{"hypothesis_id": f"H-{cid}", "statement": f"{primary['candidate_constraint']} 可能限制当前 CM3 表现。", "mechanism": "该阶段指标变化通过漏斗传导至经营结果，但仍需实验或补充数据验证。", "evidence_ids": primary.get("supporting_evidence_ids", []), "counter_evidence_ids": primary.get("counter_evidence_ids", []), "disconfirmation_condition": "相关阶段指标恢复而下游结果仍不改善。", "next_information": primary.get("required_follow_up", []), "confidence": "medium"}], "alternative_explanations": ["追踪或归因口径变化", "商品/渠道 mix 变化"], "what_not_to_do_rationale": primary.get("prohibited_claims", []), "missing_evidence_questions": diagnosis.get("unknowns", [])}


def validate_interpretation(*, context: dict[str, Any], interpretation: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    if not isinstance(interpretation, dict):
        return {"valid": False, "errors": ["interpretation_not_object"]}
    if context.get("schema_version") != "0.1": errors.append("context_schema_version_invalid")
    if interpretation.get("schema_version") != "0.1": errors.append("interpretation_schema_version_invalid")
    if interpretation.get("analysis_id") != context.get("analysis_id"): errors.append("analysis_id_mismatch")
    known_ids = {item.get("evidence_id") for item in context.get("evidence_items", [])}
    for hypothesis in interpretation.get("hypothesis_drafts", []):
        if hypothesis.get("confidence") == "high": errors.append("confidence_high_not_allowed")
        # Deterministic fallback hypotheses omit the marker. If a producer
        # declares an LLM-generated hypothesis, it must explicitly be true.
        if "llm_generated" in hypothesis and hypothesis.get("llm_generated") is not True: errors.append(f"{hypothesis.get('hypothesis_id')}:llm_generated_required")
        missing = set(hypothesis.get("evidence_ids", [])) - known_ids
        if missing: errors.append(f"{hypothesis.get('hypothesis_id')}:unknown_evidence:{sorted(missing)}")
        text = " ".join(str(hypothesis.get(key, "")) for key in ("statement", "mechanism", "disconfirmation_condition"))
        if AUTO_ACTION_RE.search(text): errors.append(f"{hypothesis.get('hypothesis_id')}:automatic_action_language")
    all_text = json.dumps(interpretation, ensure_ascii=False)
    if "<script" in all_text.lower() or "</script" in all_text.lower(): errors.append("unsafe_markup")
    return {"valid": not errors, "errors": errors, "accepted": interpretation if not errors else None, "rejected_fields": errors}
