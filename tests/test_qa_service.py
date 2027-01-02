import json
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from src.import_pipeline import ImportedDocument
from src.models import Chunk, Course, Document, DocumentFormat, LocationType, MaterialRole
from src.qa_service import QwenChatProvider, answer_question
from src.storage import LibraryStore


class FakeEmbedding:
    def embed_texts(self, texts):
        return [[1.0, 0.0] for _ in texts]


class FakeChat:
    def __init__(self):
        self.calls = []
        self.response = dict(concise_explanation="核心", detailed_explanation="展开",
                             insufficient_evidence=False, has_conflict=False,
                             cited_evidence=["E1", "E2"])

    def chat(self, prompt):
        self.calls.append(prompt)
        return self.response if isinstance(self.response, str) else json.dumps(self.response)


class QaTests(unittest.TestCase):
    def setUp(self):
        temp = Path.cwd() / ("test-temp-" + uuid4().hex)
        temp.mkdir()
        self.addCleanup(temp.rmdir)
        self.addCleanup((temp / "test.db").unlink, missing_ok=True)
        self.store = LibraryStore(temp / "test.db")
        self.store.save_course(Course("c", "课程"))
        self.embedding = FakeEmbedding()
        self.chat = FakeChat()

    def add_document(self, id, role):
        doc = Document(id, "c", id + ".md", DocumentFormat.MD, role, fingerprint=id)
        chunk = Chunk(id + ":1", id, "线性代数知识", LocationType.PAGE, 1,
                      ["章节"], [], [1.0, 0.0])
        self.store.save_imported(ImportedDocument(doc, [chunk]))

    def ask(self, question="线性代数", top_k=6):
        return answer_question(question, "c", self.store, self.embedding, self.chat, top_k)

    def test_empty_and_invalid(self):
        self.assertTrue(self.ask().answer.insufficient_evidence)
        for question, k in [("", 1), ("问题", 0), ("问题", True)]:
            with self.assertRaises(ValueError):
                self.ask(question, k)
        self.assertEqual(self.chat.calls, [])

    def test_layered_answer_and_roles(self):
        self.add_document("detail", MaterialRole.DETAILED_TEXTBOOK)
        self.add_document("short", MaterialRole.CONCISE_NOTES)
        result = self.ask()
        self.assertEqual(result.answer.concise_explanation, "核心")
        self.assertEqual([c.document_id for c in result.evidence_cards], ["short", "detail"])
        self.assertEqual(len(result.answer.evidence), 2)
        sources = json.loads(self.chat.calls[0].split("\n")[-1])["evidence"]
        self.assertEqual([s["file"] for s in sources], ["short.md", "detail.md"])
        self.assertTrue(all(0 <= c.relevance_score <= 1 for c in result.evidence_cards))

    def test_flags_and_invalid_responses(self):
        self.add_document("d", MaterialRole.NOTES)
        self.chat.response.update(insufficient_evidence=True, has_conflict=True, cited_evidence=["E1"])
        result = self.ask()
        self.assertTrue(result.answer.insufficient_evidence)
        self.assertTrue(result.answer.has_conflict)
        for response in ["{", "{}", '{"concise_explanation": 1}',
                         dict(self.chat.response, cited_evidence=["E99"])]:
            self.chat.response = response
            with self.assertRaisesRegex(ValueError, "问答"):
                self.ask()

    def test_generation_json_retry(self):
        self.add_document("d", MaterialRole.NOTES)
        good = dict(self.chat.response, cited_evidence=["E1"])
        with patch.object(self.chat, "chat", side_effect=["{", json.dumps(good)]) as chat:
            result = self.ask()
        self.assertEqual(result.answer.concise_explanation, "核心")
        self.assertEqual(chat.call_count, 2)
        self.assertIn("校验失败", chat.call_args.args[0])
        prompt = chat.call_args_list[0].args[0]
        for rule in ("直接支持", "考频数字只引用考频表", "不要引用仅沾边"):
            self.assertIn(rule, prompt)
        with patch.object(self.chat, "chat", side_effect=["{", "{}"]) as chat:
            with self.assertRaisesRegex(ValueError, "重试后仍失败"):
                self.ask()
        self.assertEqual(chat.call_count, 2)

    def test_missing_key(self):
        with patch.dict("os.environ", {}, clear=True), patch("src.qa_service.OpenAI") as client:
            with self.assertRaisesRegex(ValueError, "缺少 API Key"):
                QwenChatProvider()
            client.assert_not_called()

    def test_answer_scope_preserves_complex_requests_and_the_evidence(self):
        from src.qa_service import build_answer_prompt

        sources = [{"id": "E1", "file": "课程考频表", "text": "归并排序 6 次"}]
        lookup = build_answer_prompt("归并排序的总考频是多少？", sources)
        self.assertIn("核对表头和同一行", lookup)
        self.assertIn("详细字段可为空字符串", lookup)
        complex_prompt = build_answer_prompt("请解释归并排序，并说明它的考频是多少", sources)
        self.assertIn("按用户要求展开", complex_prompt)
        for prompt in (lookup, complex_prompt):
            self.assertIn("部分有据", prompt)
            self.assertIn("资料冲突", prompt)
            self.assertEqual(json.loads(prompt.splitlines()[-1])["evidence"], sources)

    def test_optional_rerank(self):
        self.add_document("a", MaterialRole.NOTES)
        self.add_document("b", MaterialRole.NOTES)
        self.chat.response["cited_evidence"] = ["E1"]

        class ReverseRerank:
            def rerank(self, question, documents, top_n):
                self.count = len(documents)
                return [(i, float(i)) for i in reversed(range(len(documents)))][:top_n]

        original = self.ask(top_k=1)
        provider = ReverseRerank()
        reranked = answer_question("线性代数", "c", self.store, self.embedding, self.chat,
                                   top_k=1, rerank_provider=provider)
        self.assertEqual(provider.count, 2)
        self.assertNotEqual(original.evidence_cards[0].document_id,
                            reranked.evidence_cards[0].document_id)
        self.assertEqual(len(reranked.retrieved_cards), 1)

    def test_rerank_failure(self):
        self.add_document("a", MaterialRole.NOTES)

        class BrokenRerank:
            def rerank(self, *args):
                raise RuntimeError("failure")

        with self.assertRaisesRegex(ValueError, "重排失败"):
            answer_question("问题", "c", self.store, self.embedding, self.chat,
                            rerank_provider=BrokenRerank())
        self.assertEqual(self.chat.calls, [])
