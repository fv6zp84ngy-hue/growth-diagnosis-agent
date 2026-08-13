"""Versioned sample and magnitude thresholds for phase 4."""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace


@dataclass(frozen=True)
class ThresholdProfile:
    profile_id: str
    minimum_denominator: int
    minimum_numerator: int
    minimum_relative_change: float
    robust_z_threshold: float
    wilson_confidence: float


DTC_DEFAULT_V1 = ThresholdProfile("dtc_default_v1", 20, 10, 0.20, 3.0, 0.95)


def load_threshold_profile(profile_id: str) -> ThresholdProfile:
    # ``mvp_default`` was used by the pre-phase-4 fixtures. Keep it as a
    # read-only alias; the actual threshold contract remains versioned as
    # dtc_default_v1 and cannot be overridden field-by-field.
    if profile_id == "mvp_default":
        return replace(DTC_DEFAULT_V1, profile_id="dtc_default_v1")
    if profile_id != DTC_DEFAULT_V1.profile_id:
        raise ValueError(f"Unknown threshold profile: {profile_id}")
    return DTC_DEFAULT_V1


def threshold_payload(profile: ThresholdProfile = DTC_DEFAULT_V1) -> dict[str, object]:
    return {"threshold_version": "0.1", "profile": asdict(profile)}
