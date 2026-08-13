# G06_small_sample: 小样本误报保护

data_classification: simulated
analysis_window: 2026-06-04..2026-07-15
comparison_window: 2026-07-02..2026-07-08
current_window: 2026-07-09..2026-07-15
scenario: 购买量低于样本门槛，CPA/CVR 的大幅变化只允许作为观察。
injected_change: current 每日仅 1 个订单，总购买量为 7。
expected_boundary: assertions lock the expected evidence boundary; no production diagnosis is claimed.
forbidden_interpretation: 将小样本波动写成稳定异常
