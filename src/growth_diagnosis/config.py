"""Strict diagnosis_config.json parsing and deterministic serialization."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import CONFIG_VERSION
from .errors import ConfigError, InputError
from .models import (
    AnalysisPeriod,
    AttributionConfig,
    BaselineConfig,
    ComparisonPeriod,
    DiagnosisConfig,
    EconomicsConfig,
    TargetConfig,
)

TOP_LEVEL_KEYS = {
    "config_version",
    "analysis_id",
    "data_classification",
    "reporting_timezone",
    "reporting_currency",
    "analysis_period",
    "comparison_period",
    "baseline",
    "attribution",
    "targets",
    "economics",
    "sample_threshold_profile",
    "experiment_policy",
    "known_tracking_change",
}
ALLOWED_CLASSIFICATIONS = {"simulated", "desensitized"}
ALLOWED_MISSING_COST_POLICIES = {"return_null"}
CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
ANALYSIS_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


def _require_object(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ConfigError(f"{label} must be an object.")
    return value


def _require_keys(obj: dict[str, Any], allowed: set[str], label: str) -> None:
    unknown = sorted(set(obj) - allowed)
    if unknown:
        raise ConfigError(f"{label} contains unknown key(s): {', '.join(unknown)}")


def _required(obj: dict[str, Any], key: str, label: str) -> Any:
    if key not in obj:
        raise ConfigError(f"{label}.{key} is required.")
    return obj[key]


def _string(value: Any, label: str, *, nonempty: bool = True) -> str:
    if not isinstance(value, str) or (nonempty and not value.strip()):
        raise ConfigError(f"{label} must be a non-empty string.")
    return value.strip()


def _bool(value: Any, label: str) -> bool:
    if not isinstance(value, bool):
        raise ConfigError(f"{label} must be a boolean.")
    return value


def _integer(value: Any, label: str, *, minimum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"{label} must be an integer.")
    if minimum is not None and value < minimum:
        raise ConfigError(f"{label} must be >= {minimum}.")
    return value


def _decimal(value: Any, label: str, *, minimum: Decimal | None = None) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
        raise ConfigError(f"{label} must be a finite decimal number.")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ConfigError(f"{label} must be a finite decimal number.") from exc
    if not result.is_finite():
        raise ConfigError(f"{label} must be a finite decimal number.")
    if minimum is not None and result < minimum:
        raise ConfigError(f"{label} must be >= {minimum}.")
    return result


def _optional_decimal(value: Any, label: str, *, minimum: Decimal | None = None) -> Decimal | None:
    if value is None:
        return None
    return _decimal(value, label, minimum=minimum)


def _date(value: Any, label: str) -> date:
    text = _string(value, label)
    try:
        parsed = date.fromisoformat(text)
    except ValueError as exc:
        raise ConfigError(f"{label} must use YYYY-MM-DD.") from exc
    if parsed.isoformat() != text:
        raise ConfigError(f"{label} must use YYYY-MM-DD.")
    return parsed


def _parse_period(value: Any, label: str) -> AnalysisPeriod:
    obj = _require_object(value, label)
    _require_keys(obj, {"start", "end"}, label)
    period = AnalysisPeriod(start=_date(_required(obj, "start", label), f"{label}.start"), end=_date(_required(obj, "end", label), f"{label}.end"))
    if period.start > period.end:
        raise ConfigError(f"{label}.start must be on or before {label}.end.")
    return period


def _parse_comparison(value: Any) -> ComparisonPeriod:
    label = "comparison_period"
    obj = _require_object(value, label)
    _require_keys(obj, {"mode", "start", "end"}, label)
    mode = obj.get("mode")
    if mode == "previous_equal_period":
        if "start" in obj or "end" in obj:
            raise ConfigError("comparison_period previous_equal_period cannot include start/end.")
        return ComparisonPeriod(mode=mode)
    if mode is not None:
        raise ConfigError("comparison_period.mode must be previous_equal_period when provided.")
    if "start" not in obj or "end" not in obj:
        raise ConfigError("comparison_period requires mode or explicit start/end.")
    period = _parse_period(obj, label)
    return ComparisonPeriod(start=period.start, end=period.end)


def _parse_config(payload: Any) -> DiagnosisConfig:
    obj = _require_object(payload, "config")
    _require_keys(obj, TOP_LEVEL_KEYS, "config")

    config_version = _string(_required(obj, "config_version", "config"), "config.config_version")
    if config_version != CONFIG_VERSION:
        raise ConfigError(f"config.config_version must be {CONFIG_VERSION}.")
    analysis_id = _string(_required(obj, "analysis_id", "config"), "config.analysis_id")
    if not ANALYSIS_ID_RE.fullmatch(analysis_id):
        raise ConfigError("config.analysis_id contains unsupported characters or is too long.")
    data_classification = _string(_required(obj, "data_classification", "config"), "config.data_classification")
    if data_classification not in ALLOWED_CLASSIFICATIONS:
        raise ConfigError("config.data_classification must be simulated or desensitized in the v0.2 local scope.")
    reporting_timezone = _string(_required(obj, "reporting_timezone", "config"), "config.reporting_timezone")
    try:
        ZoneInfo(reporting_timezone)
    except ZoneInfoNotFoundError as exc:
        raise ConfigError(f"config.reporting_timezone is not an installed IANA timezone: {reporting_timezone}") from exc
    reporting_currency = _string(_required(obj, "reporting_currency", "config"), "config.reporting_currency")
    if not CURRENCY_RE.fullmatch(reporting_currency):
        raise ConfigError("config.reporting_currency must be a three-letter uppercase ISO code.")

    analysis_period = _parse_period(_required(obj, "analysis_period", "config"), "analysis_period")
    comparison_period = _parse_comparison(_required(obj, "comparison_period", "config"))
    if comparison_period.start and comparison_period.end:
        current_days = (analysis_period.end - analysis_period.start).days
        comparison_days = (comparison_period.end - comparison_period.start).days
        if current_days != comparison_days:
            raise ConfigError("comparison_period must be the same length as analysis_period.")
        if comparison_period.end >= analysis_period.start:
            raise ConfigError("comparison_period must end before analysis_period.")

    baseline_obj = _require_object(_required(obj, "baseline", "config"), "baseline")
    _require_keys(baseline_obj, {"lookback_days", "weekday_aligned"}, "baseline")
    baseline = BaselineConfig(
        lookback_days=_integer(_required(baseline_obj, "lookback_days", "baseline"), "baseline.lookback_days", minimum=1),
        weekday_aligned=_bool(_required(baseline_obj, "weekday_aligned", "baseline"), "baseline.weekday_aligned"),
    )

    attribution_obj = _require_object(_required(obj, "attribution", "config"), "attribution")
    _require_keys(attribution_obj, {"platform_settings_are_source_of_record", "click_window_days", "view_window_days", "business_ledger_model"}, "attribution")
    attribution = AttributionConfig(
        platform_settings_are_source_of_record=_bool(_required(attribution_obj, "platform_settings_are_source_of_record", "attribution"), "attribution.platform_settings_are_source_of_record"),
        click_window_days=_integer(_required(attribution_obj, "click_window_days", "attribution"), "attribution.click_window_days", minimum=0),
        view_window_days=_integer(_required(attribution_obj, "view_window_days", "attribution"), "attribution.view_window_days", minimum=0),
        business_ledger_model=_string(_required(attribution_obj, "business_ledger_model", "attribution"), "attribution.business_ledger_model"),
    )

    targets_obj = _require_object(_required(obj, "targets", "config"), "targets")
    _require_keys(targets_obj, {"target_cpa", "minimum_cm3_margin"}, "targets")
    targets = TargetConfig(
        target_cpa=_optional_decimal(targets_obj.get("target_cpa"), "targets.target_cpa", minimum=Decimal("0")),
        minimum_cm3_margin=_optional_decimal(targets_obj.get("minimum_cm3_margin"), "targets.minimum_cm3_margin"),
    )
    if targets.minimum_cm3_margin is not None and not Decimal("-1") <= targets.minimum_cm3_margin <= Decimal("1"):
        raise ConfigError("targets.minimum_cm3_margin must be between -1 and 1.")

    economics_obj = _require_object(_required(obj, "economics", "config"), "economics")
    _require_keys(economics_obj, {"tax_included_in_gross_revenue", "shipping_revenue_included", "missing_cost_policy"}, "economics")
    missing_cost_policy = _string(_required(economics_obj, "missing_cost_policy", "economics"), "economics.missing_cost_policy")
    if missing_cost_policy not in ALLOWED_MISSING_COST_POLICIES:
        raise ConfigError("economics.missing_cost_policy must be return_null.")
    economics = EconomicsConfig(
        tax_included_in_gross_revenue=_bool(_required(economics_obj, "tax_included_in_gross_revenue", "economics"), "economics.tax_included_in_gross_revenue"),
        shipping_revenue_included=_bool(_required(economics_obj, "shipping_revenue_included", "economics"), "economics.shipping_revenue_included"),
        missing_cost_policy=missing_cost_policy,
    )

    sample_threshold_profile = _string(_required(obj, "sample_threshold_profile", "config"), "config.sample_threshold_profile")
    experiment_policy = obj.get("experiment_policy")
    if experiment_policy is not None:
        experiment_policy = _require_object(experiment_policy, "experiment_policy")
        _require_keys(experiment_policy, {"paid_experiment_budget_cap"}, "experiment_policy")
        cap = experiment_policy.get("paid_experiment_budget_cap")
        if cap is not None:
            cap = _require_object(cap, "experiment_policy.paid_experiment_budget_cap")
            _require_keys(cap, {"amount", "currency"}, "experiment_policy.paid_experiment_budget_cap")
            _decimal(_required(cap, "amount", "experiment_policy.paid_experiment_budget_cap"), "experiment_policy.paid_experiment_budget_cap.amount", minimum=Decimal("0"))
            currency = _string(_required(cap, "currency", "experiment_policy.paid_experiment_budget_cap"), "experiment_policy.paid_experiment_budget_cap.currency")
            if not CURRENCY_RE.fullmatch(currency):
                raise ConfigError("experiment_policy.paid_experiment_budget_cap.currency must be a three-letter uppercase ISO code.")
    known_tracking_change = obj.get("known_tracking_change")
    if known_tracking_change is not None:
        known_tracking_change = _require_object(known_tracking_change, "known_tracking_change")
        _require_keys(known_tracking_change, {"date", "kind", "description"}, "known_tracking_change")
        change_date = _date(_required(known_tracking_change, "date", "known_tracking_change"), "known_tracking_change.date")
        kind = _string(_required(known_tracking_change, "kind", "known_tracking_change"), "known_tracking_change.kind")
        if kind not in {"event_definition", "consent"}:
            raise ConfigError("known_tracking_change.kind must be event_definition or consent.")
        known_tracking_change = {
            "date": change_date.isoformat(),
            "kind": kind,
            "description": _string(_required(known_tracking_change, "description", "known_tracking_change"), "known_tracking_change.description"),
        }
    return DiagnosisConfig(
        config_version=config_version,
        analysis_id=analysis_id,
        data_classification=data_classification,  # type: ignore[arg-type]
        reporting_timezone=reporting_timezone,
        reporting_currency=reporting_currency,
        analysis_period=analysis_period,
        comparison_period=comparison_period,
        baseline=baseline,
        attribution=attribution,
        targets=targets,
        economics=economics,
        sample_threshold_profile=sample_threshold_profile,
        experiment_policy=experiment_policy,
        known_tracking_change=known_tracking_change,
    )


def load_config(path: Path, *, today: date | None = None) -> DiagnosisConfig:
    if not path.exists() or not path.is_file():
        raise InputError(f"Config file does not exist or is not a file: {path}")
    try:
        raw = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InputError("Config file must be UTF-8 encoded.") from exc
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"Config file is not valid JSON: line {exc.lineno} column {exc.colno}.") from exc
    # Parse the timezone before applying the "completed reporting day" gate.
    # When callers do not provide a test date, use the configured reporting
    # timezone rather than the machine's local timezone.
    config = _parse_config(payload)
    effective_today = today or datetime.now(ZoneInfo(config.reporting_timezone)).date()
    if config.analysis_period.end >= effective_today:
        raise ConfigError("analysis_period must end before the current reporting date.")
    return config


def _canonical(value: Any) -> Any:
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, dict):
        return {key: _canonical(value[key]) for key in sorted(value)}
    if isinstance(value, (list, tuple)):
        return [_canonical(item) for item in value]
    return value


def canonical_config(config: DiagnosisConfig) -> dict[str, Any]:
    return _canonical(asdict(config))


def canonical_config_bytes(config: DiagnosisConfig) -> bytes:
    return json.dumps(canonical_config(config), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def config_hash(config: DiagnosisConfig) -> str:
    return hashlib.sha256(canonical_config_bytes(config)).hexdigest()
