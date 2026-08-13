"""Evidence registry and deterministic confidence calculation for phase 5."""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any


@dataclass(frozen=True)
class EvidenceItem:
    evidence_id: str
    claim_type: str
    quality_grade: str
    observation: str
    supports_candidate_ids: tuple[str, ...]
    strength: int
    dependency_group: str
    lineage: tuple[dict[str, Any], ...]
    source_freshness: str

    def payload(self) -> dict[str, Any]:
        return asdict(self)


def _grade_score(grade: str) -> int:
    return {"A": 100, "B": 80, "C": 60, "D": 30, "E": 0}.get(grade, 0)


def confidence_for_evidence(items: list[EvidenceItem]) -> dict[str, Any]:
    if not items:
        return {"source_quality": 0, "direct_observability": 0, "triangulation": 0, "data_completeness": 0, "recency": 0, "dependency_penalty": 0, "total": 0, "level": "unsupported", "formula_version": "0.1"}
    source_quality = sum(_grade_score(item.quality_grade) for item in items) / len(items)
    direct = sum(100 if item.claim_type in {"observed", "derived"} else 40 for item in items) / len(items)
    groups = {item.dependency_group for item in items}
    triangulation = min(100, 50 + 25 * max(0, len(groups) - 1))
    completeness = sum(max(0, min(100, item.strength)) for item in items) / len(items)
    recency = sum(100 if item.source_freshness in {"current_period", "comparison_period", "baseline_28d"} else 50 for item in items) / len(items)
    dependency_penalty = min(20, max(0, len(items) - len(groups)) * 5)
    total = max(0, min(100, round(0.30 * source_quality + 0.25 * direct + 0.20 * triangulation + 0.15 * completeness + 0.10 * recency - dependency_penalty, 2)))
    level = "high" if total >= 85 else "fairly_strong" if total >= 70 else "moderate" if total >= 50 else "weak" if total >= 30 else "unsupported"
    return {"source_quality": round(source_quality, 2), "direct_observability": round(direct, 2), "triangulation": round(triangulation, 2), "data_completeness": round(completeness, 2), "recency": round(recency, 2), "dependency_penalty": dependency_penalty, "total": total, "level": level, "formula_version": "0.1"}


def evidence_payload(items: list[EvidenceItem]) -> list[dict[str, Any]]:
    return [item.payload() for item in sorted(items, key=lambda value: value.evidence_id)]
