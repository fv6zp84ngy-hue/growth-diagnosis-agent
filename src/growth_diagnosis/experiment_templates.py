"""Small, reviewable experiment templates for phase 5."""

from __future__ import annotations

from typing import Any


def templates_for_constraint(constraint: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not constraint:
        return [
            {"experiment_id": "EXP-001", "experiment_type": "information_acquisition", "action": "验证稳定期基线与漏斗口径", "primary_metric": "cm3", "template_rank": 1},
            {"experiment_id": "EXP-002", "experiment_type": "information_acquisition", "action": "验证素材与落地页组合的可重复性", "primary_metric": "session_purchase_cvr", "template_rank": 2},
            {"experiment_id": "EXP-003", "experiment_type": "information_acquisition", "action": "验证付款与履约护栏", "primary_metric": "payment_success_rate", "template_rank": 3},
        ]
    stage = constraint.get("stage")
    if stage == "landing":
        return [
            {"experiment_id": "EXP-LANDING-001", "experiment_type": "diagnostic", "action": "按设备与页面版本检查 redirect、load 与 LPV 事件覆盖", "primary_metric": "click_to_lpv_rate", "template_rank": 1},
            {"experiment_id": "EXP-LANDING-002", "experiment_type": "controlled_page_test", "action": "对照现有页面与修复加载/跳转版本", "primary_metric": "click_to_lpv_rate", "template_rank": 2},
            {"experiment_id": "EXP-LANDING-003", "experiment_type": "mechanism_validation", "action": "验证 LPV、session 与 purchase event 的连续覆盖", "primary_metric": "lpv_to_session_rate", "template_rank": 3},
        ]
    if stage == "commerce":
        return [
            {"experiment_id": "EXP-COMMERCE-001", "experiment_type": "diagnostic", "action": "核对商品、价格、库存与购买意图事件", "primary_metric": "add_to_cart_rate", "template_rank": 1},
            {"experiment_id": "EXP-COMMERCE-002", "experiment_type": "controlled_page_test", "action": "测试商品价值证明/价格信息的单变量页面版本", "primary_metric": "add_to_cart_rate", "template_rank": 2},
            {"experiment_id": "EXP-COMMERCE-003", "experiment_type": "mechanism_validation", "action": "验证 checkout intent 到 purchase intent 的机制链路", "primary_metric": "session_purchase_cvr", "template_rank": 3},
        ]
    if stage == "payment":
        return [
            {"experiment_id": "EXP-PAYMENT-001", "experiment_type": "diagnostic", "action": "按支付方式与错误码检查 payment success 流程", "primary_metric": "payment_success_rate", "template_rank": 1},
            {"experiment_id": "EXP-PAYMENT-002", "experiment_type": "controlled_flow_test", "action": "对照现有支付方式与修复后的支付路径", "primary_metric": "payment_success_rate", "template_rank": 2},
            {"experiment_id": "EXP-PAYMENT-003", "experiment_type": "mechanism_validation", "action": "验证 checkout、attempt、success 的事件连续性", "primary_metric": "payment_attempt_rate", "template_rank": 3},
        ]
    if stage == "refund_fulfillment":
        return [
            {"experiment_id": "EXP-REFUND-001", "experiment_type": "diagnostic", "action": "按 SKU/履约批次核对退款与履约成本差异", "primary_metric": "refund_rate_value", "template_rank": 1},
            {"experiment_id": "EXP-REFUND-002", "experiment_type": "cohort_test", "action": "对照高退款批次与标准履约批次", "primary_metric": "refund_rate_value", "template_rank": 2},
            {"experiment_id": "EXP-REFUND-003", "experiment_type": "mechanism_validation", "action": "验证退款原因到 CM3 侵蚀的机制链路", "primary_metric": "cm3", "template_rank": 3},
        ]
    if stage == "economics":
        return [
            {"experiment_id": "EXP-ECONOMICS-001", "experiment_type": "diagnostic", "action": "按平台账本与订单 CM3 对账后确认利润变化", "primary_metric": "cm3", "template_rank": 1},
            {"experiment_id": "EXP-ECONOMICS-002", "experiment_type": "controlled_offer_test", "action": "在固定预算上限内测试折扣/成本 mix", "primary_metric": "cm3", "template_rank": 2},
            {"experiment_id": "EXP-ECONOMICS-003", "experiment_type": "mechanism_validation", "action": "验证退款、COGS、履约成本对 CM3 的贡献", "primary_metric": "cm3_margin", "template_rank": 3},
        ]
    if constraint.get("constraint_domain") in {"reconciliation", "data_quality", "economics_input"}:
        return [
            {"experiment_id": "EXP-DIAGNOSTIC-001", "experiment_type": "diagnostic", "action": "补齐边界所需字段并复跑对账", "primary_metric": "reconciliation_confidence", "template_rank": 1},
            {"experiment_id": "EXP-DIAGNOSTIC-002", "experiment_type": "controlled_validation", "action": "对照修复前后的数据口径与决策输出", "primary_metric": "data_completeness", "template_rank": 2},
            {"experiment_id": "EXP-DIAGNOSTIC-003", "experiment_type": "mechanism_validation", "action": "验证边界解除后关键指标是否可解释", "primary_metric": "reconciliation_confidence", "template_rank": 3},
        ]
    return [{"experiment_id": "EXP-DIAGNOSTIC-001", "experiment_type": "diagnostic", "action": "补充分层数据以验证候选约束", "primary_metric": "reconciliation_confidence"}]
