"""Safe single-file HTML renderer for the canonical report."""

from __future__ import annotations

import html
import json
from typing import Any


CSS = """
:root{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:#1f2937;background:#f5f7fa}
body{margin:0;padding:24px;line-height:1.5}main{max-width:1100px;margin:auto;background:#fff;padding:28px;border-radius:16px;box-shadow:0 4px 18px #0001}
h1{margin:0 0 6px;font-size:28px}h2{margin-top:30px;border-bottom:2px solid #e5e7eb;padding-bottom:8px;font-size:19px}
.meta{color:#4b5563;font-size:13px}.badge{display:inline-block;border:1px solid #cbd5e1;border-radius:999px;padding:2px 9px;margin:2px;font-size:12px}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{border:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top;overflow-wrap:anywhere}th{background:#f1f5f9}
.warning{background:#fff7ed;border-left:4px solid #f97316;padding:10px}.unknown{color:#92400e}.muted{color:#64748b}
.cards{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px}.card{border:1px solid #e2e8f0;border-radius:10px;padding:12px;background:#f8fafc}.card strong{display:block;font-size:19px}.funnel-svg{width:100%;height:auto;max-height:180px}.compact td,.compact th{padding:5px;font-size:12px}.page-break{break-before:page}
@media(max-width:700px){body{padding:10px}main{padding:16px}.cards{grid-template-columns:repeat(2,minmax(0,1fr))}table{display:block;overflow-x:auto;white-space:normal}.funnel-svg{min-width:520px}}
@media print{body{background:#fff;padding:0}main{box-shadow:none;padding:0;max-width:none}h2{break-after:avoid}table{font-size:10px}}
"""


def _text(value: Any) -> str:
    if value is None:
        return "不可计算（null）"
    if isinstance(value, (dict, list)):
        return html.escape(json.dumps(value, ensure_ascii=False, sort_keys=True, default=str))
    return html.escape(str(value))


def _table(rows: list[dict[str, Any]], columns: list[str]) -> str:
    if not rows:
        return '<p class="muted">暂无可用记录。</p>'
    head = "".join(f"<th>{_text(column)}</th>" for column in columns)
    body = "".join("<tr>" + "".join(f"<td>{_text(row.get(column))}</td>" for column in columns) + "</tr>" for row in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _cards(report: dict[str, Any]) -> str:
    periods = report.get("metric_reconciliation", {}).get("periods", {})
    current = periods.get("current", {})
    subset = current.get("comparable_subset", {})
    confidence = current.get("reconciliation_confidence", {})
    cards = [("对账可比", subset.get("is_comparable")), ("Join coverage", subset.get("join_coverage")), ("对账置信度", confidence.get("total")), ("CM3", report.get("budget_margin_impact", {}).get("status"))]
    return '<div class="cards">' + ''.join(f'<div class="card"><span class="muted">{_text(label)}</span><strong>{_text(value)}</strong></div>' for label, value in cards) + '</div>'


def _funnel_svg(rows: list[dict[str, Any]]) -> str:
    colors = {"degraded": "#fdba74", "improved": "#86efac", "unknown": "#cbd5e1", "stable_observation": "#bfdbfe"}
    shapes = []
    for index, row in enumerate(rows):
        width = max(90, 500 - index * 52)
        x = (560 - width) / 2
        y = 8 + index * 22
        label = html.escape(str(row.get("stage_id", "")))
        shapes.append(f'<polygon points="{x},{y} {x+width},{y} {x+width-18},{y+18} {x+18},{y+18}" fill="{colors.get(row.get("status"), "#e2e8f0")}"/><text x="280" y="{y+14}" text-anchor="middle" font-size="11" fill="#1f2937">{label} · {html.escape(str(row.get("status", "")))}</text>')
    return f'<svg class="funnel-svg" viewBox="0 0 560 170" role="img" aria-label="七段漏斗">{"".join(shapes)}</svg>'


def _experiment_rows(experiments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"experiment_id": item.get("experiment_id"), "action": item.get("action"), "priority_score": item.get("priority_score"), "score_breakdown": ", ".join(f"{key}={value}" for key, value in (item.get("score_breakdown") or {}).items()), "budget_cap": (item.get("budget_cap") or {}).get("mode"), "execution_allowed": item.get("execution_allowed")} for item in experiments]


def _waterfall_rows(waterfall: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"component": item.get("label", item.get("component")), "current": item.get("current"), "comparison": item.get("comparison"), "delta": item.get("delta")} for item in waterfall.get("waterfall", [])]


def render_html(report: dict[str, Any]) -> str:
    disclosure = report.get("data_disclosure", {})
    executive = report.get("executive_diagnosis", {})
    sections = [f"<section><h2>Executive diagnosis</h2>{_cards(report)}<div class=\"warning\">{_text(executive.get('summary'))}</div><p>状态：{_text(executive.get('status'))}；第一动作：{_text(executive.get('first_action'))}</p></section>"]
    sections.append(f"<section><h2>Metric reconciliation</h2>{_table([{'scope': key, 'is_comparable': value.get('comparable_subset', {}).get('is_comparable'), 'conversion_variance': value.get('comparable_subset', {}).get('conversion_variance'), 'revenue_variance': value.get('comparable_subset', {}).get('revenue_variance'), 'confidence': value.get('reconciliation_confidence', {}).get('total')} for key, value in report.get('metric_reconciliation', {}).get('periods', {}).items()], ['scope','is_comparable','conversion_variance','revenue_variance','confidence'])}</section>")
    funnel = report.get('funnel_decomposition', [])
    sections.append(f"<section><h2>Funnel decomposition</h2>{_funnel_svg(funnel)}{_table(funnel, ['stage_id','status','primary_metric_ids','unknowns'])}</section>")
    sections.append(f"<section><h2>CM3 waterfall</h2><p class=\"muted\">状态：{_text(report.get('cm3_waterfall', {}).get('status'))}；CM3 变化：{_text(report.get('cm3_waterfall', {}).get('cm3_delta'))}</p>{_table(_waterfall_rows(report.get('cm3_waterfall', {})), ['component','current','comparison','delta'])}</section>")
    primary = report.get("primary_growth_constraint")
    sections.append(f"<section><h2>Primary growth constraint</h2>{_table([primary] if primary else [], ['constraint_id','candidate_constraint','status','score','stage'])}</section>")
    evidence = report.get("evidence_and_confidence", {})
    sections.append(f"<section><h2>Evidence and confidence</h2>{_table(evidence.get('items', []), ['evidence_id','claim_type','quality_grade','observation','dependency_group'])}</section>")
    sections.append(f"<section><h2>Ranked hypotheses</h2>{_table(report.get('ranked_hypotheses', []), ['hypothesis_id','statement','confidence','evidence_ids','disconfirmation_condition'])}</section>")
    sections.append(f"<section><h2>Recommended experiments</h2>{_table(_experiment_rows(report.get('recommended_experiments', [])), ['experiment_id','action','priority_score','score_breakdown','budget_cap','execution_allowed'])}</section>")
    impact = report.get('budget_margin_impact', {})
    impact_rows = [{"status": item.get("status"), "missing_variables": ", ".join(item.get("missing_variables", [])), "reason": item.get("reason"), "no_uplift_claim": item.get("no_uplift_claim")} for item in impact.get("scenarios", [])]
    sections.append(f"<section><h2>Budget / margin impact</h2>{_table(impact_rows, ['status','missing_variables','reason','no_uplift_claim'])}</section>")
    sections.append(f"<section><h2>What not to do</h2><ul>{''.join(f'<li>{_text(item)}</li>' for item in report.get('what_not_to_do', []))}</ul></section>")
    approval = report.get("human_approval_checkpoint", {})
    review = approval.get("last_review") or {}
    review_html = f"<p class=\"muted\">最近审批：{_text(review)}</p>" if review else ""
    sections.append(f"<section><h2>Human approval checkpoint</h2><p class=\"badge\">{_text(approval.get('status'))}</p>{review_html}{_table(approval.get('experiments', []), ['experiment_id','status','reviewer','note','report_fingerprint','timestamp'])}</section>")
    unknowns = report.get("unknowns", [])
    unknown_html = '<div class="warning"><strong>Unknowns / blockers：</strong>' + _text(unknowns) + '</div>' if unknowns else ''
    return f"<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>{_text(report.get('analysis_id'))} Growth Diagnosis</title><style>{CSS}</style></head><body><main><h1>Growth Diagnosis Report</h1><p class=\"meta\">分析 ID：{_text(report.get('analysis_id'))} · 报告状态：<span class=\"badge\">{_text(report.get('report_status'))}</span> · 数据：<span class=\"badge\">{_text(disclosure.get('classification'))}</span> · 币种：{_text(disclosure.get('reporting_currency'))}</p>{unknown_html}{''.join(sections)}<p class=\"meta\">Input fingerprint：{_text(report.get('input_fingerprint'))} · Analysis fingerprint：{_text(report.get('analysis_fingerprint'))} · Interpretation fingerprint：{_text(report.get('interpretation_fingerprint'))}</p></main></body></html>"
