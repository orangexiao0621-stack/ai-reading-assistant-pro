"""V2.0 核心数据模型。"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum


class DocumentFormat(str, Enum):
    PDF = "pdf"
    PPTX = "pptx"
    DOCX = "docx"
    MD = "md"


class MaterialRole(str, Enum):
    EXAM_OUTLINE = "exam_outline"
    CONCISE_NOTES = "concise_notes"
    DETAILED_TEXTBOOK = "detailed_textbook"
    SLIDES = "slides"
    NOTES = "notes"
    OTHER = "other"


class ParseStatus(str, Enum):
    PENDING = "pending"
    PARSING = "parsing"
    READY = "ready"
    FAILED = "failed"


class LocationType(str, Enum):
    PAGE = "page"
    SLIDE = "slide"
    HEADING = "heading"
    PARAGRAPH = "paragraph"


def _require_text(value: str, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} 不能为空")


@dataclass
class Course:
    id: str
    name: str
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        _require_text(self.name, "name")


@dataclass
class Document:
    id: str
    course_id: str
    filename: str
    format: DocumentFormat
    role: MaterialRole
    page_count: int | None = None
    parse_status: ParseStatus = ParseStatus.PENDING
    fingerprint: str | None = None

    def __post_init__(self) -> None:
        _require_text(self.filename, "filename")
        self.format = DocumentFormat(self.format)
        self.role = MaterialRole(self.role)
        self.parse_status = ParseStatus(self.parse_status)
        if self.page_count is not None and self.page_count < 0:
            raise ValueError("page_count 不能为负数")


@dataclass
class Chunk:
    id: str
    document_id: str
    text: str
    location_type: LocationType
    location_value: int | str
    heading_path: list[str] = field(default_factory=list)
    topic_ids: list[str] = field(default_factory=list)
    embedding: list[float] | None = None

    def __post_init__(self) -> None:
        _require_text(self.text, "text")
        self.location_type = LocationType(self.location_type)


@dataclass
class Topic:
    id: str
    course_id: str
    name: str
    exam_frequency: float | None = None

    def __post_init__(self) -> None:
        _require_text(self.name, "name")
        if self.exam_frequency is not None and self.exam_frequency < 0:
            raise ValueError("exam_frequency 不能为负数")


@dataclass
class Evidence:
    chunk_id: str
    document_id: str
    excerpt: str
    location_type: LocationType
    location_value: int | str
    relevance_score: float

    def __post_init__(self) -> None:
        _require_text(self.excerpt, "excerpt")
        self.location_type = LocationType(self.location_type)
        if not 0 <= self.relevance_score <= 1:
            raise ValueError("relevance_score 必须在 0 到 1 之间")


@dataclass
class Answer:
    question: str
    concise_explanation: str
    detailed_explanation: str | None = None
    evidence: list[Evidence] = field(default_factory=list)
    insufficient_evidence: bool = False
    has_conflict: bool = False
    model_name: str | None = None
    token_usage: dict[str, int] | None = None
    cost: float | None = None

    def __post_init__(self) -> None:
        _require_text(self.question, "question")


@dataclass
class EvalCase:
    id: str
    question: str
    category: str
    expected_document_ids: list[str] = field(default_factory=list)
    expected_locations: list[int | str] = field(default_factory=list)
    should_answer: bool = True

    def __post_init__(self) -> None:
        _require_text(self.question, "question")


@dataclass
class EvalRun:
    case_id: str
    actual_document_ids: list[str] = field(default_factory=list)
    actual_locations: list[int | str] = field(default_factory=list)
    retrieval_hit: bool = False
    citation_correct: bool = False
    no_answer_correct: bool | None = None
    faithful: bool | None = None
    latency_ms: float | None = None
    token_usage: dict[str, int] | None = None
    cost: float | None = None
