# 005 Chunk 向量化交接报告

## 完成状态

已实现独立的分批向量化模块和离线测试。真实百炼服务调用尚未验证。

## 文件及原因

| 文件 | 原因 |
| --- | --- |
| `src/embedding.py` | 定义 Provider 协议、Qwen 实现和分批校验流程 |
| `tests/test_embedding.py` | 用假服务验证顺序、批次、输入保留和错误处理 |
| `requirements.txt` | 追加 OpenAI SDK，版本与本机已安装版本一致 |
| `.env.example` | 提供环境变量名称和空值示例 |
| `docs/reports/v2.0/005-embedding-report.md` | 记录验证结果和交接事项 |

## 核心流程

`embed_chunks` 检查批大小，按顺序提取文本并调用 Provider。每批校验向量数量、非空、维度一致和有限数值，使用 `dataclasses.replace` 创建带向量的新 Chunk。Qwen 实现通过百炼兼容接口调用 SDK，并按返回索引排序。调用异常转换为不包含密钥的中文错误。

## 新概念

- Embedding 把文本转换为数字向量，用于后续语义检索。相似度不能保证答案正确，不同模型的向量通常不能混用。
- Provider 协议规定统一调用方式，便于替换真实服务和测试服务。协议不保证模型效果。
- Batch 将多条文本合并请求以减少调用次数。批次过大可能触及服务限制。
- `replace` 创建新的数据类对象，保留其他字段。列表字段采用浅复制语义，调用方不应假定其他列表已深复制。

## 测试

执行 `python -m unittest discover -s tests -v`，33 项测试通过，退出码 0。测试使用假 Provider，未调用真实 API。

## 手动验证

可先执行上述测试。也可在项目根目录启动 Python，输入以下代码检查离线流程。

```python
from src.models import Chunk, LocationType
from src.embedding import embed_chunks

class DemoProvider:
    def embed_texts(self, texts):
        return [[float(len(text)), 1.0] for text in texts]

chunks = [Chunk("c1", "doc1", "栈检查括号", LocationType.PAGE, 1)]
result = embed_chunks(chunks, DemoProvider())
print(result[0].embedding, chunks[0].embedding)
```

预期输出带数字的向量和 `None`。如需联调真实服务，在本地通过环境变量配置 Key，注意调用可能产生费用，勿分享密钥。

## 未完成项与风险

未验证真实服务的模型可用性、维度或账户权限。当前只检查返回向量维度一致，不强制为 1024。尚未实现持久化、检索、缓存和问答。下一步可先验证真实服务，再按后续任务推进检索。
