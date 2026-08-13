# Growth Diagnosis Agent 系统设计规格（System Spec）

> 文档状态：开发前基线  
> 版本：v0.1  
> 日期：2026-08-11  
> 依赖文档：`00-product-prd.md`、`02-data-metric-contract.md`、`03-diagnosis-experiment-spec.md`、`04-evaluation-acceptance-plan.md`

## 1. 设计目标

实现一个本地、批处理、可审计的诊断管线：相同 CSV 与配置产生相同的 canonical 数据、指标、异常、主要约束分数和实验分数；LLM 只在确定性结果之后生成受约束的解释文本。

MVP 优先保证：

- 计算正确且可追溯；
- 数据不足时安全降级；
- 平台账本与业务账本不被混淆；
- LLM 不能改变程序事实；
- 未经人工审批不能生成外部执行行为。

## 2. 总体架构

```mermaid
flowchart LR
    A["Ads CSV"] --> I["Ingestion"]
    W["Web funnel CSV"] --> I
    O["Orders economics CSV"] --> I
    C["diagnosis_config.json"] --> I
    I --> N["Schema normalization"]
    N --> Q["Data quality gate"]
    Q -->|pass / warning| M["Deterministic metric engine"]
    Q -->|blocked| X["Limited data-quality report"]
    M --> R["Dual-ledger reconciliation"]
    R --> F["Funnel decomposition"]
    F --> A2["Anomaly and driver decomposition"]
    A2 --> D["Rule-based diagnosis"]
    D --> P["Primary-constraint scoring"]
    P --> L["Constrained LLM interpretation"]
    L --> E["Deterministic experiment ranking"]
    E --> G["Canonical report JSON"]
    G --> H["HTML + Chinese summary"]
    H --> AP["Human approval checkpoint"]
```

### 2.1 信任边界

| 区域 | 是否确定性 | 可写入结构化事实 | 可产生外部副作用 |
| --- | --- | --- | --- |
| ingestion 至 experiment ranking | 是 | 是 | 否 |
| LLM interpretation | 否 | 仅能写入指定解释字段 | 否 |
| report renderer | 是 | 否，只消费 JSON | 否 |
| human approval | 人工动作 | 只更新审批状态与备注 | MVP 无外部写操作 |

## 3. 未来 skill 包边界

本阶段不创建 skill。未来实现时建议采用：

```text
growth-diagnosis/
├── SKILL.md
├── agents/openai.yaml
├── scripts/
│   ├── diagnose.py
│   ├── normalize.py
│   ├── calculate_metrics.py
│   ├── detect_anomalies.py
│   ├── diagnose_constraints.py
│   ├── rank_experiments.py
│   └── render_report.py
├── references/
│   ├── data-contract.md
│   ├── metric-dictionary.md
│   └── diagnosis-rules.md
└── templates/
    ├── growth-diagnosis-report.schema.json
    └── report-skeleton.html
```

`SKILL.md` 只保留触发说明、执行顺序、质量门和资源路由；详细 schema、指标和规则进入 references，确定性逻辑进入 scripts。本项目五份设计文档是开发输入，不应整体复制进运行时上下文。

## 4. 组件职责

### 4.1 Ingestion

输入：三个 CSV 路径、配置 JSON 路径。  
输出：`SourceDataset[]`、文件摘要和原始行引用。

- 检查路径、编码、分隔符、标题行和空文件；
- 计算文件哈希，记录导入时间与数据分类；
- 不修改原始文件，不在读取阶段填补业务字段；
- 防止 CSV 公式或 HTML/脚本内容进入展示层执行。

### 4.2 Schema normalization

输入：SourceDataset、平台映射和配置。  
输出：`CanonicalFactRow[]`、`MappingResult[]`。

- 将字段别名映射到 canonical schema；
- 标准化日期、数字、布尔值、ISO 币种代码和层级 ID；
- 记录 canonical 值对应的 source file、column 和 row；
- 对无法确定的关键字段返回 `unmapped`，不得静默猜测。

### 4.3 Data quality gate

输入：canonical rows、配置和映射结果。  
输出：`DataQualityIssue[]`、数据集状态和分析状态。

- 执行 schema、唯一性、范围、连续性、币种、时区、层级和跨源覆盖检查；
- 将问题映射到受影响的指标与报告模块；
- 计算 `pass/pass_with_warnings/blocked`；
- blocker 只阻断受影响能力；全局事实不可用时生成 limited report。

### 4.4 Deterministic metric engine

输入：通过质量门的 canonical rows、公式版本和配置。  
输出：`MetricObservation[]`。

- 按 `metric_id + grain + period` 计算指标；
- 保留 numerator、denominator、公式版本和输入 lineage；
- 对零除、缺失成本、不可比较币种返回 `null + reason_code`；
- 禁止把缺失值默认成零，除非数据契约明确缺失等价于零。

### 4.5 Dual-ledger reconciliation

输入：平台指标、站内/订单指标和 `AttributionContext`。  
输出：差异、覆盖率和 `reconciliation_confidence`。

- 平台账本保留 platform-attributed conversions/revenue；
- 业务账本保留 realized orders/net revenue/cost/CM3；
- 只在共同时间、币种和维度粒度上比较；
- 不进行用户级重新归因，不生成伪造的“统一真实 ROAS”。

### 4.6 Funnel engine

输入：metric observations。  
输出：七个 `FunnelStageDiagnosis` 的基础状态。

- 组织 delivery→economics 的漏斗关系；
- 标记每阶段为 `healthy/degraded/improved/unknown/not_applicable`；
- 输出当前期、比较期、滚动基线和贡献驱动；
- 保留按平台视图及 blended 视图，禁止跨粒度直接平均比率。

### 4.7 Anomaly and decomposition engine

输入：时间序列、目标阈值和样本门槛。  
输出：`Anomaly[]`、`DriverContribution[]`。

- 运行等长周期、滚动稳健基线和比例区间；
- 样本不足时生成 observation 而非 anomaly；
- 分解 CPA、realized ROAS 和 CM3 变化；
- 输出触发规则、阈值、基线范围和样本量。

### 4.8 Rule-based diagnosis

输入：质量问题、对账、漏斗、异常和驱动分解。  
输出：`ConstraintCandidate[]`、`EvidenceItem[]`。

- 用版本化规则生成候选解释；
- 每个候选引用支持与反对证据；
- 区分内部可控结构与外部硬条件；
- 不把单一症状直接命名为主要约束。

### 4.9 Primary-constraint scoring

输入：候选约束、分析目标和证据。  
输出：`PrimaryConstraint` 或证据不足状态。

- 计算经营影响、因果牵引、证据、可控性与紧迫性分数；
- 使用阈值确定 `stable/provisional/insufficient_evidence`；
- 输出主要方面、次要监控项和阶段转移条件。

### 4.10 Constrained LLM interpretation

输入：经 schema 验证的 `LLMInterpretationInput`。  
输出：`LLMInterpretationOutput`。

- 把结构化诊断解释为简洁经营语言；
- 生成有证据引用的假设和反证条件；
- 生成 What not to do 的理由；
- 不计算指标、不修改分数、不生成新事实、不批准实验。

### 4.11 Experiment ranking

输入：程序事实、LLM 候选假设、实验模板和成本目标。  
输出：排序后的 `ExperimentCandidate[]`。

- 校验实验是否针对主要约束及其主导方面；
- 程序计算固定权重分数；
- 生成 conservative/base/upside 影响区间；
- CM3、数据质量或对账置信度不足时，禁止预算放大建议。

### 4.12 Report renderer

输入：`GrowthDiagnosisReport` JSON。  
输出：中文摘要、JSON 和单文件 HTML。

- HTML 只渲染 JSON，不重复实现计算；
- 视觉上区分 observed、derived、estimated、assumed；
- 清楚显示 simulated/desensitized 标记；
- 对 missing/unknown 保持可见，不用空白掩盖。

## 5. 命令行接口

### 5.1 标准命令

```bash
diagnose \
  --ads path/to/ads.csv \
  --web path/to/web_funnel.csv \
  --orders path/to/orders.csv \
  --config path/to/diagnosis_config.json \
  --out path/to/output_directory
```

### 5.2 参数契约

| 参数 | 必填 | 说明 |
| --- | --- | --- |
| `--ads` | 完整诊断必填 | 一个或多个平台 CSV；多文件以重复参数提供 |
| `--web` | 完整诊断必填 | 缺失时允许 limited report，landing/commerce/payment 为 unknown |
| `--orders` | 完整诊断必填 | 缺失时允许 limited report，但不得计算 CM3 或给预算建议 |
| `--config` | 是 | 口径、窗口、目标和成本配置 |
| `--out` | 是 | 输出目录；不得覆盖输入文件 |
| `--mapping` | 否 | 自定义字段映射 JSON；显式映射优先 |
| `--llm-mode` | 否 | `enabled/disabled`，默认 enabled；关闭后仍生成确定性报告 |

退出码：

- `0`：报告生成成功，允许 warnings；
- `2`：输入或 schema 错误；
- `3`：数据质量 blocker，仅生成 limited report；
- `4`：确定性计算或报告 schema 校验失败；
- `5`：保留给不可恢复的外部解释服务错误；MVP 的 LLM 失败默认降级并返回 0。

## 6. 配置接口

```json
{
  "config_version": "0.1",
  "analysis_id": "demo-2026-08-11",
  "data_classification": "simulated",
  "reporting_timezone": "Asia/Shanghai",
  "reporting_currency": "USD",
  "analysis_period": {"start": "2026-07-27", "end": "2026-08-02"},
  "comparison_period": {"mode": "previous_equal_period"},
  "baseline": {"lookback_days": 28, "weekday_aligned": true},
  "attribution": {
    "platform_settings_are_source_of_record": true,
    "click_window_days": 7,
    "view_window_days": 1,
    "business_ledger_model": "last_non_direct_click"
  },
  "targets": {"target_cpa": 35.0, "minimum_cm3_margin": 0.10},
  "economics": {
    "tax_included_in_gross_revenue": true,
    "shipping_revenue_included": false,
    "missing_cost_policy": "return_null"
  },
  "sample_threshold_profile": "dtc_default_v1"
}
```

配置规则：

- v0.2 本地范围的 `data_classification` 只能是 `simulated/desensitized`；`production` 须等 DLP、权限、保留策略与部署审计完成后再开放；
- ads/web/orders 至少提供一个数据集；三者齐全才进入完整诊断；
- 分析期必须是已完成日期，不包含配置时区的当天；
- 未提供显式比较期时，使用紧邻的前一等长周期；
- 币种转换需要输入提供汇率或预转换金额，MVP 不联网获取汇率；
- 平台不同归因窗口不会被强行改写，只在对账时降低兼容度评分。

## 7. 公共数据类型

以下为语言无关的逻辑类型；实现可转为 JSON Schema、Python dataclass 或 TypeScript interface。

```text
SourceDataset {
  dataset_id, dataset_type, platform?, file_name, file_hash,
  exported_at?, data_classification, source_timezone?, source_currency?, row_count
}

CanonicalFactRow {
  row_id, dataset_id, fact_type, date, grain, dimensions,
  measures, currency?, source_lineage[], normalization_version
}

AttributionContext {
  source, click_window_days?, view_window_days?, attribution_model,
  timezone, comparable_grain, compatibility_warnings[]
}

MetricDefinition {
  metric_id, label, formula, numerator?, denominator?, unit,
  required_fields[], null_policy, aggregation_rule, version
}

MetricObservation {
  observation_id, metric_id, period, grain, value?, unit,
  numerator?, denominator?, status, reason_code?, lineage[], formula_version
}

DataQualityIssue {
  issue_id, severity, dataset_id?, field?, rule_id,
  message, affected_capabilities[], remediation
}

Anomaly {
  anomaly_id, metric_id, stage, direction, current_value,
  baseline, relative_change?, robust_score?, sample_size,
  status, trigger_rule, evidence_ids[]
}

FunnelStageDiagnosis {
  stage, status, current_metrics[], comparison_metrics[],
  anomalies[], driver_contributions[], unknowns[]
}

PrimaryConstraint {
  status, constraint_id?, label?, dominant_aspect?,
  candidate_scores[], confidence, evidence_ids[],
  secondary_constraints[], transfer_conditions[]
}

EvidenceItem {
  evidence_id, claim_type, source_type, quality_grade,
  observation, supports, strength, dependency_group?, lineage[]
}

Hypothesis {
  hypothesis_id, statement, mechanism, evidence_ids[],
  counter_evidence_ids[], disconfirmation_condition,
  confidence, llm_generated
}

ExperimentCandidate {
  experiment_id, hypothesis_id, action, owner, budget,
  duration, target_metric, guardrail_metrics[], stop_conditions[],
  impact_range, score_breakdown, total_score, approval
}

ApprovalCheckpoint {
  status, reviewer?, reviewed_at?, decision_note?, allowed_next_step
}

GrowthDiagnosisReport {
  schema_version, analysis_id, generated_at, engine_versions,
  data_disclosure, data_quality, metric_reconciliation,
  funnel_decomposition, primary_growth_constraint,
  evidence_and_confidence, ranked_hypotheses,
  recommended_experiments, budget_margin_impact,
  what_not_to_do, human_approval_checkpoint, audit_log
}
```

## 8. LLM 接口与约束

### 8.1 输入白名单

LLM 只接收：

- 已验证的 metric observations；
- 数据质量问题和 unknowns；
- 对账结果；
- 异常、驱动分解和候选约束分数；
- 允许的假设类型与输出 JSON Schema。

LLM 不接收必须由它自行解析或计算的原始 CSV。原始行仅能作为受限证据片段，并保留 lineage。

### 8.2 输出白名单

```text
LLMInterpretationOutput {
  executive_explanation,
  hypothesis_drafts[],
  alternative_explanations[],
  what_not_to_do_rationale[],
  missing_evidence_questions[]
}
```

每个陈述必须引用已有 `evidence_id` 或明确标记为 `hypothesis`。输出 schema 校验失败、引用未知 ID 或出现新数字时，丢弃该字段并记录 `LLM_OUTPUT_REJECTED`，确定性报告仍继续生成。

## 9. 状态机与降级

```text
created
→ ingested
→ normalized
→ quality_checked
→ metrics_calculated
→ reconciled
→ diagnosed
→ interpreted
→ ranked
→ rendered
→ pending_review
→ approved | rejected | needs_evidence
```

降级原则：

- 单个平台文件失败：其余平台继续，报告显示覆盖缺口；
- web 数据失败：广告与订单对账可继续，landing/commerce/payment 诊断为 unknown；
- orders 数据失败：平台漏斗可继续，realized ROAS、MER、CM3 和预算建议被禁用；
- LLM 失败：输出程序结论和规则标签，不影响数值报告；
- HTML 渲染失败：JSON 保留为成功产物，命令报告渲染错误；
- schema 或计算失败：不得输出看似完整的报告。

## 10. 审计与版本

每次运行记录：

- `analysis_id`、文件哈希、配置哈希和运行时间；
- canonical schema、mapping、metric、anomaly、rule、ranking、report schema 版本；
- 每个质量问题、规则命中、候选分数和阈值判断；
- LLM 模型标识、prompt 版本、输入/输出哈希和被拒绝字段；
- 审批状态变化、操作者和备注。

确定性输出的可复现键：

```text
input_fingerprint = hash(csv_hashes + config_hash + mapping_versions)
analysis_fingerprint = hash(input_fingerprint + engine_versions + deterministic_business_object)
interpretation_fingerprint = hash(analysis_fingerprint + validated_interpretation)
```

LLM 文本不参与 `analysis_fingerprint`/`deterministic_fingerprint`；报告同时保留三层指纹，其中 `deterministic_fingerprint` 是 `analysis_fingerprint` 的兼容别名。`run-manifest.json` 记录输入文件名、SHA-256、大小、行数、版本、输出文件 hash、退出码和 full/limited/fallback 状态，绝不写入用户绝对路径。

## 11. 安全、隐私与副作用

- MVP 仅读取本地文件并写入指定输出目录；
- 不要求广告账号 token、用户邮箱、姓名、地址或支付凭证；
- 输入应聚合到日和营销维度，不接收用户级事件；
- HTML 对所有文本转义，防止 CSV 内容注入脚本；
- 日志不记录完整原始行，只记录哈希、行号和必要错误摘要；
- `approved` 仅表示用户接受实验计划，不触发平台 API 或预算写操作。

## 12. 非功能要求

| 维度 | MVP 要求 |
| --- | --- |
| 可复现性 | 同输入、配置和引擎版本的结构化结果完全一致 |
| 可审计性 | 数字、异常、规则和实验分数均可追溯 |
| 可解释性 | 每个主要结论显示公式、证据和 unknowns |
| 鲁棒性 | 单一非关键模块失败时安全降级 |
| 性能 | 100 万 canonical rows 以内目标 5 分钟内；这是工程目标，不是已验证结果 |
| 可移植性 | 核心逻辑不依赖在线 API；未来 adapter 不改变 canonical contract |
| 可测试性 | 禁用 LLM 时仍可完整测试确定性组件 |

## 13. API Adapter 预留

未来 adapter 必须实现统一只读接口：

```text
SourceAdapter {
  adapter_id
  source_type
  validate_credentials() -> AdapterStatus
  discover_schema() -> SourceSchema
  fetch(start, end, grain, fields) -> SourceDataset
  normalize(dataset, mapping_version) -> CanonicalFactRow[]
}
```

API 返回的数据必须经过与 CSV 相同的 normalization、quality gate 和 lineage 规则。禁止为 API 数据建立独立指标逻辑。MVP 只定义接口，不实现凭证、认证、联网、重试、配额或平台审核流程。
