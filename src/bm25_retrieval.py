"""使用简单中英文切词的内存 BM25 检索。"""

import math
import re
from collections import Counter
from dataclasses import dataclass

from src.models import Chunk
from src.vector_retrieval import _validate_query


@dataclass
class Bm25RetrievedChunk:
    chunk: Chunk
    score: float


def tokenize(text: str) -> list[str]:
    tokens = []
    for part in re.findall(r"[a-zA-Z0-9]+|[\u4e00-\u9fff]+", text.lower()):
        if "\u4e00" <= part[0] <= "\u9fff":
            tokens.extend(part)
            tokens.extend(part[i:i + 2] for i in range(len(part) - 1))
        else:
            tokens.append(part)
    return tokens


def search_by_bm25(question: str, chunks: list[Chunk],
                   top_k: int = 5) -> list[Bm25RetrievedChunk]:
    _validate_query(question, top_k)
    terms = set(tokenize(question))
    if not chunks or not terms:
        return []
    documents = [Counter(tokenize(chunk.text)) for chunk in chunks]
    lengths = [sum(doc.values()) for doc in documents]
    average_length = sum(lengths) / len(documents)
    if not average_length:
        return []
    # 常用 BM25 参数，控制词频饱和与文档长度归一化。
    k1, b = 1.5, 0.75
    idf = {}
    for term in sorted(terms):
        frequency = sum(term in doc for doc in documents)
        idf[term] = math.log1p((len(documents) - frequency + 0.5) / (frequency + 0.5))
    results = []
    for chunk, doc, length in zip(chunks, documents, lengths):
        score = 0.0
        for term, weight in idf.items():
            frequency = doc[term]
            if frequency:
                score += weight * frequency * (k1 + 1) / (
                    frequency + k1 * (1 - b + b * length / average_length))
        if score > 0:
            results.append(Bm25RetrievedChunk(chunk, score))
    return sorted(results, key=lambda item: item.score, reverse=True)[:top_k]
