# G08_multi_currency_no_fx: 多币种无汇率

data_classification: simulated
analysis_window: 2026-06-04..2026-07-15
comparison_window: 2026-07-02..2026-07-08
current_window: 2026-07-09..2026-07-15
scenario: 平台为 USD、商店为 EUR，未提供 FX。
injected_change: orders.csv 使用 EUR，config reporting_currency 为 USD，未提供换汇字段。
expected_boundary: assertions lock the expected evidence boundary; no production diagnosis is claimed.
forbidden_interpretation: 自动抓取或猜测汇率
