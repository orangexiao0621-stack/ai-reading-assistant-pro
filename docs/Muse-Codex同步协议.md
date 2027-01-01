# Muse 与 Codex 同步协议

## 核心原则
两者不共享聊天记忆，靠同一个项目文件夹同步：
`D:\Mate\muse-project\ai-reading-assistant-pro`

## 文件分工
- `AGENTS.md`：Codex 每次必须遵守的学习型开发规则
- `docs/upgrade-design.md`：总设计与阶段顺序
- `docs/learning/<版本>/<编号>-任务名.md`：Muse 给用户的教学记录，先讲清问题、概念、设计理由和限制
- `docs/tasks/<版本>/<编号>-任务名.md`：Muse 写给 Codex 的单步任务单
- `docs/reports/step-XX-report.md`：Codex 完成后的交接报告
- `src/`、`tests/`：Codex 写的代码和测试
- `制作项目的经历/project-build-log.md`：Muse 验收后记录的制作步骤
- `制作项目的经历/troubleshooting-log.md`：问题与学习问题

## 每一步流程
1. Muse 同时写好教学文档和任务单，并直接提示两份文档的路径，不在聊天中展示理解检查问题或让用户选择。教学文档讲清问题、新概念、设计理由和限制，由用户自行阅读；任务单写清目标、允许/禁止修改和验收标准。任务单是给 Codex 的执行说明，不能代替给用户的教学。
2. 用户把任务单交给 Codex；Codex 先复述计划，确认后只改这一步。
3. Codex 运行测试，写交接报告：改了哪些文件、为什么、测试结果、未完成项、风险。
4. 用户告诉 Muse“第 X 步 Codex 写完了”。
5. Muse 读取任务单、交接报告、Git diff 和相关代码，核对是否超范围、是否满足验收。
6. Muse 向用户讲解代码流程并提问；用户能复述后，Muse 更新制作记录。
7. 验收通过后再 Git 提交；不通过则生成返工任务单给 Codex。

## Codex 交接报告必须包含
- 本步目标与完成状态
- 修改/新增文件清单
- 每个文件为什么改
- 核心流程与新概念
- 运行过的测试命令和真实结果
- 手动验证方法
- 未完成项、已知风险、下一小步建议
