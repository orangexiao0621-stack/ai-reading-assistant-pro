"""文本切分的页码、重叠和参数测试。"""

import unittest

from src.models import LocationType
from src.pdf_parser import ParsedPage, ParsedPdf
from src.text_chunking import split_pdf_pages


def make_pdf(*texts: str) -> ParsedPdf:
    return ParsedPdf(
        page_count=len(texts),
        pages=[ParsedPage(number, text) for number, text in enumerate(texts, 1)],
    )


class TextChunkingTests(unittest.TestCase):
    def test_short_page_preserves_text_and_location(self):
        chunks = split_pdf_pages(" doc1 ", make_pdf("  第一页文字。  "))
        self.assertEqual(len(chunks), 1)
        chunk = chunks[0]
        self.assertEqual(chunk.id, "doc1:p1:c1")
        self.assertEqual(chunk.document_id, "doc1")
        self.assertEqual(chunk.text, "第一页文字。")
        self.assertEqual(chunk.location_type, LocationType.PAGE)
        self.assertEqual(chunk.location_value, 1)

    def test_long_page_splits_with_overlap(self):
        original = "abcdefghijklmnopqrstuvwxyz" * 3
        chunks = split_pdf_pages("d", make_pdf(original), chunk_size=20, overlap=5)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(0 < len(chunk.text) <= 20 for chunk in chunks))
        for first, second in zip(chunks, chunks[1:]):
            self.assertEqual(first.text[-5:], second.text[:5])

    def test_pages_are_separate_and_blank_pages_skipped(self):
        chunks = split_pdf_pages("d", make_pdf("第一页", " \n\t ", "第三页"))
        self.assertEqual([c.location_value for c in chunks], [1, 3])
        self.assertEqual([c.text for c in chunks], ["第一页", "第三页"])
        self.assertEqual([c.id for c in chunks], ["d:p1:c1", "d:p3:c1"])

    def test_ids_and_order_are_stable(self):
        pdf = make_pdf("甲" * 35, "乙" * 25)
        first = split_pdf_pages("d", pdf, chunk_size=12, overlap=3)
        second = split_pdf_pages("d", pdf, chunk_size=12, overlap=3)
        self.assertEqual(first, second)
        self.assertEqual(first[0].id, "d:p1:c1")
        self.assertIn("d:p2:c1", [chunk.id for chunk in first])

    def test_prefers_natural_boundary(self):
        chunks = split_pdf_pages("d", make_pdf("甲" * 17 + "。" + "乙" * 15), 20, 4)
        self.assertEqual(chunks[0].text, "甲" * 17 + "。")
        self.assertEqual(chunks[0].text[-4:], chunks[1].text[:4])

    def test_large_overlap_still_advances(self):
        chunks = split_pdf_pages("d", make_pdf("甲。" * 8), 5, 4)
        self.assertEqual(len(chunks), 12)

    def test_invalid_parameters_have_chinese_errors(self):
        pdf = make_pdf("文字")
        for document_id, size, overlap in [("  ", 10, 1), ("d", 0, 0), ("d", -1, 0),
                                            ("d", 10, -1), ("d", 10, 10), ("d", 10, 11)]:
            with self.subTest(document_id=document_id, size=size, overlap=overlap):
                with self.assertRaisesRegex(ValueError, "[\u4e00-\u9fff]"):
                    split_pdf_pages(document_id, pdf, size, overlap)


if __name__ == "__main__":
    unittest.main()
