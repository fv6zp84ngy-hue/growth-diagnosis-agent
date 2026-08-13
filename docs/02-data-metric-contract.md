# Growth Diagnosis Agent 数据与指标契约

> 文档状态：开发前基线  
> 版本：v0.1  
> 日期：2026-08-11  
> 原则：原始数据只读、派生计算可追溯、缺失不等于零、平台账本不覆盖业务账本。

## 1. 契约目标

本文件定义 MVP 唯一的数据与公式口径。平台 adapter、CSV importer、指标引擎、诊断规则和报告均必须消费相同的 canonical schema，不得各自解释字段。

数据分三层：

1. **Source Data**：用户上传的原始 CSV，保持不变；
2. **Canonical Facts**：标准字段、统一类型、保留 lineage；
3. **Metrics and Diagnosis**：只从 canonical facts 计算，不直接引用散落的原始列。

## 2. 通用数据约定

### 2.1 文件格式

- UTF-8 CSV，首行为唯一字段名；
- 小数点使用 `.`，数字列不得包含已格式化的货币字符串；
- 日期使用 `YYYY-MM-DD`，时间戳使用 ISO 8601；
- 币种使用 ISO 4217 三位代码；
- ID 按字符串读取，保留前导零；
- 空值使用空单元格或 `null`，不得用 `N/A`、`-`、`unknown` 混入数值列；
- 所有金额必须提供对应币种或声明为已经转换到 reporting currency。

### 2.2 默认粒度

MVP 默认以“日”为时间粒度。维度从细到粗为：

```text
date
→ platform
→ account
→ campaign
→ ad_group/ad_set
→ ad
→ landing_page
→ utm_source / utm_medium / utm_campaign / utm_content
```

每一行必须声明自己的 `grain`。同一数据集中不得把 account total、campaign total 和 ad total 当成可相加事实。存在多层汇总时，必须选择一个一致层级进入计算，其余层级只作校验。

### 2.3 主键

| fact_type | canonical 主键 |
| --- | --- |
| `ads_performance_daily` | date + platform + account_id + campaign_id + ad_group_id + ad_id + attribution_setting |
| `web_funnel_daily` | date + source/medium + campaign_key + landing_page_id + device? |
| `order_economics_daily` | date + channel_key + campaign_key? + store_id + reporting_currency |

可选维度只在整份数据中口径一致时进入主键。主键完全重复且数值相同可去重并记录 warning；主键相同但数值不同为 blocker，不自动相加。

## 3. 广告数据契约

### 3.1 Canonical schema：ads_performance_daily

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `date` | date | 是 | 平台账户时区下的自然日 |
| `platform` | enum | 是 | meta / tiktok / reddit |
| `account_id` | string | 是 | 广告账户 ID |
| `campaign_id` | string | 是 | campaign ID |
| `campaign_name` | string | 否 | 展示字段，不作连接主键 |
| `ad_group_id` | string | 否 | Meta ad set、TikTok ad group、Reddit ad group |
| `ad_group_name` | string | 否 | 展示字段 |
| `ad_id` | string | 否 | 广告或 creative delivery 单元 ID |
| `ad_name` | string | 否 | 展示字段 |
| `objective` | string | 否 | 平台优化目标 |
| `currency` | string | 是 | 账户金额币种 |
| `spend` | decimal | 是 | 平台实际花费，非预算 |
| `impressions` | integer | 是 | 曝光次数 |
| `reach` | integer | 否 | 去重触达 |
| `clicks_all` | integer | 否 | 全部点击 |
| `link_clicks` | integer | 是 | 指向站外的链接点击 |
| `landing_page_views` | integer | 否 | 平台测得的落地页浏览 |
| `platform_conversions` | decimal | 否 | 平台归因购买；允许模型归因小数 |
| `platform_revenue` | decimal | 否 | 平台归因购买价值 |
| `attribution_setting` | string | 是 | 如 7d_click_1d_view |
| `source_exported_at` | timestamp | 否 | 导出时间 |

规则：

- 诊断 CTR/CPC 默认使用 `link_clicks`，不使用 clicks_all；
- `platform_conversions` 和 `platform_revenue` 只进入平台账本；
- 不提供 landing_page_views 时，landing 阶段使用 web CSV，不能将 link_clicks 当作页面成功加载；
- spend、impressions 和 clicks 不得为负；退款不写入广告事实。

### 3.2 平台字段映射

字段名会随导出语言和 API 版本变化，以下是 MVP 别名，不是平台 API 的永久承诺。映射必须记录 `mapping_version`。

| canonical | Meta 常见导出 | TikTok 常见导出 | Reddit 常见导出 |
| --- | --- | --- | --- |
| date | Day / Reporting starts | Date | Date |
| account_id | Account ID | Advertiser ID | Account ID |
| campaign_id | Campaign ID | Campaign ID | Campaign ID |
| ad_group_id | Ad set ID | Ad group ID | Ad Group ID |
| ad_id | Ad ID | Ad ID | Ad ID |
| spend | Amount spent | Cost | Spend |
| impressions | Impressions | Impressions | Impressions |
| reach | Reach | Reach | — |
| link_clicks | Link clicks | Clicks (destination) | Clicks |
| landing_page_views | Landing page views | Landing Page View | — |
| platform_conversions | Purchases | Complete Payment | Purchases |
| platform_revenue | Purchases conversion value | Complete Payment Value | Purchase Value |

映射优先级：

1. 用户显式 mapping；
2. 版本化平台模板；
3. 精确列名别名；
4. 无法确定则 `unmapped`，禁止模糊字符串自动绑定金额或转化字段。

## 4. 站内漏斗数据契约

### 4.1 Canonical schema：web_funnel_daily

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `date` | date | 是 | reporting timezone 下自然日 |
| `source` | string | 是 | 规范化流量来源 |
| `medium` | string | 否 | paid_social、cpc 等 |
| `campaign_key` | string | 否 | 优先平台 campaign_id，其次 UTM campaign |
| `landing_page_id` | string | 否 | URL 规范化后的稳定 ID |
| `device` | enum | 否 | mobile / desktop / tablet / other |
| `sessions` | integer | 是 | 会话口径，定义必须全期一致 |
| `landing_page_views` | integer | 否 | 若 sessions 已限定入口页，可二者相同但需声明 |
| `add_to_carts` | integer | 否 | 去重或事件次数需在 config 声明 |
| `checkout_starts` | integer | 否 | 开始结账 |
| `payment_attempts` | integer | 否 | 支付提交或支付尝试 |
| `web_purchases` | integer | 是 | 站内测得购买事件 |
| `web_purchase_revenue` | decimal | 否 | 分析工具记录收入，仅作站内账本参考 |
| `currency` | string | 否 | 有金额时必填 |

站内漏斗可以缺少中间事件，但缺失阶段必须为 `unknown`，不能用前后两个事件插值。若事件定义、去重方式或 consent 覆盖率在分析期发生变化，需作为数据质量 issue。

### 4.2 Channel key 规范化

推荐连接优先级：

1. 平台 campaign ID 被完整写入 UTM 或站内字段；
2. `utm_source + utm_medium + utm_campaign` 显式映射；
3. 仅 channel/day 级连接；
4. 无法连接时只做 blended business ledger，不给 campaign 级 realized ROAS。

名称相似不构成可靠连接。系统不得仅凭 campaign_name 的模糊匹配将订单归因到广告。

## 5. 订单经济数据契约

### 5.1 Canonical schema：order_economics_daily

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `date` | date | 是 | 订单确认日；退款另按配置归属 |
| `store_id` | string | 是 | 商店或站点 ID |
| `channel_key` | string | 是 | paid_social / organic / direct 等 |
| `campaign_key` | string | 否 | 有可靠归因时提供 |
| `currency` | string | 是 | 原始金额币种 |
| `orders` | integer | 是 | 去重有效订单数 |
| `gross_item_revenue` | decimal | 是 | 折扣、退款、税前商品收入基数 |
| `discounts` | decimal | 是 | 正数表示收入扣减 |
| `refunds` | decimal | 是 | 正数表示收入扣减 |
| `sales_tax` | decimal | 否 | 代收税；配置决定是否从原始收入剔除 |
| `shipping_revenue` | decimal | 否 | 向客户收取的运费 |
| `cogs` | decimal | 条件必填 | 计算 gross profit/CM3 必须提供 |
| `payment_fees` | decimal | 条件必填 | 计算 CM3 必须提供或提供明确估算规则 |
| `fulfillment_cost` | decimal | 条件必填 | 仓配、包材和出库变动成本 |
| `shipping_subsidy` | decimal | 否 | 商家承担且未含 fulfillment 的运费 |
| `other_variable_cost` | decimal | 否 | 可归属于订单的其他变动成本 |
| `cancelled_orders` | integer | 否 | 已取消订单 |
| `returned_orders` | integer | 否 | 发生退货的订单 |

`cogs/payment_fees/fulfillment_cost` 只要有一个缺失，CM3 即为 `null`，除非配置中提供显式、可审计的估算公式。估算必须标为 `estimated`，显示公式和置信度。

### 5.2 收入与退款时间口径

MVP 默认：

- 订单按 order date 进入收入和订单数；
- 退款金额按 refund event date 进入当期经营损益；
- 若用户提供 cohort-adjusted refunds，可选择将退款回写原订单 cohort，但不能与 event-date 退款混用；
- cancelled orders 不计入有效 orders；
- sales tax 作为代收款，不计入 net revenue；
- shipping revenue 是否进入 net revenue 由配置明确，默认不进入。

## 6. 时间、币种与归因

### 6.1 时区

- 每个数据集声明 source timezone；
- 先转换到 reporting timezone，再聚合到日；
- 仅日粒度且无法重新转换时，必须检查平台账户时区与商城时区；不一致会降低 reconciliation confidence；
- 分析期不得包含 reporting timezone 下的未完成当天。

### 6.2 币种

- 单一数据集的金额列只能对应一个显式币种；
- 多币种必须提供 `fx_rate_to_reporting_currency` 和 `fx_rate_date`，或上传已转换列；
- MVP 不联网获取汇率；
- 缺少汇率时可报告各币种原值，但禁止计算 blended ROAS、MER 或 CM3。

### 6.3 归因元数据

`AttributionContext` 至少记录：

- 平台 click/view window；
- 平台 attribution model；
- 站内/business ledger attribution model；
- 数据导出时间与可能的转化回补延迟；
- 可比较的最细粒度；
- 是否包含 view-through conversion。

平台归因设置只作为平台事实保留。系统不会把平台 7d click/1d view 转化改写成订单系统口径。

## 7. 数据质量规则

### 7.1 严重度

| 严重度 | 含义 | 行为 |
| --- | --- | --- |
| `info` | 口径说明，不影响计算 | 记录 |
| `warning` | 结果仍可用但受限制 | 显示并降低 confidence |
| `error` | 局部指标不可用 | 受影响字段返回 null |
| `blocker` | 可能生成错误经营结论 | 阻断受影响诊断或全局报告 |

### 7.2 必须实现的规则

| rule_id | 检查 | 默认严重度 |
| --- | --- | --- |
| DQ-SCHEMA-001 | 必填列缺失 | blocker |
| DQ-TYPE-001 | 数字/date 无法解析 | error |
| DQ-KEY-001 | 主键重复且数值冲突 | blocker |
| DQ-RANGE-001 | spend、impressions、clicks、orders 或成本为负 | error |
| DQ-FUNNEL-001 | 下游事件显著大于上游且口径未解释 | warning |
| DQ-GRAIN-001 | 同一数据混入可重复相加的多层汇总 | blocker |
| DQ-DATE-001 | 分析期日期缺失或包含未完成日 | warning/error |
| DQ-CURRENCY-001 | 币种不同且无汇率 | blocker for blended economics |
| DQ-TZ-001 | source timezone 缺失或跨源不一致 | warning |
| DQ-ATTR-001 | 跨源 attribution window 不兼容 | warning |
| DQ-FRESH-001 | 数据导出早于归因回补窗口结束 | warning |
| DQ-COST-001 | CM3 所需成本缺失 | error for CM3 |
| DQ-JOIN-001 | campaign/channel 连接覆盖低 | warning |

## 8. 指标字典

所有比率先汇总 numerator 与 denominator，再相除；不得直接平均行级比率。除数为零返回 null。

### 8.1 广告与参与指标

| metric_id | 公式 | 单位 |
| --- | --- | --- |
| `spend` | Σ spend | currency |
| `cpm` | spend / impressions × 1000 | currency |
| `link_ctr` | link_clicks / impressions | % |
| `cpc` | spend / link_clicks | currency |
| `frequency` | impressions / reach | ratio |
| `platform_cpa` | spend / platform_conversions | currency |
| `platform_roas` | platform_revenue / spend | ratio |

### 8.2 站内漏斗指标

| metric_id | 公式 | 解释 |
| --- | --- | --- |
| `click_to_lpv_rate` | landing_page_views / link_clicks | 点击后成功到达 |
| `lpv_to_session_rate` | sessions / landing_page_views | 仅口径可比较时计算 |
| `add_to_cart_rate` | add_to_carts / sessions | 会话到加购 |
| `checkout_start_rate` | checkout_starts / add_to_carts | 加购到 checkout |
| `payment_attempt_rate` | payment_attempts / checkout_starts | checkout 到支付提交 |
| `payment_success_rate` | web_purchases / payment_attempts | 支付成功 |
| `session_purchase_cvr` | web_purchases / sessions | post-click 主转化率 |

若没有 payment_attempts，不得用 checkout_starts 伪装支付尝试；payment stage 标为 unknown。

### 8.3 业务经济指标

默认公式：

```text
net_revenue =
  gross_item_revenue
  - discounts
  - refunds
  + shipping_revenue_if_configured

gross_profit = net_revenue - cogs

pre_ad_contribution =
  gross_profit
  - payment_fees
  - fulfillment_cost
  - shipping_subsidy
  - other_variable_cost

cm3 = pre_ad_contribution - ad_spend
cm3_margin = cm3 / net_revenue
```

| metric_id | 公式 | 说明 |
| --- | --- | --- |
| `realized_orders` | Σ orders | 业务账本有效订单 |
| `net_revenue` | 上述公式 | 税不作为收入 |
| `aov` | net_revenue / orders | 退款调整后 AOV |
| `refund_rate_value` | refunds / (gross_item_revenue - discounts) | 金额退款率 |
| `gross_margin` | gross_profit / net_revenue | 缺 COGS 时 null |
| `realized_cpa` | paid ad spend / attributed paid orders | 仅可靠 paid channel 连接范围 |
| `realized_roas` | attributed paid net revenue / paid ad spend | 业务账本 ROAS |
| `mer` | total net revenue / total marketing spend | blended 经营效率 |
| `cm3` | pre_ad_contribution - ad_spend | 北极星金额 |
| `cm3_margin` | cm3 / net_revenue | 北极星率 |

### 8.4 Null 与估算策略

| 情况 | 输出 |
| --- | --- |
| denominator = 0 | value = null，reason = zero_denominator |
| 字段缺失 | value = null，reason = missing_required_field |
| 币种不可比较 | value = null，reason = currency_not_comparable |
| campaign join 不可靠 | campaign-level value = null；保留 blended |
| 成本由显式费率估算 | value 可计算，source_type = estimated |
| 成本既缺失又无估算 | CM3/gross margin = null，绝不按 0 |

## 9. 双账本与对账契约

### 9.1 两套账本

**平台归因账本**

- spend、impressions、clicks；
- platform_conversions；
- platform_revenue；
- platform CPA/ROAS；
- 平台 attribution metadata。

**业务实现账本**

- sessions、web purchases；
- realized orders、net revenue；
- discounts、refunds、COGS、变动成本；
- realized CPA/ROAS、MER、CM3。

两套账本同时存在。平台账本用于解释广告系统如何看待转化，业务账本用于经营结果。任何报告不得将二者拼成一个未命名的 `revenue` 或 `ROAS`。

### 9.2 对账指标

```text
conversion_variance =
  platform_conversions - comparable_business_orders

conversion_variance_rate =
  conversion_variance / comparable_business_orders

revenue_variance =
  platform_revenue - comparable_business_net_revenue

revenue_variance_rate =
  revenue_variance / comparable_business_net_revenue

join_coverage =
  business_orders_joined_to_common_grain / eligible_business_orders
```

差异不自动解释为平台“错报”。潜在原因包括归因窗口、view-through、跨设备、consent、退款时点、多个平台重复认领和站内追踪缺失。

### 9.3 Reconciliation confidence

五个维度各打 0–100 分：

```text
reconciliation_confidence =
  0.30 × data_completeness
  + 0.25 × join_coverage
  + 0.20 × attribution_compatibility
  + 0.15 × time_currency_alignment
  + 0.10 × data_freshness
```

所有分项先限制在 0–100，总分也限制在 0–100。

| 分数 | 解释 | 允许结论 |
| --- | --- | --- |
| 85–100 | high | 可作摘要结论，仍保留双账本 |
| 70–84 | fairly_strong | 可作方向判断，内联说明限制 |
| 50–69 | moderate | 仅作 bounded estimate，不作预算放大 |
| 30–49 | weak | 只进入风险与证据缺口 |
| <30 | unsupported | 不输出跨源归因结论 |

## 10. 聚合与连接规则

- 金额、数量先在同币种同粒度求和；
- 比率由聚合后的 numerator/denominator 重算；
- campaign/ad 维度只能与明确 ID/UTM 映射的 business facts 连接；
- blended 指标按 date/channel 汇总，不把 organic revenue 分配给 paid campaign；
- 平台之间的 attributed conversions 可并列展示，但不得求和后当作真实 orders；
- 对账只使用当前期和比较期都覆盖的数据范围；
- 维度 coverage 不一致时，报告同时展示 total 与 comparable subset，禁止用 subset 冒充 total。

## 11. Canonical lineage

每个派生值必须能够返回：

```text
metric observation
→ formula version
→ canonical row IDs
→ source dataset ID
→ source file hash + row numbers + source columns
```

报告默认不展示所有行号，但 JSON 中保留 lineage 摘要；审计模式可展开。LLM 只能引用 `observation_id/evidence_id`，不能制造新的 lineage。

## 12. API Adapter 一致性要求

未来 Meta、TikTok、Reddit 或电商 API adapter 必须：

- 输出与 CSV importer 完全相同的 canonical facts；
- 保留 API endpoint、请求时间、账户时区、币种和 attribution setting；
- 保存分页完整性和回补延迟状态；
- 经过相同的数据质量与公式引擎；
- 不因 API 提供平台预计算指标而跳过本地重算；
- 平台预计算指标只用于 reconciliation spot check。
