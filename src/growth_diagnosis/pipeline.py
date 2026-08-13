"""Phase-2 normalize pipeline: ingestion -> mapping -> facts -> quality."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from .ingestion import MAX_TOTAL_BYTES, SourceReadResult, read_csv_source
from .normalization import normalize_source, resolve_mapping
from .quality import check_facts, deduplicate_identical_facts
from .metrics import calculate_metrics
from .reconciliation import reconcile
from .models import AnalysisPeriod, ComparisonPeriod
from .funnel import STAGES, build_periods, build_stage_diagnoses
from .thresholds import load_threshold_profile
from .decomposition import build_driver_decomposition
from .business_events import build_business_event_context
from .diagnosis import build_diagnosis
from .interpretation import build_llm_context, deterministic_interpretation, validate_interpretation
from .experiment_templates import templates_for_constraint
from .experiments import rank_experiments
from .scenarios import scenario_payload


def _dataset_payload(source: SourceReadResult, *, platform: str | None = None) -> dict[str, Any]:
    return {
        "dataset_id": source.dataset.dataset_id,
        "dataset_type": source.dataset.dataset_type,
        "platform": platform or source.dataset.platform,
        "file_name": source.dataset.file_name,
        "file_hash": source.dataset.file_hash,
        "exported_at": source.dataset.exported_at,
        "data_classification": source.dataset.data_classification,
        "source_timezone": source.dataset.source_timezone,
        "source_currency": source.dataset.source_currency,
        "row_count": source.dataset.row_count,
    }


def run_normalize(*, ads: list[Path], web: Path | None, orders: Path | None, config: Any, mapping_dir: Path, explicit_mapping: Path | None = None, platform: str | None = None) -> dict[str, Any]:
    inputs: list[tuple[Path, str]] = [(path, "ads") for path in ads]
    if web:
        inputs.append((web, "web_funnel"))
    if orders:
        inputs.append((orders, "orders"))
    total_bytes = 0
    for path, _dataset_type in inputs:
        if path.is_symlink():
            raise ValueError(f"CSV input symlinks are not supported: {path.name}")
        total_bytes += path.stat().st_size
    if total_bytes > MAX_TOTAL_BYTES:
        raise ValueError(f"CSV inputs exceed the {MAX_TOTAL_BYTES} byte total limit.")
    source_results: list[SourceReadResult] = []
    source_metadata: dict[str, dict[str, Any]] = {}
    source_issue_payloads: list[dict[str, Any]] = []
    normalized: list[dict[str, Any]] = []
    mapping_report: list[dict[str, Any]] = []
    for path, dataset_type in inputs:
        source = read_csv_source(path, dataset_type=dataset_type, data_classification=config.data_classification)
        source_results.append(source)
        decision = resolve_mapping(tuple(source.headers), dataset_type=dataset_type, platform=platform, mapping_dir=mapping_dir, explicit_mapping=explicit_mapping if dataset_type == "ads" else None)
        result = normalize_source(source, decision, platform=decision.platform)
        normalized.extend(result.facts)
        source_issue_payloads.extend({"rule_id": item.get("rule_id", "DQ-SCHEMA-001"), "severity": item.get("severity", "error"), "dataset_id": source.dataset.dataset_id, "field": item.get("field"), "message": item.get("message", "Mapping issue"), "source_row": item.get("source_row"), "affected_capabilities": item.get("affected_capabilities", [dataset_type, "normalization"]), "remediation": item.get("remediation", "Resolve the mapping before continuing."), "report_visible": item.get("report_visible", True)} for item in decision.issues)
        inferred_platform = decision.platform
        if dataset_type == "ads" and not inferred_platform:
            platforms = {fact.get("dimensions", {}).get("platform") for fact in result.facts if fact.get("dimensions", {}).get("platform")}
            inferred_platform = next(iter(platforms)) if len(platforms) == 1 else None
        currencies = {fact.get("currency") for fact in result.facts if fact.get("currency")}
        source_metadata[source.dataset.dataset_id] = {"platform": inferred_platform, "source_currency": next(iter(currencies)) if len(currencies) == 1 else None}
        source_issue_payloads.extend({"rule_id": issue.rule_id, "severity": issue.severity, "dataset_id": source.dataset.dataset_id, "field": issue.field, "message": issue.message, "source_row": issue.source_row, "affected_capabilities": list(issue.affected_capabilities), "remediation": issue.remediation} for issue in source.issues)
        mapping_report.append({"dataset_id": source.dataset.dataset_id, "dataset_type": dataset_type, "mapping_version": decision.mapping_version, "platform": decision.platform, "field_map": decision.field_map, "field_mappings": [{"source_column": source_column, "canonical_field": canonical_field, "match_method": decision.match_methods.get(canonical_field, "unknown")} for canonical_field, source_column in sorted(decision.field_map.items())], "match_methods": decision.match_methods, "issues": list(decision.issues)})
    source_payloads = []
    for source in source_results:
        payload = _dataset_payload(source, platform=source_metadata[source.dataset.dataset_id]["platform"])
        payload["source_currency"] = source_metadata[source.dataset.dataset_id]["source_currency"]
        source_payloads.append(payload)
    comparison_start = config.comparison_period.start or (config.analysis_period.start - timedelta(days=(config.analysis_period.end - config.analysis_period.start).days + 1))
    allowed_start = comparison_start - timedelta(days=config.baseline.lookback_days)
    period = (allowed_start.isoformat(), config.analysis_period.end.isoformat())
    quality = check_facts(normalized, source_datasets=source_payloads, analysis_period=period, configured_timezone=config.reporting_timezone, source_issues=source_issue_payloads)
    normalized, _duplicate_issues = deduplicate_identical_facts(normalized)
    # A blocker means no canonical facts may be offered to downstream engines.
    facts_for_output = [] if not quality["downstream_allowed"] else [{key: value for key, value in fact.items() if key != "_row_issues"} for fact in normalized]
    return {"source_datasets": source_payloads, "ingestion_issues": source_issue_payloads, "canonical_facts": facts_for_output, "mapping_report": {"mapping_report_version": "0.1", "datasets": mapping_report}, "data_quality": quality, "analysis_manifest": {"manifest_version": "0.1", "analysis_id": config.analysis_id, "status": quality["analysis_status"], "business_data_loaded": bool(source_results), "downstream_allowed": quality["downstream_allowed"], "implemented_scope": ["csv_ingestion", "mapping_resolution", "canonical_normalization", "lineage", "data_quality_gate"], "excluded_scope": ["metrics", "reconciliation", "anomaly_detection", "diagnosis", "llm_interpretation", "experiment_ranking", "html_report"], "input_dataset_ids": [source.dataset.dataset_id for source in source_results]}, "config": config}


def write_ndjson(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise ValueError(f"Refusing to overwrite output: {path.name}")
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary_path = Path(temporary)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write("".join(json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n" for row in rows))
            handle.flush()
            os.fsync(handle.fileno())
        temporary_path.replace(path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def load_canonical_facts(path: Path) -> list[dict[str, Any]]:
    facts: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        value = json.loads(line)
        if not isinstance(value, dict):
            raise ValueError(f"canonical facts line {line_number} must be an object")
        facts.append(value)
    return facts


def run_calculate(*, canonical_path: Path, quality_path: Path, config: Any) -> dict[str, Any]:
    facts = load_canonical_facts(canonical_path)
    quality = json.loads(quality_path.read_text(encoding="utf-8"))
    if not isinstance(quality, dict):
        raise ValueError("quality report must be an object")
    metrics = calculate_metrics(facts, config=config, quality=quality)
    reconciliation = reconcile(facts, periods=metrics["periods"], quality=quality, config=config)
    return {"facts": facts, "quality": quality, "metrics": metrics, "reconciliation": reconciliation}


def _period_metric_observations(facts: list[dict[str, Any]], quality: dict[str, Any], config: Any, start: date, end: date) -> list[dict[str, Any]]:
    length = (end - start).days + 1
    previous_end = start - timedelta(days=1)
    previous_start = previous_end - timedelta(days=length - 1)
    scoped = replace(config, analysis_period=AnalysisPeriod(start=start, end=end), comparison_period=ComparisonPeriod(start=previous_start, end=previous_end))
    return calculate_metrics(facts, config=scoped, quality=quality)["observations"]


def run_analyze(*, canonical_path: Path, quality_path: Path, config: Any) -> dict[str, Any]:
    facts = load_canonical_facts(canonical_path)
    quality = json.loads(quality_path.read_text(encoding="utf-8"))
    if not isinstance(quality, dict):
        raise ValueError("quality report must be an object")
    periods = build_periods(config)
    calculated = calculate_metrics(facts, config=config, quality=quality)
    baseline_by_metric: dict[str, list[float]] = {}
    included_dates = [date.fromisoformat(value) for value in periods["baseline"]["included_dates"]]
    for day in included_dates:
        day_observations = _period_metric_observations(facts, quality, config, day, day)
        for item in day_observations:
            if item.get("period") != "current" or item.get("value") is None:
                continue
            try:
                baseline_by_metric.setdefault(item["metric_id"], []).append(float(item["value"]))
            except (TypeError, ValueError):
                continue
    profile = load_threshold_profile(config.sample_threshold_profile)
    diagnoses, anomalies = build_stage_diagnoses(observations=calculated["observations"], baseline_by_metric=baseline_by_metric, profile=profile)
    decomposition = build_driver_decomposition(observations=calculated["observations"], facts=facts, periods=periods, config=config)
    funnel_payload = {"funnel_version": "0.1", "registry": [stage.__dict__ for stage in STAGES], "periods": periods, "diagnoses": diagnoses}
    anomaly_payload = {"anomaly_version": "0.1", "profile": profile.__dict__, "anomalies": anomalies}
    calculated_quality = quality
    # Reconciliation is needed by phase 5 but is kept inside analyze so the
    # phase-3 calculate contract remains unchanged.
    from .reconciliation import reconcile
    reconciliation = reconcile(facts, periods=calculated["periods"], quality=quality, config=config)
    diagnosis = build_diagnosis(quality=quality, reconciliation=reconciliation, funnel=funnel_payload, anomalies=anomaly_payload, observations=calculated["observations"], decomposition=decomposition, config=config)
    if quality.get("analysis_status") == "blocked" and not diagnosis.get("hard_boundaries"):
        diagnosis["status"] = "insufficient_evidence"
        diagnosis["primary_constraint"] = None
        boundary_evidence = [f"EV-{issue.get('issue_id')}" for issue in quality.get("issues", []) if issue.get("severity") == "blocker" and issue.get("issue_id")]
        diagnosis["hard_boundaries"] = [{"constraint_id": "CC-R-DATA", "candidate_constraint": "decision_evidence_completeness", "constraint_domain": "data_quality", "constraint_code": "decision_evidence_completeness", "stage": None, "funnel_stage": None, "status": "hard_boundary", "supporting_evidence_ids": boundary_evidence}]
    llm_context = build_llm_context(analysis_id=config.analysis_id, config=config, quality=quality, observations=calculated["observations"], reconciliation=reconciliation, funnel=funnel_payload, anomalies=anomaly_payload, decomposition=decomposition, diagnosis=diagnosis)
    deterministic = deterministic_interpretation(diagnosis, analysis_id=config.analysis_id)
    primary = diagnosis.get("primary_constraint")
    template_constraint = primary if diagnosis["status"] != "insufficient_evidence" else None
    experiments = []
    budget_policy = getattr(config, "experiment_policy", None) or {}
    paid_cap = budget_policy.get("paid_experiment_budget_cap") if isinstance(budget_policy, dict) else None
    if paid_cap:
        budget_cap = {"mode": "fixed", "amount": str(paid_cap["amount"]), "currency": paid_cap["currency"], "source": "diagnosis_config.experiment_policy", "requires_human_approval": True}
    else:
        budget_cap = {"mode": "no_incremental_spend", "amount": None, "currency": config.reporting_currency, "source": "diagnostic_only", "requires_human_approval": True}
    for template in templates_for_constraint(template_constraint):
        experiment = {**template, "constraint_id": primary.get("constraint_id") if primary else "CC-INSUFFICIENT", "hypothesis_id": f"H-{primary.get('constraint_id')}" if primary else "H-INFO", "owner": "growth_owner", "design": "control/treatment or diagnostic cohort defined before launch", "budget_cap": dict(budget_cap), "duration_days": 14, "guardrails": ["cm3", "refund_rate_value"], "minimum_sample": "profile_threshold", "stop_conditions": ["guardrail breach", "data quality regression"], "risk": "bounded and reversible", "reversibility": 90, "risk_reversibility": 90, "cm3_impact": 35 if not primary else 60, "evidence_confidence": primary.get("score_breakdown", {}).get("evidence_strength", 0) if primary else 0, "speed_to_signal": 70, "cost_efficiency": 70, "learning_value": 85, "experiment_type": template.get("experiment_type", "diagnostic"), "scenario": scenario_payload(eligible_volume=None, expected_change=None, unit_contribution=None, incremental_cost=None)}
        experiments.append(experiment)
    ranked = rank_experiments(candidates=experiments, diagnosis_status=diagnosis["status"], cm3_available=decomposition.get("cm3_waterfall", {}).get("status") == "ok", reconciliation_confidence=float(next(iter(reconciliation.get("periods", {}).values()), {}).get("reconciliation_confidence", {}).get("total", 0) or 0))
    return {"facts": facts, "quality": quality, "periods": periods, "profile": profile, "metric_observations": calculated["observations"], "funnel_stage_diagnoses": funnel_payload, "anomalies": anomaly_payload, "decomposition": decomposition, "business_events": build_business_event_context(quality=quality, config=config), "reconciliation": reconciliation, "diagnosis": diagnosis, "llm_context": llm_context, "deterministic_interpretation": deterministic, "experiments": ranked}
