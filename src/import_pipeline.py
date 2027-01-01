"""在内存中完成资料解析、切分和可选向量化。"""

from dataclasses import dataclass, replace
from io import BytesIO

from pptx import Presentation

from src.document_parsers import parse_document
from src.embedding import EmbeddingProvider, embed_chunks
from src.file_validation import validate_file
from src.models import Chunk, Document, DocumentFormat, MaterialRole, ParseStatus
from src.pdf_parser import ParsedPage, ParsedPdf, parse_pdf
from src.text_chunking import split_pdf_pages


@dataclass
class ImportedDocument:
    document: Document
    chunks: list[Chunk]


def import_document(filename: str, content: bytes, role: MaterialRole, course_id: str,
                    provider: EmbeddingProvider | None = None) -> ImportedDocument:
    validated = validate_file(filename, content)
    sections = parse_document(validated.filename, content)
    page_count = None
    if validated.format == DocumentFormat.PDF:
        page_count = parse_pdf(content).page_count
    elif validated.format == DocumentFormat.PPTX:
        page_count = len(Presentation(BytesIO(content)).slides)

    document = Document(
        id=validated.fingerprint, course_id=course_id, filename=validated.filename,
        format=validated.format, role=role, fingerprint=validated.fingerprint,
        page_count=page_count, parse_status=ParseStatus.READY,
    )
    chunks = []
    for section in sections:
        # 借用已有页内切分规则，随后恢复真实的位置类型与标题。
        page = ParsedPage(section.location_value, section.text)
        for index, chunk in enumerate(split_pdf_pages(document.id, ParsedPdf(1, [page])), 1):
            chunks.append(replace(
                chunk,
                id=f"{document.id}:{section.location_type.value}{section.location_value}:c{index}",
                location_type=section.location_type,
                heading_path=section.heading_path.copy(),
            ))
    if provider is not None:
        chunks = embed_chunks(chunks, provider)
    return ImportedDocument(document, chunks)
