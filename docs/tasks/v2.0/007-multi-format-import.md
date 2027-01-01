# 任务 007：多格式解析与导入流水线

## 目标

补齐 PPTX、DOCX、MD 解析，复用已有 PDF 解析、文件校验、切分和向量化，组成统一导入流水线：输入文件名、文件内容和资料角色，输出带角色的 Document 与保留引用位置的 Chunk 列表。

## 允许修改的文件

- `src/document_parsers.py`
- `src/import_pipeline.py`
- `tests/test_document_parsers.py`
- `tests/test_import_pipeline.py`
- `requirements.txt`（仅追加 `python-pptx`、`python-docx`）
- `docs/reports/v2.0/007-multi-format-import-report.md`

如认为必须修改 `src/models.py`、`src/pdf_parser.py`、`src/text_chunking.py`、`src/embedding.py` 或公共接口，先说明原因并等待确认。优先在新模块内适配现有接口，不要为了复用而大改旧代码。

## 禁止范围

- 不保存到 SQLite、文件或向量索引，不做重复导入合并。
- 不做 OCR、图片理解、公式还原、旧版 PPT/DOC 自动转换。
- 不做问答、Rerank、评测、资料角色自动判断或界面。
- 不新增 `python-pptx`、`python-docx` 以外的第三方依赖。若本机未安装这两个库，先报告并等待确认，不要自行联网安装或改用其他解析方式。
- 单元测试不联网、不调用真实 API、不使用真实教材样本；向量化使用假 Provider。
- 不读取或输出 `.env` 中的密钥。
- 不修改样本、设计文档、教学记录和项目记录。
- 不提交 Git。

## 接口要求

`src/document_parsers.py`：

- `ParsedSection` 数据类，包含 `text: str`、`location_type: LocationType`、`location_value: int`、`heading_path: list[str]`。
- `parse_document(filename: str, content: bytes) -> list[ParsedSection]`：先复用任务 002 的格式校验，再按格式分发解析。
- PDF 复用 `src.pdf_parser.parse_pdf`，每页一个 section，位置类型为页码，空白页不产生 section 但后续页码不偏移。
- PPTX 每张幻灯片一个 section，位置类型为幻灯片编号，从 1 开始；提取文本框和表格文字，空白幻灯片不产生 section 但编号不偏移。
- DOCX 按段落和表格顺序提取；标题样式更新标题路径，正文段落位置类型为段落、位置值为段落序号，`heading_path` 保存当前标题层级。
- MD 按标题行更新标题路径，正文段落位置类型为段落、位置值为段落序号；代码块文字保留。
- 空内容、损坏文件、解析后无可提取文字时抛出中文 `ValueError`。不支持格式沿用任务 002 的中文提示。

`src/import_pipeline.py`：

- `ImportedDocument` 数据类，包含 `document: Document` 和 `chunks: list[Chunk]`。
- `import_document(filename: str, content: bytes, role: MaterialRole, course_id: str, provider: EmbeddingProvider | None = None) -> ImportedDocument`
- 复用任务 002 校验得到格式与指纹；Document 编号由指纹稳定生成，保存课程编号、文件名、格式、角色、指纹和解析状态。页数仅 PDF/PPTX 有明确值时填写，其余按模型约定处理并在报告说明。
- 每个 ParsedSection 独立切分，不跨页、跨幻灯片、跨标题段落拼接；默认约 600 字、约 100 字重叠，复用或适配任务 004 的切分规则。
- Chunk 编号稳定且能区分资料、位置和块序号；保留位置类型、位置值和标题路径。
- 传入 Provider 时调用任务 005 的 `embed_chunks` 完成向量化；不传时 Chunk 的 `embedding` 为 `None`。
- 任一步失败都抛出中文错误，不返回半成品。

## 测试要求

使用标准库 `unittest`，在内存中生成样本，至少覆盖：

1. PPTX 两张幻灯片的文字、表格文字、幻灯片编号和空白页编号不偏移。
2. DOCX 标题层级、段落位置、表格文字。
3. MD 多级标题、段落位置、代码块文字。
4. PDF 经统一入口解析后页码正确。
5. 不支持格式、空文件、损坏 PPTX/DOCX、无文字内容给出中文错误。
6. 导入流水线输出 Document 角色、格式、指纹正确，Chunk 位置与标题路径保留。
7. 长 section 被切成多块且不跨位置拼接；不传 Provider 时无向量，传假 Provider 时有向量且顺序不变。
8. 同一文件重复导入得到相同 Document 编号和 Chunk 编号。

## 验收命令

```powershell
python -m unittest discover -s tests -v
```

任务 001 至 007 的测试必须全部通过。交接报告写明文件、流程、新概念、依赖版本、真实测试结果、手动验证方法、未完成项和风险。
