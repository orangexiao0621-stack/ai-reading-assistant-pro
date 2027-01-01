# V2.0 任务 004：保留页码的文本切分

## 背景

任务 003 已完成 PDF 逐页解析。下一步只把每页文字切成 Chunk，为后续向量化和证据检索做准备。

教学说明见 `docs/learning/v2.0/004-text-chunking.md`。

## 本步目标

实现独立的文本切分模块：

- 输入资料编号和任务 003 的逐页解析结果。
- 只在同一页内部切分，不跨页拼接。
- 默认每块约 600 字，相邻块约 100 字重叠。
- 每块保留资料编号、页码和原文。
- 空白页不生成 Chunk。
- Chunk 编号稳定，同一输入重复切分得到相同编号。

## 允许新增或修改的文件

- `src/text_chunking.py`
- `tests/test_text_chunking.py`
- `docs/reports/v2.0/004-text-chunking-report.md`

如确实需要修改 `src/models.py`、`src/pdf_parser.py` 或调整公共接口，先说明原因并等待用户确认。

## 禁止范围

- 不生成向量，不做关键词或向量检索。
- 不调用 Qwen，不回答问题。
- 不保存文件，不接数据库，不做界面。
- 不识别标题层级、考点标签、表格结构或水印。
- 不解析 PPTX、DOCX、MD。
- 不新增第三方依赖。
- 不修改样本资料、设计文档、教学记录和制作记录。
- 不读取或输出 `.env`。
- 不提交 Git。

## 接口要求

在 `src/text_chunking.py` 中提供清晰、简单的接口，建议包括：

- `split_pdf_pages(document_id: str, parsed_pdf: ParsedPdf, chunk_size: int = 600, overlap: int = 100) -> list[Chunk]`

复用 `src.models.Chunk` 和 `LocationType.PAGE`，不要重复定义 Chunk 数据类。

## 切分规则

1. `document_id` 去掉首尾空格后不能为空。
2. `chunk_size` 必须大于 0，`overlap` 必须大于等于 0 且小于 `chunk_size`；参数不合法时抛出中文 `ValueError`。
3. 每页单独切分，任何 Chunk 都不能包含两页文字。
4. 空白页或只有空白字符的页面不生成 Chunk。
5. 短页面只生成一个 Chunk，原文完整保留。
6. 长页面按约 `chunk_size` 切分；优先在接近上限的段落或句末标点处断开，找不到自然边界时再按长度断开。
7. 相邻 Chunk 保留约 `overlap` 字重叠；最后一块不要求补足长度。
8. 每个 Chunk 的 `location_type` 为 `LocationType.PAGE`，`location_value` 为原页码。
9. Chunk 编号使用稳定格式，建议为 `{document_id}:p{page_number}:c{页内序号}`，页内序号从 1 开始。
10. 不改写原文内容，只清理每块首尾空白；清理后为空的块不返回。

## 测试要求

在 `tests/test_text_chunking.py` 中使用标准库 `unittest`，直接构造 `ParsedPdf` 和 `ParsedPage`，不要依赖真实样本。至少覆盖：

1. 短页面生成一个 Chunk，资料编号、页码和原文正确。
2. 长页面生成多个 Chunk，每块长度不超过约定上限附近的合理范围。
3. 相邻 Chunk 存在重叠文字。
4. 两页文字分别切分，不出现跨页 Chunk，页码分别正确。
5. 空白页不生成 Chunk，后续页码不错位。
6. 同一输入重复切分，Chunk 编号和顺序稳定一致。
7. 空 `document_id`、不合法 `chunk_size`、不合法 `overlap` 被拒绝，错误信息为中文。

验收命令：

```powershell
python -m unittest discover -s tests -v
```

任务 001、002、003 的原有测试也必须继续通过。

## 执行方式

1. 先复述本步目标、允许修改文件、禁止范围和验收标准。
2. 说明实现计划，等待用户确认后再写代码。
3. 只完成本任务，不提前做向量、检索、保存或界面。
4. 运行验收命令并报告真实结果。
5. 将交接报告写入 `docs/reports/v2.0/004-text-chunking-report.md`。

## 交接报告必须包含

- 本步目标与完成状态
- 修改/新增文件清单
- 每个文件为什么改
- 核心代码流程
- 新概念：是什么、为什么用、有什么限制
- 运行过的测试命令和真实结果
- 手动验证方法
- 未完成项、已知风险、下一小步建议
