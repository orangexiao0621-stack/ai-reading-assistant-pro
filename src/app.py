"""证据优先的学习研究助手界面。"""

import hashlib
import os
import re
from pathlib import Path
import sys
import unicodedata

# Streamlit 直接运行此文件时也能从项目根目录导入服务模块。
project_root = str(Path(__file__).resolve().parents[1])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from src.embedding import QwenEmbeddingProvider
from src.agent_workflow import AgentPlanError, run_agent
from src.file_validation import validate_file
from src.import_pipeline import import_document
from src.models import Course, LocationType, MaterialRole
from src.qa_service import QwenChatProvider, answer_question
from src.rerank import QwenRerankProvider
from src.skills import ExamReviewSkill
from src.storage import LibraryStore


ROLE_LABELS = {
    MaterialRole.EXAM_OUTLINE: "考点表",
    MaterialRole.CONCISE_NOTES: "精简知识点",
    MaterialRole.DETAILED_TEXTBOOK: "详细教材",
    MaterialRole.SLIDES: "课件",
    MaterialRole.NOTES: "笔记",
    MaterialRole.OTHER: "其他",
}


def course_id(name: str) -> str:
    normalized = " ".join(unicodedata.normalize("NFKC", name).split()).casefold()
    if not normalized:
        raise ValueError("课程名不能为空")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def format_excerpt(text: str) -> str:
    """把证据原文按小节和句号分段显示，不改动原文内容。"""
    formatted = re.sub(r"\s*([一二三四五六七八九十]+[、.．])", r"\n\n\1", text)
    formatted = formatted.replace("●", "\n● ")
    formatted = re.sub(r"([。；])\s*", r"\1\n", formatted)
    lines = [line.strip() for line in formatted.splitlines() if line.strip()]
    merged = []
    for line in lines:
        if line in ("✓", "✔", "√"):
            continue
        if len(line) <= 4 and merged and len(merged[-1]) <= 30 and not merged[-1].endswith(("。", "；")):
            merged[-1] += " " + line
        else:
            merged.append(line)
    return "\n\n".join(merged)


def role_label(role: MaterialRole) -> str:
    return ROLE_LABELS[role]


def location_label(location_type: LocationType, value: int | str) -> str:
    if location_type == LocationType.PAGE:
        return f"第 {value} 页"
    if location_type == LocationType.SLIDE:
        return f"第 {value} 张幻灯片"
    if location_type == LocationType.PARAGRAPH:
        return f"第 {value} 段"
    return f"标题位置：{value}"


def configuration_hint(api_key: str | None) -> str | None:
    if not api_key or not api_key.strip():
        return "请设置环境变量 DASHSCOPE_API_KEY 后重新启动应用。"
    return None


def load_local_env() -> None:
    """从项目或基础版本地 .env 读取配置，不打印密钥。"""
    candidates = [Path(__file__).resolve().parents[1] / ".env",
                  Path(r"D:\Mate\muse-project\ai-reading-assistant\.env")]
    for path in candidates:
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" not in line or line.strip().startswith("#"):
                continue
            key, value = line.split("=", 1)
            if key.strip() in ("DASHSCOPE_API_KEY", "DASHSCOPE_WORKSPACE_ID"):
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def show_execution(st, result) -> None:
    """从实际轨迹说明本次采取的步骤，技术明细按需展开。"""
    calls = getattr(result.trace, "model_calls", [])
    searches = sum(step.tool_name == "search_materials" and step.status == "success"
                   for step in result.trace.steps)
    checks = sum(call["kind"] == "verification" and call["status"] == "success" for call in calls)
    parts = [f"检索成功 {searches} 次"]
    if any(call["kind"] == "planning" for call in calls):
        parts.insert(0, "已规划")
    queries = getattr(result, "rewritten_queries", [])
    if queries:
        parts.append(f"用 {len(queries)} 条改写查询补查")
    if checks:
        parts.append(f"证据复核 {checks} 次")
    if queries and result.answer.insufficient_evidence:
        parts.append("补查后证据仍不足")
    elif queries and result.evidence_cards:
        parts.append("补查后给出带引用的回答")
    st.caption("本次处理 · " + " · ".join(parts))
    with st.expander("查看处理步骤", expanded=False):
        for index, step in enumerate(result.plan, 1):
            st.write(f"{index}. {step.purpose}（{step.tool_name}）")
        for query in queries:
            st.write(f"补查问题：{query}")
        _show_tool_steps(st, result.trace)


def _show_tool_steps(st, trace):
    for step in trace.steps:
        status = {"success": "成功", "failed": "失败"}.get(step.status, step.status)
        st.write(f"{step.step_id}. {step.tool_name} · {step.duration_ms:.1f} ms · {status}")
        if step.error:
            st.caption(step.error)


def show_trace(st, trace) -> None:
    with st.expander("执行轨迹", expanded=True):
        _show_tool_steps(st, trace)


def show_answer(st, result) -> None:
    st.caption(f"问题：{result.answer.question}")
    if result.answer.insufficient_evidence:
        st.warning("证据不足，请谨慎使用回答。")
    if result.answer.has_conflict:
        st.warning("资料中的说法存在冲突。")
    st.markdown(result.answer.concise_explanation)
    if result.answer.detailed_explanation:
        with st.expander("详细解释"):
            st.markdown(result.answer.detailed_explanation)
    if result.evidence_cards:
        with st.expander(f"查看引用原文（{len(result.evidence_cards)} 处）", expanded=False):
            for card in result.evidence_cards:
                position = location_label(card.location_type, card.location_value)
                st.write(f"{card.evidence_id} · {card.filename} · {position}")
                st.caption(" · ".join([role_label(card.role), *card.heading_path]))
                st.markdown(format_excerpt(card.excerpt))


def _cached_submission(st, cache, key, submit_label, refresh_label, waiting, disabled, generate):
    """缓存仅用于当前界面会话。模型及检索 Provider 在未命中时才创建。"""
    submitted = st.button(submit_label, disabled=disabled)
    refresh = st.button(refresh_label, disabled=disabled) if key in cache else False
    display_key = "last_submission_" + key[1]
    if submitted or refresh:
        if refresh:
            st.session_state[display_key] = (key, True)
        hit = key in cache and not refresh
        try:
            if not hit:
                with st.spinner(waiting, show_time=True):
                    result = generate()
                cache.pop(key, None)
                cache[key] = result
                if len(cache) > 32:
                    del cache[next(iter(cache))]
            st.session_state[display_key] = (key, hit)
            # 首次生成完成后立即显示重新生成按钮。
            if not hit and not refresh:
                st.button(refresh_label, disabled=disabled)
        except AgentPlanError as exc:
            st.error(f"生成失败：{exc}")
            show_trace(st, exc.trace)
        except ValueError as exc:
            st.error(f"生成失败：{exc}")
        except Exception:
            st.error("生成失败，请检查服务配置后重试。")
    last = st.session_state.get(display_key)
    if last and last[0] == key and key in cache:
        if last[1]:
            st.caption("来自本次会话缓存，可重新生成。")
        return cache[key]
    return None


def main() -> None:
    import streamlit as st

    load_local_env()

    st.set_page_config(page_title="学习研究助手", layout="wide")
    st.title("证据优先的学习研究助手")
    st.caption("导入课程资料，提问并查看回答所引用的原文。")
    database = Path(__file__).resolve().parents[1] / "data" / "library.db"
    database.parent.mkdir(parents=True, exist_ok=True)
    store = LibraryStore(database)
    hint = configuration_hint(os.getenv("DASHSCOPE_API_KEY"))
    if hint:
        st.warning(hint)

    st.sidebar.header("课程空间")
    name = st.sidebar.text_input("新课程名称")
    if st.sidebar.button("创建课程", disabled=not name.strip()):
        try:
            identifier = course_id(name)
            if not any(c.id == identifier for c in store.list_courses()):
                store.save_course(Course(identifier, name.strip()))
            st.session_state["selected_course"] = identifier
        except ValueError as exc:
            st.sidebar.error(str(exc))
    courses = store.list_courses()
    if not courses:
        st.info("请先在左侧创建课程。")
        return
    names = {course.id: course.name for course in courses}
    ids = list(names)
    if st.session_state.get("selected_course") not in ids:
        st.session_state["selected_course"] = ids[0]
    selected = st.sidebar.selectbox("切换课程", ids, format_func=names.get,
                                    key="selected_course")

    documents = store.list_documents(selected)
    with st.expander("课程资料与导入", expanded=not documents):
        st.caption("支持 PDF、PPTX、DOCX、MD，单个文件最大 512 MB。大文件解析和向量化耗时较长，也会产生模型费用，请耐心等待。")
        uploaded = st.file_uploader("选择要导入的课程资料文件",
                                    type=["pdf", "pptx", "docx", "md"],
                                    key=f"upload_{selected}")
        role = st.selectbox("资料角色", list(MaterialRole), format_func=role_label)
        if st.button("导入资料", disabled=uploaded is None or bool(hint)):
            try:
                content = uploaded.getvalue()
                validated = validate_file(uploaded.name, content)
                if any(doc.fingerprint == validated.fingerprint
                       for doc in documents):
                    st.info("此文件已存在。")
                else:
                    with st.spinner("正在解析并建立索引……"):
                        imported = import_document(uploaded.name, content, role, selected,
                                                   QwenEmbeddingProvider())
                        saved = store.save_imported(imported)
                    if saved:
                        documents = store.list_documents(selected)
                        st.success("资料已导入。")
                    else:
                        st.info("此文件已存在。")
            except ValueError as exc:
                st.error(f"导入失败：{exc}")
            except Exception:
                st.error("导入失败，请检查文件和服务配置。")

        if not documents:
            st.info("当前课程尚未导入资料。")
        for doc in documents:
            position = (f"{doc.page_count} 页" if doc.format.value == "pdf" else
                        f"{doc.page_count} 张幻灯片") if doc.page_count is not None else "按段落定位"
            st.write(f"{doc.filename} · {role_label(doc.role)} · {position}")

    st.header("课程问答")
    mode = st.radio("问答模式", ["普通问答", "Agent 模式"], horizontal=True)
    workspace = os.getenv("DASHSCOPE_WORKSPACE_ID", "").strip()
    use_rerank = False
    if mode == "Agent 模式":
        st.caption("适合跨资料比较或核对冲突。Agent 会按需分步检索、复核引用，证据不足时再补查。")
    else:
        use_rerank = st.checkbox("启用 Rerank", disabled=not workspace)
        if not workspace:
            st.caption("设置 DASHSCOPE_WORKSPACE_ID 后可启用重排。")
    question = st.text_input("输入问题", key=f"question_{selected}")
    version = tuple(sorted((d.id, d.fingerprint, d.filename, d.role.value, d.format.value,
                            d.page_count, d.parse_status.value) for d in documents))
    cache = st.session_state.setdefault("result_cache", {})
    for old_key in list(cache):
        if old_key[0] == selected and old_key[2] != version:
            del cache[old_key]

    def generate_answer():
        if mode == "Agent 模式":
            return run_agent(question, selected, store, QwenEmbeddingProvider(), QwenChatProvider())
        return answer_question(question, selected, store, QwenEmbeddingProvider(), QwenChatProvider(),
                               rerank_provider=QwenRerankProvider() if use_rerank else None)

    answer_key = (selected, mode, version, question.strip(), use_rerank)
    result = _cached_submission(st, cache, answer_key, "提问", "重新生成答案",
                                "正在查阅课程资料并回答……", not question.strip() or bool(hint)
                                or not documents, generate_answer)
    if result:
        show_answer(st, result)
        if mode == "Agent 模式":
            show_execution(st, result)

    st.header("考前复习")
    scope = st.text_input("考点范围（可选，最多 5 个，用逗号分隔）", key=f"review_scope_{selected}")
    topics = [part.strip() for part in re.split(r"[,，、]", scope) if part.strip()]
    review_key = (selected, "考前复习", version, tuple(sorted(set(topics))))
    review = _cached_submission(st, cache, review_key, "生成复习提纲", "重新生成提纲",
                                "正在生成复习提纲……", bool(hint) or not documents,
                                lambda: ExamReviewSkill().run(selected, store, QwenEmbeddingProvider(),
                                                              QwenChatProvider(), topics))
    if review:
        st.subheader("复习提纲")
        show_answer(st, review)
        show_execution(st, review)


if __name__ == "__main__":
    main()
