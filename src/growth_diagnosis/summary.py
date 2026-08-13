"""Deterministic Chinese executive summary."""

from __future__ import annotations

from typing import Any


def render_summary(report: dict[str, Any]) -> str:
    executive = report.get("executive_diagnosis", {})
    primary = report.get("primary_growth_constraint")
    quality = report.get("data_quality", {})
    approval = report.get("human_approval_checkpoint", {})
    lines = [f"# Growth Diagnosis 摘要：{report.get('analysis_id')}", "", f"- 数据分类：{report.get('data_disclosure', {}).get('classification')}", f"- 诊断状态：{executive.get('status')}", f"- 主要约束：{primary.get('candidate_constraint') if primary else '当前证据不足'}", f"- 第一动作：{executive.get('first_action')}", f"- 质量状态：{quality.get('analysis_status')}", f"- 人工审批：{approval.get('status')}", "", executive.get("summary", "")]
    unknowns = report.get("unknowns", [])
    if unknowns:
        lines.extend(["", "## Unknowns / blockers", "", *[f"- {item}" for item in unknowns]])
    lines.extend(["", "## 边界", "", "本摘要只描述程序计算的事实与受约束解释；未经人工审批不会执行预算或平台动作。"])
    return "\n".join(lines) + "\n"
