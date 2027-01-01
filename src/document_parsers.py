"""将不同格式的文字统一为带引用位置的片段。"""

from dataclasses import dataclass
from io import BytesIO
import re

from docx import Document as WordDocument
from docx.table import Table
from docx.text.paragraph import Paragraph
from pptx import Presentation

from src.file_validation import validate_file
from src.models import DocumentFormat, LocationType
from src.pdf_parser import parse_pdf


@dataclass
class ParsedSection:
    text: str
    location_type: LocationType
    location_value: int
    heading_path: list[str]


def _update_heading(path: list[str], levels: list[int], level: int, title: str) -> None:
    while levels and levels[-1] >= level:
        levels.pop()
        path.pop()
    levels.append(level)
    path.append(title)


def _parse_slides(content: bytes) -> list[ParsedSection]:
    presentation = Presentation(BytesIO(content))
    sections = []
    for number, slide in enumerate(presentation.slides, 1):
        parts = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                parts.append(shape.text_frame.text)
            if shape.has_table:
                for row in shape.table.rows:
                    cells = [cell.text.strip() for cell in row.cells]
                    if any(cells):
                        parts.append(" | ".join(cells))
        text = "\n".join(part.strip() for part in parts if part.strip())
        if text:
            sections.append(ParsedSection(text, LocationType.SLIDE, number, []))
    return sections


def _parse_word(content: bytes) -> list[ParsedSection]:
    document = WordDocument(BytesIO(content))
    sections = []
    path: list[str] = []
    levels: list[int] = []
    for number, block in enumerate(document.iter_inner_content(), 1):
        if isinstance(block, Paragraph):
            text = block.text.strip()
            heading = re.fullmatch(r"Heading ([1-9])", block.style.name or "", re.I)
            if heading:
                if text:
                    _update_heading(path, levels, int(heading.group(1)), text)
                continue
        elif isinstance(block, Table):
            text = "\n".join(" | ".join(cell.text for cell in row.cells)
                             for row in block.rows).strip(" \n|")
        else:
            continue
        if text:
            sections.append(ParsedSection(text, LocationType.PARAGRAPH, number, path.copy()))
    return sections


def _parse_markdown(content: bytes) -> list[ParsedSection]:
    lines = content.decode("utf-8-sig").splitlines()
    sections = []
    path: list[str] = []
    levels: list[int] = []
    buffer: list[str] = []
    number = 0
    fence = ""

    def flush() -> None:
        nonlocal number
        text = "\n".join(buffer).strip()
        if text:
            number += 1
            sections.append(ParsedSection(text, LocationType.PARAGRAPH, number, path.copy()))
        buffer.clear()

    for line in lines:
        marker = re.match(r"^\s*(`{3,}|~{3,})", line)
        if fence:
            buffer.append(line)
            if marker and marker.group(1).startswith(fence):
                fence = ""
                flush()
        elif marker:
            flush()
            fence = marker.group(1)
            buffer.append(line)
        else:
            heading = re.match(r"^ {0,3}(#{1,6})\s+(.+?)\s*#*\s*$", line)
            if heading:
                flush()
                _update_heading(path, levels, len(heading.group(1)), heading.group(2))
            elif not line.strip():
                flush()
            else:
                buffer.append(line)
    flush()
    return sections


def parse_document(filename: str, content: bytes) -> list[ParsedSection]:
    validated = validate_file(filename, content)
    try:
        if validated.format == DocumentFormat.PDF:
            sections = [ParsedSection(page.text, LocationType.PAGE, page.page_number, [])
                        for page in parse_pdf(content).pages if page.text.strip()]
        elif validated.format == DocumentFormat.PPTX:
            sections = _parse_slides(content)
        elif validated.format == DocumentFormat.DOCX:
            sections = _parse_word(content)
        else:
            sections = _parse_markdown(content)
    except Exception:
        raise ValueError("无法解析文件，文件可能已损坏或编码不正确") from None
    if not sections:
        raise ValueError("文件没有可提取的文字")
    return sections
