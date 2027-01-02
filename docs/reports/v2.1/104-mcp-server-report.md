# 任务 104 交接报告

## 修改文件与原因

- `src/mcp_server.py` 注入存储和向量服务，注册三个只读工具，复用任务 101 的调用与参数规则。SDK 扩展将协议参数错误转换为中文工具错误。
- `scripts/run_mcp_server.py` 加载本地配置，打开 `data/library.db`，创建 Qwen 向量服务并启动 stdio。
- `requirements.txt` 锁定官方 `mcp==2.4.1`。
- `tests/test_mcp_server.py` 使用假向量服务和临时数据库验证工具及 stdio 客户端。
- 本报告记录使用方法和限制。

## 流程与概念

客户端通过 stdio 发现工具，传入参数，经校验后调用任务 101 的检索、资料列表或引用校验函数。依赖注入允许测试替换真实服务。stdio 使用子进程的标准输入输出传递协议消息，调试输出应写 stderr。只读提示供客户端参考，服务仅注册上述三个工具。

## 客户端配置

将路径替换为本机实际路径。使用安装了项目依赖的 Python 3.13。

```json
{
  "mcpServers": {
    "course-library": {
      "command": "C:\\Users\\Lenovo\\AppData\\Local\\Programs\\Python\\Python313\\python.exe",
      "args": ["D:\\Mate\\muse-project\\ai-reading-assistant-pro\\scripts\\run_mcp_server.py"]
    }
  }
}
```

## 手动验证

在项目根目录运行 `py -3.13 -m unittest discover -s tests -v`。在 MCP 客户端配置上述服务并重启客户端，确认发现 `search_materials`、`list_documents` 和 `verify_citations`。使用已有课程编号调用列表和检索，传入引用编号检查校验结果。真实检索需要本地配置有效的 Qwen 凭据，勿将密钥写入客户端配置。

## 测试与局限

Python 3.13 安装成功。默认 Python 3.15 的首次安装未找到发行版本。修正 SDK 结果属性名后，在沙箱外运行全量测试通过 99 项，包含 stdio 发现、调用与中文错误测试。沙箱内 Windows 管道创建被拒绝，需在允许子进程管道的环境运行此测试。

仅支持本地 stdio，不提供 HTTP、界面或写入工具。引用校验只检查编号是否存在。真实 Qwen 服务未调用，未验证线上检索。未提交 Git。
