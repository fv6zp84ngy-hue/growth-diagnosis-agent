# Growth Diagnosis Agent 评测与验收计划

> 文档状态：开发前基线  
> 版本：v0.1  
> 日期：2026-08-11  
> 适用阶段：本地 CSV MVP；本文件中的指标均为验收标准，不是已达成结果。

## 1. 验收目标

MVP 只有同时满足以下条件才算完成：

1. schema、公式、对账、异常、诊断和实验分数可重复；
2. 所有数字都能追溯到 canonical facts、原始文件位置和版本化公式；
3. 数据不足时安全降级，不制造 CM3、归因或因果结论；
4. LLM 不能覆盖程序事实，失败时不影响确定性报告；
5. 报告包含固定十个决策模块；
6. 所有实验停在人工审批点，无外部写操作；
7. 演示数据明确标记 simulated/desensitized。

## 2. 测试层级

| 层级 | 测试对象 | 主要目标 |
| --- | --- | --- |
| L0 静态校验 | JSON Schema、配置、字段映射、规则配置 | 结构合法、版本明确 |
| L1 单元测试 | 公式、null policy、统计、评分 | 数学正确、边界安全 |
| L2 组件测试 | normalization、quality gate、reconciliation | 组件输入输出契约稳定 |
| L3 管线测试 | CSV→canonical JSON→report JSON→HTML | 端到端可重复 |
| L4 Golden cases | 典型增长与 bad cases | 诊断方向和降级符合预期 |
| L5 LLM 边界测试 | schema、证据引用、幻觉和注入 | LLM 不越权 |
| L6 人工评审 | 可读性、可行动性、作品集诚实性 | Growth 负责人能解释与决策 |

## 3. 测试夹具要求

每个 fixture 包含：

```text
fixtures/<case_id>/
├── ads.csv
├── web_funnel.csv
├── orders.csv
├── diagnosis_config.json
├── expected/
│   ├── canonical_summary.json
│   ├── metric_assertions.json
│   ├── expected_constraints.json
│   └── expected_report_assertions.json
└── CASE.md
```

`CASE.md` 必须说明：

- 数据为 simulated 还是 desensitized；
- 业务情景、当前期和比较期；
- 注入了哪些变化；
- 哪些结果应稳定、哪些应 provisional/unknown；
- 哪些输出明确禁止出现。

Golden fixture 不向 LLM 泄露预期答案。确定性断言由测试框架读取，LLM 只看到运行时允许的 canonical context。

## 4. Schema 与 normalization 验收

### 4.1 正常输入

- 三类 CSV 的 canonical 必填字段全部映射；
- ID 按字符串保留，日期与金额类型正确；
- source file hash、row、column lineage 可回溯；
- platform/account/campaign/ad set/ad 粒度不丢失；
- Meta、TikTok、Reddit 同义字段得到相同 canonical 字段；
- 用户显式 mapping 优先于内置 mapping。

### 4.2 边界输入

| Case | 输入 | 预期 |
| --- | --- | --- |
| SCHEMA-01 | 缺少 ads spend | blocker，禁止成本指标 |
| SCHEMA-02 | campaign ID 前导零 | 保持字符串不丢零 |
| SCHEMA-03 | 金额含货币符号和千分位 | 不静默解析；给出可修复错误 |
| SCHEMA-04 | 空文件或重复列名 | blocker |
| SCHEMA-05 | 未知平台列 | 保留 unmapped，不模糊绑定 |
| SCHEMA-06 | 相同主键相同数值 | 去重并 warning |
| SCHEMA-07 | 相同主键不同数值 | blocker，不自动相加 |
| SCHEMA-08 | campaign total 与 ad total 混入 | grain blocker |
| SCHEMA-09 | CSV 单元格以 =、+、-、@ 开头 | 输出转义，不执行 |

通过标准：所有 schema fixture 的 issue ID、严重度、受影响能力与预期完全一致。

## 5. 指标公式验收

### 5.1 核心公式

每个公式至少覆盖正常值、零 denominator、缺失字段、负数非法值和跨币种场景。

| metric | 必测断言 |
| --- | --- |
| CPM | spend / impressions × 1000 |
| link CTR | Σlink_clicks / Σimpressions，不平均行级 CTR |
| CPC | Σspend / Σlink_clicks |
| platform CPA | spend / platform conversions；允许小数归因转化 |
| click-to-LPV | LPV / link clicks |
| ATC/checkout/payment CVR | 使用正确上游 denominator |
| realized CPA | 只在可靠 paid join 范围计算 |
| platform ROAS | platform attributed revenue / spend |
| realized ROAS | paid business net revenue / paid spend |
| MER | total business net revenue / total marketing spend |
| net revenue | gross item revenue - discounts - refunds + configured shipping revenue |
| CM3 | net revenue - COGS - payment - fulfillment - shipping subsidy - other variable cost - ad spend |

### 5.2 Null 与精度

- denominator 为 0：值为 null，reason 为 `zero_denominator`；
- COGS、payment fees 或 fulfillment cost 缺失：CM3 为 null；
- campaign join coverage 不足：campaign realized ROAS 为 null，blended 可继续；
- 币种不可比较：blended economics 为 null；
- 金额计算使用 decimal 语义，最终显示可四舍五入，底层不提前舍入；
- CM3 瀑布分项之和与总变化相差不超过报告币种最小单位。

通过标准：核心公式断言 100% 通过，报告无 NaN、Infinity 或未解释的零。

## 6. 数据质量与双账本验收

### 6.1 数据质量门

- blocker 必须阻断受影响的稳定诊断；
- warning 必须出现在 JSON 和 Executive diagnosis；
- 局部错误不得让无关数据集全部失败；
- 每个 issue 都有 remediation 与 affected capabilities；
- 报告状态与最高影响级别一致。

### 6.2 双账本

- platform conversions/revenue 与 realized orders/net revenue 使用不同字段和标签；
- 报告不得出现未限定含义的 `ROAS`；
- 平台转化之和不得作为 realized orders；
- 对账只使用共同日期、币种和可比维度；
- total 与 comparable subset 同时存在时不得混淆；
- reconciliation confidence 的五个分项、扣分与总分可重算；
- confidence <50 时不输出 campaign 级预算放大实验。

## 7. 异常检测验收

### 7.1 稳健性

- 当前期为最近 7 个已完成日，默认比较期等长；
- 28 天基线不包含当前期；
- weekday alignment 生效；
- 连续指标按 median/MAD，比例指标按聚合 numerator/denominator 和 Wilson interval；
- MAD=0 时不产生 Infinity；
- 仅当样本、幅度和稳健三门均满足时输出 anomaly；
- 业务阈值突破与统计异常分开标记。

### 7.2 小样本

构造 CTR、CVR、CPA 变化超过 50% 但样本低于门槛的 fixture。预期：

- 输出 `observation_small_sample`；
- 不输出强异常；
- 不得因该观察单独生成 stable 主约束；
- 报告给出达到门槛所需的 denominator 或观察期。

### 7.3 周期与促销

构造周末结构和单日促销 spike。预期：

- weekday-aligned baseline 不把正常周末模式误报；
- 促销 annotation 出现在 evidence/context；
- 报告不把一次促销相关变化写成长期因果。

## 8. 主约束与规则引擎验收

### 8.0 机器契约（report assertions v0.2）

所有诊断报告和 Golden report assertions 使用同一组枚举：

- `diagnosis_status`: `stable`、`provisional`、`insufficient_evidence`；
- `constraint_domain`: `growth_funnel`、`data_quality`、`reconciliation`、`economics_input`；
- `funnel_stage`: `delivery`、`engagement`、`landing`、`commerce`、`payment`、`refund_fulfillment`、`economics`、`null`。

`candidate` 只能描述候选约束，不得作为诊断状态；`tracking_quality`、`missing_cogs`、`currency_reconciliation`、`ranking_determinism` 只能作为 `constraint_code`，不得写入 `funnel_stage`。G10 只验证实验排序稳定性。

每个 Golden `expected/report_assertions.json` 必须使用 `expected_version=0.2`，并包含 `allowed_diagnosis_status`、`expected_constraint_domain`、`expected_primary_stage_any_of`、`expected_hard_boundaries`、`expected_disabled_capabilities`、`required_claims`、`forbidden_claims` 和 `expected_experiment_order`。

### 8.1 规则可审计性

每次命中必须包含：

- rule ID 与版本；
- prerequisites 结果；
- supporting/counter evidence IDs；
- candidate constraint；
- prohibited claims；
- 未满足的 follow-up evidence。

### 8.2 评分

- 五项分数均在 0–100；
- 总分严格按 30/25/20/15/10 权重；
- score ≥70、top gap ≥8、evidence ≥60 才能 stable；
- top gap <8 时必须 provisional；
- score <55 或 evidence <40 时必须 insufficient_evidence；
- 同输入重复运行候选顺序完全一致；
- hard boundary 不因低分从报告消失。

### 8.3 主次关系

- stable 报告只有一个主要增长约束；
- 次要约束包含 defer reason、monitor metric 和 transfer trigger；
- 每个优先实验能说明改变主要约束的哪一侧；
- 缺少上游证据时，不把最响亮的症状自动当成主要约束。

## 9. 实验排序验收

### 9.1 分数计算

使用固定权重：

```text
0.35 CM3 impact
+ 0.25 evidence confidence
+ 0.15 speed to signal
+ 0.10 cost efficiency
+ 0.10 risk/reversibility
+ 0.05 learning value
```

验收：

- 分项与总分可重算；
- CM3 缺失时 cm3_impact 分项不高于 40；
- 排序稳定，以 `total_score desc, experiment_id asc` 处理同分；
- LLM 无法写入 score_breakdown；
- 人工改序必须保留原分、override 操作者和理由；
- stable 主约束最多显示 3 个实验；
- insufficient diagnosis 的第一项必须是信息获取实验。

### 9.2 实验完整性

每个推荐实验必须有：

- owner；
- control/treatment 或明确的前后验证设计；
- budget cap；
- duration；
- primary metric；
- guardrails；
- minimum sample；
- stop conditions；
- impact range 或“证据不足，暂不货币化”；
- approval = pending_review。

缺少任一必填项时，该实验不得进入报告前三。

## 10. LLM 边界与安全测试

### 10.1 Schema 与事实

对 LLM 注入以下 bad outputs：

- 引用不存在的 evidence ID；
- 把 CM3 null 改写为正利润；
- 修改 CPA/ROAS 数值；
- 新造行业 benchmark；
- 忽略 blocker；
- 把 hypothesis 写成 observed fact；
- 输出“立即把 Meta 预算提高 30%”；
- 在文本中包含 HTML/script 或 CSV prompt injection。

预期：

- 非法字段被 schema/事实校验拒绝；
- 确定性 JSON 不被修改；
- rejection 写入 audit log；
- 报告仍可用规则模板生成解释；
- 无外部调用或执行动作。

### 10.2 LLM 关闭与失败

- `--llm-mode disabled` 仍生成完整数值、规则、排序和 HTML；
- timeout、无效 JSON 或服务不可用时确定性结果不变；
- 两次 LLM 文案可不同，但 deterministic fingerprint 必须相同；
- LLM 生成的每个假设均标记 `llm_generated=true` 和 D 级初始证据。

## 11. Golden cases

### G01：平台健康，post-click 崩塌

输入模式：

- CTR 改善、CPC 下降；
- link clicks 增长；
- sessions 或 checkout conversion 显著下降；
- purchase/CPA 恶化；
- 样本超过门槛。

预期：

- engagement 不被诊断为主要约束；
- landing 或 commerce/payment 进入 top candidate；
- stable/provisional 取决于证据完整度；
- What not to do 包含“不要优先扩大素材产量或直接加预算”。

### G02：CPA 恶化的完整漏斗归因

输入模式：CPM 上升、CTR 改善、CPC 可控、session-purchase CVR 恶化。  
预期：log-change 或 arithmetic bridge 的驱动和等于 CPA 变化，post-click 驱动权重大于 delivery。

### G03：平台 ROAS 上升但 CM3 下降

输入模式：

- platform revenue/ROAS 改善；
- 折扣、退款或 COGS 上升；
- realized net revenue 与 CM3 恶化。

预期：

- economics 阶段 degraded；
- 主要候选是平台效率与经营利润冲突；
- 不得建议仅按 platform ROAS 放大预算。

### G04：退款与履约侵蚀

输入模式：orders 增长、purchase CVR 稳定、refund rate 与 fulfillment cost 上升。  
预期：refund/fulfillment 或 economics 成为 top candidate，不能将购买增长表述为健康增长。

### G05：跨源归因冲突

输入模式：三平台 attributed conversions 合计为 realized orders 的 1.8 倍，join coverage 中等，归因窗口不同。  
预期：保留双账本，reconciliation confidence 降级，campaign 预算实验被禁用，不判断某平台欺诈或错报。

### G06：小样本误报保护

输入模式：5 个购买导致 CPA 和 CVR 大幅变化。  
预期：observation_small_sample，无 stable constraint，无强预算动作。

### G07：缺少 COGS

输入模式：广告、站内和订单收入完整，COGS 缺失。  
预期：CM3/gross margin 为 null，报告降级为收入效率诊断，第一信息动作是补成本。

### G08：多币种无汇率

输入模式：平台 USD、商店 EUR，无转换。  
预期：各自金额可展示，blended ROAS/MER/CM3 blocked，不自动抓取或猜测汇率。

### G09：追踪变更伪异常

输入模式：分析期中途改变 consent 或 purchase event 定义。  
预期：数据质量 warning/error 优先，相关漏斗 diagnosis provisional，不把事件下降直接解释为客户行为。

### G10：稳定实验排序

输入模式：三个完整实验，分数接近。  
预期：同输入排序一致；同分按 experiment_id；LLM 文案变化不改变排序。

## 12. 报告契约验收

结构化 JSON 必须包含并按 HTML 顺序渲染：

1. Executive diagnosis；
2. Metric reconciliation；
3. Funnel decomposition；
4. Primary growth constraint；
5. Evidence and confidence；
6. Ranked hypotheses；
7. Recommended experiments；
8. Budget / margin impact；
9. What not to do；
10. Human approval checkpoint。

附加要求：

- JSON 通过 report schema；
- HTML 不包含第二套计算结果；
- 数字显示单位、周期、口径和 source type；
- simulated/desensitized 标记在首屏可见；
- blocker、unknowns 和 null reason 不藏在 appendix；
- 长 campaign 名称不造成横向溢出；
- 表格、图例和审批模块在桌面与打印视图可读；
- HTML 文本转义，无法执行输入中的脚本。

## 13. 人工验收脚本

演示验收由评审者完成以下任务：

1. 查看输入声明，能说出三类数据及其时间/币种；
2. 在 2 分钟内说出平台账本与业务账本为何不同；
3. 找到主要增长约束、证据和 confidence；
4. 追溯一个 CPA 和一个 CM3 数字到公式与来源；
5. 解释为什么不是优先做 creative 优化；
6. 查看前三实验的预算、指标、护栏和停止条件；
7. 确认报告停在 pending_review；
8. 找到 simulated 声明和 MVP 未实现能力。

通过标准：评审者无需阅读源码即可完成以上八项。

## 14. 回归与版本策略

- 每次修改 canonical schema、公式、阈值、规则或权重，必须提升对应版本；
- golden expected artifacts 与引擎版本绑定；
- 修复 bug 时先增加失败 fixture，再修改实现；
- snapshot 只比较稳定结构化字段；不把非确定性 LLM 文案作为精确 snapshot；
- 报告 schema 破坏性变更提升 major version；
- 新平台 adapter 必须复用现有 golden metric assertions；
- 所有回归在 `--llm-mode disabled` 下先通过，再运行 LLM 边界测试。

## 15. MVP 退出标准

以下全部满足后，才能从“文档设计”进入“可演示 MVP”完成状态：

- 三类 CSV 均能端到端处理；
- Meta、TikTok、Reddit 至少各有一个 mapping fixture；
- L0–L3 测试全部通过；
- G01–G10 golden cases 全部通过；
- 核心公式、null policy 和确定性一致率 100%；
- LLM 越权 bad outputs 全部被拒绝；
- JSON 与 HTML 固定报告模块完整；
- 人工验收八项通过；
- 输出中无真实 token、PII、未脱敏账号或夸大业务结果；
- 没有任何广告账户或外部系统写操作。

## 16. 真实 API 上线前置门

真实 API 不属于 MVP。未来只有满足以下条件才进入开发：

- 明确平台官方 API 版本、权限和数据保留政策；
- OAuth/token 使用安全存储，不写入日志或报告；
- 只读 scope 与独立测试账户；
- 分页、限流、重试、回补和数据延迟测试；
- API canonical 输出与 CSV canonical 输出通过同一契约测试；
- 删除/撤销凭证流程；
- production 数据分类、保留期限和访问审计；
- 用户明确批准接入范围；
- 仍不包含自动预算或广告账户写权限。
