"""真实模型小联调：向量化、存储、检索、问答各跑一次。Key 不打印。"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
BASIC_ENV = Path(r"D:\Mate\muse-project\ai-reading-assistant\.env")


def load_key() -> None:
    if os.getenv("DASHSCOPE_API_KEY"):
        return
    if BASIC_ENV.exists():
        for line in BASIC_ENV.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("DASHSCOPE_API_KEY="):
                os.environ["DASHSCOPE_API_KEY"] = line.split("=", 1)[1].strip().strip('"').strip("'")
                return
    raise SystemExit("没有找到 DASHSCOPE_API_KEY，请先在本地 .env 或环境变量中配置")


def main() -> None:
    load_key()
    from src.embedding import QwenEmbeddingProvider
    from src.import_pipeline import import_document
    from src.models import Course, MaterialRole
    from src.qa_service import QwenChatProvider, answer_question
    from src.storage import LibraryStore

    content = "# 数据结构\n\n## 栈\n\n栈是一种后进先出的数据结构。利用栈可以检查括号是否匹配：遇到左括号时入栈，遇到右括号时与栈顶左括号比较，匹配则出栈。\n\n## 队列\n\n队列是一种先进先出的数据结构，常用于任务排队和广度优先搜索。\n".encode("utf-8")
    embedding_provider = QwenEmbeddingProvider()
    imported = import_document("smoke-notes.md", content, MaterialRole.CONCISE_NOTES, "smoke-course", provider=embedding_provider)
    dimension = len(imported.chunks[0].embedding) if imported.chunks else 0
    print(f"向量化成功：{len(imported.chunks)} 个 Chunk，向量维度 {dimension}")
    db_path = Path(__file__).resolve().parent.parent / "data" / "smoke-test.db"
    db_path.parent.mkdir(exist_ok=True)
    store = LibraryStore(str(db_path))
    store.save_course(Course("smoke-course", "联调测试"))
    saved = store.save_imported(imported)
    print(f"存储完成：{'新保存' if saved else '已存在，未重复保存'}")
    result = answer_question("怎样用栈检查括号是否配对？", "smoke-course", store, embedding_provider, QwenChatProvider())
    print("精简解释：", result.answer.concise_explanation)
    print("详细解释：", result.answer.detailed_explanation)
    print("证据不足：", result.answer.insufficient_evidence, "说法冲突：", result.answer.has_conflict)
    for card in result.evidence_cards:
        print(f"证据 {card.evidence_id}：{card.filename}，位置 {card.location_value}，标题 {'/'.join(card.heading_path)}")
        print("原文：", card.excerpt)
    print("真实联调完成")


if __name__ == "__main__":
    main()
