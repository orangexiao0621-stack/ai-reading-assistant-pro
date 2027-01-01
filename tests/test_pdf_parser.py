import unittest

import pymupdf

from src.pdf_parser import parse_pdf


def make_pdf(page_texts: list[str]) -> bytes:
    """在内存中生成测试 PDF，空字符串表示空白页。"""
    with pymupdf.open() as document:
        for text in page_texts:
            page = document.new_page()
            if text:
                page.insert_text((72, 72), text)
        return document.tobytes()


class PdfParserTests(unittest.TestCase):
    def test_two_pages_preserve_text_and_numbers(self):
        result = parse_pdf(make_pdf(["First page", "Second page"]))
        self.assertEqual(result.page_count, 2)
        self.assertEqual(len(result.pages), result.page_count)
        self.assertEqual([page.page_number for page in result.pages], [1, 2])
        self.assertEqual([page.text for page in result.pages], ["First page", "Second page"])

    def test_blank_pages_keep_their_numbers(self):
        result = parse_pdf(make_pdf(["First", "", "Third", ""]))
        self.assertEqual(result.page_count, 4)
        self.assertEqual([page.page_number for page in result.pages], [1, 2, 3, 4])
        self.assertEqual([page.text for page in result.pages], ["First", "", "Third", ""])

    def test_empty_content(self):
        with self.assertRaisesRegex(ValueError, "内容不能为空"):
            parse_pdf(b"")

    def test_invalid_and_damaged_pdf(self):
        for content in (b"plain text", b"\x89PNG\r\n\x1a\n", b"%PDF-1.7\ninvalid"):
            with self.subTest(content=content), self.assertRaisesRegex(ValueError, "PDF"):
                parse_pdf(content)

    def test_no_extractable_text(self):
        with self.assertRaisesRegex(ValueError, "扫描图片 PDF.*暂不支持 OCR"):
            parse_pdf(make_pdf(["", ""]))


if __name__ == "__main__":
    unittest.main()
