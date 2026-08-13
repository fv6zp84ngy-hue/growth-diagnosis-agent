"""Phase-2 data-quality rules and capability-level status aggregation."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Any, Iterable


SEVERITY_ORDER = {"info": 0, "warning": 1, "error": 2, "blocker": 3}


def _issue(rule_id: str, severity: str, message: str, *, dataset_id: str | None = None, field: str | None = None, affected_capabilities: Iterable[str] = (), remediation: str = "", source_row: int | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {"issue_id": f"{rule_id}:{dataset_id or 'analysis'}:{field or '-'}:{source_row or 0}", "rule_id": rule_id, "severity": severity, "dataset_id": dataset_id, "field": field, "message": message, "affected_capabilities": sorted(set(affected_capabilities)), "remediation": remediation}
    if source_row is not None:
        payload["source_row"] = source_row
    return payload


def _status(issues: list[dict[str, Any]]) -> str:
    if any(item.get("severity") == "blocker" for item in issues):
        return "blocked"
    if any(item.get("severity") in {"warning", "error"} for item in issues):
        return "pass_with_warnings"
    return "pass"


def _primary_key(fact: dict[str, Any]) -> tuple[Any, ...]:
    dimensions = fact.get("dimensions", {})
    if fact["fact_type"] == "ads_performance_daily":
        fields = ("date", "platform", "account_id", "campaign_id", "ad_group_id", "ad_id", "attribution_setting")
    elif fact["fact_type"] == "web_funnel_daily":
        fields = ("date", "source", "medium", "campaign_key", "landing_page_id", "device")
    else:
        fields = ("date", "channel_key", "campaign_key", "store_id", "currency")
    return tuple(fact.get("date") if field == "date" else dimensions.get(field) for field in fields)


def deduplicate_identical_facts(facts: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Retain the first identical-key fact; leave conflicting duplicates intact."""

    retained: list[dict[str, Any]] = []
    seen: dict[tuple[Any, ...], dict[str, Any]] = {}
    issues: list[dict[str, Any]] = []
    for fact in facts:
        key = _primary_key(fact)
        previous = seen.get(key)
        if previous is None:
            seen[key] = fact
            retained.append(fact)
            continue
        if previous.get("measures") == fact.get("measures"):
            issues.append(_issue("DQ-KEY-001", "warning", "Duplicate primary key with identical measures; first row is retained.", dataset_id=fact["dataset_id"], field="primary_key", affected_capabilities=(fact["fact_type"],), remediation="Remove duplicate source rows or document the duplicate lineage."))
        else:
            retained.append(fact)
    return retained, issues


def _with_issue_id(item: dict[str, Any], index: int) -> dict[str, Any]:
    if item.get("issue_id"):
        return item
    copy = dict(item)
    copy["issue_id"] = f"{copy.get('rule_id', 'DQ-UNKNOWN')}:{copy.get('dataset_id', 'analysis')}:{copy.get('field') or '-'}:{copy.get('source_row') or index}"
    return copy


def check_facts(facts: list[dict[str, Any]], *, source_datasets: list[dict[str, Any]], analysis_period: tuple[str, str] | None, configured_timezone: str | None = None, source_issues: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    issues: list[dict[str, Any]] = []
    issues.extend(_with_issue_id(item, index) for index, item in enumerate(source_issues or [], start=1))
    by_dataset: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for fact in facts:
        by_dataset[fact["dataset_id"]].append(fact)
        issues.extend(_with_issue_id(item, index) for index, item in enumerate(fact.pop("_row_issues", []), start=1))
        for field, value in fact.get("measures", {}).items():
            if isinstance(value, (int, float)) and value < 0:
                issues.append(_issue("DQ-RANGE-001", "error", f"{field} must not be negative.", dataset_id=fact["dataset_id"], field=field, affected_capabilities=(fact["fact_type"],), remediation="Correct the source value; do not silently clamp it."))
            if isinstance(value, str) and value.startswith("-") and value[1:].replace(".", "", 1).isdigit():
                issues.append(_issue("DQ-RANGE-001", "error", f"{field} must not be negative.", dataset_id=fact["dataset_id"], field=field, affected_capabilities=(fact["fact_type"],), remediation="Correct the source value; do not silently clamp it."))
        if analysis_period and fact.get("date") and not (analysis_period[0] <= fact["date"] <= analysis_period[1]):
            issues.append(_issue("DQ-DATE-001", "warning", f"Date {fact['date']} is outside the configured analysis period.", dataset_id=fact["dataset_id"], field="date", affected_capabilities=(fact["fact_type"],), remediation="Confirm the analysis window or exclude the row explicitly."))
        if fact["fact_type"] == "web_funnel_daily":
            measures = fact.get("measures", {})
            for upstream, downstream in (("sessions", "landing_page_views"), ("sessions", "add_to_carts"), ("add_to_carts", "checkout_starts"), ("checkout_starts", "payment_attempts"), ("payment_attempts", "web_purchases")):
                if upstream in measures and downstream in measures and measures[downstream] > measures[upstream]:
                    issues.append(_issue("DQ-FUNNEL-001", "warning", f"{downstream} is greater than upstream {upstream}.", dataset_id=fact["dataset_id"], field=downstream, affected_capabilities=("web_funnel_daily", "metrics", "diagnosis"), remediation="Confirm event counting and deduplication definitions."))
        if fact["fact_type"] == "order_economics_daily":
            for cost_field in ("cogs", "payment_fees", "fulfillment_cost"):
                if cost_field not in fact.get("measures", {}):
                    issues.append(_issue("DQ-COST-001", "error", f"Required variable cost {cost_field} is missing; CM3 cannot be calculated safely.", dataset_id=fact["dataset_id"], field=cost_field, affected_capabilities=("cm3", "economics"), remediation="Provide the cost field or an explicit audited estimate; missing does not mean zero."))
    for dataset_id, dataset_facts in by_dataset.items():
        grains = {fact.get("grain") for fact in dataset_facts}
        if len(grains) > 1:
            issues.append(_issue("DQ-GRAIN-001", "blocker", f"Mixed aggregation grain detected: {sorted(grains)}.", dataset_id=dataset_id, field="grain", affected_capabilities=("normalization", "metrics", "diagnosis"), remediation="Select one explicit grain before aggregation."))
        currencies = {fact.get("currency") for fact in dataset_facts if fact.get("currency")}
        if len(currencies) > 1:
            issues.append(_issue("DQ-CURRENCY-001", "blocker", f"Multiple currencies in one dataset: {sorted(currencies)}.", dataset_id=dataset_id, field="currency", affected_capabilities=("reconciliation", "metrics", "diagnosis"), remediation="Split datasets or provide explicit FX conversion in a later approved phase."))
        seen: dict[tuple[Any, ...], dict[str, Any]] = {}
        for fact in dataset_facts:
            key = _primary_key(fact)
            if key in seen:
                previous = seen[key]
                if previous.get("measures") == fact.get("measures"):
                    duplicate_issue = _issue("DQ-KEY-001", "warning", "Duplicate primary key with identical measures; first row is retained.", dataset_id=dataset_id, field="primary_key", affected_capabilities=(fact["fact_type"],), remediation="Remove duplicate source rows or document the duplicate lineage.")
                    duplicate_issue["lineage"] = [*previous.get("source_lineage", []), *fact.get("source_lineage", [])]
                    issues.append(duplicate_issue)
                else:
                    conflict_issue = _issue("DQ-KEY-001", "blocker", "Duplicate primary key has conflicting measures.", dataset_id=dataset_id, field="primary_key", affected_capabilities=(fact["fact_type"], "metrics", "diagnosis"), remediation="Resolve the conflicting source rows; do not add them automatically.")
                    conflict_issue["lineage"] = [*previous.get("source_lineage", []), *fact.get("source_lineage", [])]
                    issues.append(conflict_issue)
            else:
                seen[key] = fact
    cross_dataset_seen: dict[tuple[str, tuple[Any, ...]], dict[str, Any]] = {}
    for fact in facts:
        identity = (fact["fact_type"], _primary_key(fact))
        previous = cross_dataset_seen.get(identity)
        if previous is None:
            cross_dataset_seen[identity] = fact
            continue
        if previous["dataset_id"] == fact["dataset_id"]:
            continue
        same_measures = previous.get("measures") == fact.get("measures")
        duplicate_issue = _issue("DQ-KEY-001", "warning" if same_measures else "blocker", "Duplicate primary key is repeated across source files; identical rows are not added automatically." if same_measures else "Duplicate primary key conflicts across source files; rows are not added automatically.", dataset_id=fact["dataset_id"], field="primary_key", affected_capabilities=(fact["fact_type"], "metrics", "diagnosis"), remediation="Resolve cross-file duplicate rows before aggregation.")
        duplicate_issue["lineage"] = [*previous.get("source_lineage", []), *fact.get("source_lineage", [])]
        issues.append(duplicate_issue)
    for dataset in source_datasets:
        dataset_id = dataset["dataset_id"]
        dataset_issues = [item for item in issues if item.get("dataset_id") == dataset_id]
        if not dataset.get("source_timezone"):
            issues.append(_issue("DQ-TZ-001", "warning", "Source timezone is missing.", dataset_id=dataset_id, field="source_timezone", affected_capabilities=("date", "reconciliation"), remediation="Declare the source timezone before comparing daily facts."))
    all_currencies = {fact.get("currency") for fact in facts if fact.get("currency")}
    if len(all_currencies) > 1:
        issues.append(_issue("DQ-CURRENCY-001", "blocker", f"Cross-source currencies are not comparable without FX: {sorted(all_currencies)}.", field="currency", affected_capabilities=("blended_economics", "reconciliation", "metrics", "diagnosis"), remediation="Provide an explicit FX rate and date in a later phase."))
    dataset_types = {dataset.get("dataset_type") for dataset in source_datasets}
    for missing_type, capabilities in (("web_funnel", ("landing", "commerce", "payment")), ("orders", ("economics", "cm3", "reconciliation"))):
        if missing_type not in dataset_types:
            issues.append(_issue("DQ-JOIN-001", "warning", f"{missing_type} dataset is missing; downstream capabilities are limited.", field=missing_type, affected_capabilities=capabilities, remediation=f"Provide the {missing_type} CSV before using the affected capabilities."))
    ads_campaigns = {fact.get("dimensions", {}).get("campaign_id") for fact in facts if fact.get("fact_type") == "ads_performance_daily" and fact.get("dimensions", {}).get("campaign_id")}
    downstream_campaigns = {fact.get("dimensions", {}).get("campaign_key") for fact in facts if fact.get("fact_type") in {"web_funnel_daily", "order_economics_daily"} and fact.get("dimensions", {}).get("campaign_key")}
    if ads_campaigns and downstream_campaigns and not ads_campaigns.intersection(downstream_campaigns):
        issues.append(_issue("DQ-JOIN-001", "warning", "No exact campaign key overlap exists between ads and downstream facts.", field="campaign_key", affected_capabilities=("campaign_reconciliation", "diagnosis"), remediation="Use explicit UTM/campaign mapping; do not fuzzy-match campaign names."))
    fact_by_dataset = defaultdict(list)
    for fact in facts:
        fact_by_dataset[fact["dataset_id"]].append(fact)
    for index, item in enumerate(issues, start=1):
        if "lineage" in item:
            continue
        candidates = fact_by_dataset.get(item.get("dataset_id"), [])
        if candidates:
            matching = []
            for candidate in candidates:
                matching.extend(entry for entry in candidate.get("source_lineage", []) if entry.get("source_column") == item.get("field"))
            item["lineage"] = matching or candidates[0].get("source_lineage", [])
        else:
            item["lineage"] = []
    seen_issue_ids: dict[str, int] = defaultdict(int)
    for item in issues:
        base_id = str(item.get("issue_id") or f"DQ-UNKNOWN:analysis:{item.get('field') or '-'}")
        seen_issue_ids[base_id] += 1
        item["issue_id"] = base_id if seen_issue_ids[base_id] == 1 else f"{base_id}:{seen_issue_ids[base_id]}"
    capability_issues: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in issues:
        for capability in item.get("affected_capabilities", []):
            capability_issues[capability].append(item)
    dataset_statuses = {dataset["dataset_id"]: _status([item for item in issues if item.get("dataset_id") == dataset["dataset_id"]]) for dataset in source_datasets}
    capability_statuses = {capability: _status(items) for capability, items in sorted(capability_issues.items())}
    analysis_status = "blocked" if any(status == "blocked" for status in dataset_statuses.values()) or any(status == "blocked" for status in capability_statuses.values()) else ("pass_with_warnings" if any(status == "pass_with_warnings" for status in dataset_statuses.values()) or any(status == "pass_with_warnings" for status in capability_statuses.values()) else "pass")
    return {"quality_version": "0.1", "analysis_status": analysis_status, "downstream_allowed": analysis_status != "blocked", "issues": issues, "dataset_statuses": dataset_statuses, "capability_statuses": capability_statuses, "issue_counts": {severity: sum(1 for item in issues if item.get("severity") == severity) for severity in SEVERITY_ORDER}}
