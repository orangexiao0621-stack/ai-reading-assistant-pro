# 006 混合检索交接报告

## 修改文件及原因

- `src/vector_retrieval.py`：校验问题和向量，计算余弦相似度并返回排序结果。
- `src/bm25_retrieval.py`：实现标准库切词与 BM25 评分。
- `src/hybrid_retrieval.py`：合并两路候选，按编号去重并进行 RRF 融合。
- `tests/test_vector_retrieval.py`：验证向量计算、排序、输入校验和假 Provider 行为。
- `tests/test_bm25_retrieval.py`：验证切词、关键词命中和稀有词权重。
- `tests/test_hybrid_retrieval.py`：验证融合分、单路候选、去重、排序和参数校验。
- 本报告记录实现、测试与限制。

## 核心流程

校验问题和 K 值后，向量路线调用 Provider 一次，将问题向量与各 Chunk 向量比较。BM25 路线按词频、文档频率和长度计算分数，仅保留正分结果。两路各取最多 `candidate_k` 个候选，按编号合并，每路首次出现的名次贡献 `1 / (60 + 名次)`。最终按融合分降序返回 Top-K，同分按输入顺序排列。未进入某一路候选的对应分数为 `None`。

## 新概念与选择

- BM25 根据词频、稀有程度和文本长度排序。本步使用 `k1=1.5`、`b=0.75`，中文使用单字和相邻双字，英文数字使用连续词。简单切词便于离线运行，对术语和复杂表达的识别有限。
- RRF 按名次累加贡献，避免直接相加不同尺度的原始分数。相比加权原始分数，配置简单，但会丢失分数差距信息。

## 测试结果

运行 `python -m unittest discover -s tests -v`，共 43 项通过，退出码 0。新增测试使用人工向量和假 Provider，没有调用真实服务。

## 手动验证

在项目根目录执行上述验收命令。也可在 Python 中构造带 `embedding` 的 `Chunk`，用实现 `embed_texts` 的假对象调用 `search_hybrid`，查看 `score`、`vector_score`、`bm25_score` 和 `chunk.location_value`。

## 未完成项与风险

本步没有实现持久化、Rerank、资料角色权重、回答生成或界面。没有使用真实模型验证召回质量。向量必须来自同一模型，当前接口无法自动核验模型来源。切词与候选数量对效果的影响需后续通过固定评测集验证。
