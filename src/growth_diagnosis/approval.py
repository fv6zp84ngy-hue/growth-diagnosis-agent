"""Local-only approval state transition with fingerprint expiry."""

from __future__ import annotations

import copy
from datetime import datetime, timezone
from typing import Any


ALLOWED = {"approved", "rejected", "needs_evidence"}


def apply_approval(report: dict[str, Any], *, experiment_id: str, decision: str, reviewer: str, note: str) -> dict[str, Any]:
    if decision not in ALLOWED:
        raise ValueError(f"Unsupported approval decision: {decision}")
    result = copy.deepcopy(report)
    checkpoint = result.setdefault("human_approval_checkpoint", {"status": "pending_review", "experiments": []})
    current_fingerprint = result.get("deterministic_fingerprint")
    if checkpoint.get("report_fingerprint") not in {None, current_fingerprint}:
        checkpoint["status"] = "expired"
        timestamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        checkpoint["expired_at"] = timestamp
        checkpoint["expired_report_fingerprint"] = current_fingerprint
        checkpoint["last_review"] = {"status": "expired", "report_fingerprint": current_fingerprint, "reviewer": reviewer, "note": note, "timestamp": timestamp}
        result.setdefault("audit_log", []).append({"event": "approval_expired", "experiment_id": experiment_id, "report_fingerprint": current_fingerprint, "reviewer": reviewer, "note": note, "timestamp": timestamp})
        return result
    matched = False
    for item in checkpoint.setdefault("experiments", []):
        if item.get("experiment_id") == experiment_id:
            item["status"] = decision
            item["reviewer"] = reviewer
            item["note"] = note
            item["timestamp"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
            item["report_fingerprint"] = current_fingerprint
            matched = True
    if not matched:
        raise ValueError(f"Experiment not found: {experiment_id}")
    statuses = [item.get("status") for item in checkpoint.get("experiments", [])]
    checkpoint["status"] = "approved" if statuses and all(value == "approved" for value in statuses) else decision
    checkpoint["report_fingerprint"] = current_fingerprint
    checkpoint["last_review"] = {"status": decision, "experiment_id": experiment_id, "report_fingerprint": current_fingerprint, "reviewer": reviewer, "note": note, "timestamp": next(item["timestamp"] for item in checkpoint["experiments"] if item.get("experiment_id") == experiment_id)}
    return result
