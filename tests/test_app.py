import unittest
from contextlib import nullcontext
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from src.app import configuration_hint, course_id, location_label, role_label, show_execution
from src.models import Answer, Course, Document, DocumentFormat, LocationType, MaterialRole
from src.trace import ExecutionTrace, TraceStep


class AppHelpersTests(unittest.TestCase):
    def test_course_id_is_stable(self):
        self.assertEqual(course_id(" 数据结构 "), course_id("数据结构"))
        self.assertEqual(course_id("Ａ  B"), course_id("a b"))
        self.assertNotEqual(course_id("数据结构"), course_id("操作系统"))
        with self.assertRaises(ValueError):
            course_id("  ")

    def test_all_roles_have_chinese_labels(self):
        self.assertEqual([role_label(role) for role in MaterialRole],
                         ["考点表", "精简知识点", "详细教材", "课件", "笔记", "其他"])

    def test_location_labels(self):
        self.assertEqual(location_label(LocationType.PAGE, 3), "第 3 页")
        self.assertEqual(location_label(LocationType.SLIDE, 2), "第 2 张幻灯片")
        self.assertEqual(location_label(LocationType.PARAGRAPH, 4), "第 4 段")
        self.assertEqual(location_label(LocationType.HEADING, "目录"), "标题位置：目录")

    def test_configuration_hint(self):
        self.assertIn("DASHSCOPE_API_KEY", configuration_hint(None))
        self.assertIsNotNone(configuration_hint("  "))
        self.assertIsNone(configuration_hint("configured"))

    def test_execution_shows_plan_and_trace(self):
        ui = MagicMock()
        ui.expander.return_value = nullcontext()
        trace = ExecutionTrace()
        trace.add_step(TraceStep(1, "search_materials", {}, "failed", "now", 12.5, "调用失败"))
        result = SimpleNamespace(plan=[SimpleNamespace(purpose="检索", tool_name="search_materials")],
                                 trace=trace)
        show_execution(ui, result)
        self.assertIn("检索", ui.write.call_args_list[0].args[0])
        self.assertIn("12.5 ms · 失败", ui.write.call_args_list[1].args[0])
        ui.caption.assert_called_with("调用失败")

    def test_streamlit_three_entries(self):
        from streamlit.testing.v1 import AppTest

        store = MagicMock()
        store.list_courses.return_value = [Course("c", "数据结构")]
        store.list_documents.return_value = [Document("d", "c", "notes.md", DocumentFormat.MD,
                                                     MaterialRole.CONCISE_NOTES)]
        card = SimpleNamespace(evidence_id="E1", filename="notes.md", role=MaterialRole.CONCISE_NOTES,
                               location_type=LocationType.PAGE, location_value=3, heading_path=["算法"],
                               excerpt="可核对的原文")
        result = SimpleNamespace(answer=Answer("KMP", "重点 [E1]"), evidence_cards=[card],
                                 plan=[], trace=ExecutionTrace())
        with ExitStack() as stack:
            stack.enter_context(patch("src.app.load_local_env"))
            stack.enter_context(patch("src.app.configuration_hint", return_value=None))
            stack.enter_context(patch("src.app.LibraryStore", return_value=store))
            stack.enter_context(patch("src.app.QwenEmbeddingProvider"))
            stack.enter_context(patch("src.app.QwenChatProvider"))
            ordinary = stack.enter_context(patch("src.app.answer_question", return_value=result))
            agent = stack.enter_context(patch("src.app.run_agent", return_value=result))
            skill = stack.enter_context(patch("src.app.ExamReviewSkill"))
            skill.return_value.run.return_value = result
            app = AppTest.from_string("from src.app import main\nmain()")
            app.run()
            next(widget for widget in app.text_input if widget.label == "输入问题").set_value("KMP").run()
            next(widget for widget in app.button if widget.label == "提问").click().run()
            ordinary.assert_called_once()
            evidence = next(panel for panel in app.expander if panel.label == "查看引用原文（1 处）")
            self.assertFalse(evidence.proto.expanded)
            self.assertIn("可核对的原文", [item.value for item in evidence.markdown])
            self.assertTrue(any("E1 · notes.md · 第 3 页" in item.value for item in evidence.markdown))
            self.assertNotIn("详细解释", [panel.label for panel in app.expander])
            app.radio[0].set_value("Agent 模式").run()
            next(widget for widget in app.button if widget.label == "提问").click().run()
            agent.assert_called_once()
            self.assertIn("本次处理 · 检索成功 0 次", [item.value for item in app.caption])
            details = next(panel for panel in app.expander if panel.label == "查看处理步骤")
            self.assertFalse(details.proto.expanded)
            next(widget for widget in app.button if widget.label == "生成复习提纲").click().run()
            skill.return_value.run.assert_called_once()
            def click(label):
                next(widget for widget in app.button if widget.label == label).click().run()

            click("提问")
            agent.assert_called_once()
            self.assertIn("来自本次会话缓存，可重新生成。", [item.value for item in app.caption])
            click("重新生成答案")
            self.assertEqual(agent.call_count, 2)
            click("生成复习提纲")
            skill.return_value.run.assert_called_once()
            click("重新生成提纲")
            self.assertEqual(skill.return_value.run.call_count, 2)
            store.list_documents.return_value[0].fingerprint = "updated-content"
            app.run()
            self.assertFalse(any(panel.label.startswith("查看引用原文") for panel in app.expander))
            click("提问")
            click("生成复习提纲")
            self.assertEqual(agent.call_count, 3)
            self.assertEqual(skill.return_value.run.call_count, 3)
            app.radio[0].set_value("普通问答").run()
            click("提问")
            click("提问")
            self.assertEqual(ordinary.call_count, 2)
            question = lambda: next(w for w in app.text_input if w.label == "输入问题")
            question().set_value("另一个问题").run()
            click("提问")
            question().set_value("KMP").run()
            click("提问")
            self.assertEqual(ordinary.call_count, 3)
            scope = lambda: next(w for w in app.text_input if w.label.startswith("考点范围"))
            scope().set_value("栈，队列").run()
            click("生成复习提纲")
            scope().set_value("队列、 栈").run()
            click("生成复习提纲")
            self.assertEqual(skill.return_value.run.call_count, 4)
            self.assertFalse(app.exception)

    def test_agent_summary_only_reports_steps_that_ran(self):
        ui = MagicMock()
        trace = ExecutionTrace()
        for i, status in enumerate(["failed", "success", "success"], 1):
            trace.add_step(TraceStep(i, "search_materials", {}, status, "now", 10))
        trace.model_calls = [dict(kind=k, status="success") for k in
                             ("planning", "generation", "verification", "rewrite")]
        show_execution(ui, SimpleNamespace(trace=trace, plan=[], rewritten_queries=["栈顶操作"],
                                           answer=Answer("栈", "依据不足", insufficient_evidence=True),
                                           evidence_cards=[]))
        summary = ui.caption.call_args_list[0].args[0]
        self.assertIn("已规划", summary)
        self.assertIn("检索成功 2 次", summary)
        self.assertIn("1 条改写查询补查", summary)
        self.assertIn("证据复核 1 次", summary)
        self.assertIn("补查后证据仍不足", summary)
        ui.write.assert_any_call("补查问题：栈顶操作")
