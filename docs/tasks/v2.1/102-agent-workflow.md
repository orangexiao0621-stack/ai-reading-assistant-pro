# 任务 102：Agent 规划与工作流

## 目标

实现 Agent 工作流：模型规划步骤 → 逐步调用任务 101 工具收集证据 → 生成带引用分层回答，返回回答、证据卡和执行轨迹。

## 允许修改

- 新增 `src/agent_workflow.py`
- 新增 `tests/test_agent_workflow.py`
- 新增 `docs/reports/v2.1/102-agent-workflow-report.md`

## 禁止范围

- 不改 V2.0 模块和任务 101 的 tools/trace 接口，只读复用。
- 不做失败重试策略（任务 103）、MCP、Skill、界面。
- 不新增第三方依赖，不提交 Git，不读取或输出 `.env`。

## 实现要求

- `PlanStep`：tool_name、arguments、purpose。
- `AgentResult`：answer（复用 models.Answer）、evidence_cards、trace、plan。
- `run_agent(question, course_id, store, embedding_provider, chat_provider, max_steps=5)`：
  1. 校验问题非空、max_steps 为正整数且不超过 10。
  2. 规划：把可用工具说明和问题发给 chat_provider，要求返回 JSON `{"steps": [{"tool": ..., "arguments": {...}, "purpose": ...}]}`；校验结构、步数上限、工具名必须在注册表内，不合法抛中文 ValueError。
  3. 执行：逐步 call_tool，收集 search_materials 返回的证据，证据编号全局重新编号避免多次检索冲突。
  4. 生成：把全部证据发给 chat_provider，要求返回与 V2.0 相同的 JSON 字段（concise_explanation、detailed_explanation、insufficient_evidence、has_conflict、cited_evidence）；校验引用编号存在。
  5. 无证据时返回 insufficient_evidence=True，不调用生成。
- chat_provider 复用 qa_service.ChatProvider 协议；测试用假 Provider 按调用顺序返回规划和生成 JSON。

## 验收标准

- 全部单元测试通过，不联网、不调用真实 API。
- 覆盖：单步规划、多步规划、规划 JSON 不合法、未知工具、超步数、无证据、引用不存在、轨迹完整记录。
- 交接报告写明实现、测试结果、已知局限。
