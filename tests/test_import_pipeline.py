"""内存导入流水线测试。"""
import hashlib
import unittest

from src.import_pipeline import import_document
from src.models import DocumentFormat, MaterialRole, ParseStatus


class FakeProvider:
    def embed_texts(self, texts):
        return [[float(len(text))] for text in texts]


class PipelineTests(unittest.TestCase):
    def test_import_and_stability(self):
        content = ("# Main\n\n" + "a" * 1300 + "\n\n## Sub\n\nSecond").encode()
        first = import_document("a.md", content, MaterialRole.NOTES, "course")
        second = import_document("a.md", content, MaterialRole.NOTES, "course", FakeProvider())
        self.assertEqual(first.document.fingerprint, hashlib.sha256(content).hexdigest())
        self.assertEqual(first.document.format, DocumentFormat.MD)
        self.assertEqual(first.document.role, MaterialRole.NOTES)
        self.assertEqual(first.document.parse_status, ParseStatus.READY)
        self.assertIsNone(first.document.page_count)
        self.assertEqual(first.document.id, second.document.id)
        self.assertEqual([c.id for c in first.chunks], [c.id for c in second.chunks])
        self.assertGreater(len(first.chunks), 2)
        self.assertEqual(first.chunks[-1].heading_path, ["Main", "Sub"])
        self.assertEqual(first.chunks[-1].location_value, 2)
        self.assertTrue(all(c.location_value == 1 for c in first.chunks[:-1]))
        self.assertTrue(all(c.embedding is None for c in first.chunks))
        self.assertEqual([c.embedding for c in second.chunks],
                         [[float(len(c.text))] for c in first.chunks])

    def test_provider_failure(self):
        class BrokenProvider:
            def embed_texts(self, texts):
                raise RuntimeError()
        with self.assertRaisesRegex(ValueError, "向量"):
            import_document("a.md", b"text", MaterialRole.NOTES, "course", BrokenProvider())
