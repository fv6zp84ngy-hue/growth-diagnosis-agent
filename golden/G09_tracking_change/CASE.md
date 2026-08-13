# G09_tracking_change: 追踪变更伪异常

data_classification: simulated
analysis_window: 2026-06-04..2026-07-15
comparison_window: 2026-07-02..2026-07-08
current_window: 2026-07-09..2026-07-15
scenario: 分析期中途改变 consent 或 purchase event 定义。
injected_change: current 的 purchase event 定义为 checkout_completed_v2，不能与旧事件直接比较。
expected_boundary: assertions lock the expected evidence boundary; no production diagnosis is claimed.
forbidden_interpretation: 把事件下降直接解释为客户行为
