"""Chunk 向量化及百炼 OpenAI 兼容服务。"""

import math
import os
from dataclasses import replace
from typing import Protocol

from openai import OpenAI

from src.models import Chunk


class EmbeddingProvider(Protocol):
    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        ...


class QwenEmbeddingProvider:
    def __init__(self, api_key: str | None = None,
                 model: str = "qwen3.7-text-embedding-flash") -> None:
        key = api_key if api_key is not None else os.getenv("DASHSCOPE_API_KEY")
        if not key or not key.strip():
            raise ValueError("缺少 API Key，请设置 DASHSCOPE_API_KEY")
        self._client = OpenAI(api_key=key, base_url="https://dashscope.aliyuncs.com/compatible-mode/v1")
        self._model = model

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            response = self._client.embeddings.create(model=self._model, input=texts)
            items = sorted(response.data, key=lambda item: item.index)
            if [item.index for item in items] != list(range(len(texts))):
                raise ValueError("向量索引异常")
            return [item.embedding for item in items]
        except Exception:
            raise ValueError("Qwen 向量服务调用失败，请检查服务配置或返回结果") from None


def embed_chunks(chunks: list[Chunk], provider: EmbeddingProvider,
                 batch_size: int = 10) -> list[Chunk]:
    if type(batch_size) is not int or batch_size <= 0:
        raise ValueError("批大小必须为正整数")
    result = []
    dimension = None
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start:start + batch_size]
        try:
            vectors = provider.embed_texts([chunk.text for chunk in batch])
        except Exception:
            raise ValueError("向量服务调用失败，请检查服务配置") from None
        if not isinstance(vectors, list) or len(vectors) != len(batch):
            raise ValueError("返回的向量数量与文本数量不一致")
        for chunk, vector in zip(batch, vectors):
            if not isinstance(vector, list) or not vector:
                raise ValueError("向量必须为非空列表")
            if dimension is None:
                dimension = len(vector)
            if len(vector) != dimension:
                raise ValueError("向量维度必须一致")
            if any(type(value) not in (int, float) or
                   (isinstance(value, float) and not math.isfinite(value)) for value in vector):
                raise ValueError("向量数值必须为有限数字")
            result.append(replace(chunk, embedding=list(vector)))
    return result
