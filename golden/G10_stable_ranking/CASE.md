# G10_stable_ranking: 稳定实验排序

data_classification: simulated
analysis_window: 2026-06-04..2026-07-15
comparison_window: 2026-07-02..2026-07-08
current_window: 2026-07-09..2026-07-15
scenario: 三个完整实验分数接近，排序必须由固定权重和 experiment_id tie-break 决定。
injected_change: 输入在 baseline/comparison/current 期间保持稳定，预期排序为 EXP-001、EXP-002、EXP-003。
expected_boundary: assertions lock the expected evidence boundary; no production diagnosis is claimed.
forbidden_interpretation: 让 LLM 改写固定评分或静默改变排序
