# Agent 消息格式

## 开发派工

```text
[AGENT_MESSAGE]
message_id:
parent_message_id:
release_id:
from: 产品规划 Agent
to: 开发执行 Agent
task_type: implementation_request
project: D:\kf\xiangmu
version:

收件人:
- 开发执行 Agent thread_id:
- 验收测试 Agent thread_id:

目标:

范围:

不做:

验收标准:

验证命令:

完成后输出:
- 开发执行 Agent 必须直接向验收测试 Agent 发送 `[REVIEW_REQUEST]`，收件人必须使用上方验收测试 Agent thread_id。
- 开发执行 Agent 必须向产品规划 / 监工 Agent 发送 `[DEV_RESULT]`，说明是否已提交验收。
- 开发执行 Agent 必须在 `docs/agents/activity-log.md` 追加本次动作。
[/AGENT_MESSAGE]
```

## 开发结果

```text
[DEV_RESULT]
message_id:
parent_message_id:
release_id:
from: 开发执行 Agent
to: 产品规划 Agent / 验收测试 Agent
status: done / blocked / failed

完成内容:

修改文件:

验证命令和结果:

未解决风险:

需要验收:

验收通知:
- 已发送给验收测试 Agent: yes / no
- 验收测试 Agent thread_id:
- REVIEW_REQUEST message_id:
- 发送时间:
- 已写入 activity-log.md: yes / no
[/DEV_RESULT]
```

## 验收请求

```text
[REVIEW_REQUEST]
message_id:
parent_message_id:
release_id:
from: 产品规划 Agent / 开发执行 Agent
to: 验收测试 Agent
project: D:\kf\xiangmu
version:

需求来源:

开发结果:

验收标准:

重点检查:
[/REVIEW_REQUEST]
```

## Gate 检查

```text
[GATE_CHECK]
message_id:
parent_message_id:
release_id:
from: 产品规划 Agent
to: 产品规划 Agent / 开发执行 Agent
status: pass / fail

检查项:
| 检查项 | 结果 | 证据 | 失败处理 |
|---|---|---|---|
| 存在版本任务单 | pass/fail | 文件路径 | 如失败，补版本任务单 |
| 开发结果包含修改文件 | pass/fail | DEV_RESULT 摘要 | 如失败，打回开发补充 |
| 开发结果包含验证命令和结果 | pass/fail | DEV_RESULT 摘要 | 如失败，打回开发补充 |
| 已直接通知验收测试 Agent | pass/fail | REVIEW_REQUEST message_id | 如失败，要求开发补发 |
| 验收测试 Agent thread_id 正确 | pass/fail | registry.md 对照 | 如失败，要求开发重发 |
| 已写入 activity-log.md | pass/fail | activity-log.md 行 | 如失败，补写流水 |

下一步:
- pass: 进入 waiting_qa
- fail: 停留在 gate_failed 或 dev_done_but_not_sent_to_qa，打回开发执行 Agent
[/GATE_CHECK]
```

## 验收结果

```text
[QA_RESULT]
message_id:
parent_message_id:
release_id:
from: 验收测试 Agent
to: 产品规划 Agent / 开发执行 Agent
status: pass / fail / conditional_pass

验收结论:

逐项验收结果:
| 验收项 | 结果 | 证据 | 失败原因 | 下一步 |
|---|---|---|---|---|
| 示例：NAT 有什么作用？-> 那它有哪些类型？ | pass/fail | trace/测试名/页面截图/命令输出摘要 | 如无则写“无” | 如无则写“无” |

通过项:

阻塞问题:

非阻塞问题:

复现步骤:

建议修复消息:

如果 status 是 fail 或 conditional_pass:
- 验收测试 Agent 必须直接把建议修复消息发给开发执行 Agent。
- 产品规划 / 监工 Agent 负责确认开发执行 Agent 已收到修复消息。
[/QA_RESULT]
```

验收测试 Agent 必须逐条覆盖产品规划 / 监工 Agent 给出的验收标准，不能只写总评。每一条都要明确：

- `结果`：`pass` / `fail` / `not_tested`
- `证据`：测试名、命令结果、trace 字段、页面行为或文件检查结论
- `失败原因`：通过时写“无”
- `下一步`：通过时写“无”；失败或未测时写具体交给谁做什么

如果验收标准包含固定问题，例如：

```text
“那这个跟 RAG 是什么关系呢”不再被判断成多问题。
“NAT 有什么作用？→ 那它有哪些类型？”能稳定回答 NAT 类型。
“Docker 镜像和容器有什么区别？→ 那 Dockerfile 又是什么？”能稳定继承 Docker 文档。
Docker 区别题来源只保留 Image 和 Container，不展示 Dockerfile。
网络管理五大功能必须答出 5 个。
OpenStack 排错题不能误判资料不足。
来源位置默认展开，并且数量和实际展示条数一致。
trace 能看到 rewritten_query、is_followup、inherited_document。
所有后端测试通过，前端 JS 检查通过。
输出本轮测试结果报告，列出通过/失败/原因/下一步。
```

则 `[QA_RESULT]` 的“逐项验收结果”必须按同样顺序逐条输出。

## 监工状态

产品规划 / 监工 Agent 对用户只报告以下状态：

```text
[SUPERVISOR_STATUS]
version:
release_id:
status: planning / sent_to_dev / dev_in_progress / gate_checking / gate_failed / dev_done_but_not_sent_to_qa / waiting_qa / qa_in_progress / returned_to_dev / pass

当前结论:

下一步负责人:

不能直接判定完成的原因:
[/SUPERVISOR_STATUS]
```
