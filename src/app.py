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
from src.file_validation import validate_file
from src.import_pipeline import import_document
from src.models import Course, LocationType, MaterialRole
from src.qa_service import QwenChatProvider, answer_question
from src.rerank import QwenRerankProvider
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
    return "\n\n".join(lines)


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

    st.header("上传资料")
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
                   for doc in store.list_documents(selected)):
                st.info("此文件已存在。")
            else:
                with st.spinner("正在解析并建立索引……"):
                    imported = import_document(uploaded.name, content, role, selected,
                                               QwenEmbeddingProvider())
                    saved = store.save_imported(imported)
                if saved:
                    st.success("资料已导入。")
                else:
                    st.info("此文件已存在。")
        except ValueError as exc:
            st.error(f"导入失败：{exc}")
        except Exception:
            st.error("导入失败，请检查文件和服务配置。")

    st.header("资料库")
    documents = store.list_documents(selected)
    if not documents:
        st.info("当前课程尚未导入资料。")
    for doc in documents:
        position = (f"{doc.page_count} 页" if doc.format.value == "pdf" else
                    f"{doc.page_count} 张幻灯片") if doc.page_count is not None else "按段落定位"
        st.write(f"{doc.filename} · {role_label(doc.role)} · {position}")

    st.header("课程问答")
    workspace = os.getenv("DASHSCOPE_WORKSPACE_ID", "").strip()
    use_rerank = st.checkbox("启用 Rerank", disabled=not workspace)
    if not workspace:
        st.caption("设置 DASHSCOPE_WORKSPACE_ID 后可启用重排。")
    question = st.text_input("输入问题", key=f"question_{selected}")
    result_key = f"answer_{selected}"
    if st.button("提问", disabled=not question.strip() or bool(hint) or not documents):
        st.session_state.pop(result_key, None)
        try:
            with st.spinner("正在检索并生成回答……"):
                result = answer_question(question, selected, store, QwenEmbeddingProvider(),
                                         QwenChatProvider(),
                                         rerank_provider=QwenRerankProvider() if use_rerank else None)
            st.session_state[result_key] = result
        except ValueError as exc:
            st.error(f"提问失败：{exc}")
        except Exception:
            st.error("提问失败，请检查服务配置后重试。")
    result = st.session_state.get(result_key)
    if result:
        st.caption(f"问题：{result.answer.question}")
        if result.answer.insufficient_evidence:
            st.warning("证据不足，请谨慎使用回答。")
        if result.answer.has_conflict:
            st.warning("资料中的说法存在冲突。")
        st.subheader("精简解释")
        st.markdown(result.answer.concise_explanation)
        with st.expander("详细解释"):
            st.markdown(result.answer.detailed_explanation or "暂无详细解释。")
        st.subheader("证据卡")
        for card in result.evidence_cards:
            with st.container(border=True):
                st.write(f"{card.evidence_id} · {card.filename} · {role_label(card.role)}")
                st.caption(location_label(card.location_type, card.location_value))
                st.caption("标题路径：" + (" / ".join(card.heading_path) or "无"))
                st.markdown(format_excerpt(card.excerpt))


if __name__ == "__main__":
    main()
