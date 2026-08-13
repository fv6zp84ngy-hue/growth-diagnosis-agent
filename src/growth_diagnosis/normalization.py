"""Explicit mapping resolution and canonical fact conversion for phase 2."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from .ingestion import SourceDataset, SourceRow, SourceReadResult
from .lineage import canonical_row_id, lineage_entry


ADS_FIELDS = {
    "grain",
    "date", "platform", "account_id", "campaign_id", "campaign_name", "ad_group_id",
    "ad_group_name", "ad_id", "ad_name", "objective", "currency", "spend", "impressions",
    "reach", "clicks_all", "link_clicks", "landing_page_views", "platform_conversions",
    "platform_revenue", "attribution_setting", "source_exported_at",
}
WEB_FIELDS = {"grain", "date", "source", "medium", "campaign_key", "landing_page_id", "device", "sessions", "landing_page_views", "add_to_carts", "checkout_starts", "payment_attempts", "web_purchases", "web_purchase_revenue", "currency"}
ORDER_FIELDS = {"grain", "date", "store_id", "channel_key", "campaign_key", "currency", "orders", "gross_item_revenue", "discounts", "refunds", "sales_tax", "shipping_revenue", "cogs", "payment_fees", "fulfillment_cost", "shipping_subsidy", "other_variable_cost", "cancelled_orders", "returned_orders"}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CURRENCY_RE = re.compile(r"^[A-Z]{3}$")


@dataclass(frozen=True)
class MappingDecision:
    mapping_version: str | None
    platform: str | None
    field_map: dict[str, str]
    match_methods: dict[str, str]
    issues: tuple[dict[str, Any], ...]


@dataclass(frozen=True)
class NormalizationResult:
    facts: tuple[dict[str, Any], ...]
    decision: MappingDecision
    issues: tuple[dict[str, Any], ...]


def load_mapping(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"mapping must be an object: {path}")
    return payload


def _mapping_candidates(headers: tuple[str, ...], mapping: dict[str, Any]) -> tuple[dict[str, str], dict[str, str], list[dict[str, Any]]]:
    aliases = mapping.get("aliases", {})
    forbidden = {item.get("alias"): item for item in mapping.get("forbidden_ambiguous_aliases", []) if isinstance(item, dict)}
    field_map: dict[str, str] = {}
    methods: dict[str, str] = {}
    issues: list[dict[str, Any]] = []
    header_set = set(headers)
    for canonical, names in aliases.items():
        exact = [name for name in names if name in header_set]
        if len(exact) > 1:
            issues.append({"rule_id": "DQ-SCHEMA-001", "severity": "blocker", "field": canonical, "message": f"Multiple aliases match canonical field {canonical}: {exact}", "affected_capabilities": ["normalization"], "remediation": "Provide an explicit mapping with one source column."})
        elif exact:
            field_map[canonical] = exact[0]
            methods[canonical] = "exact_alias"
    reverse_matches: dict[str, list[str]] = {}
    for canonical, source_column in field_map.items():
        reverse_matches.setdefault(source_column, []).append(canonical)
    for source_column, canonicals in reverse_matches.items():
        if len(canonicals) > 1:
            issues.append({"rule_id": "DQ-SCHEMA-001", "severity": "blocker", "field": source_column, "message": f"Source column {source_column!r} is mapped to multiple canonical fields: {canonicals}.", "affected_capabilities": ["normalization"], "remediation": "Provide one explicit source-column to canonical-field mapping."})
    for alias, item in forbidden.items():
        if alias in header_set:
            issues.append({"rule_id": "DQ-SCHEMA-001", "severity": "blocker", "field": alias, "message": f"Ambiguous source column {alias!r} requires explicit mapping; candidates: {item.get('candidates', [])}.", "affected_capabilities": ["normalization"], "remediation": "Use --mapping with a canonical field assignment."})
    mapped_columns = set(field_map.values())
    for header in headers:
        if header not in mapped_columns:
            issues.append({"rule_id": "DQ-SCHEMA-001", "severity": "warning", "field": header, "message": f"Source column {header!r} has no canonical mapping and is preserved only in the source dataset.", "affected_capabilities": ["normalization"], "remediation": "Add an explicit mapping if the column is required for a later capability.", "report_visible": False})
    return field_map, methods, issues


def resolve_mapping(headers: tuple[str, ...], *, dataset_type: str, platform: str | None, mapping_dir: Path, explicit_mapping: Path | None = None) -> MappingDecision:
    issues: list[dict[str, Any]] = []
    if explicit_mapping:
        mapping = load_mapping(explicit_mapping)
        mapping_version = mapping.get("mapping_version", explicit_mapping.stem)
        mapping_platform = mapping.get("platform", platform)
        field_map, methods, mapping_issues = _mapping_candidates(headers, mapping)
        methods = {key: "explicit_mapping" for key in field_map}
        issues.extend(mapping_issues)
        for required in sorted(_required_fields(dataset_type)):
            if required not in field_map:
                issues.append({"rule_id": "DQ-SCHEMA-001", "severity": "blocker", "field": required, "message": f"Required canonical field {required} is not mapped.", "affected_capabilities": [dataset_type, "normalization"], "remediation": "Add the required source column to the explicit mapping."})
        return MappingDecision(mapping_version, mapping_platform, field_map, methods, tuple(issues))
    if dataset_type != "ads":
        canonical = WEB_FIELDS if dataset_type == "web_funnel" else ORDER_FIELDS
        field_map = {field: field for field in headers if field in canonical}
        missing = sorted(canonical.intersection({"date", "sessions", "web_purchases"} if dataset_type == "web_funnel" else {"date", "store_id", "channel_key", "currency", "orders", "gross_item_revenue", "discounts", "refunds"}) - set(field_map))
        if missing:
            issues.append({"rule_id": "DQ-SCHEMA-001", "severity": "blocker", "message": f"Missing required canonical column(s): {', '.join(missing)}", "affected_capabilities": [dataset_type], "remediation": "Add the required canonical columns or provide an explicit mapping."})
        for header in headers:
            if header not in field_map:
                issues.append({"rule_id": "DQ-SCHEMA-001", "severity": "warning", "field": header, "message": f"Source column {header!r} is not part of the canonical {dataset_type} contract.", "affected_capabilities": ["normalization"], "remediation": "Add an explicit mapping only when the field is intentionally supported.", "report_visible": False})
        return MappingDecision("canonical-v1", platform, field_map, {key: "canonical_name" for key in field_map}, tuple(issues))
    ads_required = _required_fields("ads")
    if ads_required.issubset(set(headers)):
        field_map = {field: field for field in headers if field in ADS_FIELDS}
        for header in headers:
            if header not in field_map:
                issues.append({"rule_id": "DQ-SCHEMA-001", "severity": "warning", "field": header, "message": f"Source column {header!r} is not part of the canonical ads contract.", "affected_capabilities": ["normalization"], "remediation": "Add an explicit mapping only when the field is intentionally supported.", "report_visible": False})
        return MappingDecision("canonical-v1", platform, field_map, {key: "canonical_name" for key in field_map}, tuple(issues))
    paths = sorted(mapping_dir.glob("*.json"))
    matches: list[tuple[Path, dict[str, str], dict[str, str], list[dict[str, Any]]]] = []
    for path in paths:
        mapping = load_mapping(path)
        if platform and mapping.get("platform") != platform:
            continue
        field_map, methods, mapping_issues = _mapping_candidates(headers, mapping)
        if field_map:
            matches.append((path, field_map, methods, mapping_issues))
    if len(matches) != 1:
        if not matches:
            issues.append({"rule_id": "DQ-SCHEMA-001", "severity": "blocker", "message": "No unique platform mapping matched the ads header.", "affected_capabilities": ["ads", "normalization"], "remediation": "Declare platform or provide --mapping explicitly."})
        else:
            issues.append({"rule_id": "DQ-SCHEMA-001", "severity": "blocker", "message": f"Multiple platform mappings matched the ads header: {[item[0].stem for item in matches]}", "affected_capabilities": ["ads", "normalization"], "remediation": "Declare platform or provide --mapping explicitly."})
        return MappingDecision(None, platform, {}, {}, tuple(issues))
    path, field_map, methods, mapping_issues = matches[0]
    issues.extend(mapping_issues)
    mapping = load_mapping(path)
    for required in sorted(_required_fields(dataset_type)):
        if required not in field_map:
            issues.append({"rule_id": "DQ-SCHEMA-001", "severity": "blocker", "field": required, "message": f"Required canonical field {required} is not mapped.", "affected_capabilities": [dataset_type, "normalization"], "remediation": "Provide the required source column or an explicit mapping."})
    return MappingDecision(mapping.get("mapping_version"), mapping.get("platform"), field_map, methods, tuple(issues))


def _parse_date(value: str) -> str | None:
    if not DATE_RE.fullmatch(value):
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        return None


def _parse_integer(value: str) -> int | None:
    if value == "":
        return None
    if not re.fullmatch(r"-?\d+", value):
        return None
    return int(value)


def _parse_decimal(value: str) -> str | None:
    if value == "":
        return None
    try:
        decimal = Decimal(value)
    except InvalidOperation:
        return None
    if not decimal.is_finite():
        return None
    return format(decimal, "f")


def _value(field: str, raw: str) -> object:
    if field == "date":
        return _parse_date(raw)
    if field in {"spend", "platform_revenue", "platform_conversions", "web_purchase_revenue", "gross_item_revenue", "discounts", "refunds", "sales_tax", "shipping_revenue", "cogs", "payment_fees", "fulfillment_cost", "shipping_subsidy", "other_variable_cost"}:
        return _parse_decimal(raw)
    if field in {"impressions", "reach", "clicks_all", "link_clicks", "landing_page_views", "sessions", "add_to_carts", "checkout_starts", "payment_attempts", "web_purchases", "orders", "cancelled_orders", "returned_orders"}:
        return _parse_integer(raw)
    if field == "currency":
        return raw if CURRENCY_RE.fullmatch(raw) else None
    return raw or None


def _required_fields(dataset_type: str) -> set[str]:
    if dataset_type == "ads":
        return {"date", "account_id", "campaign_id", "currency", "spend", "impressions", "link_clicks", "attribution_setting"}
    if dataset_type == "web_funnel":
        return {"date", "sessions", "web_purchases"}
    return {"date", "store_id", "channel_key", "currency", "orders", "gross_item_revenue", "discounts", "refunds"}


def normalize_source(source: SourceReadResult, decision: MappingDecision, *, platform: str | None = None) -> NormalizationResult:
    dataset = source.dataset
    issues: list[dict[str, Any]] = list(decision.issues)
    facts: list[dict[str, Any]] = []
    for row in source.rows:
        dimensions: dict[str, Any] = {}
        measures: dict[str, Any] = {}
        row_issues: list[dict[str, Any]] = []
        canonical_values: dict[str, Any] = {}
        for field, column in decision.field_map.items():
            raw = row.values.get(column, "")
            value = _value(field, raw)
            canonical_values[field] = value
            if value is None and raw != "":
                row_issues.append({"rule_id": "DQ-TYPE-001", "severity": "error", "field": field, "source_row": row.row_number, "message": f"Cannot parse {field} from source column {column}.", "affected_capabilities": [dataset.dataset_type], "remediation": "Use the canonical date, integer, decimal or currency format."})
            if field == "platform" and value not in {None, "meta", "tiktok", "reddit"}:
                row_issues.append({"rule_id": "DQ-SCHEMA-001", "severity": "error", "field": field, "source_row": row.row_number, "message": f"Unsupported platform enum value: {value!r}.", "affected_capabilities": ["ads", "normalization"], "remediation": "Use meta, tiktok or reddit, or declare an explicit supported adapter."})
            if field == "device" and value not in {None, "mobile", "desktop", "tablet", "other"}:
                row_issues.append({"rule_id": "DQ-SCHEMA-001", "severity": "error", "field": field, "source_row": row.row_number, "message": f"Unsupported device enum value: {value!r}.", "affected_capabilities": ["web_funnel", "normalization"], "remediation": "Use mobile, desktop, tablet or other."})
            if field in {"date", "currency", "grain"} or field.endswith("_id") or field in {"platform", "campaign_name", "ad_group_name", "ad_name", "objective", "attribution_setting", "source", "medium", "campaign_key", "landing_page_id", "device", "store_id", "channel_key"}:
                if value is not None:
                    dimensions[field] = value
            elif value is not None:
                measures[field] = value
        for required in sorted(_required_fields(dataset.dataset_type)):
            if required not in decision.field_map:
                row_issues.append({"rule_id": "DQ-SCHEMA-001", "severity": "blocker", "field": required, "source_row": row.row_number, "message": f"Required canonical field {required} is unmapped.", "affected_capabilities": [dataset.dataset_type, "normalization"], "remediation": "Provide the field in the CSV or explicit mapping."})
            elif canonical_values.get(required) is None:
                row_issues.append({"rule_id": "DQ-TYPE-001", "severity": "error", "field": required, "source_row": row.row_number, "message": f"Required field {required} is empty or invalid.", "affected_capabilities": [dataset.dataset_type], "remediation": "Correct the source value; missing does not mean zero."})
        if dataset.dataset_type == "ads" and platform:
            dimensions["platform"] = platform
        lineage: list[dict[str, object]] = []
        lineage_by_field: dict[str, dict[str, object]] = {}
        for field, column in decision.field_map.items():
            raw = row.values.get(column, "")
            entry = lineage_entry(dataset_id=dataset.dataset_id, file_hash=dataset.file_hash, source_row=row.row_number, source_column=column, mapping_version=decision.mapping_version or "unmapped", raw_value=raw)
            lineage.append(entry)
            lineage_by_field[field] = entry
        for item in row_issues:
            field = item.get("field")
            if field in lineage_by_field:
                item["lineage"] = [lineage_by_field[field]]
        source_grain = row.values.get("grain", "")
        facts.append({"row_id": canonical_row_id(dataset.dataset_id, row.row_number), "dataset_id": dataset.dataset_id, "fact_type": {"ads": "ads_performance_daily", "web_funnel": "web_funnel_daily", "orders": "order_economics_daily"}[dataset.dataset_type], "date": canonical_values.get("date"), "grain": source_grain or "daily", "dimensions": dimensions, "measures": measures, "currency": canonical_values.get("currency"), "source_lineage": lineage, "normalization_version": "0.1", "_row_issues": row_issues})
        issues.extend(row_issues)
    return NormalizationResult(tuple(facts), decision, tuple(issues))
