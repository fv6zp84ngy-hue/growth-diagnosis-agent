# G03_roas_up_cm3_down: 平台 ROAS 上升但 CM3 下降

data_classification: simulated
analysis_window: 2026-06-04..2026-07-15
comparison_window: 2026-07-02..2026-07-08
current_window: 2026-07-09..2026-07-15
scenario: 平台归因收入提高，但折扣、退款与 COGS 侵蚀经营利润。
injected_change: current platform_revenue=700/day，订单退款/折扣/COGS 同时上升。
expected_boundary: assertions lock the expected evidence boundary; no production diagnosis is claimed.
forbidden_interpretation: 仅按 platform ROAS 放大预算
