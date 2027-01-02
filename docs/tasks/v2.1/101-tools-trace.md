# 任务 101：工具层与执行轨迹

## 目标

把混合检索、查资料库、引用校验包装为标准工具，建立工具注册表和执行轨迹记录，为任务 102 Agent 工作流和任务 104 MCP Server 提供统一接口。

## 允许修改

- 新增 `src/tools.py`
- 新增 `src/trace.py`
- 新增 `tests/test_tools.py`
- 新增 `tests/test_trace.py`
- 新增 `docs/reports/v2.1/101-tools-trace-report.md`

## 禁止范围

- 不改 V2.0 现有模块（qa_service、storage、hybrid_retrieval 等只读复用）。
- 不做 Agent 规划、MCP、Skill、界面。
- 不新增第三方依赖。
- 不读取或输出 `.env` 内容；轨迹不记录密钥。
- 不提交 Git。

## 实现要求

### src/trace.py

- `TraceStep`：step_id、tool_name、arguments（字典）、status（success/failed）、started_at、duration_ms、error（可空）。
- `ExecutionTrace`：add_step、steps 列表、to_dict 导出、成功/失败计数。
- 参数记录前过滤疑似密钥字段（键名含 key/token/secret/password 时值替换为 `***`）。

### src/tools.py

- `ToolSpec`：name、description、parameters（JSON Schema 风格字典）。
- `ToolRegistry`：register、get、list_specs；重名注册报错；未知工具调用报错。
- 三个工具工厂函数，注入依赖（store、embedding_provider 等），不自己读环境变量：
  - `search_materials(course_id, question, top_k=6)`：复用 search_hybrid，返回证据卡字典列表（evidence_id、filename、role、location、excerpt、relevance）。
  - `list_documents(course_id)`：返回资料文件名、角色、页数。
  - `verify_citations(cited_ids, available_ids)`：返回 valid 布尔值和 invalid_ids 列表。
- `call_tool(registry, name, arguments, trace)`：校验参数类型，执行并写入轨迹；工具抛错时轨迹记 failed 并把错误转为中文 ValueError，不吞错。

## 验收标准

- 全部单元测试通过（原有 74 项加新增），测试用假 Provider 和临时数据库，不联网、不调用真实 API。
- 覆盖：注册/重名/未知工具、三个工具正常与参数错误、轨迹成功与失败记录、密钥字段过滤。
- 交接报告写明实现内容、测试结果、已知局限。
