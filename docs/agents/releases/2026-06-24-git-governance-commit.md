# 版本任务单

## release_id

2026-06-24-git-governance-commit

## 版本目标

- 将已经验收通过的 Git 仓库治理成果纳入本地 Git commit。
- 明确 staged 范围，避免把隐私数据、运行数据、虚拟环境或个人学习资料提交进仓库。

## 背景判断

- `2026-06-23-git-repo-governance` 已通过验收测试 Agent 最终验收：`[QA_RESULT] qa-20260624-gitgov-002 status: pass`。
- 当前工作区显示：
  - `M .gitignore`
  - `?? AGENTS.md`
  - `?? docs/`
  - `?? scripts/`
  - `?? tests/`
- 本轮只做本地 commit，不 push。

## 本次做

- 复核 `git status --short`。
- 复核 staged 范围前，不纳入 `.env`、`data/`、`.venv/`、本地资料目录。
- 将以下内容 stage：
  - `.gitignore`
  - `AGENTS.md`
  - `docs/agents/`
  - `scripts/`
  - `tests/`
- 执行本地 commit，建议提交信息：
  - `Track project governance and tests`
- 提交后检查：
  - `git status --short`
  - `git log --oneline -3`
- 按协作规范追加 `docs/agents/activity-log.md`。

## 本次不做

- 不执行 `git push`。
- 不修改业务代码。
- 不删除文件或目录。
- 不修改 `.env`。
- 不提交 `data/`、`.venv/`、`测试/`、`龙之谷/`、`学习的知识.txt`。
- 不调整数据库 schema 或迁移数据。
- 不安装新依赖。

## 验收标准

- 新 commit 存在，提交信息为 `Track project governance and tests` 或等价清晰信息。
- commit 中包含 `.gitignore`、`AGENTS.md`、`docs/agents/`、`scripts/`、`tests/`。
- commit 中不包含 `.env`、`data/`、`.venv/`、`测试/`、`龙之谷/`、`学习的知识.txt`。
- `git status --short` 在提交后应为空，或只剩与本轮无关且明确说明的未提交内容。
- `git log --oneline -3` 能看到新提交。
- 开发执行 Agent 必须直接向验收测试 Agent 发送 `[REVIEW_REQUEST]`。
- 开发执行 Agent 的 `[DEV_RESULT]` 必须包含 commit hash、staged 范围、验证命令和结果、未解决风险、验收测试 Agent thread_id、`REVIEW_REQUEST message_id`、activity-log 写入状态。

## 验证命令

```powershell
git status --short
git diff --cached --name-only
git commit --name-only --oneline -1
git log --oneline -3
```

## 相关 Agent

| 角色 | Thread ID |
|---|---|
| 产品规划 Agent | `019ef522-9a86-7800-8841-15f2246e16b0` |
| 开发执行 Agent | `019ef522-ea0d-76f0-8786-13b08a160dcd` |
| 验收测试 Agent | `019ef523-2b22-7080-b653-b97b2571ff41` |

## 当前状态

developing

## 消息记录

| 类型 | message_id | 发送方 | 接收方 | 状态 |
|---|---|---|---|---|
| AGENT_MESSAGE | plan-20260624-gitcommit-001 | 产品规划 Agent | 开发执行 Agent | sent |

## Gate 检查结果

-

## 开发结果

-

## 验收结果

-
