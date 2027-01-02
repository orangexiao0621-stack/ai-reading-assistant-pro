# 任务 104：MCP Server

## 目标

用官方 MCP Python SDK 把任务 101 三个只读工具暴露为 MCP Server，stdio 传输，可被外部 MCP 客户端发现和调用。

## 允许修改

- 新增 `src/mcp_server.py`
- 新增 `scripts/run_mcp_server.py`
- 新增 `tests/test_mcp_server.py`
- 修改 `requirements.txt`（追加 mcp 依赖并锁定版本）
- 新增 `docs/reports/v2.1/104-mcp-server-report.md`

## 禁止范围

- 不改 tools/trace/agent_workflow 和 V2.0 模块接口。
- 只暴露只读工具，不暴露写入、删除、文件访问。
- 不做 HTTP 传输、Skill、界面。
- 不提交 Git，不读取或输出 `.env` 内容；服务器不向 stdout 打印日志。

## 实现要求

- 安装官方 `mcp` 包（pip），在 requirements.txt 锁定实际安装版本；若安装失败，在报告中说明并停止，不要用非官方替代。
- `create_mcp_server(store, embedding_provider)` 工厂：用 SDK 的 MCPServer 注册三个工具，函数签名带类型标注和中文 docstring，内部复用任务 101 工具函数。
- 工具参数错误返回中文错误信息，不抛未处理异常到协议层。
- `scripts/run_mcp_server.py`：读本地 .env（复用 app 的加载方式或等价实现）、打开 data/library.db、构造 QwenEmbeddingProvider、stdio 运行。
- README 不在本任务修改，客户端配置示例写进交接报告。

## 验收标准

- 全部单元测试通过；测试用假 Provider 和临时数据库，验证三个工具可调用、参数错误有中文提示。
- 报告写明：安装的 mcp 版本、客户端配置 JSON 示例、手动验证方法、已知局限。
