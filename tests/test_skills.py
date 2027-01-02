import json
from pathlib import Path
import unittest
from unittest.mock import patch
from uuid import uuid4

from src.agent_workflow import AgentPlanError
from src.import_pipeline import ImportedDocument
from src.models import Chunk, Course, Document, DocumentFormat, LocationType, MaterialRole
from src.skills import ExamReviewSkill
from src.storage import LibraryStore


class FakeEmbedding:
    def embed_texts(self, texts):
        return [[1.0, 0.0] for _ in texts]


class FakeChat:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def chat(self, prompt):
        self.calls.append(prompt)
        return json.dumps(self.responses.pop(0), ensure_ascii=False)


def outline():
    return {"concise_explanation": "重点：KMP [E1]", "detailed_explanation": "自测：KMP 是什么？答案见 [E1]",
            "insufficient_evidence": False, "has_conflict": False, "cited_evidence": ["E1"]}


def check():
    return {"supported": True, "unsupported_claims": []}


class ExamReviewTests(unittest.TestCase):
    def setUp(self):
        temp = Path.cwd() / ("test-temp-" + uuid4().hex)
        temp.mkdir()
        self.addCleanup(temp.rmdir)
        self.addCleanup((temp / "test.db").unlink, missing_ok=True)
        self.store = LibraryStore(temp / "test.db")
        self.store.save_course(Course("c", "数据结构"))
        doc = Document("d", "c", "考点.md", DocumentFormat.MD, MaterialRole.EXAM_OUTLINE)
        chunk = Chunk("k", "d", "KMP 是字符串匹配算法，考试重点。", LocationType.PARAGRAPH,
                      1, embedding=[1.0, 0.0])
        self.store.save_imported(ImportedDocument(doc, [chunk]))
        self.skill = ExamReviewSkill()
        self.embedding = FakeEmbedding()

    def test_scoped_review_runs_fixed_steps_and_cites(self):
        chat = FakeChat(outline(), check())
        result = self.skill.run("c", self.store, self.embedding, chat, [" KMP ", "KMP"])
        self.assertEqual([s.tool_name for s in result.trace.steps],
                         ["list_documents", "search_materials", "search_materials"])
        self.assertEqual(result.trace.success_count, 3)
        self.assertEqual(result.evidence_cards[0].evidence_id, "E1")
        self.assertEqual(result.answer.evidence[0].chunk_id, "k")
        self.assertIn("自测题", chat.calls[0])
        self.assertIn("未记载考频", chat.calls[0])
        self.assertFalse(result.answer.insufficient_evidence)

    def test_automatic_topics_use_evidence(self):
        chat = FakeChat({"topics": [{"name": "KMP", "evidence_id": "E1"}]}, outline(), check())
        result = self.skill.run("c", self.store, self.embedding, chat)
        self.assertEqual(len(result.trace.steps), 3)
        self.assertIn("KMP", result.trace.steps[-1].arguments["question"])
        self.assertEqual(len(chat.calls), 3)

    def test_generation_retry_is_traced(self):
        class RetryChat:
            def __init__(self):
                self.responses = iter(["{", json.dumps(outline()), json.dumps(check())])

            def chat(self, prompt):
                return next(self.responses)

        result = self.skill.run("c", self.store, self.embedding, RetryChat(), ["KMP"])
        self.assertFalse(result.answer.insufficient_evidence)
        self.assertEqual([call["kind"] for call in result.trace.to_dict()["model_calls"]],
                         ["generation", "generation_retry", "verification"])

    def test_invalid_scope_and_course_are_rejected_before_calls(self):
        chat = FakeChat()
        for course, topics in [(" ", None), ("c", "KMP"), ("c", [""]), ("c", ["x"] * 6)]:
            with self.subTest(course=course, topics=topics), self.assertRaises(ValueError):
                self.skill.run(course, self.store, self.embedding, chat, topics)
        self.assertEqual(chat.calls, [])

    def test_no_documents_or_evidence(self):
        chat = FakeChat()
        result = self.skill.run("empty", self.store, self.embedding, chat)
        self.assertTrue(result.answer.insufficient_evidence)
        self.assertEqual(len(result.trace.steps), 1)
        with patch("src.tools.search_hybrid", return_value=[]):
            result = self.skill.run("c", self.store, self.embedding, chat)
        self.assertTrue(result.answer.insufficient_evidence)
        self.assertEqual(chat.calls, [])

    def test_invalid_topic_citation_and_tool_failure(self):
        chat = FakeChat({"topics": [{"name": "KMP", "evidence_id": "E99"}]})
        with self.assertRaisesRegex(ValueError, "考点结果"):
            self.skill.run("c", self.store, self.embedding, chat)
        with patch("src.tools.search_hybrid", side_effect=RuntimeError):
            with self.assertRaises(AgentPlanError) as caught:
                self.skill.run("c", self.store, self.embedding, FakeChat())
        self.assertEqual(caught.exception.trace.failure_count, 1)
