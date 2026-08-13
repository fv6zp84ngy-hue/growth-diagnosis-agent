"""Versioned phase-5 rules; evaluators are explicit Python predicates."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class DiagnosisRule:
    rule_id: str
    version: str
    stage: str | None
    candidate_constraint: str
    constraint_domain: str
    constraint_code: str
    prerequisites: tuple[str, ...]
    supporting_template: str
    counter_template: str
    follow_up: tuple[str, ...]
    prohibited_claims: tuple[str, ...]
    evaluator: Callable[[dict[str, Any]], bool]


def _anomaly(ctx: dict[str, Any], metric: str, direction: str) -> bool:
    return any(item.get("metric_id") == metric and item.get("status") == "anomaly" and item.get("direction") == direction for item in ctx.get("anomalies", []))


def _stage(ctx: dict[str, Any], stage_id: str, status: str) -> bool:
    return any(item.get("stage_id") == stage_id and item.get("status") == status for item in ctx.get("stages", []))


def _stage_has_evidence(ctx: dict[str, Any], stage_id: str, metric_ids: set[str] | None = None) -> bool:
    for item in ctx.get("stages", []):
        if item.get("stage_id") != stage_id:
            continue
        ids = set(item.get("metric_observation_ids", [])) | set(item.get("anomaly_ids", []))
        if metric_ids is None or any(metric in str(value) for value in ids for metric in metric_ids):
            return bool(ids)
    return False


def _issue(ctx: dict[str, Any], rule_id: str, *, field: str | None = None) -> bool:
    return any(item.get("rule_id") == rule_id and (field is None or item.get("field") == field) for item in ctx.get("quality_issues", []))


def _reconciliation_signal(ctx: dict[str, Any]) -> bool:
    return bool(ctx.get("attribution_conflict"))


def _currency_signal(ctx: dict[str, Any]) -> bool:
    return bool(ctx.get("currency_boundary"))


def _economics_input_signal(ctx: dict[str, Any]) -> bool:
    return bool(ctx.get("economics_input_boundary"))


def _tracking_signal(ctx: dict[str, Any]) -> bool:
    return bool(ctx.get("tracking_boundary"))


def _commerce_not_improved(ctx: dict[str, Any]) -> bool:
    return not _stage(ctx, "commerce", "improved")


RULES: tuple[DiagnosisRule, ...] = (
    DiagnosisRule("R-DELIVERY-CPM", "0.1", "delivery", "delivery_cost_pressure", "growth_funnel", "delivery_cost_pressure", ("cpm anomaly",), "CPM anomaly with downstream evidence", "CTR or post-click evidence does not confirm delivery as the bottleneck", ("Verify auction/placement mix and reach/frequency." ,), ("CPM increase proves auction causality",), lambda c: _anomaly(c, "cpm", "up")),
    DiagnosisRule("R-ENGAGEMENT", "0.1", "engagement", "ad_message_audience_fit", "growth_funnel", "ad_message_audience_fit", ("ctr/cpc anomaly",), "CTR/CPC deterioration with stable post-click evidence", "Post-click stage is also degraded or engagement is not anomalous", ("Break down placement and creative cohort." ,), ("Creative is the proven cause",), lambda c: _anomaly(c, "link_ctr", "down") or _anomaly(c, "cpc", "up")),
    DiagnosisRule("R-LANDING", "0.2", "landing", "click_to_usable_landing_experience", "growth_funnel", "click_to_usable_landing_experience", ("click/LPV/session evidence", "landing anomaly", "no tracking hard boundary", "post-click downstream not improved"), "Clicks are stable/improving while landing/session quality falls", "Tracking or consent change remains an alternative explanation", ("Check page-load, redirect and event coverage by day." ,), ("Landing failure is proven customer behavior",), lambda c: _stage(c, "landing", "degraded") and _stage_has_evidence(c, "landing", {"click_to_lpv_rate", "lpv_to_session_rate"}) and _commerce_not_improved(c) and not _tracking_signal(c)),
    DiagnosisRule("R-COMMERCE", "0.2", "commerce", "landing_to_purchase_intent", "growth_funnel", "landing_to_purchase_intent", ("ATC/checkout/purchase-intent evidence",), "Landing is available but ATC or checkout intent falls", "Offer, inventory and tracking changes remain unresolved", ("Compare product, price, inventory and page cohorts." ,), ("Product value is proven as the cause",), lambda c: _stage(c, "commerce", "degraded") and _stage_has_evidence(c, "commerce", {"add_to_cart_rate", "checkout_start_rate", "session_purchase_cvr"})),
    DiagnosisRule("R-PAYMENT", "0.2", "payment", "payment_completion", "growth_funnel", "payment_completion", ("checkout holds", "payment success evidence"), "Checkout intent holds while payment success falls", "Provider outage, risk rules or tracking can explain the gap", ("Inspect payment error codes and method-level success." ,), ("Payment provider is proven at fault",), lambda c: _stage(c, "payment", "degraded") and _stage_has_evidence(c, "payment", {"payment_attempt_rate", "payment_success_rate"})),
    DiagnosisRule("R-REFUND", "0.1", "refund_fulfillment", "order_quality_after_acquisition", "growth_funnel", "order_quality_after_acquisition", ("refund anomaly",), "Orders grow while refund or fulfillment economics deteriorate", "Mix and refund timing may explain part of the change", ("Join refund reason, SKU and fulfillment cohort." ,), ("Acquisition growth is healthy growth",), lambda c: _stage(c, "refund_fulfillment", "degraded")),
    DiagnosisRule("R-ECONOMICS", "0.2", "economics", "platform_efficiency_vs_cm3", "growth_funnel", "platform_efficiency_vs_cm3", ("CM3/refund/cost/net revenue evidence complete",), "Platform efficiency improves while CM3 deteriorates", "Currency, cost completeness and mix may limit comparability", ("Reconcile platform ledger to realized margin components." ,), ("Platform ROAS justifies budget scale",), lambda c: _stage(c, "economics", "degraded") and not _economics_input_signal(c) and not _currency_signal(c)),
    DiagnosisRule("R-ATTRIBUTION", "0.2", None, "attribution_vs_business_reconciliation", "reconciliation", "attribution_conflict", ("platform/business variance", "join coverage", "attribution window context"), "Platform attribution and realized business outcomes diverge", "Join coverage and attribution windows may be incomplete", ("Review attribution settings and comparable subset coverage." ,), ("Any platform is fraudulent or wrong",), _reconciliation_signal),
    DiagnosisRule("R-TRACKING-QUALITY", "0.1", None, "tracking_quality", "data_quality", "tracking_quality", ("event/consent definition changed",), "Event definition or consent coverage changed; behavior interpretation is provisional", "A clean event contract supports behavior interpretation", ("Reconcile event names, consent coverage and deployment time." ,), ("Event decline proves customer behavior",), _tracking_signal),
    DiagnosisRule("R-CURRENCY-RECONCILIATION", "0.1", None, "currency_reconciliation", "reconciliation", "currency_reconciliation", ("cross-source currencies not comparable",), "Cross-source currencies cannot be reconciled without an explicit FX input", "A single reporting currency and FX date are available", ("Provide approved FX rates and rerun reconciliation." ,), ("Automatic or guessed FX is safe",), _currency_signal),
    DiagnosisRule("R-ECONOMICS-INPUT-GAP", "0.1", None, "missing_cogs", "economics_input", "missing_cogs", ("required cost field missing",), "COGS is missing; CM3 and margin-based budget decisions are disabled", "All required cost fields are present", ("Collect COGS before making margin or budget decisions." ,), ("Missing COGS equals zero cost",), _economics_input_signal),
    DiagnosisRule("R-DATA", "0.2", None, "decision_evidence_completeness", "data_quality", "decision_evidence_completeness", ("quality blocker or critical decision unknown" ,), "Critical data quality issue blocks a reliable decision", "Optional unknowns do not block a narrower observation", ("Collect the missing field or fix the quality issue." ,), ("Missing data equals zero cost or zero impact",), lambda c: bool(c.get("quality_blocked")) or bool(c.get("critical_unknowns")) or bool(c.get("decision_limited_unknowns"))),
)


def evaluate_rules(context: dict[str, Any]) -> list[dict[str, Any]]:
    results = []
    for rule in RULES:
        matched = bool(rule.evaluator(context))
        results.append({"rule_id": rule.rule_id, "version": rule.version, "stage": rule.stage, "funnel_stage": rule.stage, "constraint_domain": rule.constraint_domain, "constraint_code": rule.constraint_code, "matched": matched, "prerequisites": list(rule.prerequisites), "candidate_constraint": rule.candidate_constraint, "supporting_evidence_template": rule.supporting_template, "counter_evidence_template": rule.counter_template, "required_follow_up": list(rule.follow_up), "prohibited_claims": list(rule.prohibited_claims), "unmet_conditions": [] if matched else list(rule.prerequisites)})
    return results
