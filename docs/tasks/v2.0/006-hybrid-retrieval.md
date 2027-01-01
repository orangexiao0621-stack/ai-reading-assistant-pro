# 任务 006：混合检索（向量 + BM25 + 融合排序）

## 背景

基础版已做过向量检索，Pro 不再把熟悉内容拆成多个小任务。本任务一次完成向量检索、BM25 关键词检索、候选合并去重和 RRF 融合排序。

## 目标

实现独立的内存混合检索模块：问题分别走向量路线和 BM25 路线，合并候选后用 RRF 融合排序，返回 Top-K 候选证据，并保留各路线分数供后续评测分析。

## 允许修改的文件

- `src/vector_retrieval.py`
- `src/bm25_retrieval.py`
- `src/hybrid_retrieval.py`
- `tests/test_vector_retrieval.py`
- `tests/test_bm25_retrieval.py`
- `tests/test_hybrid_retrieval.py`
- `docs/reports/v2.0/006-hybrid-retrieval-report.md`

如认为必须修改 `src/models.py`、`src/embedding.py` 或公共接口，先说明原因并等待确认。

## 禁止范围

- 不保存向量或索引到数据库、文件，不实现向量数据库。
- 不做 Rerank、资料角色分组/加权、问答生成、证据不足判断或界面。
- 不设定相似度及格线。
- 不新增第三方依赖；BM25 和切词只用 Python 标准库实现。
- 单元测试不联网、不调用真实 API、不使用真实 API Key。
- 不读取或输出 `.env` 中的密钥。
- 不修改样本、设计文档、教学记录和项目记录。
- 不提交 Git。

## 接口要求

`src/vector_retrieval.py`：

- `VectorRetrievedChunk` 数据类，包含 `chunk: Chunk` 和 `score: float`。
- `cosine_similarity(left: list[float], right: list[float]) -> float`
- `search_by_vector(question: str, chunks: list[Chunk], provider: EmbeddingProvider, top_k: int = 5) -> list[VectorRetrievedChunk]`

`src/bm25_retrieval.py`：

- `Bm25RetrievedChunk` 数据类，包含 `chunk: Chunk` 和 `score: float`。
- `tokenize(text: str) -> list[str]`：英文和数字按连续词切分并转小写；中文按单字和相邻双字组合切分。
- `search_by_bm25(question: str, chunks: list[Chunk], top_k: int = 5) -> list[Bm25RetrievedChunk]`，使用标准 BM25 公式，参数取常用默认值并在代码中注明。

`src/hybrid_retrieval.py`：

- `HybridRetrievedChunk` 数据类，包含 `chunk: Chunk`、`score: float`（RRF 融合分）、`vector_score: float | None`、`bm25_score: float | None`。
- `search_hybrid(question: str, chunks: list[Chunk], provider: EmbeddingProvider, top_k: int = 5, candidate_k: int = 20) -> list[HybridRetrievedChunk]`

复用 `src.models.Chunk` 和 `src.embedding.EmbeddingProvider`，不要复制模型定义。

## 行为要求

1. 问题不能为空或只有空白；`top_k`、`candidate_k` 必须为正整数。非法时抛出中文 `ValueError`，且不调用 Provider。
2. Chunk 列表为空时，三种检索都返回空列表，向量路线不调用 Provider。
3. 向量路线只调用一次 Provider 向量化问题；Provider 必须恰好返回一个非空、有限数值向量，否则抛出中文 `ValueError`。
4. 每个 Chunk 必须已有非空向量；缺向量、维度与问题不一致、包含非有限或非数值时抛出中文 `ValueError`，不要悄悄跳过。余弦相似度的零向量同样抛出中文 `ValueError`。
5. BM25 只返回有关键词命中且分数大于 0 的 Chunk；问题切词后为空时返回空列表。
6. 混合检索中两条路线各取最多 `candidate_k` 个候选，按 Chunk 编号去重，用 RRF 融合：每个候选的融合分等于它在各路线中 `1 / (60 + 名次)` 之和，名次从 1 开始。
7. 混合结果按融合分从高到低排序；融合分相同时保持输入顺序稳定；只出现在一条路线中的 Chunk 也要保留，另一条路线的分数为 `None`。
8. `top_k` 大于结果数量时返回全部结果。
9. 不修改输入 Chunk 和输入列表顺序。
10. Provider 调用失败时转换为中文错误，不泄露原始异常中的敏感内容。

## 测试要求

使用标准库 `unittest` 和假 Provider，至少覆盖：

1. 余弦相似度的相同、垂直、相反方向和零向量。
2. 向量检索按分数降序、Top-K 截断、原文与页码不变。
3. 中英文切词；BM25 精确词命中排在前面，无命中返回空列表，稀有词权重高于常见词。
4. 混合检索中两条路线都命中的 Chunk 排名靠前，去重正确，单路线结果保留且另一分数为 `None`。
5. 空列表、空问题、非法 `top_k`/`candidate_k` 时不调用 Provider。
6. 缺向量、维度不一致、非有限数值、Provider 返回异常和调用失败时给出中文错误。
7. 输入 Chunk 和列表不被修改。

## 验收命令

```powershell
python -m unittest discover -s tests -v
```

任务 001 至 006 的测试必须全部通过。交接报告写明文件、流程、新概念、真实测试结果、手动验证方法、未完成项和风险。
