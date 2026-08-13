"""Deterministic checks for the v0.2 Golden report contract.

This module deliberately compares report facts only.  It does not infer a
diagnosis from prose and it never changes a report when an assertion fails.
"""

from __future__ import annotations

from typing import Any


def _flatten_text(value: Any) -> str:
    if isinstance(value, dict):
        return " ".join(f"{_flatten_text(key)} {_flatten_text(item)}" for key, item in value.items())
    if isinstance(value, list):
        return " ".join(_flatten_text(item) for item in value)
    if value is None:
        return ""
    return str(value)


def _actual_boundary_tokens(report: dict[str, Any]) -> set[str]:
    tokens: set[str] = set()
    for item in report.get("hard_boundaries", []) or []:
        if isinstance(item, str):
            tokens.add(item)
            continue
        if isinstance(item, dict):
            for key in ("constraint_domain", "constraint_code", "candidate_constraint", "constraint_id"):
                value = item.get(key)
                if value:
                    tokens.add(str(value))
    return tokens


def _actual_disabled_capabilities(report: dict[str, Any]) -> set[str]:
    values: set[str] = set()
    for key in ("disabled_capabilities", "disabledCapabilities"):
        raw = report.get(key, [])
        if isinstance(raw, list):
            values.update(str(item) for item in raw)
    quality = report.get("data_quality", {}) or {}
    raw = quality.get("disabled_capabilities", [])
    if isinstance(raw, list):
        values.update(str(item) for item in raw)
    statuses = quality.get("capability_statuses", {}) or {}
    if isinstance(statuses, dict):
        values.update(str(key) for key, status in statuses.items() if status == "blocked")
    return values


def _check(assertion_id: str, expected: Any, actual: Any, passed: bool) -> dict[str, Any]:
    return {"assertion_id": assertion_id, "expected": expected, "actual": actual, "passed": bool(passed)}


def evaluate_report_assertions(report: dict[str, Any], expected: dict[str, Any]) -> list[dict[str, Any]]:
    """Return auditable assertion results for one report and one Golden case."""

    primary = report.get("primary_growth_constraint") or {}
    status = report.get("diagnosis_status", report.get("executive_diagnosis", {}).get("status"))
    domain = primary.get("constraint_domain")
    code = primary.get("constraint_code")
    stage = primary.get("funnel_stage", primary.get("stage"))
    allowed_status = expected.get("allowed_diagnosis_status", [])
    expected_codes = expected.get("expected_constraint_code_any_of", [])
    expected_stages = expected.get("expected_primary_stage_any_of", [])
    expected_domain = expected.get("expected_constraint_domain")
    assertions = [
        _check("diagnosis_status_allowed", allowed_status, status, status in allowed_status),
        _check("constraint_domain", expected_domain, domain, domain == expected_domain),
        _check("constraint_code", expected_codes, code, (code in expected_codes) if expected_codes else code is None),
        _check("primary_funnel_stage", expected_stages, stage, (stage in expected_stages) if expected_stages else stage is None),
    ]
    actual_boundaries = sorted(_actual_boundary_tokens(report))
    expected_boundaries = sorted(str(item) for item in expected.get("expected_hard_boundaries", []))
    boundaries_pass = (not expected_boundaries and not actual_boundaries) or set(expected_boundaries).issubset(set(actual_boundaries))
    assertions.append(_check("hard_boundaries", expected_boundaries, actual_boundaries, boundaries_pass))
    actual_disabled = sorted(_actual_disabled_capabilities(report))
    expected_disabled = sorted(str(item) for item in expected.get("expected_disabled_capabilities", []))
    assertions.append(_check("disabled_capabilities", expected_disabled, actual_disabled, set(expected_disabled).issubset(set(actual_disabled))))
    # Claims are explicit Golden expectations and may intentionally be shown
    # in bounded natural-language sections; they are not used for fingerprint
    # equality.
    text = _flatten_text(report)
    for index, claim in enumerate(expected.get("required_claims", []), start=1):
        assertions.append(_check(f"required_claim_{index}", claim, claim in text, claim in text))
    for index, claim in enumerate(expected.get("forbidden_claims", []), start=1):
        assertions.append(_check(f"forbidden_claim_{index}", claim, claim in text, claim not in text))
    expected_order = list(expected.get("expected_experiment_order", []))
    actual_order = [item.get("experiment_id") for item in report.get("recommended_experiments", [])]
    # An empty expected order means this case does not assert ranking.  G10 is
    # the explicit ranking contract and supplies the three expected IDs.
    assertions.append(_check("experiment_order", expected_order, actual_order, not expected_order or actual_order == expected_order))
    return assertions


def assertion_summary(assertions: list[dict[str, Any]]) -> dict[str, Any]:
    return {item["assertion_id"]: item["passed"] for item in assertions}

