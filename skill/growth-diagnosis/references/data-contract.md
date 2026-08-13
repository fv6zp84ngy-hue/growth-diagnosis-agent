# Data contract reference

The runtime accepts daily ads, web-funnel and order-economics CSVs. Preserve source lineage and IDs. Platform-attributed conversions/revenue stay in the platform ledger; realized orders, net revenue, costs and CM3 stay in the business ledger. Missing costs remain null and produce an explicit reason.

Canonical metric families include spend, impressions, link clicks, CPM, link CTR, CPC, platform CPA/ROAS, LPV/session/commerce/payment rates, realized CPA/ROAS, MER, net revenue, gross margin and CM3. Reporting timezone, reporting currency, comparison window, baseline and attribution settings come from `diagnosis_config.json`.
