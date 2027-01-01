# 任务 008：存储与问答证据

## 目标

实现 SQLite 存储和证据问答服务：课程、资料、Chunk 与向量可保存和读回；用户提问时用混合检索找证据，按资料角色整理后调用 Qwen 分层回答，返回带证据卡的 Answer。

## 允许修改的文件

- `src/storage.py`
- `src/qa_service.py`
- `tests/test_storage.py`
- `tests/test_qa_service.py`
- `docs/reports/v2.0/008-storage-qa-evidence-report.md`

如认为必须修改现有模型、导入、检索、向量化模块或公共接口，先说明原因并等待确认。

## 禁止范围

- 不引入向量数据库或任何新第三方依赖；SQLite 和 JSON 只用标准库。不要把本步说成向量数据库。
- 不做 Rerank、固定评测、Streamlit 界面、登录、云端部署。
- 不读取或输出 `.env` 中的密钥；API Key 只从环境变量读取。
- 单元测试不联网、不调用真实 API，使用临时数据库文件和假 Provider。
- 不修改样本、设计文档、教学记录和项目记录。
- 不提交 Git。

## 存储接口要求（src/storage.py）

- `LibraryStore` 类，构造时接收数据库文件路径，自动建表。表至少包含课程、资料、Chunk；Chunk 保存原文、位置类型、位置值、标题路径、主题编号和向量（JSON）。
- `save_course(course: Course) -> None`：保存或更新课程。
- `save_imported(imported: ImportedDocument) -> bool`：在事务中保存资料和全部 Chunk；同一课程内相同指纹已存在时不重复保存并返回 `False`，新保存返回 `True`。不同课程保存相同文件互不影响。
- `list_documents(course_id: str) -> list[Document]`：按导入顺序返回该课程资料。
- `load_chunks(course_id: str) -> list[Chunk]`：返回该课程全部 Chunk，向量、位置、标题路径完整读回。
- `document_roles(course_id: str) -> dict[str, MaterialRole]`：返回资料编号到角色的映射，供问答分组。
- 数据库错误转换为中文 `ValueError`，不泄露原始异常敏感内容。

## 问答接口要求（src/qa_service.py）

- `ChatProvider` 协议：`chat(prompt: str) -> str`。
- `QwenChatProvider`：复用百炼 OpenAI 兼容接口，默认模型 `qwen3.7-flash`，Key 从 `DASHSCOPE_API_KEY` 读取，缺失时中文报错且不发请求；调用失败转换为不含密钥的中文错误。
- `EvidenceCard` 数据类：包含证据编号、资料编号、文件名、角色、位置类型、位置值、标题路径、原文摘录、相关性。
- `QaResult` 数据类：包含 `answer: Answer` 和 `evidence_cards: list[EvidenceCard]`。
- `answer_question(question: str, course_id: str, store: LibraryStore, embedding_provider: EmbeddingProvider, chat_provider: ChatProvider, top_k: int = 6) -> QaResult`

## 问答行为要求

1. 问题为空或 `top_k` 非法时中文报错，不调用任何 Provider。
2. 从存储读出该课程 Chunk；没有 Chunk 时直接返回证据不足的 Answer，不调用聊天模型。
3. 用任务 006 混合检索取候选，按资料角色整理证据顺序：精简知识点、考点表、详细教材、课件、笔记、其他；同角色内保持检索名次。
4. 提示词中给每条证据编号，并明确要求：只根据证据回答；先精简后详细；证据不足或冲突时如实标记；引用使用证据编号。
5. 要求模型返回 JSON，字段至少包含 `concise_explanation`、`detailed_explanation`、`insufficient_evidence`、`has_conflict`、`cited_evidence`（编号列表）。解析失败或字段不合法时抛出中文错误。
6. 校验引用编号必须存在于本次证据中；出现编造编号时抛出中文错误，不把不可信回答返回给用户。
7. Answer 的 evidence 由被引用证据生成，相关性用融合分相对最大值归一化到 0–1，并在报告中说明这不是概率。证据卡与被引用证据一一对应。
8. 模型标记证据不足时，Answer 的 `insufficient_evidence` 为真；标记冲突时 `has_conflict` 为真。

## 测试要求

使用标准库 `unittest`、临时目录和假 Provider，至少覆盖：

1. 课程、资料、Chunk 保存后完整读回，向量和位置不丢失。
2. 同课程重复导入不重复保存；不同课程保存相同文件互不影响。
3. 资料角色映射正确。
4. 无 Chunk 时证据不足且不调用聊天模型。
5. 正常问答返回分层解释、证据卡，角色顺序和引用对应正确。
6. 模型标记证据不足、冲突时 Answer 标记正确。
7. 模型返回非法 JSON、编造引用编号时中文报错。
8. 缺少 API Key 时 QwenChatProvider 中文报错且不发请求。

## 验收命令

```powershell
python -m unittest discover -s tests -v
```

任务 001 至 008 的测试必须全部通过。交接报告写明文件、表结构、流程、新概念、真实测试结果、手动验证方法、未完成项和风险，并如实说明向量存于 SQLite、检索在内存完成，不是向量数据库。
