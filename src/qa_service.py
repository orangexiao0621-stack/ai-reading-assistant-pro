"""基于课程检索证据的分层问答。"""

from dataclasses import dataclass, field
import json
import logging
import os
import re
from typing import Protocol

from openai import OpenAI

from src.embedding import EmbeddingProvider
from src.hybrid_retrieval import search_hybrid
from src.models import Answer, Evidence, LocationType, MaterialRole
from src.rerank import RerankProvider, validate_ranking
from src.storage import LibraryStore


class ChatProvider(Protocol):
    def chat(self, prompt: str) -> str:
        ...


class QwenChatProvider:
    def __init__(self, model: str = "qwen3.8-flash") -> None:
        key = os.getenv("DASHSCOPE_API_KEY")
        if not key or not key.strip():
            raise ValueError("缺少 API Key，请设置 DASHSCOPE_API_KEY")
        self._client = OpenAI(api_key=key, base_url="https://dashscope.aliyuncs.com/compatible-mode/v1")
        self._model = model

    def chat(self, prompt: str) -> str:
        try:
            response = self._client.chat.completions.create(
                model=self._model, messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"})
            return response.choices[0].message.content
        except Exception:
            raise ValueError("Qwen 问答调用失败，请检查服务配置或返回结果") from None


@dataclass
class EvidenceCard:
    evidence_id: str
    document_id: str
    filename: str
    role: MaterialRole
    location_type: LocationType
    location_value: int | str
    heading_path: list[str]
    excerpt: str
    relevance_score: float


@dataclass
class QaResult:
    answer: Answer
    evidence_cards: list[EvidenceCard]
    retrieved_cards: list[EvidenceCard] = field(default_factory=list)


ROLE_ORDER = [MaterialRole.CONCISE_NOTES, MaterialRole.EXAM_OUTLINE,
              MaterialRole.DETAILED_TEXTBOOK, MaterialRole.SLIDES,
              MaterialRole.NOTES, MaterialRole.OTHER]


def _is_frequency_lookup(question: str) -> bool:
    """识别只问一项考频数值的短问句；带额外任务时走通用流程。"""
    text = question.strip().rstrip("？?").strip()
    if re.search(r"[，,。；;、？?\n]|分别|各自|各考|比较|对比|解释|说明|分析原因|举例|为什么|如何|并且|同时|以及", text):
        return False
    return bool(re.fullmatch(r"[^\s]{1,60}(?:考频(?:是|为)?多少(?:次)?|考(?:过|了)?多少次)", text))


def build_answer_prompt(question, sources):
    if _is_frequency_lookup(question):
        format_request = (
            "直接回答所问次数，注明考点和列名（如总考频、选择题）；核对表头和同一行。"
            "没有明确合计依据时不要把多个考点相加。无需附加概念解释，详细字段可为空字符串。"
        )
    else:
        format_request = (
            "精简字段直接回答所问，用一至三句或短要点。单一事实已答清时，详细字段用空字符串。"
            "对比、推导、复习提纲或明确要求详解时，详细字段按用户要求展开，用 Markdown 分点，避免重复摘要。"
        )
    return (
        "请只根据提供的证据回答问题。" + format_request
        + "引用编号跟在对应结论后面。每条结论只引用直接支持它的证据，"
        "不要引用仅沾边的证据。考频数字只引用考频表证据，"
        "知识点资料不能作为考频数字的依据。"
        "部分有据时只回答有据部分并标记不足。完全无依据时标记不足，简短说明缺口，"
        "cited_evidence 用空列表，详细字段留空。不要用常识补充。资料冲突时标记冲突并说明。"
        "仅返回 JSON 对象，字段为 concise_explanation（字符串）、"
        "detailed_explanation（字符串）、insufficient_evidence（布尔值）、"
        "has_conflict（布尔值）、cited_evidence（证据编号字符串列表）。\n"
        + json.dumps({"question": question, "evidence": sources}, ensure_ascii=False))


def generate_answer_json(prompt, chat):
    """仅对生成结果的 JSON 和字段错误重试一次，chat 接收提示词与调用类型。"""
    for attempt in range(2):
        raw = chat(prompt, "generation" if attempt == 0 else "generation_retry")
        try:
            data = json.loads(raw)
            if (not isinstance(data, dict) or not isinstance(data.get("concise_explanation"), str)
                    or not isinstance(data.get("detailed_explanation"), str)
                    or type(data.get("insufficient_evidence")) is not bool
                    or type(data.get("has_conflict")) is not bool
                    or not isinstance(data.get("cited_evidence"), list)
                    or any(not isinstance(key, str) for key in data["cited_evidence"])):
                raise ValueError("字段缺失或类型不符合要求")
            return data
        except (ValueError, TypeError) as exc:
            if attempt == 1:
                raise ValueError("问答结果 JSON 格式或字段不合法，重试后仍失败") from None
            logging.getLogger(__name__).info("问答生成 JSON 校验失败，重试一次")
            prompt += ("\n上次输出 JSON 校验失败。错误为：" + str(exc)
                       + "。请按上述字段重新输出完整、合法的 JSON 对象，不要附加其他文字。")


def answer_question(question: str, course_id: str, store: LibraryStore,
                    embedding_provider: EmbeddingProvider, chat_provider: ChatProvider,
                    top_k: int = 6, rerank_provider: RerankProvider | None = None) -> QaResult:
    if not isinstance(question, str) or not question.strip():
        raise ValueError("问题不能为空")
    if type(top_k) is not int or top_k <= 0:
        raise ValueError("top_k 必须为正整数")
    chunks = store.load_chunks(course_id)
    if not chunks:
        return QaResult(Answer(question, "资料中没有足够的证据。", insufficient_evidence=True), [])

    recall_k = top_k * 3 if rerank_provider is not None else top_k
    results = search_hybrid(question, chunks, embedding_provider, top_k=recall_k,
                            candidate_k=max(20, recall_k))
    if not results:
        return QaResult(Answer(question, "资料中没有足够的证据。", insufficient_evidence=True), [])
    if rerank_provider is not None:
        try:
            limit = min(top_k, len(results))
            ranking = validate_ranking(rerank_provider.rerank(
                question, [item.chunk.text for item in results], limit), len(results), limit)
            results = [results[index] for index, _ in ranking]
        except Exception:
            raise ValueError("重排失败，请检查重排服务或返回结果") from None
    documents = {doc.id: doc for doc in store.list_documents(course_id)}
    roles = store.document_roles(course_id)
    results.sort(key=lambda item: ROLE_ORDER.index(roles[item.chunk.document_id]))
    maximum = max(item.score for item in results)
    cards = {}
    chunks_by_id = {}
    for index, item in enumerate(results, 1):
        chunk = item.chunk
        evidence_id = f"E{index}"
        cards[evidence_id] = EvidenceCard(
            evidence_id, chunk.document_id, documents[chunk.document_id].filename,
            roles[chunk.document_id], chunk.location_type, chunk.location_value,
            chunk.heading_path, chunk.text, item.score / maximum if maximum else 0.0)
        chunks_by_id[evidence_id] = chunk

    sources = [{"id": c.evidence_id, "file": c.filename, "role": c.role.value,
                "location": c.location_value, "text": c.excerpt} for c in cards.values()]
    prompt = build_answer_prompt(question, sources)
    data = generate_answer_json(prompt, lambda text, kind: chat_provider.chat(text))
    cited = list(dict.fromkeys(data["cited_evidence"]))
    if any(key not in cards for key in cited):
        raise ValueError("问答引用了本次检索中不存在的证据编号")
    selected = [cards[key] for key in cited]
    evidence = [Evidence(chunks_by_id[c.evidence_id].id, c.document_id, c.excerpt,
                         c.location_type, c.location_value, c.relevance_score) for c in selected]
    answer = Answer(question, data["concise_explanation"], data["detailed_explanation"],
                    evidence, data["insufficient_evidence"], data["has_conflict"])
    return QaResult(answer, selected, list(cards.values()))
