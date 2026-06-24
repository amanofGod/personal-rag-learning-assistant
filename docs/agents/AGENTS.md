# Agent 协作规则

## 适用范围

本目录记录 `D:\kf\xiangmu` 项目的多会话 Agent 协作规则、登记表、消息格式和工作日志。

## 固定角色

- 产品规划 Agent：`019ef522-9a86-7800-8841-15f2246e16b0`。负责需求澄清、版本范围、验收标准、版本任务单、派工、Gate 检查和最终确认。
- 开发执行 Agent：`019ef522-ea0d-76f0-8786-13b08a160dcd`。负责按派工实施代码、运行验证、提交开发结果，并直接通知验收测试 Agent。
- 验收测试 Agent：`019ef523-2b22-7080-b653-b97b2571ff41`。负责独立验收，不主动规划或实现功能。

## 协作原则

1. 需求先由产品规划 Agent 整理为版本任务，再派给开发执行 Agent。
2. 每个版本必须有版本任务单，放在 `docs/agents/releases/`。
3. 产品规划 Agent 派工时，必须把开发执行 Agent 和验收测试 Agent 的 Thread ID 写进任务消息。
4. 开发执行 Agent 不擅自扩大范围，不把自己的判断当成产品需求。
5. 开发执行 Agent 完成后，必须直接向验收测试 Agent 发送 `[REVIEW_REQUEST]`，同时用 `[DEV_RESULT]` 向产品规划 / 监工 Agent 报告。
6. 产品规划 / 监工 Agent 收到 `[DEV_RESULT]` 后，必须先执行 `[GATE_CHECK]`，确认开发结果完整且已经通知验收测试 Agent。
7. Gate 检查不通过时，状态为 `dev_done_but_not_sent_to_qa` 或 `gate_failed`，不能进入验收阶段。
8. 验收测试 Agent 按计划和验收标准独立检查，不能只相信开发结果。
9. 如果验收不通过，验收测试 Agent 必须直接向开发执行 Agent 发送可执行修复意见，并抄送产品规划 / 监工 Agent。
10. 产品规划 / 监工 Agent 不替开发 Agent 解释交付细节，主要监督：开发是否已通知验收、验收是否真实执行、失败是否回流给开发、最终是否可告知用户完成。
11. 只有验收测试 Agent 返回 `pass` 后，产品规划 / 监工 Agent 才能告诉用户“做好了”。
12. 每次跨会话动作都要追加到 `docs/agents/activity-log.md`。
13. 任何涉及删除文件、修改 `.env`、密钥、CI/CD、数据库 schema、全局依赖、生产部署、`git push` 的操作，必须先让用户确认。
14. 所有项目文件、缓存、测试数据和报告必须放在 `D:\kf\xiangmu` 及其子目录内。

## 标准协作流程

```text
用户 -> 产品规划 / 监工 Agent：说明需求
产品规划 / 监工 Agent：生成版本任务单
产品规划 / 监工 Agent -> 开发执行 Agent：派发目标、范围、验收标准、验收测试 Agent Thread ID
开发执行 Agent -> 验收测试 Agent：提交开发交付和验收请求
开发执行 Agent -> 产品规划 / 监工 Agent：报告开发完成和已提交验收
产品规划 / 监工 Agent：执行 Gate 检查，确认 REVIEW_REQUEST 已发送给正确的验收测试 Agent
验收测试 Agent -> 开发执行 Agent：不通过时直接给修复意见
验收测试 Agent -> 产品规划 / 监工 Agent：同步验收结论
产品规划 / 监工 Agent -> 用户：只有验收通过后才报告完成
```

## Gate 检查点

产品规划 / 监工 Agent 每次都要确认：

1. 是否存在版本任务单。
2. 开发执行 Agent 是否输出了修改文件、验证命令、验证结果和风险。
3. 开发执行 Agent 是否已经把 `[REVIEW_REQUEST]` 直接发给验收测试 Agent。
4. `[DEV_RESULT]` 中的验收测试 Agent Thread ID 是否等于 `docs/agents/registry.md` 的登记值。
5. `[DEV_RESULT]` 是否包含 `REVIEW_REQUEST message_id`。
6. 本次动作是否已写入 `docs/agents/activity-log.md`。
7. 验收测试 Agent 是否读取文件并独立运行验证，而不是只复述开发结果。
8. 验收失败或条件通过时，修复任务是否已回流给开发执行 Agent。
9. 最终给用户的结论是否基于 `[QA_RESULT]`，而不是基于 `[DEV_RESULT]`。
10. `[QA_RESULT]` 是否逐条覆盖验收标准，并写清每项通过/失败、证据、失败原因和下一步。

## 默认验证

开发完成后至少运行：

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
node --check frontend\src\app.js
```

如果涉及接口或页面，还需要验证：

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

并检查：

```text
http://127.0.0.1:8000/api/health
http://127.0.0.1:8000/
```
