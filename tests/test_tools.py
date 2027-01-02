import unittest
from pathlib import Path
from uuid import uuid4

from src.import_pipeline import ImportedDocument
from src.models import Chunk, Course, Document, DocumentFormat, LocationType, MaterialRole
from src.storage import LibraryStore
from src.tools import (ToolRegistry, ToolSpec, call_tool, create_list_documents_tool,
                       create_search_materials_tool, create_verify_citations_tool)
from src.trace import ExecutionTrace


class FakeEmbedding:
    def embed_texts(self, texts):
        return [[1.0, 0.0] for _ in texts]


class ToolTests(unittest.TestCase):
    def setUp(self):
        temp = Path.cwd() / ("test-temp-" + uuid4().hex)
        temp.mkdir()
        self.addCleanup(temp.rmdir)
        self.addCleanup((temp / "test.db").unlink, missing_ok=True)
        self.store = LibraryStore(temp / "test.db")
        self.store.save_course(Course("c1", "数据结构"))
        doc = Document("d1", "c1", "notes.md", DocumentFormat.MD,
                       MaterialRole.CONCISE_NOTES, page_count=2)
        chunk = Chunk("k1", "d1", "KMP 算法", LocationType.PAGE, 1, embedding=[1.0, 0.0])
        self.store.save_imported(ImportedDocument(doc, [chunk]))
        self.registry = ToolRegistry()
        for spec, function in (create_search_materials_tool(self.store, FakeEmbedding()),
                               create_list_documents_tool(self.store),
                               create_verify_citations_tool()):
            self.registry.register(spec, function)
        self.trace = ExecutionTrace()

    def call(self, name, **arguments):
        return call_tool(self.registry, name, arguments, self.trace)

    def test_registry(self):
        specs = self.registry.list_specs()
        self.assertEqual([s.name for s in specs],
                         ["search_materials", "list_documents", "verify_citations"])
        with self.assertRaises(ValueError):
            self.registry.register(specs[0], lambda: None)
        with self.assertRaisesRegex(ValueError, "未知工具"):
            self.registry.get("missing")
        with self.assertRaisesRegex(ValueError, "未知工具"):
            self.call("missing")
        self.assertEqual(self.trace.steps[-1].status, "failed")

    def test_search_and_list(self):
        cards = self.call("search_materials", course_id="c1", question="KMP")
        self.assertEqual(cards, [{"evidence_id": "E1", "filename": "notes.md",
                                 "role": "concise_notes", "location": {"type": "page", "value": 1},
                                 "excerpt": "KMP 算法", "relevance": 1.0}])
        self.assertEqual(self.call("list_documents", course_id="c1"),
                         [{"filename": "notes.md", "role": "concise_notes", "page_count": 2}])
        self.assertEqual(self.call("search_materials", course_id="other", question="KMP"), [])
        self.assertEqual(self.call("list_documents", course_id="other"), [])
        self.assertEqual(self.trace.success_count, 4)
        self.assertTrue(all(s.duration_ms >= 0 and s.started_at for s in self.trace.steps))

    def test_verify(self):
        self.assertEqual(self.call("verify_citations", cited_ids=["E1"], available_ids=["E1"]),
                         {"valid": True, "invalid_ids": []})
        self.assertEqual(self.call("verify_citations", cited_ids=["E2", "E1"], available_ids=["E1"]),
                         {"valid": False, "invalid_ids": ["E2"]})

    def test_invalid_arguments(self):
        cases = [
            ("search_materials", {"course_id": "c1", "question": " "}),
            ("search_materials", {"course_id": "c1", "question": "问", "top_k": True}),
            ("search_materials", {"course_id": "c1", "question": "问", "top_k": 0}),
            ("list_documents", {"course_id": 1}),
            ("list_documents", {}),
            ("verify_citations", {"cited_ids": [1], "available_ids": []}),
            ("verify_citations", {"cited_ids": "E1", "available_ids": []}),
            ("list_documents", {"course_id": "c1", "api_key": "hidden"}),
        ]
        for name, arguments in cases:
            with self.subTest(name=name, arguments=arguments), self.assertRaises(ValueError):
                call_tool(self.registry, name, arguments, self.trace)
        self.assertEqual(self.trace.failure_count, len(cases))
        self.assertEqual(self.trace.steps[-1].arguments["api_key"], "***")

    def test_tool_failure_is_recorded(self):
        def fail():
            raise RuntimeError("private detail")

        self.registry.register(ToolSpec("fail", "测试失败", {
            "type": "object", "properties": {}, "required": []}), fail)
        with self.assertRaisesRegex(ValueError, "工具调用失败"):
            self.call("fail")
        step = self.trace.steps[-1]
        self.assertEqual((step.step_id, step.status), (1, "failed"))
        self.assertIn("RuntimeError", step.error)
        self.assertNotIn("private detail", step.error)
