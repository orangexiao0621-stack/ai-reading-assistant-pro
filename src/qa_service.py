"""基于课程检索证据的分层问答。"""

from dataclasses import dataclass, field
import json
import os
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
    def __init__(self, model: str = "qwen3.7-flash") -> None:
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
    prompt = (
        "请只根据提供的证据回答问题。先给精简解释，再给详细解释。"
        "精简解释用 Markdown：一句话定义后列 2 到 4 个要点，每点一行。"
        "详细解释用 Markdown 小标题分节，例如定义、核心性质、例子或应用、易错点；"
        "每节用短段落或要点列表，禁止整段长文堆积。引用编号跟在对应结论后面。"
        "证据不足时如实标记，不要用常识补充。资料冲突时标记冲突并说明。"
        "引用使用证据编号。仅返回 JSON 对象，字段为 concise_explanation（字符串）、"
        "detailed_explanation（字符串）、insufficient_evidence（布尔值）、"
        "has_conflict（布尔值）、cited_evidence（证据编号字符串列表）。\n"
        + json.dumps({"question": question, "evidence": sources}, ensure_ascii=False))
    raw = chat_provider.chat(prompt)
    try:
        data = json.loads(raw)
        if (not isinstance(data, dict)
            or not isinstance(data.get("concise_explanation"), str)
            or not isinstance(data.get("detailed_explanation"), str)
            or type(data.get("insufficient_evidence")) is not bool
            or type(data.get("has_conflict")) is not bool
            or not isinstance(data.get("cited_evidence"), list)
            or any(not isinstance(key, str) for key in data["cited_evidence"])):
            raise ValueError
    except (ValueError, TypeError):
        raise ValueError("问答结果 JSON 格式或字段不合法") from None
    cited = list(dict.fromkeys(data["cited_evidence"]))
    if any(key not in cards for key in cited):
        raise ValueError("问答引用了本次检索中不存在的证据编号")
    selected = [cards[key] for key in cited]
    evidence = [Evidence(chunks_by_id[c.evidence_id].id, c.document_id, c.excerpt,
                         c.location_type, c.location_value, c.relevance_score) for c in selected]
    answer = Answer(question, data["concise_explanation"], data["detailed_explanation"],
                    evidence, data["insufficient_evidence"], data["has_conflict"])
    return QaResult(answer, selected, list(cards.values()))
