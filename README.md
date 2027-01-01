# AI 智能读书助手 Pro

面向大学生课程学习、论文阅读与考试复习的证据优先型多文档学习研究 Agent。

## 当前状态

- 当前版本：V2.0 界面已实现，等待真实界面验收与完整评测。
- 第一核心场景：课程资料学习，首个样本为数据结构三层资料。
- V2.0 目标：多文档导入、资料角色、混合检索、证据引用、分层解释与固定评测。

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

在页面创建或切换课程，上传 PDF、PPTX、DOCX、MD 文件并选择资料角色。
导入后可查看资料库、提问、展开详细解释和查看证据卡。导入向量与问答需要访问模型服务，可能产生费用。

资料元信息、片段和向量保存在 `data/library.db`。混合检索在内存中执行，当前没有独立向量数据库。
界面面向本地单人使用，尚无登录、多人或云部署功能。扫描版 PDF 的图片文字不在当前解析范围内。

运行单元测试

```powershell
python -m unittest discover -s tests -v
```

## 版本路线

- V2.0：证据与评测
- V2.1：Agent 工作流、MCP 与第一个 Skill
- V2.2：学习闭环、Memory、长任务、Skills 与 LLM Wiki
- V2.3：FastAPI + 前端、Docker、可观测性与公开 Demo
- V3.0：Multi-Agent 对照实验

## 项目结构

- `src`：持续演进的唯一代码目录
- `tests`：自动化测试
- `docs\versions`：每个版本的设计与验收文档
- `docs\tasks`：Muse 给 Codex 的单步任务单
- `docs\reports`：Codex 交接报告
- `evals`：评测数据集与分版本结果
- `data\samples`：本地样本资料，不提交 Git
- `docs\assets\versions`：各版本界面截图与演示素材
- `制作项目的经历`：制作步骤、问题与学习记录

## 历史版本

每个完成版本都会打 Git 标签并创建 GitHub Release。当前代码只保留最新版本；旧版本通过对应标签查看和运行，并通过 CHANGELOG、版本文档、评测结果、截图与演示视频展示演进过程。
