"""手动运行真实评测，会产生模型调用费用。"""

import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.embedding import QwenEmbeddingProvider
from src.evaluation import evaluate_case, load_eval_cases, summarize
from src.import_pipeline import import_document
from src.models import Course, MaterialRole
from src.qa_service import QwenChatProvider, answer_question
from src.rerank import QwenRerankProvider
from src.storage import LibraryStore


def main():
    parser = argparse.ArgumentParser(description="运行数据结构真实评测，会产生 API 费用")
    parser.add_argument("--no-rerank", action="store_true", help="禁用重排用于对比")
    parser.add_argument("--limit", type=int, help="仅运行前 N 题以控制费用")
    args = parser.parse_args()
    if args.limit is not None and args.limit <= 0:
        parser.error("--limit 必须为正整数")
    if not os.getenv("DASHSCOPE_API_KEY", "").strip():
        basic_env = Path(r"D:\Mate\muse-project\ai-reading-assistant\.env")
        if basic_env.exists():
            for line in basic_env.read_text(encoding="utf-8").splitlines():
                if line.strip().startswith("DASHSCOPE_API_KEY="):
                    os.environ["DASHSCOPE_API_KEY"] = line.split("=", 1)[1].strip().strip('"').strip("'")
                    break
    if not os.getenv("DASHSCOPE_API_KEY", "").strip():
        parser.error("请设置 DASHSCOPE_API_KEY")
    try:
        reranker = None if args.no_rerank else QwenRerankProvider()
        embedding = QwenEmbeddingProvider()
        chat = QwenChatProvider()
        cases = load_eval_cases(ROOT / "evals/datasets/data-structures-v1.json")
        if args.limit:
            cases = cases[:args.limit]
        sample_dir = ROOT / "data/samples/data-structures"
        sources = [("数据结构（考频-考点分布）.pdf", MaterialRole.EXAM_OUTLINE),
                   ("数据结构知识点.pdf", MaterialRole.CONCISE_NOTES)]
        results = []
        with TemporaryDirectory() as temp:
            store = LibraryStore(str(Path(temp) / "evaluation.db"))
            store.save_course(Course("eval", "数据结构评测"))
            for filename, role in sources:
                imported = import_document(filename, (sample_dir / filename).read_bytes(),
                                           role, "eval", provider=embedding)
                store.save_imported(imported)
            for case in cases:
                start = perf_counter()
                result = answer_question(case["question"], "eval", store, embedding, chat,
                                         rerank_provider=reranker)
                latency = (perf_counter() - start) * 1000
                results.append(evaluate_case(case, result, latency))
        summary = summarize(results)
        out_dir = ROOT / "evals/results/v2.0"
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        output = out_dir / f"{stamp}-{'hybrid' if args.no_rerank else 'rerank'}.json"
        output.write_text(json.dumps({"rerank": not args.no_rerank, "summary": summary,
                                      "results": results}, ensure_ascii=False, indent=2),
                          encoding="utf-8")
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        print(f"结果已保存至 {output}")
    except (ValueError, OSError) as exc:
        # 服务层错误已转换为不含密钥的中文提示。
        raise SystemExit(f"评测失败，请检查配置和样本文件。{type(exc).__name__}") from None


if __name__ == "__main__":
    main()
