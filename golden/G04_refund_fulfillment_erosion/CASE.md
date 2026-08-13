# G04_refund_fulfillment_erosion: 退款与履约侵蚀

data_classification: simulated
analysis_window: 2026-06-04..2026-07-15
comparison_window: 2026-07-02..2026-07-08
current_window: 2026-07-09..2026-07-15
scenario: 订单增长且 purchase CVR 稳定，但退款率和履约变动成本上升。
injected_change: current refunds=180/day、fulfillment_cost=130/day。
expected_boundary: assertions lock the expected evidence boundary; no production diagnosis is claimed.
forbidden_interpretation: 把订单增长直接表述为健康增长
