# V2.0 任务 003 交接报告

## 目标与状态

已完成独立 PDF 文字层解析。`parse_pdf` 接收字节，返回总页数及逐页文字和页码。页码从 1 开始，空白页保留。

## 文件与原因

| 文件 | 修改原因 |
| --- | --- |
| `src/pdf_parser.py` | 定义解析结果数据类，实现逐页提取和中文错误提示。 |
| `tests/test_pdf_parser.py` | 用内存生成的 PDF 验证正常、空白页和异常情况。 |
| `requirements.txt` | 记录当前环境使用的 PyMuPDF 版本 `1.28.2`。 |
| `docs/reports/v2.0/003-pdf-parsing-report.md` | 保存本步交接信息和测试结果。 |

## 核心代码流程

1. 检查内容是否为空以及是否具有 PDF 文件头。
2. 使用 PyMuPDF 打开字节内容，拒绝需要修复或密码的文件。解析异常转换为中文 `ValueError`。
3. 遍历页面，使用 `get_text()` 提取文字，仅清理首尾空白，按顺序记录页码。
4. 若所有页面均无文字，提示可能是扫描图片 PDF，当前不支持 OCR。
5. 返回 `ParsedPdf`，其 `page_count` 由页面列表长度计算。

## 新概念

- PDF 解析器负责读取 PDF 的内部结构。PyMuPDF 提供页面遍历和文字提取功能，便于后续保留引用位置。
- 文字层是 PDF 中可提取的文字数据。扫描图像可能没有文字层，本步不进行 OCR。
- 数据类用于明确每页文字和页码的对应关系。它只保存数据，不负责恢复表格、公式或图片结构。

## 测试结果

在 PowerShell 中运行 `python -m unittest discover -s tests -v`，退出码为 0，共 19 项测试通过，包含任务 001、002 的 14 项原有测试及本步 5 项测试。运行时设置了 `PYTHONDONTWRITEBYTECODE=1`，避免生成字节码文件。

## 手动验证

在项目根目录运行以下命令，查看页码与文字。将路径替换为本地含文字层的 PDF 路径。

```powershell
python -c "from pathlib import Path; from src.pdf_parser import parse_pdf; result = parse_pdf(Path(r'C:\path\to\book.pdf').read_bytes()); print(result.page_count); print([(p.page_number, p.text[:80]) for p in result.pages])"
```

也可单独运行 `python -m unittest tests.test_pdf_parser -v` 验证空白页和中文错误提示。

## 未完成项、风险与下一步

本步未做 OCR、表格结构恢复、水印过滤、公式和图片理解，也未接入切分、向量、检索、问答、数据库或界面。复杂排版的文字阅读顺序可能与视觉顺序不同，需要用真实材料另行评测。下一步可在任务确认后设计保留页码的 Chunk 切分。
