"""混合检索离线测试。"""

import copy
import unittest

from src.hybrid_retrieval import search_hybrid
from tests.test_vector_retrieval import FakeProvider, make_chunk


class HybridTests(unittest.TestCase):
    def test_fusion_and_preservation(self):
        chunks = [make_chunk("a", "KMP", [1, 0]), make_chunk("b", "其他", [0, 1]),
                  make_chunk("c", "KMP 示例", [-1, 0])]
        original = copy.deepcopy(chunks)
        provider = FakeProvider([[1, 0]])
        results = search_hybrid("KMP", chunks, provider, top_k=10, candidate_k=2)
        self.assertEqual(results[0].chunk.id, "a")
        self.assertAlmostEqual(results[0].score, 2 / 61)
        by_id = {r.chunk.id: r for r in results}
        self.assertEqual(len(by_id), 3)
        self.assertIsNone(by_id["b"].bm25_score)
        self.assertIsNone(by_id["c"].vector_score)
        self.assertEqual(chunks, original)
        self.assertEqual(provider.calls, [["KMP"]])

    def test_validation_and_empty(self):
        provider = FakeProvider([[1]])
        self.assertEqual(search_hybrid("问", [], provider), [])
        for question, k, candidate in [(" ", 1, 1), ("问", False, 1), ("问", 1, True),
                                       ("问", 1, 0), ("问", 1, -1), ("问", 1, 2.5), ("问", 1, "2")]:
            with self.assertRaises(ValueError):
                search_hybrid(question, [], provider, k, candidate)
        self.assertEqual(provider.calls, [])

    def test_duplicate_ids_and_ties(self):
        chunks = [make_chunk("a", "无关", [1, 0]), make_chunk("a", "无关", [1, 0]),
                  make_chunk("b", "无关", [1, 0])]
        results = search_hybrid("问", chunks, FakeProvider([[1, 0]]))
        self.assertEqual([r.chunk.id for r in results], ["a", "b"])
        self.assertAlmostEqual(results[0].score, 1 / 61)

    def test_equal_fusion_scores_follow_input_order(self):
        chunks = [make_chunk("a", "KMP extra words", [1, 0]),
                  make_chunk("b", "KMP", [0, 1])]
        results = search_hybrid("KMP", chunks, FakeProvider([[1, 0]]))
        self.assertAlmostEqual(results[0].score, results[1].score)
        self.assertEqual([r.chunk.id for r in results], ["a", "b"])
