"""将 PDF 逐页文字切分为保留页码的文本块。"""

from src.models import Chunk, LocationType
from src.pdf_parser import ParsedPdf


def _find_end(text: str, start: int, chunk_size: int, overlap: int) -> int:
    """优先在末尾附近寻找段落或句末边界，并保证下一块能向前推进。"""
    limit = min(start + chunk_size, len(text))
    if limit == len(text):
        return limit

    search_start = start + max(chunk_size * 4 // 5, overlap + 1)
    for separators in ("\n", "。！？.!?"):
        for index in range(limit - 1, search_start - 2, -1):
            if text[index] in separators:
                return index + 1
    return limit


def split_pdf_pages(
    document_id: str, parsed_pdf: ParsedPdf, chunk_size: int = 600, overlap: int = 100
) -> list[Chunk]:
    """在每页内切分原文，返回带稳定编号和原始页码的 Chunk。"""
    if not isinstance(document_id, str) or not document_id.strip():
        raise ValueError("资料编号不能为空")
    if not isinstance(chunk_size, int) or chunk_size <= 0:
        raise ValueError("块大小必须为正整数")
    if not isinstance(overlap, int) or not 0 <= overlap < chunk_size:
        raise ValueError("重叠长度必须为非负整数且小于块大小")

    document_id = document_id.strip()
    chunks = []
    for page in parsed_pdf.pages:
        if not page.text.strip():
            continue
        start = 0
        number = 1
        while start < len(page.text):
            end = _find_end(page.text, start, chunk_size, overlap)
            text = page.text[start:end].strip()
            if text:
                chunks.append(
                    Chunk(
                        id=f"{document_id}:p{page.page_number}:c{number}",
                        document_id=document_id,
                        text=text,
                        location_type=LocationType.PAGE,
                        location_value=page.page_number,
                    )
                )
                number += 1
            if end == len(page.text):
                break
            start = end - overlap
    return chunks
