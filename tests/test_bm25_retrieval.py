"""BM25 离线测试。"""

import unittest

from src.bm25_retrieval import search_by_bm25, tokenize
from tests.test_vector_retrieval import make_chunk


class Bm25Tests(unittest.TestCase):
    def test_tokenize(self):
        self.assertEqual(tokenize("KMP 123 二叉树"), ["kmp", "123", "二", "叉", "树", "二叉", "叉树"])

    def test_ranking_and_no_match(self):
        chunks = [make_chunk(str(i), text, None) for i, text in enumerate(
            ["常见 普通", "常见 KMP", "常见 普通", "常见 普通"])]
        results = search_by_bm25("KMP", chunks)
        self.assertEqual([r.chunk.id for r in results], ["1"])
        self.assertEqual(search_by_bm25("不存在的词", chunks), [])
        self.assertEqual(search_by_bm25("?!", chunks), [])
        rare = search_by_bm25("KMP", chunks)[0].score
        common = search_by_bm25("常见", chunks)[0].score
        self.assertGreater(rare, common)
