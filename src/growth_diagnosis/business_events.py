"""Business-event context; events are context and never automatic exclusions."""

from __future__ import annotations

from typing import Any


def build_business_event_context(*, quality: dict[str, Any], config: Any) -> dict[str, Any]:
    issues = quality.get("issues", []) if isinstance(quality, dict) else []
    tracking = [issue for issue in issues if "TRACK" in str(issue.get("rule_id", "")).upper() or "ATTRIBUT" in str(issue.get("rule_id", "")).upper()]
    contextual = tracking or [issue for issue in issues if "reconciliation" in issue.get("affected_capabilities", [])]
    declared_change = getattr(config, "known_tracking_change", None)
    events = [{"event_type": "tracking_change", **declared_change}] if declared_change else []
    return {"context_version": "0.1", "status": "provisional" if contextual or events else "unknown", "tracking_context": contextual, "events": events, "unknowns": [] if tracking or events else ["No explicit business-event annotation was supplied; quality context is provisional and no dates were automatically removed."], "analysis_period": {"start": config.analysis_period.start.isoformat(), "end": config.analysis_period.end.isoformat()}}
