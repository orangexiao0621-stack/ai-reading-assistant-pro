"""资料文件的格式校验与内容指纹。"""

import hashlib
from dataclasses import dataclass
from pathlib import PurePath

from src.models import DocumentFormat


@dataclass
class ValidatedFile:
    filename: str
    format: DocumentFormat
    size_bytes: int
    fingerprint: str


def calculate_fingerprint(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def validate_file(filename: str, content: bytes) -> ValidatedFile:
    filename = filename.strip()
    if not filename:
        raise ValueError("文件名不能为空")
    if not content:
        raise ValueError("文件内容不能为空")

    extension = PurePath(filename).suffix.lower()
    supported = "PDF、PPTX、DOCX、MD"
    if not extension:
        raise ValueError(f"无法识别文件格式，请使用支持的格式：{supported}")
    if extension == ".ppt":
        raise ValueError("暂不支持旧版 .ppt 格式，请将课件另存为 .pptx 后重新上传。")
    if extension == ".doc":
        raise ValueError("暂不支持旧版 .doc 格式，请将文档另存为 .docx 后重新上传。")
    try:
        document_format = DocumentFormat(extension[1:])
    except ValueError:
        raise ValueError(f"当前不支持此文件格式，支持格式：{supported}") from None

    return ValidatedFile(filename, document_format, len(content), calculate_fingerprint(content))
