# 版本任务单规则

每个版本、修复或功能开发都必须先创建一份版本任务单。任务单是本轮工作的唯一事实来源，聊天消息只负责传递和补充。

## 命名规则

```text
docs/agents/releases/YYYY-MM-DD-vX.Y-short-topic.md
```

如果还没有明确版本号，可以使用：

```text
docs/agents/releases/YYYY-MM-DD-short-topic.md
```

## 状态

只允许使用以下状态：

```text
planning
developing
gate_checking
gate_failed
dev_done_but_not_sent_to_qa
waiting_qa
qa_failed
qa_passed
done
blocked
```

## 模板

````markdown
# 版本任务单

## release_id

YYYY-MM-DD-vX.Y-short-topic

## 版本目标

-

## 本次做

-

## 本次不做

-

## 验收标准

-

## 验证命令

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
node --check frontend\src\app.js
```

## 相关 Agent

| 角色 | Thread ID |
|---|---|
| 产品规划 Agent |  |
| 开发执行 Agent |  |
| 验收测试 Agent |  |

## 当前状态

planning

## 消息记录

| 类型 | message_id | 发送方 | 接收方 | 状态 |
|---|---|---|---|---|

## Gate 检查结果

-

## 开发结果

-

## 验收结果

-
````
