"""可替换的文本重排序服务。"""

import json
import math
import os
import re
from typing import Protocol
from urllib.request import Request, urlopen


class RerankProvider(Protocol):
    def rerank(self, question: str, documents: list[str],
               top_n: int) -> list[tuple[int, float]]:
        ...


def validate_inputs(question: str, documents: list[str], top_n: int) -> None:
    if not isinstance(question, str) or not question.strip():
        raise ValueError("重排问题不能为空")
    if (not isinstance(documents, list) or not documents
            or any(not isinstance(doc, str) or not doc.strip() for doc in documents)):
        raise ValueError("重排文档必须为非空文本列表")
    if type(top_n) is not int or not 1 <= top_n <= len(documents):
        raise ValueError("重排 top_n 必须为不超过文档数的正整数")


def validate_ranking(items: list[tuple[int, float]], count: int,
                     top_n: int) -> list[tuple[int, float]]:
    if not isinstance(items, list) or len(items) != top_n:
        raise ValueError("重排返回数量不正确")
    seen = set()
    for item in items:
        if not isinstance(item, (tuple, list)) or len(item) != 2:
            raise ValueError("重排返回格式不正确")
        index, score = item
        if type(index) is not int or not 0 <= index < count or index in seen:
            raise ValueError("重排返回下标越界或重复")
        if type(score) not in (int, float) or not math.isfinite(score):
            raise ValueError("重排分数必须为有限数字")
        seen.add(index)
    return sorted(items, key=lambda item: item[1], reverse=True)


class QwenRerankProvider:
    def __init__(self, model: str = "qwen3-rerank") -> None:
        self._key = os.getenv("DASHSCOPE_API_KEY", "").strip()
        workspace = os.getenv("DASHSCOPE_WORKSPACE_ID", "").strip()
        if not self._key:
            raise ValueError("缺少 API Key，请设置 DASHSCOPE_API_KEY")
        if not workspace:
            raise ValueError("缺少业务空间 ID，请设置 DASHSCOPE_WORKSPACE_ID")
        if not re.fullmatch(r"[A-Za-z0-9-]+", workspace):
            raise ValueError("业务空间 ID 格式不正确")
        self._url = f"https://{workspace}.cn-beijing.maas.aliyuncs.com/compatible-api/v1/reranks"
        self._model = model

    def rerank(self, question: str, documents: list[str],
               top_n: int) -> list[tuple[int, float]]:
        validate_inputs(question, documents, top_n)
        body = json.dumps({"model": self._model, "query": question,
                           "documents": documents, "top_n": top_n,
                           "return_documents": False}).encode("utf-8")
        request = Request(self._url, data=body, headers={
            "Authorization": f"Bearer {self._key}", "Content-Type": "application/json"
        }, method="POST")
        try:
            with urlopen(request, timeout=60) as response:
                data = json.load(response)
            items = [(item["index"], item["relevance_score"]) for item in data["results"]]
            return validate_ranking(items, len(documents), top_n)
        except Exception:
            raise ValueError("Qwen 重排调用失败或返回结果不合法，请检查服务配置") from None
