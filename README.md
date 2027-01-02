# AI 智能读书助手 Pro

面向大学生课程学习、论文阅读与考试复习的证据优先型多文档学习研究 Agent。

## 当前状态

- 当前版本：V2.1.1 质量优化已完成，Agent 工作流、MCP 与考前复习 Skill 可用。
- V2.1.1 复测（19 题，无 Rerank，生成模型 qwen3.8-flash）：检索命中 0.9375、引用正确 1.0、无答案识别 1.0、平均延迟 34.4 秒；125 项单元测试通过。
- 第一核心场景：课程资料学习，首个样本为数据结构三层资料。
- V2.1 支持 Agent 规划、工具轨迹、证据自检与有限重试，提供考前复习 Skill 和本地 MCP 工具。

## 本地运行

在项目根目录安装依赖

```powershell
python -m pip install -r requirements.txt
```

运行前在当前终端环境中配置 `DASHSCOPE_API_KEY`。如需使用 Rerank，还需配置
`DASHSCOPE_WORKSPACE_ID`。请勿将密钥写入代码或提交到版本库。

```powershell
streamlit run src/app.py
```

建议使用 Python 3.13，在项目根目录运行 `py -3.13 -m streamlit run src/app.py`。
在课程问答中选择 Agent 模式可查看计划和工具轨迹。考前复习入口可生成带引用的提纲与自测题。

在页面创建或切换课程，上传 PDF、PPTX、DOCX、MD 文件并选择资料角色。
导入后可查看资料库、提问、展开详细解释和查看证据卡。导入向量与问答需要访问模型服务，可能产生费用。

资料元信息、片段和向量保存在 `data/library.db`。混合检索在内存中执行，当前没有独立向量数据库。
界面面向本地单人使用，尚无登录、多人或云部署功能。扫描版 PDF 的图片文字不在当前解析范围内。

运行单元测试

```powershell
python -m unittest discover -s tests -v
```

## 评测与 MCP

评测会导入本地样本并调用模型，可能产生费用。确认费用后，在配置好模型环境变量的终端运行以下命令。

```powershell
py -3.13 scripts/run_evaluation.py --agent --no-rerank --limit 2
py -3.13 scripts/run_evaluation.py --agent --no-rerank
```

Agent 使用混合检索，不启用 Rerank。完整复测使用固定 19 题，结果写入 `evals/results/v2.1`，包含逐题结果和平均工具调用、重试次数。普通问答仍可通过不加 `--agent` 运行，结果写入 `evals/results/v2.0`。

启动本地 MCP 服务可运行 `py -3.13 scripts/run_mcp_server.py`。支持标准输入输出的客户端可参考以下配置，将路径替换为项目的绝对路径，并在启动环境中配置模型变量。

```json
{
  "mcpServers": {
    "course-materials": {
      "command": "py",
      "args": ["-3.13", "D:\\path\\to\\ai-reading-assistant-pro\\scripts\\run_mcp_server.py"]
    }
  }
}
```

服务提供 `search_materials`、`list_documents` 和 `verify_citations`。检索需要模型向量服务。

## 已知限制

- 生成耗时仍是延迟主要来源，复杂问题和无答案题较慢；呈现受 Streamlit 限制，前后端分离在 V2.3。
- 引用正确率按来源文件匹配计算，无法替代人工检查结论是否被原文支持。
- 资料冲突、考频理解与复习提纲质量依赖模型，扫描版 PDF 暂不支持 OCR。
- MCP 为本地标准输入输出服务，当前不提供多人服务或云部署。

## 版本路线

- V2.0：证据与评测
- V2.1：Agent 工作流、MCP 与第一个 Skill
- V2.2：学习闭环、Memory、长任务、Skills 与 LLM Wiki
- V2.3：FastAPI + 前端、Docker、可观测性与公开 Demo
- V3.0：Multi-Agent 对照实验

## 项目结构

- `src`：持续演进的唯一代码目录
- `tests`：自动化测试
- `docs\project-plan.md`：项目计划全貌
- `docs\versions`：每个版本的设计与验收文档
- `docs\learning`：教学记录
- `docs\tasks`：Muse 给 Codex 的单步任务单
- `docs\reports`：Codex 交接报告
- `evals`：评测数据集与分版本结果
- `data\samples`：本地样本资料，不提交 Git
- `docs\assets\versions`：各版本界面截图与演示素材
- `制作项目的经历`：制作步骤、问题与学习记录

## 版本记录

每个完成版本都会打 Git 标签。当前代码只保留最新版本；旧版本通过对应标签查看和运行。

### v2.1.1 - 2027-01-02

- 延迟与质量优化：考频题快速路跳过规划，默认回答缩短，无答案省重复生成，证据卡默认折叠，生成模型换 qwen3.8-flash。
- 评测（19 题，无 Rerank）：检索命中 0.9375、引用正确 1.0、无答案识别 1.0、平均延迟 34.4 秒（基线 81.4 秒）。注：本轮同时更换生成模型。
- 已知限制：生成仍是延迟主要来源；呈现受 Streamlit 限制。

### v2.1.0 - 2027-01-02

- 新增 Agent 规划、工具调用轨迹、证据自检、查询改写、有限重试、本地 MCP 工具与考前复习 Skill。
- 评测（19 题，无 Rerank）：检索命中 0.9375、引用正确 0.6875、无答案识别 1.0、平均延迟 83.5 秒。简单题快速路径使 2 题延迟从 181 秒降至 41.6 秒。
- 已知限制：Agent 延迟高于直线问答；引用失败集中在考频题；扫描 PDF 不支持 OCR。

### v2.0.0 - 2027-01-01

- 新增课程空间、多文档资料库、混合检索与可选 Rerank、分层问答、证据卡、SQLite、Streamlit、19 题固定评测。
- 评测基线（无 Rerank）：检索命中 0.9375、引用正确 0.75、无答案识别 1.0、平均延迟 40.8 秒。
- 已知限制：扫描 PDF 不支持 OCR；真实 Rerank 需业务空间 ID 后对比。
