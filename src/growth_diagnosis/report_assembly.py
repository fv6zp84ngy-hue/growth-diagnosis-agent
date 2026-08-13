"""Canonical report assembly: composition only, no metric or score recalculation."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from . import ENGINE_VERSIONS, REPORT_SCHEMA_VERSION


MODULE_ORDER = (
    "executive_diagnosis",
    "metric_reconciliation",
    "funnel_decomposition",
    "primary_growth_constraint",
    "evidence_and_confidence",
    "ranked_hypotheses",
    "recommended_experiments",
    "budget_margin_impact",
    "what_not_to_do",
    "human_approval_checkpoint",
)


def _fingerprint(payload: Any) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def input_fingerprint(*, input_hashes: dict[str, str], config_hash: str, mapping_versions: list[str]) -> str:
    return _fingerprint({"input_hashes": dict(sorted(input_hashes.items())), "config_hash": config_hash, "mapping_versions": sorted(mapping_versions)})


def analysis_fingerprint(*, input_fingerprint_value: str, engine_versions: dict[str, Any], deterministic_business_object: Any) -> str:
    return _fingerprint({"input_fingerprint": input_fingerprint_value, "engine_versions": engine_versions, "deterministic_business_object": deterministic_business_object})


def _unknowns(result: dict[str, Any]) -> list[str]:
    values = list(result.get("diagnosis", {}).get("unknowns", []))
    quality = result.get("quality", {})
    if quality.get("analysis_status") == "blocked":
        values.append("quality_gate_blocked")
    if result.get("decomposition", {}).get("cm3_waterfall", {}).get("status") != "ok":
        values.append("cm3_not_available")
    return sorted(set(str(item) for item in values))


def assemble_report(*, result: dict[str, Any], config: Any, interpretation: dict[str, Any] | None = None, interpretation_status: str = "deterministic_fallback", audit_events: list[dict[str, Any]] | None = None, input_fingerprint_value: str | None = None, report_status: str | None = None) -> dict[str, Any]:
    diagnosis = result.get("diagnosis", {})
    deterministic = result.get("deterministic_interpretation", {})
    chosen = interpretation or deterministic
    hypotheses = chosen.get("hypothesis_drafts", [])
    experiments = result.get("experiments", {}).get("experiments", [])
    scenarios = [item.get("scenario", {}) for item in experiments]
    monetized = [item for item in scenarios if item.get("status") == "monetized"]
    budget_impact = {"status": "monetized" if monetized else "not_monetized", "scenarios": scenarios, "reason": "Missing eligible volume, expected change, unit contribution or incremental cost." if not monetized else None}
    approval = {"status": "pending_review", "report_fingerprint": None, "experiments": [{"experiment_id": item.get("experiment_id"), "status": item.get("approval", {}).get("status", "pending_review"), "reviewer": item.get("approval", {}).get("reviewer"), "note": item.get("approval", {}).get("note"), "report_fingerprint": item.get("approval", {}).get("report_fingerprint"), "timestamp": item.get("approval", {}).get("timestamp")} for item in experiments]}
    resolved_input_fingerprint = input_fingerprint_value or input_fingerprint(input_hashes={}, config_hash="unknown", mapping_versions=[])
    report = {
        "schema_version": REPORT_SCHEMA_VERSION,
        "analysis_id": config.analysis_id,
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "engine_versions": ENGINE_VERSIONS,
        "input_fingerprint": resolved_input_fingerprint,
        "analysis_fingerprint": None,
        "deterministic_fingerprint": None,
        "interpretation_fingerprint": _fingerprint(chosen),
        "data_disclosure": {"classification": config.data_classification, "reporting_timezone": config.reporting_timezone, "reporting_currency": config.reporting_currency, "sources": sorted(result.get("quality", {}).get("dataset_statuses", {}).keys()) if isinstance(result.get("quality", {}).get("dataset_statuses"), dict) else [], "raw_csv_included": False, "expected_assertions_included": False},
        "data_quality": {**result.get("quality", {}), "issues": [item for item in result.get("quality", {}).get("issues", []) if item.get("report_visible", True)], "disabled_capabilities": result.get("diagnosis", {}).get("disabled_capabilities", []), "unknown_categories": result.get("diagnosis", {}).get("unknown_categories", {})},
        "unknowns": _unknowns(result),
        "diagnosis_status": diagnosis.get("status", "insufficient_evidence"),
        "report_status": report_status or ("limited" if result.get("quality", {}).get("analysis_status") == "blocked" else "full"),
        "hard_boundaries": diagnosis.get("hard_boundaries", []),
        "executive_diagnosis": {"status": diagnosis.get("status", "insufficient_evidence"), "summary": chosen.get("executive_explanation", "当前证据不足以生成确定性诊断。"), "first_action": (experiments[0].get("action") if experiments else "补齐关键数据后复跑诊断"), "interpretation_status": interpretation_status},
        "metric_reconciliation": result.get("reconciliation", {}),
        "funnel_decomposition": result.get("funnel_stage_diagnoses", {}).get("diagnoses", []),
        "cm3_waterfall": result.get("decomposition", {}).get("cm3_waterfall", {}),
        "primary_growth_constraint": diagnosis.get("primary_constraint"),
        "evidence_and_confidence": {"items": diagnosis.get("evidence_items", []), "candidate_constraints": diagnosis.get("candidate_constraints", [])},
        "ranked_hypotheses": hypotheses,
        "recommended_experiments": experiments,
        "budget_margin_impact": budget_impact,
        "what_not_to_do": chosen.get("what_not_to_do_rationale", []) or ["不要把观察性变化写成因果结论或未经审批的预算动作。"],
        "human_approval_checkpoint": approval,
        "audit_log": audit_events or [],
    }
    # The deterministic fingerprint is retained as a compatibility alias for
    # the analysis fingerprint. It must not
    # move when an external LLM changes wording, hypotheses, or guardrail
    # rationale; those remain separately auditable via interpretation_fingerprint.
    fingerprint_payload = {key: value for key, value in report.items() if key not in {"generated_at", "deterministic_fingerprint", "interpretation_fingerprint", "audit_log", "human_approval_checkpoint", "ranked_hypotheses", "what_not_to_do"}}
    executive_for_fingerprint = dict(fingerprint_payload.get("executive_diagnosis", {}))
    executive_for_fingerprint.pop("summary", None)
    executive_for_fingerprint.pop("interpretation_status", None)
    fingerprint_payload["executive_diagnosis"] = executive_for_fingerprint
    report["analysis_fingerprint"] = analysis_fingerprint(input_fingerprint_value=resolved_input_fingerprint, engine_versions=ENGINE_VERSIONS, deterministic_business_object=fingerprint_payload)
    report["deterministic_fingerprint"] = report["analysis_fingerprint"]
    report["interpretation_fingerprint"] = _fingerprint({"analysis_fingerprint": report["analysis_fingerprint"], "validated_interpretation": chosen})
    report["human_approval_checkpoint"]["report_fingerprint"] = report["deterministic_fingerprint"]
    return report


def validate_report(report: dict[str, Any]) -> list[str]:
    required = ["schema_version", "analysis_id", "generated_at", "engine_versions", "data_disclosure", "data_quality", "diagnosis_status", "report_status", "input_fingerprint", "analysis_fingerprint", "deterministic_fingerprint", "interpretation_fingerprint", "unknowns", "hard_boundaries", *MODULE_ORDER, "audit_log"]
    errors = [f"missing:{key}" for key in required if key not in report]
    if report.get("schema_version") != REPORT_SCHEMA_VERSION:
        errors.append("invalid:schema_version")
    if report.get("diagnosis_status") not in {"stable", "provisional", "insufficient_evidence"}:
        errors.append("invalid:diagnosis_status")
    if report.get("report_status") not in {"full", "limited", "fallback"}:
        errors.append("invalid:report_status")
    for key in ("input_fingerprint", "analysis_fingerprint", "deterministic_fingerprint", "interpretation_fingerprint"):
        if not isinstance(report.get(key), str) or len(report.get(key, "")) != 64:
            errors.append(f"invalid:{key}")
    primary = report.get("primary_growth_constraint")
    if primary is not None:
        if primary.get("constraint_domain") not in {"growth_funnel", "data_quality", "reconciliation", "economics_input"}:
            errors.append("invalid:primary_constraint_domain")
        allowed_stages = {"delivery", "engagement", "landing", "commerce", "payment", "refund_fulfillment", "economics", None}
        if primary.get("funnel_stage") not in allowed_stages or primary.get("stage") not in allowed_stages:
            errors.append("invalid:primary_funnel_stage")
        if primary.get("funnel_stage") != primary.get("stage"):
            errors.append("invalid:primary_stage_alias")
        if primary.get("constraint_domain") != "growth_funnel" and primary.get("funnel_stage") is not None:
            errors.append("invalid:non_funnel_constraint_stage")
    if report.get("human_approval_checkpoint", {}).get("status") not in {"pending_review", "approved", "rejected", "needs_evidence", "expired"}:
        errors.append("invalid:approval_status")
    return errors
