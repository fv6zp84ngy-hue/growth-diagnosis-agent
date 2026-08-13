# Growth Diagnosis Agent

面向 Growth 负责人的 DTC 电商增长诊断决策支持工具。它从广告、站内漏斗和订单经济 CSV 出发，沿七段付费增长漏斗定位主要约束，并以 CM3 贡献利润服务预算与实验决策。

> **Stable within the documented local CSV decision-support scope.**

它不是 production-ready automated growth optimization platform。

## 产品定位

Growth Diagnosis Agent 保留两本账：平台归因账本和真实订单经营账本。程序负责 schema、公式、异常、对账、主约束评分和实验排序；LLM 只负责解释和提出可证伪假设；所有预算动作停在人工作业审批点。

```mermaid
flowchart LR
  A[Ads CSV] --> N[Ingestion & normalization]
  B[Web funnel CSV] --> N
  C[Orders economics CSV] --> N
  N --> Q[Quality gate]
  Q --> M[Deterministic metrics]
  M --> F[7-stage funnel & anomalies]
  F --> D[Rules & primary constraint]
  D --> E[Ranked experiments]
  E --> R[Canonical JSON / HTML]
  R --> H[Human approval]
```

## 诚实边界

- 本仓库是本地 CSV MVP，fixtures 为 simulated 数据。
- v0.2 只接受 `simulated` 或经授权脱敏的 `desensitized` 数据，不接受 production 分类。
- 不接真实 Meta/TikTok/Reddit API，不联网取汇率、benchmark 或成本。
- 不自动调预算、不写入广告账户、电商、支付或履约系统。
- 不提供用户级多触点归因、因果 uplift 承诺或生产部署保证。
- 缺失 COGS、支付或履约成本时，CM3 保持 null，不默认填零。

## 从零安装

需要 Python 3.11–3.14，运行依赖为空：

```bash
python -m venv .venv
python -m pip install -e .
```

开发验证可选安装：

```bash
python -m pip install -e '.[dev]'
```

## 最小 CSV 示例

广告 CSV 至少需要：

```csv
date,platform,account_id,campaign_id,currency,spend,impressions,link_clicks,attribution_setting
2026-07-01,meta,acct-1,campaign-1,USD,100.00,10000,300,7d_click_1d_view
```

完整演示数据见 `fixtures/golden/`。输入必须为 UTF-8 CSV，且不得包含客户邮箱、电话、地址等 PII-like 列名。

## CLI

```bash
diagnose \
  --ads fixtures/golden/G01_post_click_collapse/ads.csv \
  --web fixtures/golden/G01_post_click_collapse/web_funnel.csv \
  --orders fixtures/golden/G01_post_click_collapse/orders.csv \
  --config fixtures/golden/G01_post_click_collapse/diagnosis_config.json \
  --out outputs/demo-g01
```

输出包括：

- `growth-diagnosis-report.json`：唯一 canonical fact source；
- `growth-diagnosis-report.html`：单文件静态报告；
- `executive-summary.md`：中文摘要；
- `run-manifest.json`：输入/输出 hash、版本和状态；
- `audit-log.ndjson`：本地审计事件。

## 双账本与 CM3

平台账本只承载平台归因 conversions/revenue/CPA/ROAS；业务账本承载 realized orders、净收入、COGS、支付/履约等变动成本和 CM3。CM3 为净收入减 COGS、支付/履约等变动成本和广告花费。平台 ROAS 上升不能覆盖 CM3 下滑。

## WorkBuddy Skill

构建自包含包：

```bash
python scripts/build_skill_package.py --out dist/growth-diagnosis.skill
```

然后在 WorkBuddy 中导入 `dist/growth-diagnosis.skill`。包内包含 `runtime/`、`resources/mappings/` 和 `resources/schemas/`，launcher 不依赖当前目录、`.venv` 或原始 GitHub 仓库。实机导入前不宣称官方兼容。

构建 Release artifact：

```bash
python scripts/build_release.py --out dist
```

它生成 source archive、wheel、Skill、`SHA256SUMS`、release notes 和 compatibility matrix；GitHub Release 创建与上传由维护者在审阅后执行。

## Golden Evaluation

```bash
python -m unittest discover -s tests -q
python scripts/phase7_eval.py
```

当前覆盖 G01–G10 双跑确定性、公式/对账、CM3 null、G05 reconciliation、G06 small sample、G07 missing COGS、G08 currency boundary 和 G10 实验排序。

## 安全边界

见 [SECURITY.md](SECURITY.md) 和 [docs/threat-model.md](docs/threat-model.md)。核心控制包括输入大小/行数/列数限制、PII-like 列拒绝、symlink/覆盖拒绝、原子输出、HTML 转义、无网络和无外部写入。

## 已知限制

- PII 检测基于列名模式，不替代企业 DLP。
- WorkBuddy 官方导入与触发行为尚未在目标客户端实机认证。
- `PyYAML` 仅为可选开发依赖，运行时不需要第三方包。
- 所有示例结果只证明 fixture 行为，不代表线上业务增长。

## Roadmap

1. 在目标 WorkBuddy 版本完成本地包导入和触发验证；
2. 增加更多脱敏 Golden cases 与 schema migration tests；
3. 设计只读 API adapter，不改变确定性 metric/approval 边界；
4. 在生产部署前另行完成身份、权限、DLP 和审计评审。

阶段文档、Golden fixtures、schema 和 mapping 位于 `docs/`、`fixtures/`、`src/growth_diagnosis/resources/`。可移植 Skill 使用 `python3 scripts/build_skill_package.py` 构建，包内自带 runtime/resources，不依赖当前仓库；本地生成的阶段证据与运行输出不纳入公开版本。

## License

Apache-2.0，见 [LICENSE](LICENSE)。

发布说明见 [docs/release-notes-v0.2.0.md](docs/release-notes-v0.2.0.md)，兼容性见 [docs/compatibility-matrix.md](docs/compatibility-matrix.md)。
