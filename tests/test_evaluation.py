import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from src.evaluation import evaluate_agent_case, evaluate_case, evaluate_qa_case, load_eval_cases, summarize


class EvaluationTests(unittest.TestCase):
    def test_agent_evaluation_with_fake_providers(self):
        from src.models import Chunk, Document, DocumentFormat, LocationType, MaterialRole

        class FakeEmbedding:
            def embed_texts(self, texts):
                return [[1.0, 0.0] for _ in texts]

        class FakeChat:
            def __init__(self):
                self.responses = iter([
                    {"steps": [{"tool": "search_materials", "arguments": {
                        "course_id": "c", "question": "栈"}, "purpose": "检索"}]},
                    {"concise_explanation": "栈是后进先出", "detailed_explanation": "栈 [E1]",
                     "insufficient_evidence": False, "has_conflict": False,
                     "cited_evidence": ["E1"]},
                    {"supported": True, "unsupported_claims": []},
                ])

            def chat(self, prompt):
                return json.dumps(next(self.responses), ensure_ascii=False)

        doc = Document("d", "c", "notes.pdf", DocumentFormat.PDF, MaterialRole.CONCISE_NOTES)
        chunk = Chunk("k", "d", "栈是后进先出", LocationType.PAGE, 1, embedding=[1.0, 0.0])
        store = SimpleNamespace(load_chunks=lambda course: [chunk], list_documents=lambda course: [doc])
        case = dict(id="a", question="栈是什么", category="解释", should_answer=True,
                    expected_filenames=["notes.pdf"], expected_keywords=["栈"])
        row = evaluate_agent_case(case, "c", store, FakeEmbedding(), FakeChat())
        self.assertTrue(row["retrieval_hit"])
        self.assertTrue(row["citation_correct"])
        self.assertEqual(row["tool_call_count"], 1)
        self.assertEqual(row["retry_count"], 0)

    def test_agent_metrics_use_retrieved_and_cited_cards_separately(self):
        from src import agent_workflow

        case = dict(id="a", question="栈是什么", category="解释", should_answer=True,
                    expected_filenames=["notes.pdf"], expected_keywords=["栈"])
        rows = [{"filename": "notes.pdf", "excerpt": "栈"}]
        cited = [SimpleNamespace(filename="other.pdf")]
        result = SimpleNamespace(answer=SimpleNamespace(insufficient_evidence=False),
                                 evidence_cards=cited, trace=SimpleNamespace(steps=[1, 2, 3]),
                                 retry_count=1)

        def fake_run(question, course_id, store, embedding, chat):
            spec, search = agent_workflow.create_search_materials_tool(store, embedding)
            self.assertEqual(search(course_id=course_id, question=question), rows)
            return result

        with patch.object(agent_workflow, "create_search_materials_tool",
                          return_value=(None, lambda **kwargs: rows)), \
             patch.object(agent_workflow, "run_agent", side_effect=fake_run):
            row = evaluate_agent_case(case, "c", None, None, None)
        self.assertTrue(row["retrieval_hit"])
        self.assertFalse(row["citation_correct"])
        self.assertEqual(row["tool_call_count"], 3)
        self.assertEqual(row["retry_count"], 1)
        summary = summarize([row, dict(row, tool_call_count=1, retry_count=0)])
        self.assertEqual(summary["average_tool_call_count"], 2)
        self.assertEqual(summary["average_retry_count"], 0.5)

    def test_dataset(self):
        path = Path(__file__).resolve().parents[1] / "evals/datasets/data-structures-v1.json"
        cases = load_eval_cases(path)
        self.assertGreaterEqual(len(cases), 18)
        self.assertTrue({"精简解释", "考频结合", "易混淆对比", "表格问题", "无答案"}
                        <= {c["category"] for c in cases})

    def test_invalid_dataset(self):
        for data in ["{", "{}", "[]", '[{"id":"a"}]']:
            with patch("pathlib.Path.read_text", return_value=data):
                with self.assertRaises(ValueError):
                    load_eval_cases("cases.json")
        case = dict(id="a", question="问", category="解释", should_answer=True,
                    expected_filenames=["a.pdf"], expected_keywords=["词"])
        with patch("pathlib.Path.read_text", return_value=json.dumps([case, case])):
            with self.assertRaises(ValueError):
                load_eval_cases("cases.json")

    def test_metrics(self):
        case = dict(id="a", question="问", category="解释", should_answer=True,
                    expected_filenames=["a.pdf"], expected_keywords=["栈"])
        good = SimpleNamespace(filename="a.pdf", excerpt="栈")
        bad = SimpleNamespace(filename="b.pdf", excerpt="栈")
        qa = SimpleNamespace(retrieved_cards=[good, bad], evidence_cards=[bad],
                             answer=SimpleNamespace(insufficient_evidence=False))
        first = evaluate_case(case, qa, 10)
        self.assertTrue(first["retrieval_hit"])
        self.assertFalse(first["citation_correct"])
        self.assertIsNone(first["faithful"])
        qa.evidence_cards = [good]
        second = evaluate_case(case, qa, 20)
        self.assertTrue(second["citation_correct"])
        no_answer = dict(case, should_answer=False, expected_filenames=[], expected_keywords=[])
        qa.answer.insufficient_evidence = True
        third = evaluate_case(no_answer, qa, 30)
        self.assertTrue(third["no_answer_correct"])
        summary = summarize([first, second, third])
        self.assertEqual(summary["retrieval_hit_rate"], 1)
        self.assertEqual(summary["citation_correct_rate"], 0.5)
        self.assertEqual(summary["no_answer_correct_rate"], 1)
        self.assertEqual(summary["average_latency_ms"], 20)
        self.assertIsNone(summarize([])["retrieval_hit_rate"])
        self.assertIsNone(summarize([])["average_latency_ms"])


class EvaluationTimingTests(unittest.TestCase):
    def setUp(self):
        from src.models import Chunk, Document, DocumentFormat, LocationType, MaterialRole

        self.now = 0
        for module in ("evaluation", "agent_workflow", "tools"):
            self.enterContext(patch(f"src.{module}.perf_counter", lambda: self.now))
        doc = Document("d", "c", "notes.pdf", DocumentFormat.PDF, MaterialRole.CONCISE_NOTES)
        chunk = Chunk("k", "d", "栈是后进先出", LocationType.PAGE, 1, embedding=[1.0, 0.0])
        self.store = SimpleNamespace(load_chunks=lambda course: [chunk],
                                     list_documents=lambda course: self.elapse(1, [doc]),
                                     document_roles=lambda course: {doc.id: doc.role})
        self.embedding = SimpleNamespace(embed_texts=lambda texts: self.elapse(2, [[1.0, 0.0]]))
        self.case = dict(id="a", question="请解释栈的基本特点", category="解释", should_answer=True,
                         expected_filenames=["notes.pdf"], expected_keywords=["栈"])
        self.search_step = {"tool": "search_materials", "arguments": {
            "course_id": "c", "question": "栈"}, "purpose": "检索"}
        self.answer = {"concise_explanation": "栈是后进先出", "detailed_explanation": "栈 [E1]",
                       "insufficient_evidence": False, "has_conflict": False,
                       "cited_evidence": ["E1"]}

    def elapse(self, seconds, response):
        self.now += seconds
        return response

    def fake_chat(self, *responses):
        responses = iter(responses)

        def chat(prompt):
            seconds, response = next(responses)
            self.elapse(seconds, None)
            return response if isinstance(response, str) else json.dumps(response, ensure_ascii=False)

        return SimpleNamespace(chat=chat)

    def test_agent_aggregates_all_phases_and_ignores_non_search_tools(self):
        list_step = {"tool": "list_documents", "arguments": {"course_id": "c"}, "purpose": "列资料"}
        chat = self.fake_chat(
            (3, {"steps": [list_step, self.search_step]}),
            (5, "非法 JSON"),
            (7, dict(self.answer, insufficient_evidence=True)),
            (11, {"supported": True, "unsupported_claims": []}),
            (13, {"queries": ["后进先出"]}),
            (17, self.answer),
        )
        row = evaluate_agent_case(self.case, "c", self.store, self.embedding, chat)
        self.assertEqual(row["stage_latency_ms"], {
            "planning": 3000, "retrieval": 6000, "generation": 22000,
            "verification": 11000, "rewrite": 13000, "generation_retry": 7000,
        })
        self.assertEqual(row["latency_ms"], 64000)
        self.assertEqual(row["tool_call_count"], 3)
        self.assertEqual(row["retry_count"], 0)
        self.assertTrue(row["retrieval_hit"])
        self.assertTrue(row["citation_correct"])

    def test_agent_retains_trace_when_rewrite_returns_invalid_json(self):
        chat = self.fake_chat(
            (3, {"steps": [self.search_step]}),
            (5, dict(self.answer, insufficient_evidence=True)),
            (7, {"supported": True, "unsupported_claims": []}),
            (11, "非法 JSON"),
        )
        case = dict(self.case, should_answer=False, expected_filenames=[], expected_keywords=[])
        row = evaluate_agent_case(case, "c", self.store, self.embedding, chat)
        self.assertEqual(row["stage_latency_ms"], {
            "planning": 3000, "retrieval": 3000, "generation": 5000,
            "verification": 7000, "rewrite": 11000, "generation_retry": 0,
        })
        self.assertEqual(row["latency_ms"], 30000)
        self.assertEqual(row["error"], "ValueError")
        self.assertFalse(row["no_answer_correct"])
        self.assertEqual(row["tool_call_count"], 0)
        self.assertEqual(row["retry_count"], 0)
        self.assertEqual(summarize([row])["average_latency_ms"], 30000)

    def test_agent_counts_retrieval_time_of_failed_attempts(self):
        def fail_embedding(texts):
            self.elapse(2, None)
            raise ValueError("模拟向量服务失败")

        self.embedding.embed_texts = fail_embedding
        case = dict(self.case, question="栈的特点是什么？")
        row = evaluate_agent_case(case, "c", self.store, self.embedding, self.fake_chat())
        self.assertEqual(row["stage_latency_ms"], {
            "planning": 0, "retrieval": 6000, "generation": 0,
            "verification": 0, "rewrite": 0, "generation_retry": 0,
        })
        self.assertEqual(row["latency_ms"], 7000)
        self.assertEqual(row["error"], "AgentPlanError")
        self.assertFalse(row["retrieval_hit"])
        self.assertFalse(row["citation_correct"])

    def test_qa_counts_search_reranking_and_json_retry_even_on_failure(self):
        reranker = SimpleNamespace(rerank=lambda *args: self.elapse(3, [(0, 1.0)]))
        for answer in (self.answer, "非法 JSON"):
            with self.subTest(valid=isinstance(answer, dict)):
                chat = self.fake_chat((5, "非法 JSON"), (7, answer))
                row = evaluate_qa_case(self.case, "c", self.store, self.embedding, chat, reranker)
                self.assertEqual(row["stage_latency_ms"], {
                    "planning": 0, "retrieval": 5000, "generation": 5000,
                    "verification": 0, "rewrite": 0, "generation_retry": 7000,
                })
                self.assertEqual(row["latency_ms"], 18000)
                self.assertEqual(row["citation_correct"], isinstance(answer, dict))
                if isinstance(answer, dict):
                    self.assertNotIn("error", row)
                    self.assertNotIn("tool_call_count", row)
                else:
                    self.assertEqual(row["error"], "ValueError")
                    self.assertEqual(row["tool_call_count"], 0)
