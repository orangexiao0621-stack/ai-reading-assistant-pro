"""提取 PDF 文字层，并保留原始页码。"""

from dataclasses import dataclass

import pymupdf


@dataclass
class ParsedPage:
    page_number: int
    text: str


@dataclass
class ParsedPdf:
    page_count: int
    pages: list[ParsedPage]


def parse_pdf(content: bytes) -> ParsedPdf:
    """逐页提取 PDF 文字，页码从 1 开始。"""
    if not content:
        raise ValueError("PDF 文件内容不能为空")
    if not content.startswith(b"%PDF-"):
        raise ValueError("文件不是有效的 PDF，或 PDF 已损坏")

    try:
        with pymupdf.open(stream=content, filetype="pdf") as document:
            if document.is_repaired or document.needs_pass:
                raise ValueError("PDF 已损坏或需要密码")
            pages = [
                ParsedPage(page_number=index + 1, text=page.get_text().strip())
                for index, page in enumerate(document)
            ]
    except Exception:
        # 将解析库的异常转换成调用方可理解的中文错误。
        raise ValueError("无法解析 PDF，文件可能已损坏或需要密码") from None

    if not any(page.text for page in pages):
        raise ValueError("PDF 没有可提取的文字，可能是扫描图片 PDF，当前暂不支持 OCR")

    return ParsedPdf(page_count=len(pages), pages=pages)
