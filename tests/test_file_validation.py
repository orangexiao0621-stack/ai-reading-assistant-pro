import hashlib
import unittest

from src.file_validation import calculate_fingerprint, validate_file
from src.models import DocumentFormat


class FileValidationTests(unittest.TestCase):
    def test_supported_formats(self):
        for document_format in DocumentFormat:
            with self.subTest(format=document_format):
                result = validate_file(f"教材.{document_format.value}", b"content")
                self.assertIs(result.format, document_format)

    def test_uppercase_and_metadata(self):
        result = validate_file("  教材.PDF  ", b"abc")
        self.assertEqual(result.filename, "教材.PDF")
        self.assertIs(result.format, DocumentFormat.PDF)
        self.assertEqual(result.size_bytes, 3)
        self.assertEqual(result.fingerprint, hashlib.sha256(b"abc").hexdigest())

    def test_empty_name_and_content(self):
        with self.assertRaisesRegex(ValueError, "文件名不能为空"):
            validate_file("  ", b"abc")
        with self.assertRaisesRegex(ValueError, "文件内容不能为空"):
            validate_file("教材.pdf", b"")

    def test_missing_extension(self):
        with self.assertRaisesRegex(ValueError, "无法识别.*PDF.*PPTX.*DOCX.*MD"):
            validate_file("教材", b"abc")

    def test_legacy_formats(self):
        for extension, replacement in (("ppt", "pptx"), ("doc", "docx")):
            with self.subTest(extension=extension):
                with self.assertRaisesRegex(ValueError, f"另存为 \\.{replacement}"):
                    validate_file(f"教材.{extension}", b"abc")

    def test_unsupported_formats(self):
        for extension in ("png", "jpg", "jpeg", "txt"):
            with self.subTest(extension=extension):
                with self.assertRaisesRegex(ValueError, "不支持.*PDF.*PPTX.*DOCX.*MD"):
                    validate_file(f"教材.{extension}", b"abc")

    def test_fingerprints(self):
        first = validate_file("甲.md", b"abc").fingerprint
        second = validate_file("乙.pdf", b"abc").fingerprint
        self.assertEqual(first, second)
        self.assertEqual(first, calculate_fingerprint(b"abc"))
        self.assertNotEqual(first, calculate_fingerprint(b"abd"))


if __name__ == "__main__":
    unittest.main()
