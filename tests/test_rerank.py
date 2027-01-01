import io
import json
import unittest
from unittest.mock import patch

from src.rerank import QwenRerankProvider, validate_ranking


class RerankTests(unittest.TestCase):
    def provider(self):
        with patch.dict("os.environ", {"DASHSCOPE_API_KEY": "test",
                                      "DASHSCOPE_WORKSPACE_ID": "workspace"}, clear=True):
            return QwenRerankProvider()

    @patch("src.rerank.urlopen")
    def test_sort_response(self, request):
        request.return_value = io.BytesIO(json.dumps({"results": [
            {"index": 0, "relevance_score": 0.2},
            {"index": 1, "relevance_score": 0.9}]}).encode())
        self.assertEqual(self.provider().rerank("问题", ["甲", "乙"], 2),
                         [(1, 0.9), (0, 0.2)])
        request.assert_called_once()

    @patch("src.rerank.urlopen")
    def test_invalid_inputs(self, request):
        provider = self.provider()
        for question, docs, n in [("", ["甲"], 1), ("问", [], 1), ("问", [""], 1),
                                   ("问", ["甲"], 0), ("问", ["甲"], 2),
                                   ("问", ["甲"], True)]:
            with self.assertRaises(ValueError):
                provider.rerank(question, docs, n)
        request.assert_not_called()

    def test_invalid_ranking(self):
        for items in [[(2, 0.1)], [(0, float("nan"))], [(0, float("inf"))],
                      [(True, 1)], [(0, "1")], []]:
            with self.assertRaises(ValueError):
                validate_ranking(items, 2, 1)
        with self.assertRaises(ValueError):
            validate_ranking([(0, 1), (0, 0)], 2, 2)

    @patch("src.rerank.urlopen", side_effect=RuntimeError("private"))
    def test_service_failure(self, request):
        with self.assertRaisesRegex(ValueError, "重排调用失败") as error:
            self.provider().rerank("问", ["甲"], 1)
        self.assertNotIn("private", str(error.exception))

    @patch("src.rerank.urlopen")
    def test_missing_config(self, request):
        for env, message in [({}, "API Key"), ({"DASHSCOPE_API_KEY": "test"}, "业务空间")]:
            with patch.dict("os.environ", env, clear=True):
                with self.assertRaisesRegex(ValueError, message):
                    QwenRerankProvider()
        request.assert_not_called()
