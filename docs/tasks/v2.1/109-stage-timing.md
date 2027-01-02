# 任务 109：评测分阶段耗时（V2.1.1 优化包 1/3）

先读 AGENTS.md、docs/project-plan.md、docs/learning/v2.1/109-stage-timing.md。

## 目标

评测结果记录每题分阶段耗时：规划、检索、生成、自检、查询改写、JSON 重试。复用现有执行轨迹，不新造计时体系。

## 允许修改

- src/evaluation.py、scripts/run_evaluation.py、tests/test_evaluation.py
- 新建 docs/reports/v2.1/109-stage-timing-report.md

## 要求

- 每题结果增加 stage_latency_ms 字段，按阶段汇总毫秒数；没有发生的阶段为 0 或缺省，口径在报告说明。
- 异常题记录已消耗的总时间和已完成阶段耗时，不再记 0。
- 旧指标口径不变：检索命中、引用正确、无答案识别、平均延迟、工具调用、重试次数。
- 不改评测题和标注；不新增依赖；不改数据库结构；不提交 Git；不读 .env。
- 测试用假 Provider，验证分阶段字段存在且汇总正确。

## 验收

全部单元测试通过；报告说明阶段口径、局限和改进建议。真实效果由 orange 复测 19 题确认。
