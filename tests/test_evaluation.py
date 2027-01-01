import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from src.evaluation import evaluate_case, load_eval_cases, summarize


class EvaluationTests(unittest.TestCase):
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
