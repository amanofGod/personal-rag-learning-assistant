# 版本任务单

## release_id

2026-06-23-agent-collaboration-gate

## 版本目标

重新创建 RAG 项目的多 Agent 会话，并把协作机制升级为“三 Agent + Gate 检查 + 工作流水表 + 版本任务单”。

## 本次做

- 创建产品规划 Agent、开发执行 Agent、验收测试 Agent 三个新会话。
- 更新 `docs/agents/registry.md`，登记新 Thread ID。
- 更新 `docs/agents/AGENTS.md`，加入 Gate 检查流程。
- 更新 `docs/agents/message-protocol.md`，加入 `release_id`、`parent_message_id`、`GATE_CHECK` 和验收通知证明。
- 新增 `docs/agents/activity-log.md`，记录每个 Agent 做了什么。
- 新增 `docs/agents/releases/README.md`，定义版本任务单模板。

## 本次不做

- 不修改 RAG 业务代码。
- 不删除旧工作日志。
- 不修改 `.env`、密钥、CI/CD、数据库 schema。
- 不执行 `git push` 或生产部署。

## 验收标准

- `registry.md` 使用新创建的三个 Thread ID。
- `AGENTS.md` 明确写出 Gate 检查在开发结果和测试验收之间。
- `message-protocol.md` 包含 `[GATE_CHECK]` 模板。
- `activity-log.md` 存在，并能记录 Agent、动作、输入、输出、发给谁、状态和证据。
- `releases/README.md` 存在，并提供版本任务单模板。

## 验证命令

```powershell
git diff -- docs/agents
```

## 相关 Agent

| 角色 | Thread ID |
|---|---|
| 产品规划 Agent | `019ef522-9a86-7800-8841-15f2246e16b0` |
| 开发执行 Agent | `019ef522-ea0d-76f0-8786-13b08a160dcd` |
| 验收测试 Agent | `019ef523-2b22-7080-b653-b97b2571ff41` |

## 当前状态

done

## 消息记录

| 类型 | message_id | 发送方 | 接收方 | 状态 |
|---|---|---|---|---|
| setup | setup-001 | 主会话 | 产品规划 Agent | registered |
| setup | setup-002 | 主会话 | 开发执行 Agent | registered |
| setup | setup-003 | 主会话 | 验收测试 Agent | registered |
| setup | setup-004 | 主会话 | docs/agents | done |

## Gate 检查结果

- 本轮是协作机制初始化，不进入开发验收链路。
- 后续开发任务必须在开发结果之后执行 `[GATE_CHECK]`。

## 开发结果

- 协作文档已更新。
- 三个 Agent 会话已创建并置顶。

## 验收结果

- 文档存在性检查通过。
- 新 Thread ID 已写入登记表、协作规则和本版本任务单。
- 开发执行 Agent 和验收测试 Agent 已确认更新通讯录。
- 产品规划 Agent 已创建并置顶；当前正在独立处理用户发给该会话的项目优化任务。
