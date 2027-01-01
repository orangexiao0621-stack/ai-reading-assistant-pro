"""向量检索离线测试。"""

import copy
import unittest

from src.models import Chunk, LocationType
from src.vector_retrieval import cosine_similarity, search_by_vector


class FakeProvider:
    def __init__(self, result=None, error=False):
        self.result = result
        self.error = error
        self.calls = []

    def embed_texts(self, texts):
        self.calls.append(texts)
        if self.error:
            raise RuntimeError("private detail")
        return self.result


def make_chunk(key, text, vector, page=1):
    return Chunk(key, "doc", text, LocationType.PAGE, page, embedding=vector)


class VectorTests(unittest.TestCase):
    def test_cosine(self):
        for vector, expected in [([2, 0], 1), ([0, 3], 0), ([-1, 0], -1)]:
            self.assertAlmostEqual(cosine_similarity([1, 0], vector), expected)
        for vector in ([0, 0], [], [float("nan")], [float("inf")], ["x"], [True], [1]):
            with self.assertRaises(ValueError):
                cosine_similarity([1, 0], vector)
        self.assertAlmostEqual(cosine_similarity([1e300, 0], [1e300, 0]), 1)

    def test_ranking_and_preservation(self):
        chunks = [make_chunk("a", "原文 A", [0, 1], 2),
                  make_chunk("b", "原文 B", [1, 0], 4),
                  make_chunk("c", "原文 C", [2, 0], 6)]
        original = copy.deepcopy(chunks)
        provider = FakeProvider([[1, 0]])
        results = search_by_vector("问题", chunks, provider, 2)
        self.assertEqual([r.chunk.id for r in results], ["b", "c"])
        self.assertEqual((results[0].chunk.text, results[0].chunk.location_value), ("原文 B", 4))
        self.assertEqual(chunks, original)
        self.assertEqual(provider.calls, [["问题"]])

    def test_invalid_and_empty(self):
        provider = FakeProvider([[1]])
        self.assertEqual(search_by_vector("问题", [], provider), [])
        for question, k in [(" ", 1), ("问", 0), ("问", -1), ("问", True), ("问", 1.5), ("问", "2")]:
            with self.assertRaises(ValueError):
                search_by_vector(question, [], provider, k)
        self.assertEqual(provider.calls, [])

    def test_bad_vectors_and_provider(self):
        for vector in (None, [], [1], [float("nan"), 1], ["x", 1], [0, 0]):
            with self.assertRaises(ValueError):
                search_by_vector("问", [make_chunk("a", "文", vector)], FakeProvider([[1, 0]]))
        for result in (None, [], [[1], [2]], [[]], [[float("inf")]], [["x"]], [[0]]):
            with self.assertRaises(ValueError):
                search_by_vector("问", [make_chunk("a", "文", [1])], FakeProvider(result))
        with self.assertRaisesRegex(ValueError, "向量服务调用失败") as caught:
            search_by_vector("问", [make_chunk("a", "文", [1])], FakeProvider(error=True))
        self.assertNotIn("private detail", str(caught.exception))
