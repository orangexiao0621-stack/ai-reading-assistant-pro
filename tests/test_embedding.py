"""离线验证 Chunk 向量化。"""

import os
import unittest
from unittest.mock import patch

from src.embedding import QwenEmbeddingProvider, embed_chunks
from src.models import Chunk, LocationType


class FakeProvider:
    def __init__(self):
        self.calls = []

    def embed_texts(self, texts):
        self.calls.append(texts)
        return [[float(text), 1.0] for text in texts]


class FixedProvider:
    def __init__(self, vectors):
        self.vectors = vectors

    def embed_texts(self, texts):
        return self.vectors


def make_chunks():
    return [Chunk(str(i), "doc", str(i), LocationType.PAGE, i,
                  heading_path=["标题"], topic_ids=["topic"]) for i in range(1, 4)]


class EmbeddingTests(unittest.TestCase):
    def test_order_batches_and_unchanged_input(self):
        chunks = make_chunks()
        provider = FakeProvider()
        result = embed_chunks(chunks, provider, batch_size=2)
        self.assertEqual(provider.calls, [["1", "2"], ["3"]])
        self.assertEqual([c.embedding for c in result], [[1., 1.], [2., 1.], [3., 1.]])
        for original, new in zip(chunks, result):
            self.assertIsNot(original, new)
            self.assertIsNone(original.embedding)
            for field in ("id", "document_id", "text", "location_type",
                          "location_value", "heading_path", "topic_ids"):
                self.assertEqual(getattr(original, field), getattr(new, field))

    def test_empty(self):
        provider = FakeProvider()
        self.assertEqual(embed_chunks([], provider), [])
        self.assertEqual(provider.calls, [])

    def test_invalid_batch_size(self):
        for size in (0, -1, 1.5, True, "2"):
            with self.subTest(size=size), self.assertRaisesRegex(ValueError, "批大小"):
                embed_chunks(make_chunks(), FakeProvider(), size)

    def test_invalid_vectors(self):
        for vectors, message in (
            ([], "数量"), ([[], [1], [2]], "非空"),
            ([[1], [1, 2], [3]], "维度"),
            ([[float("nan")], [1], [2]], "有限"),
            ([[float("inf")], [1], [2]], "有限"),
            ([["1"], [1], [2]], "有限"),
        ):
            with self.subTest(vectors=vectors), self.assertRaisesRegex(ValueError, message):
                embed_chunks(make_chunks(), FixedProvider(vectors))

    def test_dimension_across_batches(self):
        class ChangingProvider:
            def embed_texts(self, texts):
                return [[1] if texts[0] == "1" else [1, 2]]

        with self.assertRaisesRegex(ValueError, "维度"):
            embed_chunks(make_chunks(), ChangingProvider(), batch_size=1)

    def test_missing_key(self):
        with patch.dict(os.environ, {}, clear=True), patch("src.embedding.OpenAI") as client:
            with self.assertRaisesRegex(ValueError, "缺少 API Key"):
                QwenEmbeddingProvider()
            client.assert_not_called()

    def test_provider_failure_is_sanitized(self):
        class FailingProvider:
            def embed_texts(self, texts):
                raise RuntimeError("private-value")

        with self.assertRaisesRegex(ValueError, "向量服务调用失败") as error:
            embed_chunks(make_chunks(), FailingProvider())
        self.assertNotIn("private-value", str(error.exception))
