# 任务 009：Rerank 重排序与固定评测

## 目标

实现可替换的 Rerank Provider 并接入问答流程；建立数据结构固定评测集和评测运行器，记录检索命中、引用正确、无答案识别和延迟，形成可复跑的基线。

## 允许修改的文件

- `src/rerank.py`
- `src/qa_service.py`（仅接入可选 Rerank）
- `src/evaluation.py`
- `tests/test_rerank.py`
- `tests/test_evaluation.py`
- `tests/test_qa_service.py`（仅补充 Rerank 接入测试）
- `evals/datasets/data-structures-v1.json`
- `scripts/run_evaluation.py`
- `docs/reports/v2.0/009-rerank-evaluation-report.md`

如认为必须修改其他模块或公共接口，先说明原因并等待确认。

## 禁止范围

- 不新增第三方依赖；HTTP 调用只用标准库。
- 不做 Streamlit 界面、登录、云部署。
- 不读取或输出 `.env` 中的密钥；Key 和业务空间 ID 只从环境变量读取。
- 单元测试不联网、不调用真实 API，使用假 Provider。
- 不修改样本 PDF、设计文档、教学记录和项目记录。
- 不提交 Git。

## Rerank 接口要求（src/rerank.py）

- `RerankProvider` 协议：`rerank(question: str, documents: list[str], top_n: int) -> list[tuple[int, float]]`，返回原始下标和相关性分数，按分数降序。
- `QwenRerankProvider`：默认模型 `qwen3-rerank`；Key 从 `DASHSCOPE_API_KEY`、业务空间 ID 从 `DASHSCOPE_WORKSPACE_ID` 读取，缺失时中文报错且不发请求；调用百炼文本重排序接口，解析结果下标和分数；失败转换为不含密钥的中文错误。
- 输入校验：问题为空、文档为空、top_n 非法时中文报错；返回下标越界、重复或分数非有限时中文报错。

## 问答接入要求

- `answer_question` 增加可选参数 `rerank_provider: RerankProvider | None = None`，保持旧调用兼容。
- 传入 Rerank 时，混合检索先取更多候选（至少 top_k 的 3 倍），Rerank 后保留 top_k，再按资料角色整理证据。
- 不传 Rerank 时行为与任务 008 完全一致。
- Rerank 失败时抛出中文错误，不静默降级。

## 评测集要求

`evals/datasets/data-structures-v1.json` 至少 18 题，覆盖：精简解释、考频结合、易混淆对比、表格问题、无答案问题。每题包含 `id`、`question`、`category`、`expected_filenames`、`expected_keywords`、`should_answer`。题目围绕数据结构常见考点编写，期望文件使用样本真实文件名；无答案题的期望文件和关键词为空、`should_answer` 为 false。

## 评测运行器要求（src/evaluation.py）

- `load_eval_cases(path) -> list[dict]`：读取并校验评测集，格式错误中文报错。
- `evaluate_case(case, qa_result, latency_ms) -> dict`：计算检索命中、引用正确、无答案识别，保留问题、分类、实际引用文件和延迟。忠实度字段为 `None`，留待人工抽查，不自动编造。
- `summarize(results) -> dict`：汇总总题数、检索命中率、引用正确率、无答案识别率、平均延迟。分母为 0 时对应指标为 `None`。
- `scripts/run_evaluation.py`：真实运行脚本。导入考频表和精简知识点两份样本 PDF（角色分别为考点表、精简知识点），真实向量化后逐题问答，把结果写入 `evals/results/v2.0/` 下带日期的 JSON 并打印汇总。Key 读取方式与 `scripts/real_smoke_test.py` 一致，不打印 Key。脚本支持 `--no-rerank` 对比开关；默认使用 Rerank，缺少业务空间 ID 时给出中文提示并停止。

## 测试要求

使用标准库 `unittest` 和假 Provider，至少覆盖：

1. Rerank 正常排序、输入校验、非法返回、缺少 Key 或业务空间 ID。
2. 问答传入 Rerank 后证据顺序改变；不传时行为不变；Rerank 失败中文报错。
3. 评测集加载校验；命中、引用、无答案、汇总指标计算正确。
4. 评测集文件本身可加载，题量和分类覆盖符合要求。

## 验收命令

```powershell
python -m unittest discover -s tests -v
```

任务 001 至 009 的测试必须全部通过。交接报告写明文件、流程、新概念、真实测试结果、手动运行评测的方法与费用控制、未完成项和风险。真实评测不在单元测试中运行，由 orange 确认后单独执行脚本。
