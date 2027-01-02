import json
from pathlib import Path
import unittest
from unittest.mock import patch
from uuid import uuid4

from src.agent_workflow import AgentPlanError, _is_simple_question, run_agent
from src import agent_workflow
from src.import_pipeline import ImportedDocument
from src.models import Chunk, Course, Document, DocumentFormat, LocationType, MaterialRole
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
        response = self.responses.pop(0)
        return response if isinstance(response, str) else json.dumps(response, ensure_ascii=False)


def step(tool, arguments, purpose="查找资料"):
    return {"tool": tool, "arguments": arguments, "purpose": purpose}


def flagged_answer(*ids):
    return {"concise_explanation": "精简解释", "detailed_explanation": "详细解释",
            "insufficient_evidence": False, "has_conflict": True, "cited_evidence": list(ids)}


def check(supported=True, *claims):
    return {"supported": supported, "unsupported_claims": list(claims)}


def clean_answer(*ids):
    return dict(flagged_answer(*ids), has_conflict=False)


class AgentWorkflowTests(unittest.TestCase):
    def setUp(self):
        temp = Path.cwd() / ("test-temp-" + uuid4().hex)
        temp.mkdir()
        self.addCleanup(temp.rmdir)
        self.addCleanup((temp / "test.db").unlink, missing_ok=True)
        self.store = LibraryStore(temp / "test.db")
        self.store.save_course(Course("c", "数据结构"))
        doc = Document("d", "c", "notes.md", DocumentFormat.MD, MaterialRole.CONCISE_NOTES)
        chunk = Chunk("k", "d", "KMP 算法", LocationType.PAGE, 1,
                      ["算法"], embedding=[1.0, 0.0])
        self.store.save_imported(ImportedDocument(doc, [chunk]))
        self.embedding = FakeEmbedding()

    def run_question(self, chat, **kwargs):
        return run_agent("请比较 KMP 和朴素匹配的区别", "c", self.store, self.embedding, chat, **kwargs)

    def test_simple_fast_path_and_model_timing(self):
        chat = FakeChat(clean_answer("E1"))
        result = run_agent("KMP 是什么？", "c", self.store, self.embedding, chat)
        self.assertEqual(len(chat.calls), 1)
        self.assertEqual([s.tool_name for s in result.trace.steps], ["search_materials"])
        self.assertFalse(result.answer.insufficient_evidence)
        calls = result.trace.to_dict()["model_calls"]
        self.assertEqual([call["kind"] for call in calls], ["generation"])
        self.assertEqual(set(calls[0]), {"kind", "status", "duration_ms"})
        self.assertEqual(calls[0]["status"], "success")
        self.assertGreaterEqual(calls[0]["duration_ms"], 0)
        # 用原流程的固定规划和自检策略运行同一问题作为对照。
        baseline = FakeChat({"steps": [step("search_materials", {"course_id": "c", "question": "KMP"})]},
                            clean_answer("E1"), check())
        generate = agent_workflow._generate_answer
        with patch.object(agent_workflow, "_is_simple_question", return_value=False), \
             patch.object(agent_workflow, "_generate_answer",
                          side_effect=lambda q, c, k, p, trace: generate(q, c, k, p)):
            run_agent("KMP 是什么？", "c", self.store, self.embedding, baseline)
        self.assertEqual((len(baseline.calls), len(chat.calls)), (3, 1))

    def test_simple_rule_is_conservative(self):
        for question in ("KMP 是什么？", "二叉树的定义是什么", "哈希表是什么"):
            with self.subTest(question=question):
                self.assertTrue(_is_simple_question(question))
        for question in ("KMP 和 BM 是什么", "比较 KMP 和 BM", "什么是树以及如何遍历",
                         "KMP 的原理和复杂度是什么", "解释并举例", "A？B 是什么"):
            with self.subTest(question=question):
                self.assertFalse(_is_simple_question(question))

    def test_frequency_lookup_skips_planning_and_keeps_the_source(self):
        from src.tools import search_hybrid

        doc = Document("exam", "c", "考频表.md", DocumentFormat.MD, MaterialRole.EXAM_OUTLINE)
        chunk = Chunk("freq", "exam", "考点 / 总考频：散列冲突 4 次；二分查找 4 次。",
                      LocationType.PAGE, 1, embedding=[1.0, 0.0])
        self.store.save_imported(ImportedDocument(doc, [chunk]))
        hits = search_hybrid("总考频", self.store.load_chunks("c"), self.embedding)
        hits = [hit for hit in hits if hit.chunk.document_id == "exam"]
        for question in ("散列冲突的总考频是多少？", "二分查找考过多少次？"):
            with self.subTest(question=question), patch("src.tools.search_hybrid", return_value=hits):
                result = run_agent(question, "c", self.store, self.embedding,
                                   FakeChat(dict(clean_answer("E1"), concise_explanation="4 次 [E1]")))
                self.assertEqual([call["kind"] for call in result.trace.model_calls], ["generation"])
                self.assertEqual(result.evidence_cards[0].filename, "考频表.md")
        for question in ("解释二分查找并说明考频是多少", "两种方法分别考了多少次",
                         "写出定义，选择题考频是多少？"):
            self.assertFalse(_is_simple_question(question))

    def test_unreferenced_refusal_searches_again_before_stopping(self):
        refusal = dict(clean_answer(), insufficient_evidence=True, concise_explanation="未经证实的猜测")
        chat = FakeChat(refusal, {"queries": ["换个说法"]})
        result = run_agent("会议安排是什么", "c", self.store, self.embedding, chat)
        self.assertEqual([c["kind"] for c in result.trace.model_calls], ["generation", "rewrite"])
        self.assertEqual(len(result.trace.steps), 2)
        self.assertTrue(result.answer.insufficient_evidence)
        self.assertNotIn("猜测", result.answer.concise_explanation)
        self.assertEqual(result.evidence_cards, [])

    def test_new_evidence_can_recover_an_unreferenced_refusal(self):
        from src.tools import search_hybrid

        doc = Document("other", "c", "notice.md", DocumentFormat.MD, MaterialRole.NOTES)
        chunk = Chunk("notice", "other", "会议定于周五举行。", LocationType.PAGE, 2,
                      embedding=[1.0, 0.0])
        self.store.save_imported(ImportedDocument(doc, [chunk]))
        hits = search_hybrid("会议", self.store.load_chunks("c"), self.embedding)
        first = [hit for hit in hits if hit.chunk.document_id == "d"]
        chat = FakeChat(dict(clean_answer(), insufficient_evidence=True), {"queries": ["会议通知"]},
                        dict(clean_answer("E2"), concise_explanation="周五 [E2]"))
        with patch("src.tools.search_hybrid", side_effect=[first, hits]):
            result = run_agent("会议安排是什么", "c", self.store, self.embedding, chat)
        self.assertFalse(result.answer.insufficient_evidence)
        self.assertEqual(result.evidence_cards[0].filename, "notice.md")
        self.assertEqual([c["kind"] for c in result.trace.model_calls],
                         ["generation", "rewrite", "generation"])

    def test_inline_citation_or_conflict_keeps_verification_on_refusal(self):
        for first in (dict(clean_answer(), detailed_explanation="参见 [E99]"),
                      flagged_answer()):
            with self.subTest(first=first):
                chat = FakeChat(dict(first, insufficient_evidence=True), check(),
                                {"queries": ["出处"]}, clean_answer("E1"))
                result = run_agent("资料来源是什么", "c", self.store, self.embedding, chat)
                self.assertEqual([c["kind"] for c in result.trace.model_calls],
                                 ["generation", "verification", "rewrite", "generation"])

    def test_conditional_verification_and_timing(self):
        for response in (flagged_answer("E1"), dict(clean_answer("E1"), insufficient_evidence=True),
                         clean_answer("E99"), dict(clean_answer("E1"), detailed_explanation="见 [E2]")):
            with self.subTest(response=response):
                # 不足或错误引用会继续执行一次改写和生成。
                chat = FakeChat(response, check(), {"queries": ["KMP"]}, clean_answer("E1"))
                result = run_agent("KMP 是什么", "c", self.store, self.embedding, chat)
                kinds = [call["kind"] for call in result.trace.model_calls]
                expected = ["generation", "verification"]
                if not response["has_conflict"]:
                    expected += ["rewrite", "generation"]
                self.assertEqual(kinds, expected)
                self.assertTrue(all(call["duration_ms"] >= 0 for call in result.trace.model_calls))

    def test_default_plan_limit_and_override(self):
        plan = {"steps": [step("list_documents", {"course_id": "c"})] * 4}
        with self.assertRaisesRegex(AgentPlanError, "步数"):
            self.run_question(FakeChat(plan))
        result = self.run_question(FakeChat(plan), max_steps=4)
        self.assertEqual(len(result.plan), 4)
        self.assertEqual([call["kind"] for call in result.trace.model_calls], ["planning"])

    def test_single_step(self):
        chat = FakeChat({"steps": [step("search_materials", {"course_id": "c", "question": "KMP"})]},
                        flagged_answer("E1"), check())
        result = self.run_question(chat)
        self.assertEqual(result.answer.concise_explanation, "精简解释")
        self.assertEqual(result.answer.evidence[0].chunk_id, "k")
        self.assertEqual(result.evidence_cards[0].document_id, "d")
        self.assertEqual(result.plan[0].tool_name, "search_materials")
        self.assertEqual(result.trace.success_count, 1)
        self.assertEqual(len(chat.calls), 3)
        self.assertIn("search_materials", chat.calls[0])

    def test_multiple_steps_and_global_ids(self):
        search = {"course_id": "c", "question": "KMP"}
        chat = FakeChat({"steps": [step("list_documents", {"course_id": "c"}),
                                   step("search_materials", search),
                                   step("search_materials", search),
                                   step("verify_citations", {"cited_ids": ["E1"],
                                                             "available_ids": ["E1"]})]},
                        flagged_answer("E2", "E1"), check())
        result = self.run_question(chat, max_steps=5)
        self.assertEqual([card.evidence_id for card in result.evidence_cards], ["E2", "E1"])
        self.assertEqual([s.tool_name for s in result.trace.steps],
                         ["list_documents", "search_materials", "search_materials", "verify_citations"])
        self.assertEqual([s.step_id for s in result.trace.steps], [1, 2, 3, 4])
        self.assertEqual(result.trace.failure_count, 0)
        self.assertTrue(all(s.status == "success" and s.started_at and s.duration_ms >= 0
                            for s in result.trace.steps))
        sources = json.loads(chat.calls[1].split("\n")[-1])["evidence"]
        self.assertEqual([source["id"] for source in sources], ["E1", "E2"])

    def test_invalid_plans(self):
        for raw in ("{", "null", "{}", '{"steps":[]}', '{"steps":[{}]}',
                    '{"steps":[{"tool":"search_materials","arguments":[],"purpose":"查"}]}'):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, "规划"):
                self.run_question(FakeChat(raw))

    def test_unknown_tool_and_invalid_arguments_recorded(self):
        for name, args, message in [("missing", {}, "未知工具"),
                                    ("search_materials", {"course_id": "c"}, "必填参数"),
                                    ("list_documents", {"course_id": "other"}, "课程编号")]:
            with self.subTest(name=name):
                with self.assertRaisesRegex(AgentPlanError, message) as caught:
                    self.run_question(FakeChat({"steps": [step(name, args)]}))
                self.assertEqual(caught.exception.trace.failure_count, 1)
                self.assertEqual(caught.exception.trace.steps[-1].tool_name, name)

    def test_step_limits_and_question(self):
        chat = FakeChat()
        for limit in (0, -1, 11, True, 1.5):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                self.run_question(chat, max_steps=limit)
        with self.assertRaisesRegex(ValueError, "问题"):
            run_agent(" ", "c", self.store, self.embedding, chat)
        self.assertEqual(chat.calls, [])
        with self.assertRaisesRegex(ValueError, "步数"):
            self.run_question(FakeChat({"steps": [step("list_documents", {"course_id": "c"})] * 2}),
                              max_steps=1)

    def test_no_evidence_skips_generation(self):
        chat = FakeChat({"steps": [step("list_documents", {"course_id": "c"})]})
        result = self.run_question(chat)
        self.assertTrue(result.answer.insufficient_evidence)
        self.assertEqual(result.evidence_cards, [])
        self.assertEqual(len(chat.calls), 1)
        empty = run_agent("问题", "empty", self.store, self.embedding,
                          FakeChat({"steps": [step("search_materials",
                              {"course_id": "empty", "question": "问题"})]},
                                   {"queries": ["改写问题"]}))
        self.assertTrue(empty.answer.insufficient_evidence)

    def test_ambiguous_source_is_not_misattributed(self):
        doc = Document("d2", "c", "notes.md", DocumentFormat.MD, MaterialRole.CONCISE_NOTES)
        chunk = Chunk("k2", "d2", "KMP 算法", LocationType.PAGE, 1, embedding=[1.0, 0.0])
        self.store.save_imported(ImportedDocument(doc, [chunk]))
        chat = FakeChat({"steps": [step("search_materials", {"course_id": "c", "question": "KMP"})]})
        with self.assertRaisesRegex(ValueError, "多个资料块"):
            self.run_question(chat)
        self.assertEqual(len(chat.calls), 1)

    def test_invalid_citation_and_flagged_answer(self):
        plan = {"steps": [step("search_materials", {"course_id": "c", "question": "KMP"})]}
        result = self.run_question(FakeChat(plan, flagged_answer("E99"), check(),
            {"queries": ["KMP"]}, flagged_answer("E99"), check()))
        self.assertTrue(result.answer.insufficient_evidence)
        self.assertIn("E99", result.unsupported_claims[0])
        for response in ("{", {}, dict(flagged_answer("E1"), has_conflict="false")):
            with self.subTest(response=response), self.assertRaisesRegex(ValueError, "问答结果"):
                self.run_question(FakeChat(plan, response, response))

    def test_generation_json_retry_is_traced(self):
        chat = FakeChat("{", clean_answer("E1"))
        result = run_agent("KMP 是什么？", "c", self.store, self.embedding, chat)
        self.assertFalse(result.answer.insufficient_evidence)
        self.assertEqual([call["kind"] for call in result.trace.model_calls],
                         ["generation", "generation_retry"])
        self.assertIn("校验失败", chat.calls[1])
        self.assertIn("考频数字只引用考频表", chat.calls[0])
        chat = FakeChat("{}", "{")
        with self.assertRaisesRegex(ValueError, "重试后仍失败"):
            run_agent("KMP 是什么？", "c", self.store, self.embedding, chat)
        self.assertEqual(len(chat.calls), 2)

    def test_retry_success_and_exhaustion(self):
        plan = {"steps": [step("search_materials", {"course_id": "c", "question": "KMP"})]}
        from src.tools import search_hybrid
        with patch("src.tools.search_hybrid", side_effect=[RuntimeError(), RuntimeError(),
                                                            search_hybrid("KMP", self.store.load_chunks("c"),
                                                                          self.embedding)]):
            result = self.run_question(FakeChat(plan, flagged_answer("E1"), check()))
        self.assertEqual(result.retry_count, 2)
        self.assertEqual([s.status for s in result.trace.steps], ["failed", "failed", "success"])
        with patch("src.tools.search_hybrid", side_effect=RuntimeError):
            with self.assertRaisesRegex(AgentPlanError, "工具调用失败") as caught:
                self.run_question(FakeChat(plan), max_retries=1)
        self.assertEqual(caught.exception.trace.failure_count, 2)

    def test_argument_errors_do_not_retry(self):
        with self.assertRaisesRegex(AgentPlanError, "必填参数") as caught:
            self.run_question(FakeChat({"steps": [step("search_materials", {})]}))
        self.assertEqual(len(caught.exception.trace.steps), 1)
        for limit in (-1, 4, True, 1.5):
            with self.subTest(limit=limit), self.assertRaisesRegex(ValueError, "max_retries"):
                self.run_question(FakeChat(), max_retries=limit)

    def test_selfcheck_rewrites_only_once(self):
        plan = {"steps": [step("search_materials", {"course_id": "c", "question": "KMP"})]}
        chat = FakeChat(plan, flagged_answer("E1"), check(False, "结论甲"),
                        {"queries": ["KMP", "算法"]}, flagged_answer("E1"), check(False, "结论乙"))
        result = self.run_question(chat)
        self.assertEqual(result.rewritten_queries, ["KMP", "算法"])
        self.assertEqual(result.unsupported_claims, ["结论乙"])
        self.assertTrue(result.answer.insufficient_evidence)
        self.assertEqual(len(chat.calls), 6)
        self.assertEqual(len(result.trace.steps), 3)

    def test_rewrite_recovers_and_empty_rewrite_stops(self):
        plan = {"steps": [step("search_materials", {"course_id": "c", "question": "KMP"})]}
        chat = FakeChat(plan, flagged_answer("E1"), check(False, "错误"), {"queries": ["KMP"]},
                        flagged_answer("E1"), check())
        result = self.run_question(chat)
        self.assertFalse(result.answer.insufficient_evidence)
        self.assertEqual(result.unsupported_claims, [])
        with patch("src.tools.search_hybrid", return_value=[]):
            empty = self.run_question(FakeChat(plan, {"queries": ["新查询"]}))
        self.assertTrue(empty.answer.insufficient_evidence)
        self.assertEqual(empty.rewritten_queries, ["新查询"])
        self.assertEqual(len(empty.trace.steps), 2)

    def test_invalid_check_and_rewrite(self):
        plan = {"steps": [step("search_materials", {"course_id": "c", "question": "KMP"})]}
        with self.assertRaisesRegex(ValueError, "证据自检"):
            self.run_question(FakeChat(plan, flagged_answer("E1"), {"supported": "yes"}))
        with patch("src.tools.search_hybrid", return_value=[]):
            with self.assertRaisesRegex(ValueError, "查询改写"):
                self.run_question(FakeChat(plan, {"queries": ["a"] * 4}))

    def test_inline_unknown_citation_is_flagged(self):
        plan = {"steps": [step("search_materials", {"course_id": "c", "question": "KMP"})]}
        response = dict(flagged_answer("E1"), detailed_explanation="结论见 [E99]")
        result = self.run_question(FakeChat(plan, response, check(), {"queries": ["KMP"]},
                                            response, check()))
        self.assertTrue(result.answer.insufficient_evidence)
        self.assertTrue(any("E99" in claim for claim in result.unsupported_claims))

    def test_empty_search_can_recover(self):
        from src.tools import search_hybrid
        plan = {"steps": [step("search_materials", {"course_id": "c", "question": "原问题"})]}
        rows = search_hybrid("KMP", self.store.load_chunks("c"), self.embedding)
        with patch("src.tools.search_hybrid", side_effect=[[], rows]):
            result = self.run_question(FakeChat(plan, {"queries": ["KMP"]}, flagged_answer("E1"), check()))
        self.assertFalse(result.answer.insufficient_evidence)
        self.assertEqual(result.rewritten_queries, ["KMP"])
