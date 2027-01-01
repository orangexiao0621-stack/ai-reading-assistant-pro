# 008 存储与问答证据交接报告

## 文件与用途

- `src/storage.py`：SQLite 建表、课程保存、资料事务写入与去重、Chunk 读回和角色查询。
- `src/qa_service.py`：Qwen 聊天适配、混合检索、角色排序、证据卡及 JSON 引用校验。
- `tests/test_storage.py`：验证往返、去重、隔离、角色和事务回滚。
- `tests/test_qa_service.py`：使用假 Provider 验证问答、排序、标记、错误和缺少 Key。

## 表结构与流程

courses 保存课程编号、名称和创建时间。documents 保存资料信息和导入顺序，课程与指纹组合唯一。chunks 保存课程、资料和 Chunk 编号、原文、位置、标题路径、主题编号及向量。位置值和列表使用 JSON 保存，读回时恢复类型。

先保存课程，再事务保存资料和 Chunk。提问时加载该课程 Chunk，在内存中执行向量和 BM25 混合检索，按角色稳定排序并编号。模型返回 JSON 后校验字段及引用编号，再由被引用的证据构造 Answer 和证据卡。向量存于 SQLite，检索在内存完成，未使用向量数据库。相关性为融合分除以本次最大融合分，不是概率。

## 新概念与限制

事务使资料和 Chunk 一起提交，失败时回滚。组合唯一约束用于课程内去重和隔离。结构化输出便于检查字段和引用编号，但编号存在并不保证原文支持结论。每次加载课程向量会随资料量增长而变慢，SQLite 更适合本地使用。

## 测试

运行 `python -m unittest discover -s tests -v`，最终 59 项全部通过。测试使用临时数据库和假 Provider，未调用真实 API。首次运行遇到 Windows 沙箱临时目录权限错误，改用工作区内普通临时目录后通过。未验证真实 Qwen 服务。

## 手动验证

在 Python 中创建 LibraryStore，调用 save_course 后用 import_document 得到 ImportedDocument，再调用 save_imported 两次，检查返回值依次为 True、False。用 list_documents、load_chunks 检查读回。使用已向量化的资料以及相应 Provider 调用 answer_question，核对证据卡的文件名、位置和原文。真实问答需配置环境变量 DASHSCOPE_API_KEY。

## 未完成与风险

本步未实现 Rerank、固定评测、界面、登录和云部署。证据是否真正支持答案仍需人工检查及后续评测。未做真实服务联调。
