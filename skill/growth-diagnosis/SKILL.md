---
name: growth-diagnosis
description: Diagnose paid acquisition and DTC ecommerce growth performance from Meta, TikTok, Reddit, web-funnel and order-economics CSVs. Use this skill whenever a Growth lead needs CPA, ROAS, MER, CM3, full-funnel, post-click, payment, refund or fulfillment diagnosis, budget-aware experiment ranking, or reconciliation between platform attribution and real business outcomes. Do not use it for ad copy, creative generation, automatic campaign changes, or generic marketing brainstorming.
---

# Growth Diagnosis

Use the local deterministic CSV pipeline as the source of facts. The program owns schema normalization, quality gates, metric formulas, anomaly detection, reconciliation, constraint scoring and experiment ranking; an LLM may only explain validated facts and draft bounded hypotheses.

## Workflow

1. Intake ads CSV(s), optional web funnel CSV, optional order economics CSV and `diagnosis_config.json`. Confirm `simulated` or `desensitized` disclosure.
2. Run the bundled `scripts/diagnose.py --ads ... --config ... --out ...`. The launcher uses `sys.executable`, resolves bundled runtime/resources from its own file location, and does not depend on the current directory, a virtualenv, or the source repository.
3. Load `references/data-contract.md` for fields, null policy and dual-ledger meaning; load `references/diagnosis-rules.md` for stages, thresholds and scoring; load `references/report-contract.md` for the ten-module output.
4. Treat unknowns, blockers, CM3 nulls and low reconciliation confidence as visible limits. Never fill missing cost with zero.
5. If an external interpretation is supplied, validate it against `llm-context.json`; reject unknown evidence IDs, new numbers, causal certainty, automatic budget actions and unsafe markup. Deterministic fallback text must remain available.
6. Use the generated `growth-diagnosis-report.json` as the only structured fact source. Render or inspect the accompanying HTML and summary.
7. Stop at `human_approval_checkpoint`. Approval is local state only; never call an ad platform, ecommerce system or budget API.

## Output boundary

Always distinguish observed, derived, estimated and assumed claims. Experiments remain `pending_review` until a human explicitly changes the local approval state. This is a portfolio MVP using local simulated/desensitized data, not a production deployment or a promise of business uplift.
