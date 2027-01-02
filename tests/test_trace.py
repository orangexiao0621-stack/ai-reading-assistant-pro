import unittest

from src.trace import ExecutionTrace, TraceStep


class TraceTests(unittest.TestCase):
    def test_counts_export_and_redaction(self):
        trace = ExecutionTrace()
        arguments = {"question": "问题", "API_KEY": "hidden",
                     "nested": [{"accessToken": "hidden", "Password": "hidden",
                                 "client_secret": "hidden", "value": 2}]}
        trace.add_step(TraceStep(1, "search", arguments, "success", "now", 1.5))
        arguments["nested"][0]["value"] = 3
        trace.add_step(TraceStep(2, "list", {}, "failed", "later", 2, "失败"))
        result = trace.to_dict()
        self.assertEqual((trace.success_count, trace.failure_count), (1, 1))
        self.assertEqual((result["success_count"], result["failure_count"]), (1, 1))
        saved = result["steps"][0]["arguments"]
        self.assertEqual(saved["API_KEY"], "***")
        self.assertEqual(saved["nested"][0], {"accessToken": "***", "Password": "***",
                                              "client_secret": "***", "value": 2})
        saved["nested"][0]["value"] = 4
        self.assertEqual(trace.steps[0].arguments["nested"][0]["value"], 2)
        self.assertEqual(result["steps"][1]["error"], "失败")

    def test_independent_default_steps(self):
        first, second = ExecutionTrace(), ExecutionTrace()
        first.add_step(TraceStep(1, "tool", {}, "success", "now", 0))
        self.assertEqual(second.to_dict(), {"steps": [], "success_count": 0, "failure_count": 0})
