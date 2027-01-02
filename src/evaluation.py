"""固定评测集校验与基线指标。"""

import json
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch


def _empty_stage_latencies() -> dict[str, float]:
    return dict.fromkeys(("planning", "retrieval", "generation", "verification",
                          "rewrite", "generation_retry"), 0.0)


def _failed_case(case, error, latency_ms) -> dict:
    answerable = case["should_answer"]
    return {
        "id": case["id"], "question": case["question"], "category": case["category"],
        "error": type(error).__name__,
        "retrieval_hit": False if answerable else None,
        "citation_correct": False if answerable else None,
        "no_answer_correct": None if answerable else False,
        "actual_cited_files": [], "latency_ms": latency_ms, "faithful": None,
        "tool_call_count": 0, "retry_count": 0,
    }


def load_eval_cases(path) -> list[dict]:
    try:
        cases = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ValueError("无法读取评测集或 JSON 格式错误") from None
    if not isinstance(cases, list) or not cases:
        raise ValueError("评测集必须为非空列表")
    ids = set()
    for case in cases:
        if not isinstance(case, dict):
            raise ValueError("评测题必须为对象")
        for key in ("id", "question", "category"):
            if not isinstance(case.get(key), str) or not case[key].strip():
                raise ValueError(f"评测题 {key} 必须为非空字符串")
        if case["id"] in ids:
            raise ValueError("评测题 ID 重复")
        ids.add(case["id"])
        if type(case.get("should_answer")) is not bool:
            raise ValueError("should_answer 必须为布尔值")
        for key in ("expected_filenames", "expected_keywords"):
            values = case.get(key)
            if not isinstance(values, list) or any(
                    not isinstance(v, str) or not v.strip() for v in values):
                raise ValueError(f"{key} 必须为字符串列表")
            if bool(values) != case["should_answer"]:
                raise ValueError(f"{key} 与 should_answer 不一致")
    return cases


def evaluate_case(case, qa_result, latency_ms) -> dict:
    expected = set(case["expected_filenames"])
    keywords = case["expected_keywords"]
    retrieved = qa_result.retrieved_cards
    cited = qa_result.evidence_cards
    hit = any(c.filename in expected and any(k in c.excerpt for k in keywords)
              for c in retrieved)
    citation = bool(cited) and all(c.filename in expected for c in cited)
    answerable = case["should_answer"]
    return {
        "id": case["id"], "question": case["question"], "category": case["category"],
        "retrieval_hit": hit if answerable else None,
        "citation_correct": citation if answerable else None,
        "no_answer_correct": qa_result.answer.insufficient_evidence if not answerable else None,
        "actual_cited_files": [c.filename for c in cited],
        "latency_ms": latency_ms, "faithful": None,
    }


def summarize(results) -> dict:
    def rate(key):
        values = [r[key] for r in results if r[key] is not None]
        return sum(values) / len(values) if values else None

    latencies = [r["latency_ms"] for r in results if r["latency_ms"] is not None]
    summary = {"total": len(results), "retrieval_hit_rate": rate("retrieval_hit"),
            "citation_correct_rate": rate("citation_correct"),
            "no_answer_correct_rate": rate("no_answer_correct"),
            "average_latency_ms": sum(latencies) / len(latencies) if latencies else None}
    for key in ("tool_call_count", "retry_count"):
        values = [r[key] for r in results if key in r]
        if values:
            summary[f"average_{key}"] = sum(values) / len(values)
    return summary


def evaluate_qa_case(case, course_id, store, embedding_provider, chat_provider,
                     rerank_provider=None) -> dict:
    """普通问答没有执行轨迹，在评测中计时检索和已标明类型的生成调用。"""
    from src import qa_service

    stages = _empty_stage_latencies()
    search_hybrid = qa_service.search_hybrid
    generate_answer_json = qa_service.generate_answer_json

    def measure(stage, function, *args, **kwargs):
        start = perf_counter()
        try:
            return function(*args, **kwargs)
        finally:
            stages[stage] += (perf_counter() - start) * 1000

    def timed_search(*args, **kwargs):
        return measure("retrieval", search_hybrid, *args, **kwargs)

    def timed_generate(prompt, chat):
        return generate_answer_json(prompt, lambda text, kind: measure(kind, chat, text, kind))

    timed_reranker = None
    if rerank_provider is not None:
        timed_reranker = SimpleNamespace(
            rerank=lambda *args: measure("retrieval", rerank_provider.rerank, *args))

    with patch.object(qa_service, "search_hybrid", timed_search), \
         patch.object(qa_service, "generate_answer_json", timed_generate):
        start = perf_counter()
        try:
            result = qa_service.answer_question(case["question"], course_id, store,
                                                embedding_provider, chat_provider,
                                                rerank_provider=timed_reranker)
            row = evaluate_case(case, result, (perf_counter() - start) * 1000)
        except Exception as exc:
            row = _failed_case(case, exc, (perf_counter() - start) * 1000)
    row["stage_latency_ms"] = stages
    return row


def evaluate_agent_case(case, course_id, store, embedding_provider, chat_provider):
    """记录本次实际检索结果，复用普通问答的指标口径。"""
    from src import agent_workflow

    original_factory = agent_workflow.create_search_materials_tool
    retrieved = []
    trace = agent_workflow._AgentTrace()

    def recording_factory(*args, **kwargs):
        spec, search = original_factory(*args, **kwargs)

        def recording_search(**arguments):
            rows = search(**arguments)
            retrieved.extend(SimpleNamespace(filename=row["filename"], excerpt=row["excerpt"])
                             for row in rows)
            return rows

        return spec, recording_search

    # 评测逐题串行运行。保留工作流实际使用的轨迹，异常时也能读取已记录的耗时。
    with patch.object(agent_workflow, "create_search_materials_tool", recording_factory), \
         patch.object(agent_workflow, "_AgentTrace", return_value=trace):
        start = perf_counter()
        try:
            result = agent_workflow.run_agent(case["question"], course_id, store,
                                              embedding_provider, chat_provider)
            latency = (perf_counter() - start) * 1000
            qa_result = SimpleNamespace(retrieved_cards=retrieved, evidence_cards=result.evidence_cards,
                                        answer=result.answer)
            row = evaluate_case(case, qa_result, latency)
            row.update(tool_call_count=len(result.trace.steps), retry_count=result.retry_count)
        except Exception as exc:
            row = _failed_case(case, exc, (perf_counter() - start) * 1000)

    stages = _empty_stage_latencies()
    for call in trace.model_calls:
        stages[call["kind"]] += call["duration_ms"]
    stages["retrieval"] = sum(step.duration_ms for step in trace.steps
                              if step.tool_name == "search_materials")
    row["stage_latency_ms"] = stages
    return row
