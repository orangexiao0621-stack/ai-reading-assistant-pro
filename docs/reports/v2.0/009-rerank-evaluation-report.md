# 009 Rerank 与固定评测交接报告

## 修改文件与原因

| 文件 | 用途 |
| --- | --- |
| `src/rerank.py` | 定义可替换协议、输入与结果校验，使用标准库调用百炼重排接口 |
| `src/qa_service.py` | 可选重排，保留原有调用方式；经确认增加默认空列表 `retrieved_cards`，区分检索结果与实际引用 |
| `src/evaluation.py` | 校验题集、计算指标与汇总 |
| `tests/test_rerank.py` | 用模拟 HTTP 覆盖排序、输入、返回和配置错误 |
| `tests/test_qa_service.py` | 验证可选重排及失败行为 |
| `tests/test_evaluation.py` | 验证题集、指标及零分母 |
| `evals/datasets/data-structures-v1.json` | 固定 19 题，覆盖五类题型 |
| `scripts/run_evaluation.py` | 提供手动真实评测入口与费用控制选项 |
| 本报告 | 记录流程、测试和未验证事项 |

## 核心流程与概念

启用重排时，混合检索最多取 `top_k × 3` 个候选，重排后保留最多 `top_k` 个，再按资料角色整理。未启用时沿用原检索流程。角色优先级仍优先于同一列表中不同角色的重排顺序。重排失败会明确报错。

Rerank 对问题与候选原文进行相关性评分。它能调整候选顺序，无法找回粗召回阶段遗漏的内容，也不能证明回答忠实。使用标准库 HTTP 避免新增依赖，接口依据[百炼文本排序文档](https://help.aliyun.com/zh/model-studio/text-rerank-api)。

固定评测集让不同版本使用相同问题。检索命中要求同一证据卡的文件名匹配且原文包含至少一个期望关键词。引用正确要求存在引用且全部来自期望文件。无答案识别统计无答案题的证据不足标记。前三项各使用适用题目作为分母，分母为零返回空值。忠实度留空供人工抽查。文件名与关键词匹配只能提供粗略信号。

## 测试结果

执行 `python -m unittest discover -s tests -v`，69 项全部通过。首次运行有 1 项因系统临时目录访问权限失败，已将该测试改为模拟文件读取，随后全量通过。测试没有调用真实模型。

## 手动验证与费用控制

真实评测会调用向量、问答及可选重排服务，本次未运行。运行前在本地环境变量中配置 `DASHSCOPE_API_KEY` 和 `DASHSCOPE_WORKSPACE_ID`，不要将值写入文件或打印。无重排时无需业务空间 ID。

```powershell
python scripts/run_evaluation.py --limit 2
python scripts/run_evaluation.py --no-rerank --limit 2
```

确认费用后可去掉 `--limit` 运行全部题目。结果写入 `evals/results/v2.0/` 的带时间文件。限制题数仍需对两份 PDF 向量化，逐题问答也会产生费用。对比时使用相同题目数量和资料。以上命令仅供手动执行。

## 未完成与风险

尚未执行真实服务评测，暂无实测基线、费用或效果结论。需人工核对题目与来源标注，抽查回答忠实度及 PDF 表格提取质量。模型接口、权限和区域配置仍需真实联调确认。未修改数据库结构或新增依赖，未提交 Git。
