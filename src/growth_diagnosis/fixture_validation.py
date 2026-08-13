"""Integrity checks for the Stage-1 contract and fixture assets.

These checks inspect file shape and scenario metadata only.  They intentionally
do not normalize CSVs or calculate any business metric.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from .contracts import load_json, validate_document


REQUIRED_GOLDEN_FILES = {"ads.csv", "web_funnel.csv", "orders.csv", "diagnosis_config.json", "CASE.md"}
REQUIRED_EXPECTED_FILES = {"metric_assertions.json", "report_assertions.json"}
CASE_IDS = {
    "G01_post_click_collapse", "G02_cpa_decomposition", "G03_roas_up_cm3_down",
    "G04_refund_fulfillment_erosion", "G05_attribution_conflict", "G06_small_sample",
    "G07_missing_cogs", "G08_multi_currency_no_fx", "G09_tracking_change", "G10_stable_ranking",
}
SCHEMA_IDS = {f"SCHEMA-{index:02d}" for index in range(1, 10)}
CANONICAL_ADS_FIELDS = {
    "date", "platform", "account_id", "campaign_id", "campaign_name", "ad_group_id",
    "ad_group_name", "ad_id", "ad_name", "objective", "currency", "spend", "impressions",
    "reach", "clicks_all", "link_clicks", "landing_page_views", "platform_conversions",
    "platform_revenue", "attribution_setting", "source_exported_at",
}


def _json_error(path: Path, message: str) -> str:
    return f"{path}: {message}"


def validate_mapping_file(path: Path) -> list[str]:
    errors: list[str] = []
    try:
        payload = load_json(path)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return [_json_error(path, f"invalid JSON: {exc}")]
    if not isinstance(payload, dict):
        return [_json_error(path, "mapping root must be an object")]
    for key in ("schema_version", "mapping_version", "platform", "fact_type", "aliases", "required_canonical_fields", "forbidden_ambiguous_aliases", "unit_hints", "notes"):
        if key not in payload:
            errors.append(_json_error(path, f"missing {key}"))
    aliases = payload.get("aliases", {})
    if not isinstance(aliases, dict):
        errors.append(_json_error(path, "aliases must be an object"))
        aliases = {}
    unknown_canonical = set(aliases) - CANONICAL_ADS_FIELDS
    if unknown_canonical:
        errors.append(_json_error(path, f"unknown canonical field(s): {sorted(unknown_canonical)}"))
    required_fields = payload.get("required_canonical_fields", [])
    if not isinstance(required_fields, list) or not set(required_fields).issubset(CANONICAL_ADS_FIELDS):
        errors.append(_json_error(path, "required_canonical_fields must refer to ads canonical fields"))
    flattened: dict[str, list[str]] = {}
    for canonical, names in aliases.items():
        if not isinstance(names, list) or any(not isinstance(name, str) or not name.strip() for name in names):
            errors.append(_json_error(path, f"aliases.{canonical} must be a list of non-empty strings"))
        for name in names:
            flattened.setdefault(name, []).append(canonical)
    for alias, candidates in flattened.items():
        if len(candidates) > 1:
            errors.append(_json_error(path, f"alias {alias!r} maps to multiple fields: {candidates}"))
    forbidden = payload.get("forbidden_ambiguous_aliases", [])
    if not isinstance(forbidden, list):
        errors.append(_json_error(path, "forbidden_ambiguous_aliases must be an array"))
        forbidden = []
    for item in forbidden:
        if not isinstance(item, dict) or not {"alias", "candidates", "reason"}.issubset(item):
            errors.append(_json_error(path, "each forbidden ambiguous alias needs alias/candidates/reason"))
        elif item["alias"] in flattened:
            errors.append(_json_error(path, f"ambiguous alias {item['alias']!r} must not appear in aliases"))
    forbidden_keys = {"formula", "formulas", "metric", "metrics", "calculation", "calculations"}
    if forbidden_keys.intersection(payload):
        errors.append(_json_error(path, "mapping must not contain calculation keys"))
    return errors


def _csv_dates(path: Path) -> tuple[list[str], list[dict[str, str]], list[str]]:
    errors: list[str] = []
    try:
        with path.open(encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            fields = reader.fieldnames or []
            if not fields:
                return [], [], [f"{path}: empty or missing CSV header"]
            if len(fields) != len(set(fields)):
                errors.append(f"{path}: duplicate CSV column name")
            rows = list(reader)
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        return [], [], [f"{path}: cannot read CSV: {exc}"]
    dates = [row.get("date", "") for row in rows]
    if not all(dates):
        errors.append(f"{path}: every row must have a date for fixture integrity")
    return dates, rows, errors


def _sum_current(rows: list[dict[str, str]], field: str) -> float:
    return sum(float(row[field]) for row in rows if row.get("date", "") >= "2026-07-09" and row.get(field, "") not in {"", None})


def validate_golden_case(path: Path) -> list[str]:
    errors: list[str] = []
    missing = REQUIRED_GOLDEN_FILES - {item.name for item in path.iterdir() if item.is_file()}
    missing |= {f"expected/{item}" for item in REQUIRED_EXPECTED_FILES if not (path / "expected" / item).is_file()}
    errors.extend(f"{path}: missing {item}" for item in sorted(missing))
    case_text = (path / "CASE.md").read_text(encoding="utf-8") if (path / "CASE.md").exists() else ""
    for marker in ("data_classification: simulated", "analysis_window: 2026-06-04..2026-07-15", "scenario:", "injected_change:", "expected_boundary:"):
        if marker not in case_text:
            errors.append(f"{path}/CASE.md: missing marker {marker!r}")
    all_dates: set[str] | None = None
    loaded_rows: dict[str, list[dict[str, str]]] = {}
    for filename in ("ads.csv", "web_funnel.csv", "orders.csv"):
        file_dates, rows, csv_errors = _csv_dates(path / filename)
        loaded_rows[filename] = rows
        errors.extend(csv_errors)
        date_set = set(file_dates)
        if all_dates is None:
            all_dates = date_set
        elif date_set != all_dates:
            errors.append(f"{path}: {filename} date coverage differs from other inputs")
    expected_dates = {f"2026-06-{day:02d}" for day in range(4, 31)} | {"2026-07-01"} | {f"2026-07-{day:02d}" for day in range(2, 16)}
    if all_dates != expected_dates:
        errors.append(f"{path}: expected exactly 42 daily dates, got {len(all_dates or set())}")
    try:
        config = load_json(path / "diagnosis_config.json")
        if config.get("data_classification") != "simulated":
            errors.append(f"{path}/diagnosis_config.json: data_classification must be simulated")
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        errors.append(_json_error(path / "diagnosis_config.json", f"invalid JSON: {exc}"))
    for expected_file in REQUIRED_EXPECTED_FILES:
        expected_path = path / "expected" / expected_file
        if expected_path.exists():
            try:
                payload = load_json(expected_path)
                if expected_file == "report_assertions.json" and payload.get("expected_version") != "0.2":
                    errors.append(f"{expected_path}: report expected_version must be 0.2")
                if expected_file == "metric_assertions.json" and payload.get("expected_version") != "0.1":
                    errors.append(f"{expected_path}: metric expected_version must be 0.1")
                if payload.get("case_id") != path.name:
                    errors.append(f"{expected_path}: case_id does not match directory")
                if expected_file == "report_assertions.json":
                    required_keys = {"expected_version", "case_id", "case_signal", "allowed_diagnosis_status", "expected_constraint_domain", "expected_primary_stage_any_of", "expected_hard_boundaries", "expected_disabled_capabilities", "required_claims", "forbidden_claims", "expected_experiment_order"}
                    missing_keys = required_keys - set(payload)
                    if missing_keys:
                        errors.append(f"{expected_path}: missing contract key(s): {sorted(missing_keys)}")
                    schema_path = path.parents[4] / "src" / "growth_diagnosis" / "resources" / "schemas" / "golden-report-assertions.schema.json"
                    if schema_path.is_file():
                        errors.extend(f"{expected_path}: {item}" for item in validate_document(payload, load_json(schema_path)))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                errors.append(_json_error(expected_path, f"invalid JSON: {exc}"))
    # These are fixture invariants, not production metric calculations.
    if path.name == "G06_small_sample" and _sum_current(loaded_rows.get("web_funnel.csv", []), "web_purchases") >= 20:
        errors.append(f"{path}: G06 current purchases must stay below the MVP sample threshold")
    if path.name == "G07_missing_cogs":
        cogs_values = [row.get("cogs", "") for row in loaded_rows.get("orders.csv", [])]
        if not cogs_values or any(value not in {"", None} for value in cogs_values):
            errors.append(f"{path}: G07 must have missing COGS values, not populated or zero-filled values")
    if path.name == "G08_multi_currency_no_fx":
        ads_currencies = {row.get("currency") for row in loaded_rows.get("ads.csv", [])}
        order_currencies = {row.get("currency") for row in loaded_rows.get("orders.csv", [])}
        if ads_currencies != {"USD"} or order_currencies != {"EUR"}:
            errors.append(f"{path}: G08 must contain USD ads and EUR orders")
        if "fx_rate_to_reporting_currency" in loaded_rows.get("orders.csv", [{}])[0]:
            errors.append(f"{path}: G08 must not include an FX field")
    if path.name == "G05_attribution_conflict":
        ads_rows = loaded_rows.get("ads.csv", [])
        platforms = {row.get("platform") for row in ads_rows if row.get("date", "") >= "2026-07-09"}
        ads_conversions = _sum_current(ads_rows, "platform_conversions")
        realized_orders = _sum_current(loaded_rows.get("orders.csv", []), "orders")
        if platforms != {"meta", "tiktok", "reddit"} or realized_orders <= 0 or round(ads_conversions / realized_orders, 1) != 1.8:
            errors.append(f"{path}: G05 must have three platforms and attributed conversions at 1.8x realized orders")
    return errors


def validate_fixture_collection(root: Path) -> list[str]:
    errors: list[str] = []
    manifest_path = root / "fixtures" / "manifest.json"
    if not manifest_path.is_file():
        errors.append(f"{manifest_path}: missing fixture manifest")
    else:
        try:
            manifest = load_json(manifest_path)
            if manifest.get("manifest_version") != "0.1" or manifest.get("data_classification") != "simulated":
                errors.append(f"{manifest_path}: manifest must be versioned and simulated")
            if manifest.get("expected_is_not_runtime_input") is not True:
                errors.append(f"{manifest_path}: expected_is_not_runtime_input must be true")
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            errors.append(_json_error(manifest_path, f"invalid JSON: {exc}"))
    mappings = sorted((root / "src" / "growth_diagnosis" / "resources" / "mappings").glob("*.json"))
    if {path.stem for path in mappings} != {"meta-v1", "tiktok-v1", "reddit-v1"}:
        errors.append(f"{root}/src/growth_diagnosis/resources/mappings: expected exactly three v1 mappings")
    for path in mappings:
        errors.extend(validate_mapping_file(path))
    golden_dirs = {path.name for path in (root / "fixtures" / "golden").iterdir() if path.is_dir()}
    if golden_dirs != CASE_IDS:
        errors.append(f"golden cases mismatch: expected {sorted(CASE_IDS)}, got {sorted(golden_dirs)}")
    for case_id in sorted(golden_dirs):
        errors.extend(validate_golden_case(root / "fixtures" / "golden" / case_id))
    schema_dirs = {path.name for path in (root / "fixtures" / "schema").iterdir() if path.is_dir()}
    if schema_dirs != SCHEMA_IDS:
        errors.append(f"schema fixtures mismatch: expected {sorted(SCHEMA_IDS)}, got {sorted(schema_dirs)}")
    for schema_id in sorted(schema_dirs):
        case_path = root / "fixtures" / "schema" / schema_id
        if not (case_path / "CASE.md").is_file() or not (case_path / "input.csv").is_file():
            errors.append(f"{case_path}: requires CASE.md and input.csv")
            continue
        case_text = (case_path / "CASE.md").read_text(encoding="utf-8")
        for marker in ("data_classification: simulated", "expected_boundary:", "expected_action:"):
            if marker not in case_text:
                errors.append(f"{case_path}/CASE.md: missing marker {marker!r}")
        csv_text = (case_path / "input.csv").read_text(encoding="utf-8")
        expected_fragments = {
            "SCHEMA-01": ("date,impressions,link_clicks",),
            "SCHEMA-02": ("00123",),
            "SCHEMA-03": ("$1,234.00",),
            "SCHEMA-04": ("date,spend,spend",),
            "SCHEMA-05": ("platform_magic_score",),
            "SCHEMA-06": ("cmp-1,10\n2026-07-01,cmp-1,10",),
            "SCHEMA-07": ("cmp-1,10\n2026-07-01,cmp-1,11",),
            "SCHEMA-08": ("campaign", "ad"),
            "SCHEMA-09": ("=1+1", "<script>"),
        }
        for fragment in expected_fragments[schema_id]:
            if fragment not in csv_text:
                errors.append(f"{case_path}/input.csv: missing expected edge-case fragment {fragment!r}")
    return errors


def runtime_fixture_files(root: Path) -> list[Path]:
    """Return only input files; expected assertions are never runtime inputs."""

    result: list[Path] = []
    for case_dir in sorted((root / "fixtures" / "golden").iterdir()):
        if case_dir.is_dir():
            result.extend(sorted(path for path in case_dir.iterdir() if path.suffix in {".csv", ".json"} and path.name != "CASE.md"))
    return result
