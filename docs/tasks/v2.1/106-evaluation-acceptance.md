# 任务 106：评测复测与 V2.1 验收准备

## 目标

让固定评测集能对 Agent 工作流复测，更新版本文档，为 v2.1.0 发布做准备。真实评测运行由 orange 确认费用后执行，Codex 不自行调用真实模型。

## 允许修改

- 修改 `src/evaluation.py`、`scripts/run_evaluation.py`：增加 Agent 模式评测入口，结果写入 `evals/results/v2.1`。
- 修改 `tests/test_evaluation.py`。
- 修改 `README.md`、`CHANGELOG.md`：补充 V2.1 功能、运行方式（Python 3.13、MCP 配置示例）、已知局限；CHANGELOG 增加 v2.1.0 条目但指标留待真实复测后填写，不得编造。
- 新增 `docs/reports/v2.1/106-evaluation-acceptance-report.md`。

## 具体要求

1. 评测脚本增加 `--agent` 参数：用 `run_agent` 回答同一套 19 题，指标口径与 V2.0 一致（检索命中、引用正确、无答案识别、平均延迟），另记录平均工具调用次数与重试次数。
2. 结果 JSON 包含模式、指标和逐题结果，文件名带时间戳。
3. 测试用假 Provider 验证 Agent 模式评测逻辑，不联网。
4. 不改评测题与标注，不新增依赖，不改数据库结构，不提交 Git，不读 `.env`。

## 验收标准

- `python scripts/run_evaluation.py --agent --no-rerank --limit 2` 可运行（真实运行由 orange 执行）。
- 全部单元测试通过，报告记录测试数与手动验证命令。
- README 与 CHANGELOG 与实际功能一致，无编造指标。
