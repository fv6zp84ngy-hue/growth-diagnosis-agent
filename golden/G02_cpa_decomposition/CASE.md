# G02_cpa_decomposition: CPA 恶化的完整漏斗归因

data_classification: simulated
analysis_window: 2026-06-04..2026-07-15
comparison_window: 2026-07-02..2026-07-08
current_window: 2026-07-09..2026-07-15
scenario: CPM 上升、CTR 改善、CPC 可控，但 session-to-purchase CVR 恶化。
injected_change: current spend 与 impressions 上升，web_purchases 从 8/day 降至 4/day。
expected_boundary: assertions lock the expected evidence boundary; no production diagnosis is claimed.
forbidden_interpretation: 只把 CPA 变化归咎于 CPM
