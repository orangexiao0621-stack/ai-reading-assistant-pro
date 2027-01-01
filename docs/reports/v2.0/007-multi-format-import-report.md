# 007 多格式解析与导入流水线交接报告

## 文件与用途

- src/document_parsers.py：统一解析 PDF、PPTX、DOCX、MD，返回文字、位置和标题路径。
- src/import_pipeline.py：串联校验、解析、切分和可选向量化，返回 Document 与 Chunk。
- tests/test_document_parsers.py：用内存样本验证格式、引用位置和错误。
- tests/test_import_pipeline.py：验证角色、指纹、切分、编号和假 Provider。
- requirements.txt：追加 python-pptx 和 python-docx。
- 本报告：记录实现与验证结果。

## 核心流程与设计

先校验扩展名并计算 SHA-256 指纹，再按格式解析。PDF 复用现有解析器，PPTX 按幻灯片编号提取文本与表格。DOCX 按正文中的段落和表格顺序处理，标题更新路径。DOCX 的位置按正文块序号计算，表格占一个序号。MD 按正文段和围栏代码块编号，标题更新路径。

每个片段独立复用已有切分器，默认约 600 字、重叠约 100 字，随后恢复原始位置与标题。资料编号使用内容指纹，块编号包含位置和块序号。传入 Provider 时调用 embed_chunks，否则保留空向量。PDF 和 PPTX 填写实际页数或幻灯片数，DOCX 和 MD 的 page_count 为 None。

## 新概念

- ParsedSection：统一解析结果，让切分层无需识别文件格式。表格会转成文字，无法保留完整结构。
- 资料角色：由调用方选择，保存在 Document 上，供后续分层使用。系统不会自动判断。
- 内存流水线：各步骤依次执行，失败时抛出中文错误。同步处理大文件会占用时间与内存。

## 依赖

本机使用 python-pptx 1.0.2、python-docx 1.2.0。经授权安装了缺少的 python-pptx，安装时其依赖 XlsxWriter 随库安装。

## 测试与手动验证

运行 python -m unittest discover -s tests -v。最终全量测试 52 项全部通过，耗时 0.056 秒，退出码 0。首次运行 50 项通过，补充标题跳级与空表格测试后复验通过。

手动验证可在 Python 中调用 import_document，传入文件名、文件字节、MaterialRole 和课程编号，查看 document 和 chunks 的位置、标题与 embedding。向量化可传入实现 embed_texts 的假 Provider。

## 未完成项与风险

未实现持久化、重复导入合并、OCR、图片及公式还原、问答或界面。MD 使用简化标题和围栏解析，复杂 Markdown 语法可能丢失结构。PDF 和 PPTX 在流水线中为获取总页数再次打开，后续可按性能需求优化。内容相同的文件在不同课程中使用相同资料编号，存储阶段需考虑课程隔离。

