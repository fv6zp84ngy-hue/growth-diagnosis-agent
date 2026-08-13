# Growth Diagnosis Agent Threat Model

## 资产

1. 原始广告、站内漏斗和订单 CSV。
2. 订单经济字段、成本、退款和履约信息。
3. canonical facts、诊断报告、实验建议和审批记录。
4. 本机文件路径、运行 manifest 和审计日志。

## 信任边界

```text
用户本地文件
  -> CSV ingestion / quality gate
  -> canonical facts / deterministic engines
  -> canonical JSON report
  -> 静态 HTML / 本地审批
```

LLM（若由用户在外部环境调用）只能接收脱敏、结构化的 `llm-context.json`；它不接收原始 CSV，不能改写程序计算、评分或审批状态。

## 主要威胁与控制

| 威胁 | 控制 | 结果 |
|---|---|---|
| 超大文件、超宽表、超长字段 | 单文件/总大小、行数、列数和字段限制 | 明确拒绝，不进入计算 |
| CSV 公式/HTML 注入 | 原样视为文本；HTML 全量转义；不执行 CSV 内容 | 只展示，不执行 |
| PII 泄露 | PII-like 列名拒绝；report/LLM/audit 不保存原始值 | 降低误传风险 |
| 重复或冲突主键 | schema 检查与 quality blocker | 不静默合并冲突事实 |
| 路径穿越、输入/输出冲突、覆盖文件 | 显式 `--out`、冲突检测、拒绝覆盖、拒绝 symlink | 保持本地文件边界 |
| 临时文件半写入 | fsync 后原子 replace | 产物完整或不落地 |
| 网络/外部系统副作用 | 静态搜索、无网络依赖、无投放接口、无 API key | 仅本地决策支持 |
| LLM 篡改事实或预算 | validated context、程序拥有计算与排序、审批永远本地 pending | 不形成执行指令 |
| 缺失成本被当作零 | economics/CM3 null policy | 不虚构利润 uplift |

## 明确不解决

本项目不提供 OS 沙箱、密钥管理、DLP、恶意文件杀毒、生产级多租户隔离、用户级归因隐私模型或真实 API 权限管理。生产部署前必须另做安全评审。

## 验收证据

- `python3 -m unittest discover -s tests -q`
- `python3 scripts/phase7_eval.py`
- secret/PII/绝对路径扫描
- `rg` 静态检查网络调用、自动投放、`eval/exec` 和 `.venv` subprocess launcher
