"""按 Chunk 编号使用 RRF 融合向量与 BM25 候选。"""

from dataclasses import dataclass

from src.bm25_retrieval import search_by_bm25
from src.embedding import EmbeddingProvider
from src.models import Chunk
from src.vector_retrieval import _validate_query, search_by_vector


@dataclass
class HybridRetrievedChunk:
    chunk: Chunk
    score: float
    vector_score: float | None
    bm25_score: float | None


def search_hybrid(question: str, chunks: list[Chunk], provider: EmbeddingProvider,
                  top_k: int = 5, candidate_k: int = 20) -> list[HybridRetrievedChunk]:
    _validate_query(question, top_k)
    if type(candidate_k) is not int or candidate_k <= 0:
        raise ValueError("候选数量必须为正整数")
    if not chunks:
        return []
    vector_results = search_by_vector(question, chunks, provider, candidate_k)
    bm25_results = search_by_bm25(question, chunks, candidate_k)
    # 同一编号在每条路线只计首次出现的名次。
    scores = {}
    for route, results in enumerate((vector_results, bm25_results)):
        seen = set()
        for rank, item in enumerate(results, start=1):
            key = item.chunk.id
            if key in seen:
                continue
            seen.add(key)
            entry = scores.setdefault(key, [0.0, None, None])
            entry[0] += 1 / (60 + rank)
            entry[route + 1] = item.score
    # 按输入顺序建立结果，使融合分相同时排序稳定。
    merged = []
    seen = set()
    for chunk in chunks:
        if chunk.id in scores and chunk.id not in seen:
            seen.add(chunk.id)
            score, vector_score, bm25_score = scores[chunk.id]
            merged.append(HybridRetrievedChunk(chunk, score, vector_score, bm25_score))
    return sorted(merged, key=lambda item: item.score, reverse=True)[:top_k]
