# V2.0 任务 001：核心数据模型

## 背景

AI 智能读书助手 Pro V2.0 先验证多文档证据链。首个样本是数据结构三层资料：考频-考点分布、精简知识点、详细教材。

本任务只定义系统内部保存信息的数据模型，为后续解析、检索、证据引用和评测打基础。

## 本步目标

使用 Python 标准库定义以下核心对象，并用单元测试验证：

- Course
- Document
- Chunk
- Topic
- Evidence
- Answer
- EvalCase
- EvalRun

对象关系：

```text
Course → Document → Chunk → Evidence → Answer
Topic 与 Chunk 关联
EvalCase 记录期望来源，EvalRun 记录实际结果
```

## 允许新增或修改的文件

- `src/models.py`
- `tests/test_models.py`
- `docs/reports/v2.0/001-core-data-models-report.md`

如确实需要调整导入方式，先在计划中说明并等待用户确认，不要自行扩大范围。

## 禁止范围

- 不新增第三方依赖。
- 不接数据库，不设计数据库表。
- 不解析 PDF、PPTX、DOCX 或 MD。
- 不调用大模型或 Embedding API。
- 不做 Streamlit 界面。
- 不修改样本资料、设计文档和制作记录。
- 不读取或输出 `.env`。
- 不提交 Git。

## 数据模型要求

优先使用标准库 `dataclasses`、`enum`、`datetime` 和类型提示。代码应简单、可读，避免复杂抽象。

### 枚举

- `DocumentFormat`：`pdf`、`pptx`、`docx`、`md`
- `MaterialRole`：`exam_outline`、`concise_notes`、`detailed_textbook`、`slides`、`notes`、`other`
- `ParseStatus`：`pending`、`parsing`、`ready`、`failed`
- `LocationType`：`page`、`slide`、`heading`、`paragraph`

### Course

- `id`
- `name`
- `created_at`

### Document

- `id`
- `course_id`
- `filename`
- `format`
- `role`
- `page_count`，可为空
- `parse_status`
- `fingerprint`，可为空

### Chunk

- `id`
- `document_id`
- `text`
- `location_type`
- `location_value`
- `heading_path`
- `topic_ids`
- `embedding`，可为空

### Topic

- `id`
- `course_id`
- `name`
- `exam_frequency`，可为空

### Evidence

- `chunk_id`
- `document_id`
- `excerpt`
- `location_type`
- `location_value`
- `relevance_score`

### Answer

- `question`
- `concise_explanation`
- `detailed_explanation`，可为空
- `evidence`
- `insufficient_evidence`
- `has_conflict`
- `model_name`，可为空
- `token_usage`，可为空
- `cost`，可为空

### EvalCase

- `id`
- `question`
- `category`
- `expected_document_ids`
- `expected_locations`
- `should_answer`

### EvalRun

- `case_id`
- `actual_document_ids`
- `actual_locations`
- `retrieval_hit`
- `citation_correct`
- `no_answer_correct`，可为空
- `faithful`，可为空
- `latency_ms`，可为空
- `token_usage`，可为空
- `cost`，可为空

## 校验要求

只做本步必要的简单校验，例如：

- 名称、文件名、问题和文本不能为空。
- `page_count`、`exam_frequency` 不能为负数。
- `relevance_score` 应在 0 到 1 之间。
- 列表字段默认值不能在多个对象之间共享。

不要为了校验引入复杂框架。

## 测试要求

在 `tests/test_models.py` 中使用标准库 `unittest`，至少覆盖：

1. 能创建 Course、Document、Chunk、Topic。
2. 能创建带 Evidence 的 Answer。
3. 能创建 EvalCase 和 EvalRun。
4. 空名称或空文本会被拒绝。
5. 负数页数或超出范围的相关度会被拒绝。
6. 两个对象的列表默认值互不影响。

验收命令：

```powershell
python -m unittest discover -s tests -v
```

## 执行方式

1. 先复述本步目标、允许修改文件、禁止范围和验收标准。
2. 说明实现计划，等待用户确认后再写代码。
3. 只完成本任务，不提前做后续功能。
4. 运行验收命令并报告真实结果。
5. 将交接报告写入 `docs/reports/v2.0/001-core-data-models-report.md`。

## 交接报告必须包含

- 本步目标与完成状态
- 修改/新增文件清单
- 每个文件为什么改
- 核心代码流程
- 新概念：是什么、为什么用、有什么限制
- 运行过的测试命令和真实结果
- 手动验证方法
- 未完成项、已知风险、下一小步建议
