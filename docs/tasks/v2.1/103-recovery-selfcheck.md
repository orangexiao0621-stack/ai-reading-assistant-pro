# 任务 103：失败恢复与证据自检

## 目标

在任务 102 工作流上增加：工具调用有限重试、证据不足时查询改写再检索、回答引用自检。

## 允许修改

- 修改 `src/agent_workflow.py`
- 修改 `tests/test_agent_workflow.py`
- 新增 `docs/reports/v2.1/103-recovery-selfcheck-report.md`

## 禁止范围

- 不改 tools/trace 接口和 V2.0 模块。
- 不做 MCP、Skill、界面、长任务持久化。
- 不新增第三方依赖，不提交 Git，不读取或输出 `.env`。

## 实现要求

- `run_agent` 增加参数 `max_retries=2`（0 到 3 的整数校验）。
- 工具调用失败时重试，参数校验类错误不重试；每次尝试都记轨迹；重试耗尽抛中文 ValueError 并保留轨迹。
- 证据自检：生成回答后用规则检查引用编号存在且证据摘录非空；再调用 chat_provider 自检，返回 JSON `{"supported": 布尔, "unsupported_claims": [字符串]}`；不通过时把 unsupported_claims 写入结果并标记 insufficient_evidence=True，不静默删除回答。
- 查询改写：首次检索无证据或自检不通过时，调用 chat_provider 改写查询（JSON `{"queries": [字符串]}`，最多 3 条），逐条检索合并证据后重新生成一次；只改写一轮。
- AgentResult 增加字段：retry_count、rewritten_queries、unsupported_claims，带默认值保持兼容。

## 验收标准

- 全部单元测试通过，不联网、不调用真实 API。
- 覆盖：重试成功、重试耗尽、参数错误不重试、自检通过、自检不通过触发改写、改写后仍无证据、改写只一轮。
- 交接报告写明实现、测试结果、已知局限。
