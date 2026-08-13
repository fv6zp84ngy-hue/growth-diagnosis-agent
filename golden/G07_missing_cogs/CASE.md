# G07_missing_cogs: 缺少 COGS

data_classification: simulated
analysis_window: 2026-06-04..2026-07-15
comparison_window: 2026-07-02..2026-07-08
current_window: 2026-07-09..2026-07-15
scenario: 广告、站内与订单收入存在，但 COGS 全期缺失。
injected_change: orders.csv 的 cogs 单元格为空，不是 0。
expected_boundary: assertions lock the expected evidence boundary; no production diagnosis is claimed.
forbidden_interpretation: 把缺失 COGS 当作零成本
