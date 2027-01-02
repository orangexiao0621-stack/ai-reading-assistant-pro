"""可复用的课程复习流程。"""

import json

from src.agent_workflow import (AgentPlanError, AgentResult, PlanStep, _AgentTrace,
                                _collect_cards, _generate_answer)
from src.embedding import EmbeddingProvider
from src.models import Answer, MaterialRole
from src.qa_service import ChatProvider
from src.storage import LibraryStore
from src.tools import ToolRegistry, call_tool, create_list_documents_tool, create_search_materials_tool


def _select_topics(cards, chat_provider) -> list[str]:
    """仅从检索到的资料中选取复习考点。"""
    preferred = [card for card in cards if card.role == MaterialRole.EXAM_OUTLINE]
    sources = preferred or cards
    if not sources:
        return []
    prompt = (
        '根据资料选出最多 5 个复习考点。有明确考频时优先高频考点，缺少考频时勿推断。'
        '仅返回 JSON {"topics":[{"name":"考点名称","evidence_id":"E1"}]}。'
        '每个考点必须关联提供的证据编号。\n'
        + json.dumps([{"id": c.evidence_id, "text": c.excerpt} for c in sources],
                     ensure_ascii=False))
    try:
        data = json.loads(chat_provider.chat(prompt))
        topics = data["topics"]
        ids = {card.evidence_id for card in sources}
        if not isinstance(topics, list) or len(topics) > 5:
            raise ValueError
        names = []
        for topic in topics:
            if (not isinstance(topic, dict) or not isinstance(topic.get("name"), str)
                    or not topic["name"].strip() or topic.get("evidence_id") not in ids):
                raise ValueError
            names.append(topic["name"].strip())
        return list(dict.fromkeys(names))
    except (ValueError, TypeError, KeyError):
        raise ValueError("复习考点结果格式或证据编号不合法") from None


class ExamReviewSkill:
    """按固定顺序列资料、检索考点并生成有引用的复习提纲。"""

    def run(self, course_id: str, store: LibraryStore, embedding_provider: EmbeddingProvider,
            chat_provider: ChatProvider, topics: list[str] | None = None) -> AgentResult:
        if not isinstance(course_id, str) or not course_id.strip():
            raise ValueError("课程编号不能为空")
        if topics is not None and (not isinstance(topics, list) or len(topics) > 5
                or any(not isinstance(t, str) or not t.strip() for t in topics)):
            raise ValueError("考点范围必须为最多 5 个非空字符串的列表")
        topics = list(dict.fromkeys(t.strip() for t in (topics or [])))
        course_id = course_id.strip()
        registry = ToolRegistry()
        for spec, function in (create_list_documents_tool(store),
                               create_search_materials_tool(store, embedding_provider)):
            registry.register(spec, function)
        trace = _AgentTrace()
        plan = []

        def invoke(name, arguments, purpose):
            plan.append(PlanStep(name, arguments, purpose))
            try:
                return call_tool(registry, name, arguments, trace)
            except ValueError as exc:
                raise AgentPlanError(str(exc), trace) from None

        question = "考前复习提纲"
        listed = invoke("list_documents", {"course_id": course_id}, "列出课程资料")
        if not listed:
            return AgentResult(Answer(question, "课程尚无资料，无法生成复习提纲。",
                                      insufficient_evidence=True), [], trace, plan)
        chunks = store.load_chunks(course_id)
        documents = {doc.id: doc for doc in store.list_documents(course_id)}
        cards = []
        seen = set()

        def search(query, purpose):
            rows = invoke("search_materials", {"course_id": course_id, "question": query}, purpose)
            for row in rows:
                candidate = []
                _collect_cards([row], candidate, chunks, documents)
                card = candidate[0]
                key = (card.document_id, card.location_type, card.location_value, card.excerpt)
                if key not in seen:
                    seen.add(key)
                    card.evidence_id = f"E{len(cards) + 1}"
                    cards.append(card)

        search("考点表 考频 考试重点", "检索考频与考试重点")
        selected_topics = topics or _select_topics(cards, chat_provider)
        for topic in selected_topics:
            search(f"{topic} 精简知识点 定义 易错点", f"检索考点：{topic}")
        if not cards:
            return AgentResult(Answer(question, "资料中没有足够的证据。", insufficient_evidence=True),
                               [], trace, plan)
        outline_request = (
            "生成考前复习提纲，包含重点考点、精简解释和自测题。每条结论和自测题答案附证据编号。"
            "精简部分列出重点考点和解释，详细部分按考点展开并列出自测题及参考答案。"
            "仅按资料明确记载的考频排序，未记载考频或证据不足时明确标注。"
            f"考点范围：{'、'.join(selected_topics) or '资料中可确认的考点'}。")
        answer, selected, claims, _ = _generate_answer(outline_request, cards, chunks, chat_provider,
                                                        trace, force_verification=True)
        return AgentResult(answer, selected, trace, plan, unsupported_claims=claims)
