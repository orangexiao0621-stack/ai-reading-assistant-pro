"""课程问答的规划、工具执行与证据回答流程。"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import re
from time import perf_counter

from src.embedding import EmbeddingProvider
from src.models import Answer, Evidence, LocationType, MaterialRole
from src.qa_service import (ChatProvider, EvidenceCard, _is_frequency_lookup,
                            build_answer_prompt, generate_answer_json)
from src.storage import LibraryStore
from src.tools import (ToolRegistry, call_tool, create_list_documents_tool,
                       create_search_materials_tool, create_verify_citations_tool)
from src.trace import ExecutionTrace, TraceStep


@dataclass
class PlanStep:
    tool_name: str
    arguments: dict
    purpose: str


@dataclass
class AgentResult:
    answer: Answer
    evidence_cards: list[EvidenceCard]
    trace: ExecutionTrace
    plan: list[PlanStep]
    retry_count: int = 0
    rewritten_queries: list[str] = field(default_factory=list)
    unsupported_claims: list[str] = field(default_factory=list)


class AgentPlanError(ValueError):
    """规划被拒绝时保留轨迹，供调用方检查。"""

    def __init__(self, message: str, trace: ExecutionTrace):
        super().__init__(message)
        self.trace = trace


@dataclass
class _AgentTrace(ExecutionTrace):
    """模型调用单独计时，保留工具步骤和工具计数的含义。"""

    model_calls: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {**super().to_dict(), "model_calls": list(self.model_calls)}


def _chat(chat_provider, prompt, trace=None, kind="generation"):
    start = perf_counter()
    status = "failed"
    try:
        response = chat_provider.chat(prompt)
        status = "success"
        return response
    finally:
        if trace is not None:
            trace.model_calls.append({"kind": kind, "status": status,
                                      "duration_ms": (perf_counter() - start) * 1000})


def _is_simple_question(question: str) -> bool:
    """单一数值或定义可以先检索原问题，仍允许按证据情况补查。"""
    if _is_frequency_lookup(question):
        return True
    question = question.strip().rstrip("？?").strip()
    match = re.fullmatch(r"(.{1,24}?)\s*(?:是什[么麼]|的定义是什么|是什么含义)", question)
    if not match:
        return False
    subject = match.group(1).strip()
    # 并列、比较和多项要求可能需要多次检索，保守地交给规划。
    return bool(len(subject) >= 2
                and re.fullmatch(r"[\u4e00-\u9fffA-Za-z0-9][\u4e00-\u9fffA-Za-z0-9 ._-]*", subject)
                and not re.search(r"和|与|及|或|分别|比较|区别|联系|以及|同时|为什么|如何|、", subject))


def _parse_plan(raw: str, registry: ToolRegistry, max_steps: int,
                trace: ExecutionTrace) -> list[PlanStep]:
    try:
        data = json.loads(raw)
        steps = data["steps"]
        if not isinstance(steps, list) or not 1 <= len(steps) <= max_steps:
            raise ValueError("规划步数必须在允许范围内")
        plan = []
        names = {spec.name for spec in registry.list_specs()}
        for step in steps:
            if (not isinstance(step, dict) or not isinstance(step.get("tool"), str)
                    or not step["tool"].strip() or not isinstance(step.get("arguments"), dict)
                    or not isinstance(step.get("purpose"), str) or not step["purpose"].strip()):
                raise ValueError("规划步骤字段不合法")
            if step["tool"] not in names:
                trace.add_step(TraceStep(len(trace.steps) + 1, step["tool"], step["arguments"],
                    "failed", datetime.now(timezone.utc).isoformat(), 0, "未知工具，规划已拒绝"))
                raise ValueError("规划包含未知工具")
            plan.append(PlanStep(step["tool"], step["arguments"], step["purpose"]))
        return plan
    except (TypeError, KeyError, json.JSONDecodeError):
        raise AgentPlanError("规划 JSON 格式或字段不合法", trace) from None
    except ValueError as exc:
        raise AgentPlanError(str(exc), trace) from None


def _collect_cards(rows: list[dict], cards: list[EvidenceCard], chunks, documents) -> None:
    # 101 的工具返回文件名、位置和摘录，使用这些字段关联原始资料块。
    for row in rows:
        location = row["location"]
        matches = [chunk for chunk in chunks
                   if documents[chunk.document_id].filename == row["filename"]
                   and documents[chunk.document_id].role.value == row["role"]
                   and chunk.location_type.value == location["type"]
                   and chunk.location_value == location["value"] and chunk.text == row["excerpt"]]
        if not matches:
            raise ValueError("检索证据无法关联到课程资料块")
        if len(matches) != 1:
            raise ValueError("检索证据对应多个资料块，无法确定引用来源")
        chunk = matches[0]
        cards.append(EvidenceCard(f"E{len(cards) + 1}", chunk.document_id, row["filename"],
            MaterialRole(row["role"]), LocationType(location["type"]), location["value"],
            chunk.heading_path, row["excerpt"], row["relevance"]))


def _generate_answer(question, cards, chunks, chat_provider, trace=None, force_verification=False):
    sources = [{"id": card.evidence_id, "file": card.filename, "role": card.role.value,
                "location": card.location_value, "text": card.excerpt} for card in cards]
    prompt = build_answer_prompt(question, sources)
    data = generate_answer_json(prompt, lambda text, kind: _chat(chat_provider, text, trace, kind))
    by_id = {card.evidence_id: card for card in cards}
    cited = list(dict.fromkeys(data["cited_evidence"]))
    inline_ids = re.findall(r"(?<![A-Za-z0-9_])E[0-9]+(?![A-Za-z0-9_])",
                            data["concise_explanation"] + "\n" + data["detailed_explanation"])
    unlisted = list(dict.fromkeys(key for key in inline_ids if key not in cited))
    cited = list(dict.fromkeys(cited + inline_ids))
    # 普通 Agent 可以把完全无据的草稿替换成固定拒答；随后仍有一次改写检索。
    # 有部分引文、冲突或 Skill 强制复核时，继续走原来的校验路径。
    if (trace is not None and not force_verification and data["insufficient_evidence"]
            and not cited and not data["has_conflict"]):
        return Answer(question, "当前检索到的课程资料不足以回答这个问题。",
                      insufficient_evidence=True), [], [], True
    invalid = [key for key in cited if key not in by_id or not by_id[key].excerpt.strip()]
    selected = [by_id[key] for key in cited if key in by_id and by_id[key].excerpt.strip()]
    evidence = []
    for card in selected:
        chunk = next(chunk for chunk in chunks if chunk.document_id == card.document_id
                     and chunk.location_type == card.location_type
                     and chunk.location_value == card.location_value and chunk.text == card.excerpt)
        evidence.append(Evidence(chunk.id, card.document_id, card.excerpt, card.location_type,
                                 card.location_value, card.relevance_score))
    claims = []
    if invalid:
        claims.append("引用编号不存在或证据为空：" + "、".join(invalid))
    if unlisted:
        claims.append("正文引用未列入证据编号列表：" + "、".join(unlisted))
    if not cited:
        claims.append("回答没有引用证据")
    supported = True
    # 引用可疑、答案标记冲突或证据不足时才调用模型复核。
    # 固定复习流程未传轨迹时保留原有复核行为。
    if trace is None or force_verification or claims or data["has_conflict"] or data["insufficient_evidence"]:
        check_prompt = (
            '检查回答中的每个结论是否被所引用的证据支持。仅返回 JSON '
            '{"supported":布尔值,"unsupported_claims":[不受支持的结论字符串]}。\n'
            + json.dumps({"question": question, "answer": data, "evidence": sources},
                         ensure_ascii=False))
        try:
            check = json.loads(_chat(chat_provider, check_prompt, trace, "verification"))
            if (not isinstance(check, dict) or type(check.get("supported")) is not bool
                    or not isinstance(check.get("unsupported_claims"), list)
                    or any(not isinstance(claim, str) for claim in check["unsupported_claims"])):
                raise ValueError
        except (ValueError, TypeError):
            raise ValueError("证据自检 JSON 格式或字段不合法") from None
        claims = list(check["unsupported_claims"]) + claims
        supported = check["supported"] and not claims
    answer = Answer(question, data["concise_explanation"], data["detailed_explanation"], evidence,
                    data["insufficient_evidence"] or not supported, data["has_conflict"])
    return answer, selected, claims, supported


def _call_with_retries(registry, name, arguments, trace, max_retries):
    for attempt in range(max_retries + 1):
        try:
            return call_tool(registry, name, arguments, trace), attempt
        except ValueError as exc:
            # call_tool 将参数错误和执行错误转换为不同的中文消息。
            if not str(exc).startswith("工具调用失败（") or attempt == max_retries:
                raise AgentPlanError(str(exc), trace) from None


def _rewrite_queries(question, chat_provider, trace=None):
    prompt = ('证据不足，请改写检索查询或拆分子问题，最多 3 条。'
              '仅返回 JSON {"queries":["查询"]}。\n'
              + json.dumps({"question": question}, ensure_ascii=False))
    try:
        data = json.loads(_chat(chat_provider, prompt, trace, "rewrite"))
        queries = data["queries"]
        if (not isinstance(queries, list) or not 1 <= len(queries) <= 3
                or any(not isinstance(q, str) or not q.strip() for q in queries)):
            raise ValueError
    except (ValueError, TypeError, KeyError):
        raise ValueError("查询改写 JSON 格式或字段不合法") from None
    return list(dict.fromkeys(q.strip() for q in queries))


def run_agent(question: str, course_id: str, store: LibraryStore,
              embedding_provider: EmbeddingProvider, chat_provider: ChatProvider,
              max_steps: int = 3, max_retries: int = 2) -> AgentResult:
    if not isinstance(question, str) or not question.strip():
        raise ValueError("问题不能为空")
    if type(max_steps) is not int or not 1 <= max_steps <= 10:
        raise ValueError("max_steps 必须为 1 到 10 的整数")
    if type(max_retries) is not int or not 0 <= max_retries <= 3:
        raise ValueError("max_retries 必须为 0 到 3 的整数")
    if not isinstance(course_id, str) or not course_id.strip():
        raise ValueError("课程编号不能为空")

    registry = ToolRegistry()
    for spec, function in (create_search_materials_tool(store, embedding_provider),
                           create_list_documents_tool(store), create_verify_citations_tool()):
        registry.register(spec, function)
    trace = _AgentTrace()
    specs = [{"name": spec.name, "description": spec.description, "parameters": spec.parameters}
             for spec in registry.list_specs()]
    prompt = (
        "请规划回答问题所需的工具步骤。只使用所列工具，课程参数使用给定课程编号。"
        "简单问题可以只检索一次，复合问题可分角度检索。"
        '仅返回 JSON 对象 {"steps":[{"tool":"工具名","arguments":{},"purpose":"步骤目的"}]}。\n'
        + json.dumps({"question": question, "course_id": course_id, "max_steps": max_steps,
                      "tools": specs}, ensure_ascii=False))
    if _is_simple_question(question):
        plan = [PlanStep("search_materials", {"course_id": course_id, "question": question},
                         "直接检索原问题")]
    else:
        plan = _parse_plan(_chat(chat_provider, prompt, trace, "planning"), registry, max_steps, trace)
    cards: list[EvidenceCard] = []
    chunks = store.load_chunks(course_id)
    documents = {doc.id: doc for doc in store.list_documents(course_id)}
    retry_count = 0
    for step in plan:
        # 工具只能读取本次请求指定的课程。通过 call_tool 记录参数错误。
        if step.tool_name in ("search_materials", "list_documents") and (
                "course_id" in step.arguments and step.arguments["course_id"] != course_id):
            trace.add_step(TraceStep(len(trace.steps) + 1, step.tool_name, step.arguments,
                "failed", datetime.now(timezone.utc).isoformat(), 0, "课程编号不匹配"))
            raise AgentPlanError("工具课程编号与当前课程不匹配", trace)
        result, retries = _call_with_retries(registry, step.tool_name, step.arguments, trace, max_retries)
        retry_count += retries
        if step.tool_name == "search_materials":
            _collect_cards(result, cards, chunks, documents)
    if not any(step.tool_name == "search_materials" for step in plan):
        return AgentResult(Answer(question, "资料中没有足够的证据。", insufficient_evidence=True),
                           [], trace, plan, retry_count)

    answer, selected, claims, supported = (
        _generate_answer(question, cards, chunks, chat_provider, trace) if cards
        else (None, [], [], False))
    queries = []
    if not supported or (answer and answer.insufficient_evidence):
        queries = _rewrite_queries(question, chat_provider, trace)
        initial_count = len(cards)
        seen = {(c.document_id, c.location_type, c.location_value, c.excerpt) for c in cards}
        for query in queries:
            rows, retries = _call_with_retries(registry, "search_materials",
                {"course_id": course_id, "question": query}, trace, max_retries)
            retry_count += retries
            fresh = []
            for row in rows:
                # 先关联原始资料块，再按来源去重并分配全局编号。
                candidate = []
                _collect_cards([row], candidate, chunks, documents)
                card = candidate[0]
                key = (card.document_id, card.location_type, card.location_value, card.excerpt)
                if key not in seen:
                    seen.add(key)
                    fresh.append(row)
            _collect_cards(fresh, cards, chunks, documents)
        # 同一批证据无需再次生成固定拒答。有新材料、部分答案或引用错误仍需重答。
        clean_refusal = (answer is not None and answer.insufficient_evidence and supported
                         and not selected and not claims and not answer.has_conflict)
        if cards and (len(cards) > initial_count or not clean_refusal):
            answer, selected, claims, supported = _generate_answer(question, cards, chunks, chat_provider, trace)
    if answer is None:
        answer = Answer(question, "资料中没有足够的证据。", insufficient_evidence=True)
    return AgentResult(answer, selected, trace, plan, retry_count, queries, claims)
