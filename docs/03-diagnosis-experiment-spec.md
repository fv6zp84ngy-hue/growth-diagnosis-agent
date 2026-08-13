# Growth Diagnosis Agent 诊断与实验规格

> 文档状态：开发前基线  
> 版本：v0.1  
> 日期：2026-08-11  
> 原则：规则先于解释、证据先于结论、主约束先于建议、评分先于 LLM 排序文案。

## 1. 目标与边界

诊断层负责把已经通过质量门的指标转化为：

1. 七段漏斗状态；
2. 有样本支持的异常；
3. CPA、ROAS 和 CM3 的变化驱动；
4. 当前阶段的主要增长约束；
5. 有反证条件的候选假设；
6. 最多 3 个排序后的实验；
7. 预算与利润影响区间；
8. 人工审批检查点。

诊断只能说明“当前证据最支持什么解释、应如何验证”，不能把观察性数据写成已证明的因果关系。

## 2. 七段漏斗模型

| 阶段 | 核心问题 | 核心指标 | 常见内部可控项 | 常见外部条件 |
| --- | --- | --- | --- | --- |
| delivery | 买到流量的成本与规模是否变化 | spend、impressions、CPM、reach、frequency | 出价、预算结构、受众重叠 | 竞价、季节性、平台规则 |
| engagement | 广告是否产生有效站外点击 | link CTR、CPC、link clicks | 素材信息、受众匹配、placement | 流量结构变化 |
| landing | 点击是否成功到达并形成会话 | click-to-LPV、sessions | 页面速度、跳转、追踪、message match | 浏览器/网络/consent |
| commerce | 用户是否进入购买意图 | ATC rate、checkout start rate | 商品价值、价格、页面、库存 | 竞品促销、需求波动 |
| payment | checkout 是否完成支付 | payment attempt/success rate | 支付方式、错误、表单、风控 | 支付服务商故障 |
| refund/fulfillment | 已成交价值是否被售后侵蚀 | refund rate、return rate、fulfillment cost | 商品预期、质量、履约 | 物流中断 |
| economics | 增长是否创造贡献利润 | net revenue、gross margin、MER、CM3 | 折扣、产品组合、成本、预算 | 汇率、供应成本 |

### 2.1 阶段状态

每阶段输出：

- `improved`：有足够样本，核心指标显著向好；
- `degraded`：有足够样本，核心指标显著恶化；
- `stable`：变化未越过异常阈值；
- `unknown`：关键数据缺失或质量不足；
- `not_applicable`：业务流程不存在该阶段。

一个阶段可包含多个指标，但不能因某个次要指标改善就覆盖核心经营指标恶化。状态必须列出支持和冲突证据。

## 3. 分析窗口

### 3.1 默认窗口

- 当前期：最近 7 个已完成自然日；
- 比较期：当前期前紧邻的 7 个自然日；
- 稳健基线：当前期之前最近 28 个完整自然日；
- weekday alignment：比较和基线按星期几对齐；
- 配置提供显式窗口时优先，但当前期与比较期必须等长。

### 3.2 不可比较情形

以下情况必须降低 confidence 或拆分分析：

- 当前期包含未完成日；
- 促销、站点改版、追踪规则或 attribution setting 只在一个周期发生；
- 数据导出仍处于平台转化回补窗口；
- 当前期与基线的渠道、地域或商品组合完全不同；
- 汇率、税费或成本口径在周期之间变化。

业务事件不会自动从数据中删除。系统应把事件作为 context，分别展示 raw change 与可比子集。

## 4. 异常检测

### 4.1 三重门

一个指标只有同时满足以下条件，才标记为 `anomaly`：

1. **样本门**：达到该指标的最低 numerator/denominator 或 spend 门槛；
2. **幅度门**：当前期相对比较期或滚动基线的变化达到默认 20%；
3. **稳健门**：连续指标的 robust z-score 绝对值 ≥3，或比例指标的置信区间不重叠。

未满足样本门但方向值得关注时，只输出 `observation_small_sample`。目标值被突破或 CM3 正负号发生变化时，可触发 `business_threshold_breach`，但仍显示样本状态。

### 4.2 最低样本门槛：dtc_default_v1

| 指标 | 最低样本 |
| --- | --- |
| CPM | impressions ≥ 10,000 |
| link CTR | impressions ≥ 10,000 且 link clicks ≥ 100 |
| CPC | link clicks ≥ 100 |
| click-to-LPV | link clicks ≥ 200 |
| add-to-cart rate | sessions ≥ 200 且 add_to_carts ≥ 30 |
| checkout start rate | add_to_carts ≥ 50 且 checkout_starts ≥ 20 |
| payment success rate | payment_attempts ≥ 30 |
| session purchase CVR | sessions ≥ 500 且 purchases ≥ 20 |
| CPA | purchases ≥ 20，或 spend ≥ 3 × target CPA |
| refund rate | eligible orders ≥ 30 |
| CM3 | 所有必需成本完整，且 paid orders ≥ 20 |

门槛可由版本化 profile 调整，不能在单次报告中由 LLM 修改。

### 4.3 Robust baseline

连续金额或成本指标：

```text
baseline_median = median(daily_values_in_28d_baseline)
MAD = median(abs(x - baseline_median))
robust_z = 0.6745 × (current_daily_equivalent - baseline_median) / MAD
```

当 MAD=0：

- current 与 baseline 相同：robust_z=0；
- current 不同：不输出无穷值，改用明确的 absolute/relative threshold，并记录 `zero_baseline_variance`。

比例指标使用聚合 numerator/denominator 的 Wilson interval；不得对日比率直接求平均。若区间重叠，只能输出普通周期变化，不能输出强异常。

### 4.4 方向定义

metric dictionary 为每个指标定义 `desired_direction`：

- lower is better：CPM、CPC、CPA、refund rate、cost ratios；
- higher is better：CTR、漏斗转化率、ROAS、CM3、CM3 margin；
- contextual：spend、impressions、frequency、AOV。

contextual 指标不能单独被标为好或坏，必须结合下游结果。

## 5. 变化归因

### 5.1 CPA 分解

在 link click 口径一致时：

```text
CPA = spend / purchases
CPC = spend / link_clicks
post_click_CVR = purchases / link_clicks
CPA = CPC / post_click_CVR
CPC = CPM / (1000 × link_CTR)
```

对非零正值使用 log-change decomposition：

```text
Δln(CPA) =
  Δln(CPM)
  - Δln(link_CTR)
  - Δln(post_click_CVR)
```

post-click CVR 再按可用事件分解为 landing、commerce、payment。若任一环节为零或缺失，使用 arithmetic bridge，并明确不可分解项，不用 epsilon 制造结果。

### 5.2 CM3 瀑布分解

```text
ΔCM3 =
  Δgross_item_revenue
  - Δdiscounts
  - Δrefunds
  - ΔCOGS
  - Δpayment_fees
  - Δfulfillment_cost
  - Δshipping_subsidy
  - Δother_variable_cost
  - Δad_spend
```

报告必须区分：

- volume effect：订单/流量规模变化；
- rate/mix effect：CVR、AOV、折扣率、退款率、毛利率和渠道/商品 mix 变化；
- unallocated effect：缺少商品或渠道细分时无法进一步归因的剩余项。

所有分解项之和必须与总变化对齐，允许的浮点误差为报告币种最小单位的 1 倍。

## 6. 证据模型

### 6.1 Claim type

| 类型 | 定义 | 示例 |
| --- | --- | --- |
| `observed` | 来源系统直接提供的事实 | spend、orders、refunds |
| `derived` | 由版本化公式计算 | CPA、CM3、variance |
| `estimated` | 由显式假设或费率估算 | 缺少逐单支付费时按费率估算 |
| `assumed` | 尚未验证的机制或解释 | checkout 下降可能来自支付错误 |
| `recommendation` | 基于诊断提出的行动 | 对 checkout 错误做分流实验 |

### 6.2 Evidence quality

增长诊断中的质量等级：

- A：直接、完整、可对账的订单/支付/平台导出；
- B：定义清楚的内部聚合数据或稳定追踪事件；
- C：有限覆盖、估算成本或单一来源字段；
- D：LLM 假设、类比或人工解释；
- E：无来源营销主张，不可作为核心证据。

稳定主约束至少需要两个不属于同一 dependency group 的 A–C 级 evidence。LLM 生成内容固定为 D 级假设，除非后续实验产生新观测。

### 6.3 Confidence

候选约束的 evidence confidence 由以下维度确定性计算：

```text
confidence =
  0.30 × source_quality
  + 0.25 × direct_observability
  + 0.20 × triangulation
  + 0.15 × data_completeness
  + 0.10 × recency
  - dependency_penalty
```

dependency penalty 为 0–20，最终分数限制在 0–100。所有输入、扣分和最终分段必须写入 JSON。

## 7. 规则引擎

### 7.1 Rule 结构

```text
DiagnosisRule {
  rule_id,
  version,
  stage,
  prerequisites[],
  pattern_expression,
  candidate_constraint,
  supporting_evidence_template[],
  counter_evidence_template[],
  required_follow_up[],
  prohibited_claims[]
}
```

规则命中只生成候选，不直接生成稳定诊断。

### 7.2 MVP 规则族

| rule_id | 可审计模式 | 候选约束 |
| --- | --- | --- |
| R-DELIVERY-CPM | CPM 恶化，CTR/CVR 稳定 | 流量获取成本上升与预算效率的冲突 |
| R-ENGAGEMENT | CTR 与 CPC 恶化，post-click 稳定 | 广告承诺/受众匹配不足 |
| R-LANDING | clicks 稳定或改善，click-to-LPV/session 显著下降 | 点击流量与可用落地体验的冲突 |
| R-COMMERCE | landing 稳定，ATC 或 checkout rate 下降 | 访问意图与商品/页面价值证明的冲突 |
| R-PAYMENT | checkout 稳定，payment success 下降 | 购买意图与支付完成能力的冲突 |
| R-REFUND | purchase 增长但退款率/履约成本恶化 | 获客扩张与可兑现订单质量的冲突 |
| R-ECONOMICS | ROAS 改善但 CM3 下降 | 平台收入效率与真实贡献利润的冲突 |
| R-ATTRIBUTION | 平台合计转化显著高于可比订单 | 平台归因认领与经营事实可核对性的冲突 |
| R-DATA | 关键字段/口径阻断多个阶段 | 决策需要与可用证据不足的冲突 |

规则必须包含替代解释。例如 landing 下降可能来自页面故障，也可能来自 tracking/consent 变化；在没有对应证据前，两者都只能是假设。

## 8. 主要增长约束

### 8.1 候选评分

每个维度 0–100：

```text
primary_constraint_score =
  0.30 × business_outcome_impact
  + 0.25 × causal_leverage
  + 0.20 × evidence_strength
  + 0.15 × controllability
  + 0.10 × stage_urgency
```

| 维度 | 高分条件 |
| --- | --- |
| business outcome impact | 不处理会直接阻碍 CM3/预算目标 |
| causal leverage | 能解释多个表面症状并改善多个下游指标 |
| evidence strength | 多来源、直接、可重复且口径完整 |
| controllability | 团队能在一个实验周期内改变或验证 |
| stage urgency | 当前窗口不处理会显著增加机会成本 |

### 8.2 决策阈值

- `stable`：top score ≥70、top 与第二名差距 ≥8、evidence_strength ≥60；
- `provisional`：top score 55–69，或 top gap <8，或 evidence_strength 40–59；
- `insufficient_evidence`：top score <55 或 evidence_strength <40；
- 安全、法律、现金断裂或重大声誉风险为 hard boundary，不因总分较低而隐藏。

如果 top 两项接近，优先选择更上游、能解释更多症状且释放最稀缺资源的候选；仍无法区分时不得强行选一项，先推荐价值最高的信息获取动作。

### 8.3 主要方面与阶段转移

输出格式：

```text
diagnosis_status: stable | provisional | insufficient_evidence
constraint_domain: growth_funnel | data_quality | reconciliation | economics_input
funnel_stage: delivery | engagement | landing | commerce | payment | refund_fulfillment | economics | null
constraint_code: stable machine-readable code, for example tracking_quality or missing_cogs
```

`funnel_stage` 只能使用七段漏斗值；数据质量、归因对账、成本输入和实验排序约束必须使用 JSON `null`，不能把 `data`、`tracking_quality`、`ranking_determinism` 当作漏斗阶段。示例：G09 为 `constraint_domain=data_quality, constraint_code=tracking_quality`；G07 为 `constraint_domain=economics_input, constraint_code=missing_cogs`；G05 为 `constraint_domain=reconciliation`；G08 的 hard boundary 为 `currency_reconciliation`；G10 只验证实验排序，不生成伪造的增长漏斗主约束。

主要增长约束输出必须同时包含 `constraint_domain`、`constraint_code`、`funnel_stage` 和证据 ID。`status` 只表示诊断置信状态，不表示候选类型或漏斗阶段。

次要约束必须说明暂缓原因、监控指标和升级阈值，不能被简单忽略。

## 9. LLM 假设生成

### 9.1 输入约束

LLM 接收：主要约束、候选分数、funnel stages、anomalies、driver decomposition、evidence、unknowns、禁止结论。不得要求 LLM重新计算任何指标。

### 9.2 Hypothesis 契约

每个假设必须包含：

- `statement`：可被证明错误的具体陈述；
- `mechanism`：如何影响目标漏斗与 CM3；
- `evidence_ids`：支持证据；
- `counter_evidence_ids`：反对或冲突证据；
- `alternative_explanations`：至少一个；
- `disconfirmation_condition`：什么数据会推翻；
- `next_information`：成本最低的判别数据；
- `confidence`：low/medium/medium-high，不得由 LLM自称 high。

### 9.3 禁止输出

- 未经实验即写“X 导致 Y”；
- 新造数值、基准或行业平均；
- 没有 evidence ID 的确定性结论；
- “优化 creative”“调整受众”等没有机制、预算和停止条件的泛建议；
- 隐藏数据质量、样本或归因限制。

## 10. 实验设计

### 10.1 ExperimentCandidate 必填

- 关联的 `hypothesis_id` 和 `constraint_id`；
- owner；
- 具体改动、control/treatment 与互斥单元；
- 预算上限与持续时间；
- primary metric；
- guardrail metrics；
- 最低样本或最短观察期；
- stop conditions；
- conservative/base/upside CM3 影响区间；
- 风险、依赖和可逆性；
- 默认 `approval.status = pending_review`。

### 10.2 实验评分

每一项归一化为 0–100：

```text
experiment_priority_score =
  0.35 × cm3_impact
  + 0.25 × evidence_confidence
  + 0.15 × speed_to_signal
  + 0.10 × cost_efficiency
  + 0.10 × risk_reversibility
  + 0.05 × learning_value
```

解释：

- `cm3_impact`：基于可审计公式的潜在贡献利润影响；CM3 缺失时最高 40；
- `evidence_confidence`：使用证据质量和 dependency penalty；
- `speed_to_signal`：在更短时间达到有效样本得分更高；
- `cost_efficiency`：实现/流量成本越低得分越高；
- `risk_reversibility`：风险越低、回滚越容易得分越高；
- `learning_value`：能区分多个接近候选时得分更高。

LLM 可生成实验草案，但程序必须校验字段并计算分数。LLM 不得修改权重、原始分项或总分；人工调整只能生成 `manual_override` 记录，保留原分数、调整后顺序、操作者和理由。

### 10.3 排序门

- 数据质量 blocked：不输出实验排序，只输出修复动作；
- 主要约束 insufficient：第一建议必须是信息获取实验；
- reconciliation confidence <50：不得给 campaign 级预算放大实验；
- CM3 为 null：不得声称利润 uplift，只能用转化或净收入区间；
- 稳定主约束最多输出 3 个优先实验，其余进入 appendix。

## 11. 预算与利润影响

每个实验输出：

```text
expected_incremental_cm3 =
  eligible_volume
  × expected_metric_change
  × unit_pre_ad_contribution
  - incremental_ad_spend
  - incremental_variable_cost
  - experiment_setup_cost
```

三种情景：

- conservative：较小效果、完整成本、较高退款/风险折扣；
- base：当前证据最支持的有界估算；
- upside：较好但仍可解释的效果，不作为承诺。

区间来自历史波动、实验最小可检测效果或用户显式假设。没有依据时不输出货币 uplift，只输出公式和所需变量。

预算建议使用上限，不给自动执行命令。推荐预算不得突破用户配置的风险边界；若未提供边界，只能提出“待审批预算范围”。

## 12. What not to do

报告必须列出 1–3 个当前阶段不建议投入的动作，至少说明一项原因：

- 不作用于主要约束；
- 证据不足；
- 样本未成熟；
- 成本/风险高于学习价值；
- 会同时改变多个变量，无法归因；
- 需要先修复数据或支付/履约 hard boundary。

示例：当 CTR 改善而 session-purchase CVR 显著下降时，不优先扩大素材产量；先验证 landing/checkout 断点。

## 13. Human approval checkpoint

状态：

- `pending_review`：默认；
- `approved`：用户接受实验计划；
- `rejected`：用户拒绝；
- `needs_evidence`：先补数据；
- `expired`：分析窗口或数据已过期。

审批必须记录 reviewer、timestamp、decision note、获批预算上限和获批实验 ID。MVP 中 `approved` 的唯一结果是更新本地报告状态，不触发广告平台、商城、邮件或任何外部系统。

## 14. 实验后的证据更新

MVP 采用轻量证据更新，不实现完整贝叶斯实验排序：

- 转化率实验有 successes/trials 时，可用 beta-binomial 更新区间；
- 没有可靠先验时使用弱先验并明确 equivalent sample size；
- 多个相关信号不得被当成独立证据相乘；
- posterior 靠近行动阈值或对先验敏感时，优先继续收集信息；
- 更新结果必须形成新 evidence item，并重新运行主约束和实验评分。

任何概率均为决策支持估算，不是增长或利润保证。
