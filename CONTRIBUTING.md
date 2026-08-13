# Contributing

感谢贡献。请保持项目的核心边界：本地 CSV、确定性计算、双账本、CM3 null policy、LLM 不覆盖事实、实验不自动执行。

## 开发

```bash
python3 -m unittest discover -s tests -q
python3 scripts/phase7_eval.py
python3 scripts/build_skill_package.py
```

不要提交真实客户数据、凭证、PII、绝对路径、`.venv`、`__pycache__`、`.DS_Store`、重复运行产物或本地审批记录。新增规则必须添加对应 unit test 或 Golden assertion，并说明是否改变 schema、报告指纹或公开边界。

## Pull request

请说明：变更范围、输入/输出契约影响、测试命令、Golden 结果、是否改变安全边界，以及任何已知限制。不要把 simulated fixture 结果描述成生产业务结果。
