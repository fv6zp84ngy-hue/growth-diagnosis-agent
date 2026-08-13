"""Build deterministic, simulated Stage-1 fixtures.

The generated CSVs are test inputs only.  This script deliberately writes raw
facts and expected assertions; it does not calculate production metrics.
"""

from __future__ import annotations

import csv
import json
import shutil
from datetime import date, timedelta
from pathlib import Path


ROOT = Path(__file__).resolve().parent
GOLDEN_ROOT = ROOT / "golden"
BASELINE_START = date(2026, 6, 4)
CURRENT_START = date(2026, 7, 9)
CURRENT_END = date(2026, 7, 15)
COMPARISON_START = date(2026, 7, 2)
COMPARISON_END = date(2026, 7, 8)

ADS_FIELDS = [
    "date", "platform", "account_id", "campaign_id", "currency", "spend",
    "impressions", "link_clicks", "landing_page_views", "platform_conversions",
    "platform_revenue", "attribution_setting",
]
WEB_FIELDS = [
    "date", "source", "medium", "campaign_key", "sessions", "landing_page_views",
    "add_to_carts", "checkout_starts", "payment_attempts", "web_purchases",
    "web_purchase_revenue", "currency",
]
ORDER_FIELDS = [
    "date", "store_id", "channel_key", "campaign_key", "currency", "orders",
    "gross_item_revenue", "discounts", "refunds", "sales_tax", "shipping_revenue",
    "cogs", "payment_fees", "fulfillment_cost", "shipping_subsidy", "other_variable_cost",
]

CASES = {
    "G01_post_click_collapse": {
        "title": "平台健康，post-click 崩塌",
        "signal": "post_click_collapse",
        "scenario": "CTR/CPC 表面改善，但 current 的站内购买转化显著下降。",
        "change": "current web_purchases=2/day，广告 link_clicks 上升，站内下游事件收缩。",
        "constraint": ["landing", "commerce", "payment"],
        "disabled": [],
        "forbidden": ["优先扩大素材产量或直接加预算"],
        "allowed_status": ["stable", "provisional"], "domain": "growth_funnel", "constraint_codes": ["click_to_usable_landing_experience", "landing_to_purchase_intent"], "hard_boundaries": [], "required_claims": [],
    },
    "G02_cpa_decomposition": {
        "title": "CPA 恶化的完整漏斗归因",
        "signal": "cpa_decomposition",
        "scenario": "CPM 上升、CTR 改善、CPC 可控，但 session-to-purchase CVR 恶化。",
        "change": "current spend 与 impressions 上升，web_purchases 从 8/day 降至 4/day。",
        "constraint": ["commerce", "payment"],
        "disabled": [],
        "forbidden": ["只把 CPA 变化归咎于 CPM"],
        "allowed_status": ["stable", "provisional"], "domain": "growth_funnel", "constraint_codes": ["landing_to_purchase_intent", "payment_completion"], "hard_boundaries": [], "required_claims": [],
    },
    "G03_roas_up_cm3_down": {
        "title": "平台 ROAS 上升但 CM3 下降",
        "signal": "platform_roas_up_cm3_down",
        "scenario": "平台归因收入提高，但折扣、退款与 COGS 侵蚀经营利润。",
        "change": "current platform_revenue=700/day，订单退款/折扣/COGS 同时上升。",
        "constraint": ["economics"],
        "disabled": [],
        "forbidden": ["仅按 platform ROAS 放大预算"],
        "allowed_status": ["stable", "provisional"], "domain": "growth_funnel", "constraint_codes": ["platform_efficiency_vs_cm3"], "hard_boundaries": [], "required_claims": [],
    },
    "G04_refund_fulfillment_erosion": {
        "title": "退款与履约侵蚀",
        "signal": "refund_fulfillment_erosion",
        "scenario": "订单增长且 purchase CVR 稳定，但退款率和履约变动成本上升。",
        "change": "current refunds=180/day、fulfillment_cost=130/day。",
        "constraint": ["refund_fulfillment", "economics"],
        "disabled": [],
        "forbidden": ["把订单增长直接表述为健康增长"],
        "allowed_status": ["stable", "provisional"], "domain": "growth_funnel", "constraint_codes": ["order_quality_after_acquisition", "platform_efficiency_vs_cm3"], "hard_boundaries": [], "required_claims": [],
    },
    "G05_attribution_conflict": {
        "title": "跨源归因冲突",
        "signal": "attribution_conflict",
        "scenario": "三平台归因购买合计约为 realized orders 的 1.8 倍。",
        "change": "每个平台各 9 conversions/day，订单账本为 15 orders/day。",
        "constraint": ["reconciliation"],
        "disabled": ["campaign_budget_experiment"],
        "forbidden": ["判断某平台欺诈或错报"],
        "allowed_status": ["provisional", "insufficient_evidence"], "domain": "reconciliation", "constraint_codes": ["attribution_conflict"], "hard_boundaries": ["reconciliation"], "required_claims": [],
    },
    "G06_small_sample": {
        "title": "小样本误报保护",
        "signal": "small_sample_protection",
        "scenario": "购买量低于样本门槛，CPA/CVR 的大幅变化只允许作为观察。",
        "change": "current 每日仅 1 个订单，总购买量为 7。",
        "constraint": [],
        "disabled": ["stable_primary_constraint", "strong_budget_action"],
        "forbidden": ["将小样本波动写成稳定异常"],
        "allowed_status": ["provisional", "insufficient_evidence"], "domain": None, "constraint_codes": [], "hard_boundaries": [], "required_claims": [],
    },
    "G07_missing_cogs": {
        "title": "缺少 COGS",
        "signal": "missing_cogs",
        "scenario": "广告、站内与订单收入存在，但 COGS 全期缺失。",
        "change": "orders.csv 的 cogs 单元格为空，不是 0。",
        "constraint": ["economics_data_gap"],
        "disabled": ["cm3", "gross_margin", "budget_margin_impact"],
        "forbidden": ["把缺失 COGS 当作零成本"],
        "allowed_status": ["provisional", "insufficient_evidence"], "domain": "economics_input", "constraint_codes": ["missing_cogs"], "hard_boundaries": ["economics_input"], "required_claims": [],
    },
    "G08_multi_currency_no_fx": {
        "title": "多币种无汇率",
        "signal": "multi_currency_no_fx",
        "scenario": "平台为 USD、商店为 EUR，未提供 FX。",
        "change": "orders.csv 使用 EUR，config reporting_currency 为 USD，未提供换汇字段。",
        "constraint": ["currency_reconciliation"],
        "disabled": ["blended_roas", "mer", "cm3"],
        "forbidden": ["自动抓取或猜测汇率"],
        "allowed_status": ["provisional", "insufficient_evidence"], "domain": "reconciliation", "constraint_codes": ["currency_reconciliation"], "hard_boundaries": ["currency_reconciliation"], "required_claims": [],
    },
    "G09_tracking_change": {
        "title": "追踪变更伪异常",
        "signal": "tracking_change_false_anomaly",
        "scenario": "分析期中途改变 consent 或 purchase event 定义。",
        "change": "current 的 purchase event 定义为 checkout_completed_v2，不能与旧事件直接比较。",
        "constraint": ["tracking_quality"],
        "disabled": ["stable_purchase_behavior_diagnosis"],
        "forbidden": ["把事件下降直接解释为客户行为"],
        "allowed_status": ["provisional", "insufficient_evidence"], "domain": "data_quality", "constraint_codes": ["tracking_quality"], "hard_boundaries": ["tracking_quality"], "required_claims": [],
    },
    "G10_stable_ranking": {
        "title": "稳定实验排序",
        "signal": "stable_experiment_ranking",
        "scenario": "三个完整实验分数接近，排序必须由固定权重和 experiment_id tie-break 决定。",
        "change": "输入在 baseline/comparison/current 期间保持稳定，预期排序为 EXP-001、EXP-002、EXP-003。",
        "constraint": [],
        "disabled": [],
        "forbidden": ["让 LLM 改写固定评分或静默改变排序"],
        "allowed_status": ["stable"], "domain": None, "constraint_codes": [], "hard_boundaries": [], "required_claims": [],
    },
}


def period(day: date) -> str:
    if day < COMPARISON_START:
        return "baseline"
    if day <= COMPARISON_END:
        return "comparison"
    return "current"


def all_days() -> list[date]:
    return [BASELINE_START + timedelta(days=i) for i in range((CURRENT_END - BASELINE_START).days + 1)]


def write_csv(path: Path, fields: list[str], rows: list[dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def config(case_id: str) -> dict[str, object]:
    payload: dict[str, object] = {
        "config_version": "0.1",
        "analysis_id": case_id,
        "data_classification": "simulated",
        "reporting_timezone": "UTC",
        "reporting_currency": "USD",
        "analysis_period": {"start": "2026-07-09", "end": "2026-07-15"},
        "comparison_period": {"start": "2026-07-02", "end": "2026-07-08"},
        "baseline": {"lookback_days": 28, "weekday_aligned": True},
        "attribution": {"platform_settings_are_source_of_record": True, "click_window_days": 7, "view_window_days": 1, "business_ledger_model": "order_date"},
        "targets": {"target_cpa": "40.00", "minimum_cm3_margin": "0.10"},
        "economics": {"tax_included_in_gross_revenue": False, "shipping_revenue_included": False, "missing_cost_policy": "return_null"},
        "sample_threshold_profile": "mvp_default",
    }
    if case_id == "G09_tracking_change":
        payload["known_tracking_change"] = {"date": "2026-07-09", "kind": "event_definition", "description": "purchase event changed to checkout_completed_v2"}
    return payload


def rows_for_case(case_id: str) -> tuple[list[dict[str, object]], list[dict[str, object]], list[dict[str, object]]]:
    ads: list[dict[str, object]] = []
    web: list[dict[str, object]] = []
    orders: list[dict[str, object]] = []
    platforms = ["meta", "tiktok", "reddit"] if case_id == "G05_attribution_conflict" else ["meta"]
    for day in all_days():
        bucket = period(day)
        current = bucket == "current"
        comparison = bucket == "comparison"
        for platform in platforms:
            spend = 100 if not current else (130 if case_id == "G02_cpa_decomposition" else 110)
            impressions = 10000 if not current else (9000 if case_id == "G02_cpa_decomposition" else 10000)
            clicks = 100 if not current else (120 if case_id in {"G01_post_click_collapse", "G02_cpa_decomposition"} else 105)
            conversions = 10 if not current else 8
            revenue = 500 if not current else 550
            if case_id == "G05_attribution_conflict":
                conversions = 9 if current else 8
                revenue = 450 if current else 420
            if case_id == "G03_roas_up_cm3_down" and current:
                revenue, conversions = 700, 12
            ads.append({"date": day.isoformat(), "platform": platform, "account_id": "acct-001", "campaign_id": "cmp-001", "currency": "USD", "spend": f"{spend:.2f}", "impressions": impressions, "link_clicks": clicks, "landing_page_views": clicks - 5, "platform_conversions": conversions, "platform_revenue": f"{revenue:.2f}", "attribution_setting": "7d_click_1d_view"})

        sessions = 95
        purchases = 8
        if current and case_id in {"G01_post_click_collapse", "G02_cpa_decomposition", "G09_tracking_change"}:
            sessions, purchases = 70, (2 if case_id == "G01_post_click_collapse" else 4)
        if current and case_id == "G06_small_sample":
            purchases = 1
        web.append({"date": day.isoformat(), "source": "meta", "medium": "paid_social", "campaign_key": "cmp-001", "sessions": sessions, "landing_page_views": sessions, "add_to_carts": 20 if purchases > 2 else 8, "checkout_starts": 10 if purchases > 2 else 4, "payment_attempts": 9 if purchases > 2 else 3, "web_purchases": purchases, "web_purchase_revenue": f"{purchases * 50:.2f}", "currency": "USD"})

        order_count = 8
        refunds = 10
        discounts = 20
        cogs: object = "300.00"
        fulfillment = 40
        order_currency = "USD"
        if current and case_id == "G04_refund_fulfillment_erosion":
            order_count, refunds, fulfillment = 10, 180, 130
        if current and case_id == "G03_roas_up_cm3_down":
            discounts, refunds, cogs, fulfillment = 100, 80, "500.00", 80
        if current and case_id == "G05_attribution_conflict":
            order_count = 15
        if current and case_id == "G06_small_sample":
            order_count = 1
        if case_id == "G07_missing_cogs":
            cogs = ""
        if case_id == "G08_multi_currency_no_fx":
            order_currency = "EUR"
        orders.append({"date": day.isoformat(), "store_id": "store-001", "channel_key": "paid_social", "campaign_key": "cmp-001", "currency": order_currency, "orders": order_count, "gross_item_revenue": f"{order_count * 100:.2f}", "discounts": f"{discounts:.2f}", "refunds": f"{refunds:.2f}", "sales_tax": "80.00", "shipping_revenue": "0.00", "cogs": cogs, "payment_fees": "20.00", "fulfillment_cost": f"{fulfillment:.2f}", "shipping_subsidy": "0.00", "other_variable_cost": "0.00"})
    return ads, web, orders


def expected(case_id: str, meta: dict[str, object]) -> tuple[dict[str, object], dict[str, object]]:
    assertions = {
        "G01_post_click_collapse": [{"metric_id": "purchase_cvr", "period": "current", "operator": "lower_than", "reference": "comparison"}, {"metric_id": "link_ctr", "period": "current", "operator": "higher_than", "reference": "comparison"}],
        "G02_cpa_decomposition": [{"metric_id": "cpa", "period": "current", "operator": "higher_than", "reference": "comparison"}, {"metric_id": "post_click_driver_share", "period": "current", "operator": "greater_than", "reference": "delivery_driver_share"}],
        "G03_roas_up_cm3_down": [{"metric_id": "platform_roas", "period": "current", "operator": "higher_than", "reference": "comparison"}, {"metric_id": "cm3", "period": "current", "operator": "status", "expected": "degraded"}],
        "G04_refund_fulfillment_erosion": [{"metric_id": "refund_rate", "period": "current", "operator": "higher_than", "reference": "comparison"}, {"metric_id": "fulfillment_cost_per_order", "period": "current", "operator": "higher_than", "reference": "comparison"}],
        "G05_attribution_conflict": [{"metric_id": "platform_to_realized_order_ratio", "period": "current", "operator": "equals_approx", "expected": 1.8}, {"metric_id": "reconciliation_confidence", "period": "current", "operator": "status", "expected": "degraded"}],
        "G06_small_sample": [{"metric_id": "web_purchases", "period": "current", "operator": "less_than", "expected": 20}, {"metric_id": "primary_constraint", "period": "current", "operator": "status", "expected": "observation_small_sample"}],
        "G07_missing_cogs": [{"metric_id": "cm3", "period": "current", "operator": "status", "expected": "null_missing_cogs"}],
        "G08_multi_currency_no_fx": [{"metric_id": "blended_roas", "period": "current", "operator": "status", "expected": "blocked_no_fx"}],
        "G09_tracking_change": [{"metric_id": "web_purchases", "period": "current", "operator": "status", "expected": "not_comparable_tracking_change"}],
        "G10_stable_ranking": [{"metric_id": "experiment_score", "period": "current", "operator": "deterministic", "expected_order": ["EXP-001", "EXP-002", "EXP-003"]}],
    }[case_id]
    metric = {"expected_version": "0.1", "case_id": case_id, "case_signal": meta["signal"], "required_metric_assertions": assertions, "note": "Assertions define later-phase expected behavior; Stage 1 does not calculate the metrics."}
    contracts = {
        "G01_post_click_collapse": (["stable", "provisional"], "growth_funnel", ["click_to_usable_landing_experience", "landing_to_purchase_intent"], meta["constraint"], [], [], meta["forbidden"]),
        "G02_cpa_decomposition": (["stable", "provisional"], "growth_funnel", ["landing_to_purchase_intent", "payment_completion"], meta["constraint"], [], [], meta["forbidden"]),
        "G03_roas_up_cm3_down": (["stable", "provisional"], "growth_funnel", ["platform_efficiency_vs_cm3"], meta["constraint"], [], [], meta["forbidden"]),
        "G04_refund_fulfillment_erosion": (["stable", "provisional"], "growth_funnel", ["order_quality_after_acquisition", "platform_efficiency_vs_cm3"], meta["constraint"], [], [], meta["forbidden"]),
        "G05_attribution_conflict": (["provisional", "insufficient_evidence"], "reconciliation", ["attribution_conflict"], [], ["reconciliation"], [], meta["forbidden"]),
        "G06_small_sample": (["provisional", "insufficient_evidence"], None, [], [], [], ["stable_primary_constraint", "strong_budget_action"], meta["forbidden"]),
        "G07_missing_cogs": (["provisional", "insufficient_evidence"], "economics_input", ["missing_cogs"], [], ["economics_input"], ["cm3", "gross_margin", "budget_margin_impact"], meta["forbidden"]),
        "G08_multi_currency_no_fx": (["provisional", "insufficient_evidence"], "reconciliation", ["currency_reconciliation"], [], ["currency_reconciliation"], ["blended_roas", "mer", "cm3"], meta["forbidden"]),
        "G09_tracking_change": (["provisional", "insufficient_evidence"], "data_quality", ["tracking_quality"], [], ["tracking_quality"], ["stable_purchase_behavior_diagnosis"], meta["forbidden"]),
        "G10_stable_ranking": (["stable"], None, [], [], [], [], meta["forbidden"]),
    }[case_id]
    allowed_status, domain, codes, stages, boundaries, disabled, forbidden = contracts
    report = {"expected_version": "0.2", "case_id": case_id, "case_signal": meta["signal"], "allowed_diagnosis_status": allowed_status, "expected_constraint_domain": domain, "expected_constraint_code_any_of": codes, "expected_primary_stage_any_of": stages, "expected_hard_boundaries": boundaries, "expected_disabled_capabilities": disabled, "required_claims": [], "forbidden_claims": forbidden, "expected_experiment_order": ["EXP-001", "EXP-002", "EXP-003"] if case_id == "G10_stable_ranking" else []}
    return metric, report


def build_case(case_id: str, meta: dict[str, object]) -> None:
    target = GOLDEN_ROOT / case_id
    if target.exists():
        shutil.rmtree(target)
    (target / "expected").mkdir(parents=True)
    ads, web, orders = rows_for_case(case_id)
    write_csv(target / "ads.csv", ADS_FIELDS, ads)
    write_csv(target / "web_funnel.csv", WEB_FIELDS, web)
    write_csv(target / "orders.csv", ORDER_FIELDS, orders)
    (target / "diagnosis_config.json").write_text(json.dumps(config(case_id), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    metric, report = expected(case_id, meta)
    (target / "expected" / "metric_assertions.json").write_text(json.dumps(metric, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (target / "expected" / "report_assertions.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (target / "CASE.md").write_text("\n".join([f"# {case_id}: {meta['title']}", "", "data_classification: simulated", "analysis_window: 2026-06-04..2026-07-15", "comparison_window: 2026-07-02..2026-07-08", "current_window: 2026-07-09..2026-07-15", f"scenario: {meta['scenario']}", f"injected_change: {meta['change']}", "expected_boundary: assertions lock the expected evidence boundary; no production diagnosis is claimed.", f"forbidden_interpretation: {'；'.join(meta['forbidden'])}", ""]) , encoding="utf-8")


def main() -> None:
    GOLDEN_ROOT.mkdir(parents=True, exist_ok=True)
    for case_id, meta in CASES.items():
        build_case(case_id, meta)
    manifest = {
        "manifest_version": "0.1",
        "data_classification": "simulated",
        "generated_by": "fixtures/build_golden.py",
        "golden_cases": sorted(CASES),
        "schema_cases": [f"SCHEMA-{index:02d}" for index in range(1, 10)],
        "mappings": ["meta-v1", "tiktok-v1", "reddit-v1"],
        "expected_is_not_runtime_input": True,
    }
    (ROOT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"generated {len(CASES)} simulated golden cases under {GOLDEN_ROOT}")


if __name__ == "__main__":
    main()
