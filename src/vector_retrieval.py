"""内存向量检索。"""

import math
from dataclasses import dataclass

from src.embedding import EmbeddingProvider
from src.models import Chunk


@dataclass
class VectorRetrievedChunk:
    chunk: Chunk
    score: float


def _validate_query(question: str, top_k: int) -> None:
    if not isinstance(question, str) or not question.strip():
        raise ValueError("问题不能为空")
    if type(top_k) is not int or top_k <= 0:
        raise ValueError("K 值必须为正整数")


def _unit_vector(vector: list[float]) -> list[float]:
    if not isinstance(vector, list) or not vector:
        raise ValueError("向量必须为非空列表")
    try:
        if any(type(x) not in (int, float) or not math.isfinite(x) for x in vector):
            raise ValueError("向量必须包含有限数值")
        scale = max(abs(x) for x in vector)
        if scale == 0:
            raise ValueError("零向量无法计算余弦相似度")
        scaled = [x / scale for x in vector]
    except OverflowError:
        raise ValueError("向量必须包含有限数值") from None
    length = math.sqrt(math.fsum(x * x for x in scaled))
    return [x / length for x in scaled]


def cosine_similarity(left: list[float], right: list[float]) -> float:
    a, b = _unit_vector(left), _unit_vector(right)
    if len(a) != len(b):
        raise ValueError("向量维度必须一致")
    return max(-1.0, min(1.0, math.fsum(x * y for x, y in zip(a, b))))


def search_by_vector(question: str, chunks: list[Chunk], provider: EmbeddingProvider,
                     top_k: int = 5) -> list[VectorRetrievedChunk]:
    _validate_query(question, top_k)
    if not chunks:
        return []
    try:
        vectors = provider.embed_texts([question])
    except Exception:
        raise ValueError("向量服务调用失败，请检查服务配置") from None
    if not isinstance(vectors, list) or len(vectors) != 1:
        raise ValueError("问题向量数量必须为一个")
    query_vector = vectors[0]
    _unit_vector(query_vector)
    results = []
    for chunk in chunks:
        if chunk.embedding is None:
            raise ValueError("Chunk 缺少向量")
        results.append(VectorRetrievedChunk(chunk, cosine_similarity(query_vector, chunk.embedding)))
    return sorted(results, key=lambda item: item.score, reverse=True)[:top_k]
