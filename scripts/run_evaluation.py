"""手动运行真实评测，会产生模型调用费用。"""

import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.app import load_local_env
from src.embedding import QwenEmbeddingProvider
from src.evaluation import evaluate_agent_case, evaluate_qa_case, load_eval_cases, summarize
from src.import_pipeline import import_document
from src.models import Course, MaterialRole
from src.qa_service import QwenChatProvider
from src.rerank import QwenRerankProvider
from src.storage import LibraryStore


def main():
    parser = argparse.ArgumentParser(description="运行数据结构真实评测，会产生 API 费用")
    parser.add_argument("--no-rerank", action="store_true", help="禁用重排用于对比")
    parser.add_argument("--agent", action="store_true", help="使用 Agent 工作流评测")
    parser.add_argument("--limit", type=int, help="仅运行前 N 题以控制费用")
    args = parser.parse_args()
    if args.limit is not None and args.limit <= 0:
        parser.error("--limit 必须为正整数")
    load_local_env()
    try:
        reranker = None if args.no_rerank or args.agent else QwenRerankProvider()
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
            for index, case in enumerate(cases, 1):
                print(f"[{index}/{len(cases)}] {case['id']} {case['question']}", flush=True)
                if args.agent:
                    row = evaluate_agent_case(case, "eval", store, embedding, chat)
                else:
                    row = evaluate_qa_case(case, "eval", store, embedding, chat, rerank_provider=reranker)
                if "error" in row:
                    print(f"  失败：{row['error']}", flush=True)
                results.append(row)
        summary = summarize(results)
        out_dir = ROOT / "evals/results" / ("v2.1" if args.agent else "v2.0")
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        mode = "agent" if args.agent else "qa"
        suffix = "agent" if args.agent else ("hybrid" if args.no_rerank else "rerank")
        output = out_dir / f"{stamp}-{suffix}.json"
        output.write_text(json.dumps({"mode": mode, "rerank": reranker is not None, "summary": summary,
                                      "results": results}, ensure_ascii=False, indent=2),
                          encoding="utf-8")
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        print(f"结果已保存至 {output}")
    except (ValueError, OSError) as exc:
        # 服务层错误已转换为不含密钥的中文提示。
        raise SystemExit(f"评测失败，请检查配置和样本文件。{type(exc).__name__}") from None


if __name__ == "__main__":
    main()
