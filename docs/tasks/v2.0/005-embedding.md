# V2.0 任务 005：Chunk 向量化 Embedding

## 背景

任务 004 已完成保留页码的文本切分。下一步只把 Chunk 文字转换成向量，为后续向量检索做准备。

教学说明见 `docs/learning/v2.0/005-embedding.md`。

## 本步目标

实现独立的向量化模块：

- 定义可替换的 Embedding Provider 接口。
- 实现 Qwen Embedding Provider，默认模型 `qwen3.7-text-embedding-flash`。
- 分批把 Chunk 文字转换成向量。
- 返回带向量的新 Chunk 列表，保留原编号、资料编号、原文和页码。
- 校验向量数量、维度和数值，异常时给出中文错误。

## 允许新增或修改的文件

- `src/embedding.py`
- `tests/test_embedding.py`
- `requirements.txt`（只追加本步需要的 OpenAI SDK 依赖）
- `.env.example`（只写变量名和占位说明，不写真实 Key）
- `docs/reports/v2.0/005-embedding-report.md`

如确实需要修改 `src/models.py`、`src/text_chunking.py` 或调整公共接口，先说明原因并等待用户确认。

## 禁止范围

- 不保存向量到数据库或文件。
- 不做向量检索、BM25、Rerank 或问答。
- 不做界面、缓存、断点续传或后台任务。
- 单元测试不调用真实 API，不联网，不使用真实 API Key。
- 不读取、输出或复制 `.env` 中的真实密钥。
- 不修改样本资料、设计文档、教学记录和制作记录。
- 不提交 Git。
- 除 OpenAI SDK 外不新增第三方依赖；如果当前环境没有 OpenAI SDK，先报告并等待用户确认，不要自行换调用方式。

## 接口要求

在 `src/embedding.py` 中提供清晰、简单的接口，建议包括：

- `EmbeddingProvider` 协议：`embed_texts(texts: list[str]) -> list[list[float]]`
- `QwenEmbeddingProvider`：通过阿里云百炼 OpenAI 兼容接口调用 Qwen Embedding。
- `embed_chunks(chunks: list[Chunk], provider: EmbeddingProvider, batch_size: int = 10) -> list[Chunk]`

Qwen 配置要求：

- API Key 从环境变量 `DASHSCOPE_API_KEY` 读取，也允许构造时显式传入。
- 缺少 API Key 时抛出中文 `ValueError`，不要输出 Key 内容。
- 默认模型为 `qwen3.7-text-embedding-flash`。
- 默认接口地址为阿里云百炼 OpenAI 兼容地址。

## 向量化规则

1. 空 Chunk 列表直接返回空列表，不调用 Provider。
2. `batch_size` 必须为正整数，否则抛出中文 `ValueError`。
3. 按原顺序分批调用 Provider，返回顺序必须与输入 Chunk 顺序一致。
4. 不修改输入的原 Chunk 对象；返回带 `embedding` 的新 Chunk。
5. Provider 返回向量数量与输入文字数量不一致时，抛出中文 `ValueError`。
6. 每个向量不能为空，所有向量维度必须一致，数值必须是有限数字；否则抛出中文 `ValueError`。
7. Provider 调用失败时，转换成清楚的中文错误，不要泄露 API Key。

## 测试要求

在 `tests/test_embedding.py` 中使用标准库 `unittest` 和假 Provider，不联网。至少覆盖：

1. 多个 Chunk 能按顺序得到向量，原文、页码和编号不变。
2. 输入的原 Chunk 不被修改。
3. Chunk 数量超过 `batch_size` 时会分批调用。
4. 空列表不调用 Provider。
5. 不合法 `batch_size` 被拒绝，错误信息为中文。
6. Provider 返回数量不对、空向量、维度不一致或非有限数值时被拒绝。
7. Qwen Provider 缺少 API Key 时给出中文错误，且不发起网络请求。

验收命令：

```powershell
python -m unittest discover -s tests -v
```

任务 001 至 004 的原有测试也必须继续通过。

## 执行方式

1. 先复述本步目标、允许修改文件、禁止范围和验收标准。
2. 说明实现计划，等待用户确认后再写代码。
3. 只完成本任务，不提前做保存、检索或界面。
4. 运行验收命令并报告真实结果。
5. 将交接报告写入 `docs/reports/v2.0/005-embedding-report.md`。

## 交接报告必须包含

- 本步目标与完成状态
- 修改/新增文件清单
- 每个文件为什么改
- 核心代码流程
- 新概念：是什么、为什么用、有什么限制
- 运行过的测试命令和真实结果
- 手动验证方法（不得要求把真实 Key 发到聊天或写进报告）
- 未完成项、已知风险、下一小步建议
