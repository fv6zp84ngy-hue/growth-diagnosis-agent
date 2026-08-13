"""Frozen phase-0 configuration data models."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Literal


DataClassification = Literal["simulated", "desensitized"]


class DiagnosisStatus(str, Enum):
    """Status of the deterministic diagnosis, never a funnel stage."""

    STABLE = "stable"
    PROVISIONAL = "provisional"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


class ConstraintDomain(str, Enum):
    """Domain that owns a constraint; keeps non-funnel limits explicit."""

    GROWTH_FUNNEL = "growth_funnel"
    DATA_QUALITY = "data_quality"
    RECONCILIATION = "reconciliation"
    ECONOMICS_INPUT = "economics_input"


class FunnelStage(Enum):
    """The only values allowed in the seven-stage funnel field."""

    DELIVERY = "delivery"
    ENGAGEMENT = "engagement"
    LANDING = "landing"
    COMMERCE = "commerce"
    PAYMENT = "payment"
    REFUND_FULFILLMENT = "refund_fulfillment"
    ECONOMICS = "economics"
    NULL = None


DIAGNOSIS_STATUS_VALUES = tuple(item.value for item in DiagnosisStatus)
CONSTRAINT_DOMAIN_VALUES = tuple(item.value for item in ConstraintDomain)
FUNNEL_STAGE_VALUES = tuple(item.value for item in FunnelStage)


@dataclass(frozen=True)
class AnalysisPeriod:
    start: date
    end: date


@dataclass(frozen=True)
class ComparisonPeriod:
    mode: Literal["previous_equal_period"] | None = None
    start: date | None = None
    end: date | None = None


@dataclass(frozen=True)
class BaselineConfig:
    lookback_days: int
    weekday_aligned: bool


@dataclass(frozen=True)
class AttributionConfig:
    platform_settings_are_source_of_record: bool
    click_window_days: int
    view_window_days: int
    business_ledger_model: str


@dataclass(frozen=True)
class TargetConfig:
    target_cpa: Decimal | None
    minimum_cm3_margin: Decimal | None


@dataclass(frozen=True)
class EconomicsConfig:
    tax_included_in_gross_revenue: bool
    shipping_revenue_included: bool
    missing_cost_policy: Literal["return_null"]


@dataclass(frozen=True)
class DiagnosisConfig:
    config_version: str
    analysis_id: str
    data_classification: DataClassification
    reporting_timezone: str
    reporting_currency: str
    analysis_period: AnalysisPeriod
    comparison_period: ComparisonPeriod
    baseline: BaselineConfig
    attribution: AttributionConfig
    targets: TargetConfig
    economics: EconomicsConfig
    sample_threshold_profile: str
    experiment_policy: dict[str, object] | None = None
    known_tracking_change: dict[str, str] | None = None
