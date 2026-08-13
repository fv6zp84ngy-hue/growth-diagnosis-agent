"""Phase-0 command-line entry points."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from . import ENGINE_VERSIONS
from .audit import append_audit
from .config import DiagnosisConfig, canonical_config, config_hash, load_config
from .errors import ConfigError, GrowthDiagnosisError, InputError, OutputError
from .metric_definitions import registry_payload
from .pipeline import run_analyze, run_calculate, run_normalize, write_ndjson
from .interpretation import validate_interpretation
from .orchestrator import run_full
from .report_assembly import assemble_report, input_fingerprint, validate_report
from .report import render_html
from .summary import render_summary
from .approval import apply_approval

EXIT_OK = 0
EXIT_INPUT_OR_SCHEMA = 2
EXIT_QUALITY_BLOCKER = 3
EXIT_COMPUTATION_OR_REPORT = 4


def default_mapping_dir() -> Path:
    """Resolve bundled mappings from the installed source/package location."""
    package_root = Path(__file__).resolve().parent
    candidates = [package_root / "resources" / "mappings"]
    # Portable Skill layout: runtime/growth_diagnosis and resources are siblings.
    if len(package_root.parents) > 1:
        candidates.append(package_root.parents[1] / "resources" / "mappings")
    for bundled in candidates:
        if bundled.is_dir():
            return bundled
    project_root = package_root.parents[1]
    local = project_root / "mappings"
    if local.is_dir():
        return local
    repository = project_root.parent / "mappings"
    return repository if repository.is_dir() else local


def _ensure_output_dir(path: Path) -> None:
    if path.is_symlink():
        raise OutputError(f"Output directory symlinks are not supported: {path}")
    if path.exists() and not path.is_dir():
        raise OutputError(f"Output path is not a directory: {path}")
    path.mkdir(parents=True, exist_ok=True)


def _ensure_not_input_output_collision(output_dir: Path, input_paths: list[Path]) -> None:
    if output_dir.is_symlink():
        raise OutputError(f"Output directory symlinks are not supported: {output_dir}")
    output_resolved = output_dir.resolve()
    for input_path in input_paths:
        if input_path.is_symlink():
            raise InputError(f"Input symlinks are not supported: {input_path.name}")
        if input_path.exists() and input_path.resolve() == output_resolved:
            raise OutputError(f"Output directory cannot be an input file: {input_path}")
        if input_path.exists() and input_path.resolve().parent == output_resolved:
            raise OutputError(f"Output directory cannot contain an input file: {input_path}")


def _atomic_write_json(path: Path, payload: Any) -> None:
    if path.exists():
        raise OutputError(f"Refusing to overwrite existing output: {path}")
    data = json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2, default=lambda value: format(value, "f") if isinstance(value, Decimal) else str(value)).encode("utf-8") + b"\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary_path = Path(temporary)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        temporary_path.replace(path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def _atomic_write_text(path: Path, text: str) -> None:
    if path.exists():
        raise OutputError(f"Refusing to overwrite existing output: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary_path = Path(temporary)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        temporary_path.replace(path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def _canonical_fact_hashes(facts: list[dict[str, Any]]) -> list[str]:
    """Hash canonical rows without copying raw facts into the full report."""

    return sorted(hashlib.sha256(json.dumps(fact, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")).hexdigest() for fact in facts)


def _file_audit(path: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    return {"file_name": path.name, "sha256": hashlib.sha256(raw).hexdigest(), "size_bytes": len(raw), "row_count": max(0, raw.decode("utf-8-sig", errors="replace").count("\n") - 1)}


def _public_command(command: list[str]) -> list[str]:
    """Keep CLI shape in manifests without retaining user filesystem paths."""
    sanitized: list[str] = []
    redact_next = False
    for value in command:
        if redact_next:
            sanitized.append(Path(value).name)
            redact_next = False
            continue
        sanitized.append(value)
        redact_next = value in {"--config", "--out", "--ads", "--web", "--orders", "--mapping", "--mapping-dir", "--report", "--analysis", "--canonical", "--quality", "--context", "--interpretation"}
    return sanitized


def _deterministic_fingerprint(config: DiagnosisConfig) -> str:
    payload = {"config_hash": config_hash(config), "engine_versions": ENGINE_VERSIONS}
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _build_manifest(config: DiagnosisConfig, config_path: Path, *, command: list[str]) -> dict[str, Any]:
    return {
        "manifest_version": "0.1",
        "analysis_id": config.analysis_id,
        "status": "config_validated",
        "generated_on": date.today().isoformat(),
        "config_file": config_path.name,
        "config_hash": config_hash(config),
        "deterministic_fingerprint": _deterministic_fingerprint(config),
        "config": canonical_config(config),
        "engine_versions": ENGINE_VERSIONS,
        "business_data_loaded": False,
        "downstream_allowed": False,
        "implemented_scope": ["configuration_validation", "canonical_config_serialization", "config_fingerprint", "run_manifest", "audit_log"],
        "excluded_scope": ["csv_ingestion", "canonical_facts", "metrics", "diagnosis", "llm_interpretation", "report_generation"],
        "command": _public_command(command),
    }


def _build_phase_scope(config: DiagnosisConfig, command: list[str]) -> dict[str, Any]:
    return {
        "phase": 0,
        "status": "config_validated",
        "implemented_scope": ["configuration_validation", "canonical_config_serialization", "config_fingerprint", "run_manifest", "audit_log"],
        "excluded_scope": ["csv_ingestion", "canonical_facts", "metrics", "diagnosis", "llm_interpretation", "report_generation"],
        "commands_run": [_public_command(command)],
        "test_summary": None,
        "artifacts": ["config.normalized.json", "analysis-manifest.json", "audit-log.ndjson", "phase-0.json"],
        "known_limitations": [
            "Phase completion requires the repository test suite to pass separately.",
            "No business CSV, metric, diagnosis, LLM, or report capability is implemented.",
        ],
        "next_phase_entry_ready": False,
        "analysis_id": config.analysis_id,
    }


def _common_parser(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--out", type=Path, required=True, help="Explicit output directory.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="diagnose",
        description="Growth Diagnosis Agent CSV-first DTC growth diagnosis.",
    )
    subparsers = parser.add_subparsers(dest="command")

    versions = subparsers.add_parser("versions", help="Show package and engine versions.")
    versions.set_defaults(handler=_handle_versions)

    validate = subparsers.add_parser("validate-config", help="Validate diagnosis_config.json and write a run manifest.")
    validate.add_argument("--config", type=Path, required=True, help="Path to diagnosis_config.json.")
    _common_parser(validate)
    validate.set_defaults(handler=_handle_validate_config)

    normalize = subparsers.add_parser("normalize", help="Ingest CSVs, normalize canonical facts and run the phase-2 quality gate.")
    normalize.add_argument("--ads", type=Path, action="append", required=True, help="Ads CSV; repeat for multiple platform files.")
    normalize.add_argument("--web", type=Path, help="Web funnel CSV.")
    normalize.add_argument("--orders", type=Path, help="Order economics CSV.")
    normalize.add_argument("--config", type=Path, required=True, help="Path to diagnosis_config.json.")
    normalize.add_argument("--mapping", type=Path, help="Explicit mapping JSON for ads.")
    normalize.add_argument("--platform", choices=["meta", "tiktok", "reddit"], help="Ads platform when the header is not uniquely identifiable.")
    normalize.add_argument("--mapping-dir", type=Path, help="Directory containing versioned mappings; defaults to bundled resources.")
    _common_parser(normalize)
    normalize.set_defaults(handler=_handle_normalize)

    calculate = subparsers.add_parser("calculate", help="Calculate deterministic metrics and dual-ledger reconciliation.")
    calculate.add_argument("--canonical", type=Path, required=True, help="Path to canonical-facts.ndjson.")
    calculate.add_argument("--quality", type=Path, required=True, help="Path to data-quality-report.json.")
    calculate.add_argument("--config", type=Path, required=True, help="Path to diagnosis_config.json.")
    _common_parser(calculate)
    calculate.set_defaults(handler=_handle_calculate)

    analyze = subparsers.add_parser("analyze", help="Build seven-stage funnel diagnoses, robust anomalies and change decompositions.")
    analyze.add_argument("--canonical", type=Path, required=True, help="Path to canonical-facts.ndjson.")
    analyze.add_argument("--quality", type=Path, required=True, help="Path to data-quality-report.json.")
    analyze.add_argument("--config", type=Path, required=True, help="Path to diagnosis_config.json.")
    _common_parser(analyze)
    analyze.set_defaults(handler=_handle_analyze)

    prepare = subparsers.add_parser("prepare-interpretation", help="Write deterministic LLM context and fallback interpretation.")
    prepare.add_argument("--analysis", type=Path, required=True, help="Phase-5 analyze output directory.")
    _common_parser(prepare)
    prepare.set_defaults(handler=_handle_prepare_interpretation)

    validate = subparsers.add_parser("validate-interpretation", help="Validate a supplied bounded interpretation without changing facts or scores.")
    validate.add_argument("--context", type=Path, required=True)
    validate.add_argument("--interpretation", type=Path, required=True)
    _common_parser(validate)
    validate.set_defaults(handler=_handle_validate_interpretation)

    approve = subparsers.add_parser("approve", help="Update local experiment approval state only.")
    approve.add_argument("--report", type=Path, required=True)
    approve.add_argument("--experiment", required=True)
    approve.add_argument("--decision", choices=["approved", "rejected", "needs_evidence"], required=True)
    approve.add_argument("--reviewer", required=True)
    approve.add_argument("--note", default="")
    _common_parser(approve)
    approve.set_defaults(handler=_handle_approve)

    return parser


def _build_full_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="diagnose", description="Run the full Growth Diagnosis pipeline.")
    parser.add_argument("--ads", type=Path, action="append", required=True)
    parser.add_argument("--web", type=Path)
    parser.add_argument("--orders", type=Path)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--mapping", type=Path)
    parser.add_argument("--platform", choices=["meta", "tiktok", "reddit"])
    parser.add_argument("--mapping-dir", type=Path, help="Directory containing versioned mappings; defaults to bundled resources.")
    parser.add_argument("--llm-mode", choices=["enabled", "disabled"], default="disabled")
    parser.add_argument("--interpretation", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.set_defaults(handler=_handle_full)
    return parser


def _handle_versions(_args: argparse.Namespace) -> int:
    print(json.dumps(ENGINE_VERSIONS, ensure_ascii=False, sort_keys=True, indent=2))
    return EXIT_OK


def _handle_validate_config(args: argparse.Namespace) -> int:
    config_path: Path = args.config
    out_dir: Path = args.out
    _ensure_output_dir(out_dir)
    _ensure_not_input_output_collision(out_dir, [config_path])
    config = load_config(config_path)
    normalized_path = out_dir / "config.normalized.json"
    manifest_path = out_dir / "analysis-manifest.json"
    audit_path = out_dir / "audit-log.ndjson"
    phase_scope_path = out_dir / "phase-0.json"
    existing_outputs = [normalized_path, manifest_path, audit_path, phase_scope_path]
    existing = [path.name for path in existing_outputs if path.exists()]
    if existing:
        raise OutputError(f"Refusing to overwrite existing output(s): {', '.join(existing)}")
    command = ["diagnose", "validate-config", "--config", str(config_path), "--out", str(out_dir)]
    append_audit(audit_path, "config_validation_started", analysis_id=config.analysis_id)
    _atomic_write_json(normalized_path, canonical_config(config))
    _atomic_write_json(manifest_path, _build_manifest(config, config_path, command=command))
    _atomic_write_json(phase_scope_path, _build_phase_scope(config, command))
    append_audit(audit_path, "config_validation_succeeded", output_files=[normalized_path.name, manifest_path.name, phase_scope_path.name])
    return EXIT_OK


def _handle_normalize(args: argparse.Namespace) -> int:
    config_path: Path = args.config
    out_dir: Path = args.out
    _ensure_output_dir(out_dir)
    input_paths = list(args.ads) + ([args.web] if args.web else []) + ([args.orders] if args.orders else []) + [config_path]
    _ensure_not_input_output_collision(out_dir, input_paths)
    config = load_config(config_path)
    output_names = ["source-datasets.json", "canonical-facts.ndjson", "mapping-report.json", "data-quality-report.json", "analysis-manifest.json", "audit-log.ndjson"]
    existing = [name for name in output_names if (out_dir / name).exists()]
    if existing:
        raise OutputError(f"Refusing to overwrite existing output(s): {', '.join(existing)}")
    append_audit(out_dir / "audit-log.ndjson", "normalize_started", analysis_id=config.analysis_id)
    result = run_normalize(ads=list(args.ads), web=args.web, orders=args.orders, config=config, mapping_dir=args.mapping_dir or default_mapping_dir(), explicit_mapping=args.mapping, platform=args.platform)
    _atomic_write_json(out_dir / "source-datasets.json", {"schema_version": "0.1", "datasets": result["source_datasets"], "ingestion_issues": result["ingestion_issues"]})
    write_ndjson(out_dir / "canonical-facts.ndjson", result["canonical_facts"])
    _atomic_write_json(out_dir / "mapping-report.json", result["mapping_report"])
    _atomic_write_json(out_dir / "data-quality-report.json", result["data_quality"])
    _atomic_write_json(out_dir / "analysis-manifest.json", result["analysis_manifest"])
    append_audit(out_dir / "audit-log.ndjson", "normalize_finished", analysis_id=config.analysis_id, analysis_status=result["data_quality"]["analysis_status"], downstream_allowed=result["data_quality"]["downstream_allowed"], canonical_fact_count=len(result["canonical_facts"]))
    return EXIT_QUALITY_BLOCKER if result["data_quality"]["analysis_status"] == "blocked" else EXIT_OK


def _handle_calculate(args: argparse.Namespace) -> int:
    out_dir: Path = args.out
    _ensure_output_dir(out_dir)
    input_paths = [args.canonical, args.quality, args.config]
    _ensure_not_input_output_collision(out_dir, input_paths)
    config = load_config(args.config)
    output_names = ["metric-definitions.json", "metric-observations.json", "platform-ledger.json", "business-ledger.json", "metric-reconciliation.json", "analysis-manifest.json", "audit-log.ndjson"]
    existing = [name for name in output_names if (out_dir / name).exists()]
    if existing:
        raise OutputError(f"Refusing to overwrite existing output(s): {', '.join(existing)}")
    append_audit(out_dir / "audit-log.ndjson", "calculate_started", analysis_id=config.analysis_id)
    result = run_calculate(canonical_path=args.canonical, quality_path=args.quality, config=config)
    _atomic_write_json(out_dir / "metric-definitions.json", registry_payload())
    _atomic_write_json(out_dir / "metric-observations.json", result["metrics"])
    _atomic_write_json(out_dir / "platform-ledger.json", {"ledger_version": "0.1", "ledger": result["metrics"]["platform_ledger"]})
    _atomic_write_json(out_dir / "business-ledger.json", {"ledger_version": "0.1", "ledger": result["metrics"]["business_ledger"]})
    _atomic_write_json(out_dir / "metric-reconciliation.json", result["reconciliation"])
    _atomic_write_json(out_dir / "analysis-manifest.json", {"manifest_version": "0.1", "analysis_id": config.analysis_id, "status": result["quality"].get("analysis_status"), "downstream_allowed": result["quality"].get("downstream_allowed", False), "implemented_scope": ["deterministic_metric_engine", "business_economics", "dual_ledger_reconciliation"], "excluded_scope": ["anomaly_detection", "diagnosis", "experiment_ranking", "llm_interpretation", "html_report"], "metric_observation_count": len(result["metrics"]["observations"]), "reconciliation_confidence": {period: value["reconciliation_confidence"] for period, value in result["reconciliation"]["periods"].items()}})
    append_audit(out_dir / "audit-log.ndjson", "calculate_finished", analysis_id=config.analysis_id, metric_observation_count=len(result["metrics"]["observations"]))
    return EXIT_QUALITY_BLOCKER if result["quality"].get("analysis_status") == "blocked" else EXIT_OK


def _handle_analyze(args: argparse.Namespace) -> int:
    out_dir: Path = args.out
    _ensure_output_dir(out_dir)
    input_paths = [args.canonical, args.quality, args.config]
    _ensure_not_input_output_collision(out_dir, input_paths)
    config = load_config(args.config)
    output_names = ["funnel-stage-diagnoses.json", "anomalies.json", "driver-decomposition.json", "business-event-context.json", "reconciliation.json", "diagnosis.json", "llm-context.json", "deterministic-interpretation.json", "experiments.json", "analysis-manifest.json", "audit-log.ndjson"]
    existing = [name for name in output_names if (out_dir / name).exists()]
    if existing:
        raise OutputError(f"Refusing to overwrite existing output(s): {', '.join(existing)}")
    append_audit(out_dir / "audit-log.ndjson", "analyze_started", analysis_id=config.analysis_id)
    result = run_analyze(canonical_path=args.canonical, quality_path=args.quality, config=config)
    _atomic_write_json(out_dir / "funnel-stage-diagnoses.json", result["funnel_stage_diagnoses"])
    _atomic_write_json(out_dir / "anomalies.json", result["anomalies"])
    _atomic_write_json(out_dir / "driver-decomposition.json", result["decomposition"])
    _atomic_write_json(out_dir / "business-event-context.json", result["business_events"])
    _atomic_write_json(out_dir / "reconciliation.json", result["reconciliation"])
    _atomic_write_json(out_dir / "diagnosis.json", result["diagnosis"])
    _atomic_write_json(out_dir / "llm-context.json", result["llm_context"])
    _atomic_write_json(out_dir / "deterministic-interpretation.json", result["deterministic_interpretation"])
    _atomic_write_json(out_dir / "experiments.json", result["experiments"])
    _atomic_write_json(out_dir / "analysis-manifest.json", {"manifest_version": "0.1", "analysis_id": config.analysis_id, "status": result["quality"].get("analysis_status"), "downstream_allowed": result["quality"].get("downstream_allowed", False), "implemented_scope": ["funnel_stage_diagnosis", "robust_anomaly_detection", "cpa_change_decomposition", "cm3_waterfall", "business_event_context", "rule_diagnosis", "primary_constraint_scoring", "llm_boundary_context", "experiment_ranking"], "excluded_scope": ["html_report", "real_api", "budget_execution"], "anomaly_count": len(result["anomalies"]["anomalies"]), "strong_anomaly_count": sum(1 for item in result["anomalies"]["anomalies"] if item["status"] == "anomaly"), "diagnosis_status": result["diagnosis"]["status"], "recommended_experiments": result["experiments"]["recommended_top3"]})
    append_audit(out_dir / "audit-log.ndjson", "analyze_finished", analysis_id=config.analysis_id, anomaly_count=len(result["anomalies"]["anomalies"]))
    return EXIT_QUALITY_BLOCKER if result["quality"].get("analysis_status") == "blocked" else EXIT_OK


def _handle_prepare_interpretation(args: argparse.Namespace) -> int:
    analysis = args.analysis
    out_dir = args.out
    _ensure_output_dir(out_dir)
    context_path = analysis / "llm-context.json"
    deterministic_path = analysis / "deterministic-interpretation.json"
    if not context_path.exists() or not deterministic_path.exists():
        raise InputError("analysis directory must contain llm-context.json and deterministic-interpretation.json")
    _atomic_write_json(out_dir / "llm-context.json", json.loads(context_path.read_text(encoding="utf-8")))
    _atomic_write_json(out_dir / "deterministic-interpretation.json", json.loads(deterministic_path.read_text(encoding="utf-8")))
    return EXIT_OK


def _handle_validate_interpretation(args: argparse.Namespace) -> int:
    out_dir = args.out
    _ensure_output_dir(out_dir)
    context = json.loads(args.context.read_text(encoding="utf-8"))
    interpretation = json.loads(args.interpretation.read_text(encoding="utf-8"))
    result = validate_interpretation(context=context, interpretation=interpretation)
    _atomic_write_json(out_dir / "interpretation-validation.json", result)
    return EXIT_OK if result["valid"] else EXIT_COMPUTATION_OR_REPORT


def _handle_approve(args: argparse.Namespace) -> int:
    report_path: Path = args.report
    output_dir: Path = args.out
    _ensure_output_dir(output_dir)
    report = json.loads(report_path.read_text(encoding="utf-8"))
    updated = apply_approval(report, experiment_id=args.experiment, decision=args.decision, reviewer=args.reviewer, note=args.note)
    output_report = output_dir / "growth-diagnosis-report.json"
    _atomic_write_json(output_report, updated)
    _atomic_write_text(output_dir / "growth-diagnosis-report.html", render_html(updated))
    _atomic_write_text(output_dir / "executive-summary.md", render_summary(updated))
    append_audit(output_dir / "audit-log.ndjson", "approval_updated", analysis_id=updated.get("analysis_id"), experiment_id=args.experiment, decision=args.decision, reviewer=args.reviewer, note=args.note, report_fingerprint=updated.get("deterministic_fingerprint"))
    return EXIT_OK


def _handle_full(args: argparse.Namespace) -> int:
    out_dir: Path = args.out
    _ensure_output_dir(out_dir)
    config_path: Path = args.config
    _ensure_not_input_output_collision(out_dir, list(args.ads) + ([args.web] if args.web else []) + ([args.orders] if args.orders else []) + [config_path])
    config = load_config(config_path)
    expected = ["growth-diagnosis-report.json", "growth-diagnosis-report.html", "executive-summary.md", "run-manifest.json", "audit-log.ndjson", "canonical-fact-hashes.json", "metric-observations.json", "anomalies.json", "driver-decomposition.json", "constraint-order.json", "experiment-ranking.json"]
    existing = [item for item in expected if (out_dir / item).exists()]
    if existing:
        raise OutputError(f"Refusing to overwrite existing output(s): {', '.join(existing)}")
    append_audit(out_dir / "audit-log.ndjson", "full_diagnosis_started", analysis_id=config.analysis_id, llm_mode=args.llm_mode)
    result = run_full(ads=list(args.ads), web=args.web, orders=args.orders, config=config, mapping_dir=args.mapping_dir or default_mapping_dir(), explicit_mapping=args.mapping, platform=args.platform)
    input_hashes = {item["dataset_id"]: item["file_hash"] for item in result.get("normalized", {}).get("source_datasets", [])}
    mapping_versions = [str(item.get("mapping_version")) for item in result.get("normalized", {}).get("mapping_report", {}).get("datasets", []) if item.get("mapping_version")]
    run_input_fingerprint = input_fingerprint(input_hashes=input_hashes, config_hash=config_hash(config), mapping_versions=mapping_versions)
    interpretation = None
    interpretation_status = "deterministic_fallback"
    if args.interpretation:
        supplied = json.loads(args.interpretation.read_text(encoding="utf-8"))
        context = result["llm_context"]
        validation = validate_interpretation(context=context, interpretation=supplied)
        if validation["valid"]:
            interpretation = supplied
            interpretation_status = "validated_external"
            _atomic_write_json(out_dir / "llm-interpretation.validated.json", supplied)
        else:
            append_audit(out_dir / "audit-log.ndjson", "llm_interpretation_rejected", analysis_id=config.analysis_id, errors=validation["errors"])
    status = "limited" if result["quality"].get("analysis_status") == "blocked" or not args.web or not args.orders else "full"
    report = assemble_report(result=result, config=config, interpretation=interpretation, interpretation_status=interpretation_status, audit_events=[{"event": "full_diagnosis_started", "analysis_id": config.analysis_id, "llm_mode": args.llm_mode}], input_fingerprint_value=run_input_fingerprint, report_status=status)
    errors = validate_report(report)
    if errors:
        raise ValueError(f"report validation failed: {errors}")
    _atomic_write_json(out_dir / "growth-diagnosis-report.json", report)
    _atomic_write_text(out_dir / "growth-diagnosis-report.html", render_html(report))
    _atomic_write_text(out_dir / "executive-summary.md", render_summary(report))
    _atomic_write_json(out_dir / "canonical-fact-hashes.json", {"snapshot_version": "0.1", "hashes": _canonical_fact_hashes(result.get("facts", []))})
    _atomic_write_json(out_dir / "metric-observations.json", result.get("calculated", {}).get("metrics", {}))
    _atomic_write_json(out_dir / "anomalies.json", result.get("anomalies", {}))
    _atomic_write_json(out_dir / "driver-decomposition.json", result.get("decomposition", {}))
    _atomic_write_json(out_dir / "constraint-order.json", {"constraints": result.get("diagnosis", {}).get("candidate_constraints", [])})
    _atomic_write_json(out_dir / "experiment-ranking.json", result.get("experiments", {}))
    _atomic_write_json(out_dir / "llm-context.json", result["llm_context"])
    status = report["report_status"]
    output_names = [path.name for path in out_dir.iterdir() if path.is_file() and path.name not in {"run-manifest.json", "audit-log.ndjson"}]
    output_hashes = {name: hashlib.sha256((out_dir / name).read_bytes()).hexdigest() for name in sorted(output_names)}
    input_files = [_file_audit(path) for path in list(args.ads) + ([args.web] if args.web else []) + ([args.orders] if args.orders else [])]
    _atomic_write_json(out_dir / "run-manifest.json", {"manifest_version": "0.3", "analysis_id": config.analysis_id, "status": status, "llm_mode": args.llm_mode, "input_fingerprint": report["input_fingerprint"], "analysis_fingerprint": report["analysis_fingerprint"], "deterministic_fingerprint": report["deterministic_fingerprint"], "interpretation_fingerprint": report["interpretation_fingerprint"], "config_hash": config_hash(config), "config_file_name": config_path.name, "input_files": input_files, "mapping_versions": mapping_versions, "schema_versions": {"report": report["schema_version"], "canonical": result.get("normalized", {}).get("mapping_report", {}).get("mapping_report_version")}, "engine_versions": ENGINE_VERSIONS, "output_hashes": output_hashes, "quality_status": result["quality"].get("analysis_status"), "exit_code": EXIT_QUALITY_BLOCKER if result["quality"].get("analysis_status") == "blocked" else EXIT_OK, "report_errors": errors})
    append_audit(out_dir / "audit-log.ndjson", "full_diagnosis_finished", analysis_id=config.analysis_id, report_fingerprint=report["analysis_fingerprint"], report_status=status, exit_code=EXIT_QUALITY_BLOCKER if result["quality"].get("analysis_status") == "blocked" else EXIT_OK)
    return EXIT_QUALITY_BLOCKER if result["quality"].get("analysis_status") == "blocked" else EXIT_OK


def _error_code(error: Exception) -> int:
    if isinstance(error, (ConfigError, InputError)):
        return EXIT_INPUT_OR_SCHEMA
    if isinstance(error, OutputError):
        return EXIT_INPUT_OR_SCHEMA
    return EXIT_COMPUTATION_OR_REPORT


def main(argv: list[str] | None = None) -> int:
    effective_argv = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser() if effective_argv and effective_argv[0] in {"-h", "--help"} else (_build_full_parser() if effective_argv and effective_argv[0].startswith("-") else build_parser())
    args = parser.parse_args(effective_argv)
    if not hasattr(args, "handler"):
        # The bare command is the public full pipeline. Named subcommands are
        # retained for phase-by-phase debugging and audit.
        if argv and argv[0].startswith("-"):
            parser.print_help(sys.stdout)
            return EXIT_INPUT_OR_SCHEMA
        parser.print_help(sys.stdout)
        return EXIT_INPUT_OR_SCHEMA
    try:
        return args.handler(args)
    except GrowthDiagnosisError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return _error_code(exc)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_INPUT_OR_SCHEMA
    except TypeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_COMPUTATION_OR_REPORT


if __name__ == "__main__":
    raise SystemExit(main())
