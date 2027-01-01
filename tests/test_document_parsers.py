"""多格式解析的内存样本测试。"""
from io import BytesIO
import unittest

import pymupdf
from docx import Document
from pptx import Presentation
from pptx.util import Inches

from src.document_parsers import parse_document
from src.models import LocationType


def save_bytes(document):
    stream = BytesIO()
    document.save(stream)
    return stream.getvalue()


class ParserTests(unittest.TestCase):
    def test_slides(self):
        presentation = Presentation()
        layout = presentation.slide_layouts[6]
        first = presentation.slides.add_slide(layout)
        first.shapes.add_textbox(0, 0, Inches(2), Inches(1)).text = "First"
        table = first.shapes.add_table(1, 2, 0, 0, Inches(2), Inches(1)).table
        table.cell(0, 0).text = "Cell"
        presentation.slides.add_slide(layout)
        third = presentation.slides.add_slide(layout)
        third.shapes.add_textbox(0, 0, Inches(2), Inches(1)).text = "Third"
        sections = parse_document("a.pptx", save_bytes(presentation))
        self.assertEqual([s.location_value for s in sections], [1, 3])
        self.assertIn("Cell", sections[0].text)
        self.assertIn("First", sections[0].text)
        self.assertEqual(sections[0].location_type, LocationType.SLIDE)

    def test_word(self):
        document = Document()
        document.add_heading("Main", 1)
        document.add_heading("Sub", 2)
        document.add_paragraph("Body")
        document.add_table(rows=1, cols=1).cell(0, 0).text = "Cell"
        sections = parse_document("a.docx", save_bytes(document))
        self.assertEqual(sections[0].heading_path, ["Main", "Sub"])
        self.assertEqual([s.location_value for s in sections], [3, 4])
        self.assertEqual(sections[1].text, "Cell")

    def test_markdown(self):
        content = b"# Main\n\n## Sub\n\nBody\n\n```\n# code\nprint(1)\n```"
        sections = parse_document("a.md", content)
        self.assertEqual([s.location_value for s in sections], [1, 2])
        self.assertEqual(sections[1].heading_path, ["Main", "Sub"])
        self.assertIn("# code", sections[1].text)

    def test_pdf(self):
        with pymupdf.open() as pdf:
            pdf.new_page().insert_text((72, 72), "First")
            pdf.new_page()
            pdf.new_page().insert_text((72, 72), "Third")
            content = pdf.tobytes()
        self.assertEqual([s.location_value for s in parse_document("a.pdf", content)], [1, 3])

    def test_skipped_heading_levels(self):
        sections = parse_document("a.md", b"# Main\n### One\ntext\n### Two\nmore")
        self.assertEqual(sections[-1].heading_path, ["Main", "Two"])

    def test_blank_table(self):
        presentation = Presentation()
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        slide.shapes.add_table(1, 2, 0, 0, Inches(2), Inches(1))
        with self.assertRaisesRegex(ValueError, "文字"):
            parse_document("a.pptx", save_bytes(presentation))

    def test_errors(self):
        for filename, content in [("a.txt", b"x"), ("a.md", b""), ("a.pptx", b"bad"),
                                  ("a.docx", b"bad"), ("a.md", b"  ")]:
            with self.subTest(filename=filename), self.assertRaisesRegex(ValueError, "[\u4e00-\u9fff]"):
                parse_document(filename, content)
