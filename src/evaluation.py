"""固定评测集校验与基线指标。"""

import json
from pathlib import Path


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
    return {"total": len(results), "retrieval_hit_rate": rate("retrieval_hit"),
            "citation_correct_rate": rate("citation_correct"),
            "no_answer_correct_rate": rate("no_answer_correct"),
            "average_latency_ms": sum(latencies) / len(latencies) if latencies else None}
