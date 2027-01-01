# V2.0 任务 002：文件格式校验与文件指纹

## 背景

任务 001 已定义核心数据模型。解析资料前，系统需要先检查文件是否属于 V2.0 支持范围，并计算文件指纹以便后续判断重复上传。

教学说明见 `docs/learning/v2.0/002-file-validation.md`。

## 本步目标

使用 Python 标准库实现独立的文件校验模块：

- 只接受 `.pdf`、`.pptx`、`.docx`、`.md`。
- 拒绝空文件名、没有扩展名的文件和空文件。
- 对不支持格式给出清楚的中文提示。
- 使用 SHA-256 计算文件指纹。
- 返回校验通过后的文件名、格式、大小和指纹。

## 允许新增或修改的文件

- `src/file_validation.py`
- `tests/test_file_validation.py`
- `docs/reports/v2.0/002-file-validation-report.md`

如确实需要修改 `src/models.py` 或调整公共接口，先说明原因并等待用户确认。

## 禁止范围

- 不新增第三方依赖。
- 不解析 PDF、PPTX、DOCX、MD 正文。
- 不保存文件，不接数据库。
- 不做 Streamlit 界面。
- 不自动转换 `.ppt` 或 `.doc`。
- 不设置未经确认的文件大小上限；样本教材约 242 MB。
- 不修改样本资料、设计文档、教学记录和制作记录。
- 不读取或输出 `.env`。
- 不提交 Git。

## 接口要求

在 `src/file_validation.py` 中提供清晰、简单的接口，建议包括：

- `ValidatedFile` 数据类：`filename`、`format`、`size_bytes`、`fingerprint`
- `validate_file(filename: str, content: bytes) -> ValidatedFile`
- `calculate_fingerprint(content: bytes) -> str`

`format` 应复用 `src.models.DocumentFormat`，不要重复定义一套格式枚举。

## 校验规则

1. 文件名去掉首尾空格后不能为空。
2. 文件内容不能为空。
3. 扩展名不区分大小写，例如 `.PDF` 应识别为 PDF。
4. 只接受 `.pdf`、`.pptx`、`.docx`、`.md`。
5. `.ppt` 报错信息必须提示：暂不支持旧版 `.ppt` 格式，请将课件另存为 `.pptx` 后重新上传。
6. `.doc` 报错信息必须提示：暂不支持旧版 `.doc` 格式，请将文档另存为 `.docx` 后重新上传。
7. 图片格式（如 `.png`、`.jpg`、`.jpeg`）和其他格式必须提示当前不支持，并列出支持格式 PDF、PPTX、DOCX、MD。
8. 没有扩展名时必须明确提示无法识别文件格式，并列出支持格式。
9. 校验失败统一抛出 `ValueError`，错误信息使用中文。

## 文件指纹要求

- 使用标准库 `hashlib.sha256`。
- 相同内容必须得到相同指纹，即使文件名不同。
- 内容不同必须得到不同指纹。
- 指纹使用十六进制字符串返回。

## 测试要求

在 `tests/test_file_validation.py` 中使用标准库 `unittest`，至少覆盖：

1. 四种支持格式都能通过校验。
2. 大写扩展名 `.PDF` 能通过校验。
3. 空文件名被拒绝。
4. 空文件被拒绝。
5. 没有扩展名被拒绝，提示包含支持格式。
6. `.ppt` 被拒绝，提示包含另存为 `.pptx`。
7. `.doc` 被拒绝，提示包含另存为 `.docx`。
8. 图片格式被拒绝，提示包含支持格式。
9. 相同内容、不同文件名得到相同指纹。
10. 不同内容得到不同指纹。
11. 返回的格式、大小和指纹正确。

验收命令：

```powershell
python -m unittest discover -s tests -v
```

任务 001 的原有测试也必须继续通过。

## 执行方式

1. 先复述本步目标、允许修改文件、禁止范围和验收标准。
2. 说明实现计划，等待用户确认后再写代码。
3. 只完成本任务，不提前做解析、保存或界面。
4. 运行验收命令并报告真实结果。
5. 将交接报告写入 `docs/reports/v2.0/002-file-validation-report.md`。

## 交接报告必须包含

- 本步目标与完成状态
- 修改/新增文件清单
- 每个文件为什么改
- 核心代码流程
- 新概念：是什么、为什么用、有什么限制
- 运行过的测试命令和真实结果
- 手动验证方法
- 未完成项、已知风险、下一小步建议
