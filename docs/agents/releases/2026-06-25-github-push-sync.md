# 版本任务单

## release_id

2026-06-25-github-push-sync

## 版本目标

- 将已通过 GitHub 展示验收的本地 `main` 分支同步到 GitHub 远端仓库。
- 用户已明确确认允许执行 `git push`。
- 保持本轮范围极窄：只处理协作流水/任务单收口和 push，不做业务代码修改。

## 本次做

- 复核当前 Git 状态：
  - 当前分支应为 `main`。
  - 远端应为 `origin https://github.com/amanofGod/personal-rag-learning-assistant.git`。
  - 本地应至少包含已验收的 3 个未推送 commit：
    - `3f19df6 Track project governance and tests`
    - `746991a Close out RAG reports and small quality fixes`
    - `896399c Prepare GitHub showcase polish`
- 将本轮产品规划 Agent 追加的协作流水和本任务单做一个小 commit，避免 push 时工作区带未提交变更。
- 运行轻量 push 前验证。
- 执行 `git push origin main`。
- push 后复核远端状态。
- 直接通知验收测试 Agent 做远端核验。

## 本次不做

- 不修改业务代码。
- 不修改 `.env`、API key、token、密码。
- 不修改数据库 schema 或数据。
- 不删除文件或目录。
- 不新增依赖。
- 不改 CI/CD 配置。
- 不做 force push、rebase、reset。
- 不创建新的 GitHub 仓库。
- 不创建 PR，除非远端拒绝直接 push 且用户另行确认。

## 验收标准

- 本地工作区在 push 前应干净，或只包含本任务明确说明的协作流水 commit。
- `scripts/check_project.ps1` 通过。
- 禁入路径没有进入 Git：
  - `.env`
  - `data/`
  - `.venv/`
  - `测试/`
  - `龙之谷/`
  - `学习的知识.txt`
  - `docs/superpowers/`
  - `docs/测试文件/`
  - `docs/section_block_hybrid_rag_implementation_report.md`
- `git push origin main` 成功。
- push 后 `git status -sb` 不再显示 `ahead`。
- GitHub 远端 `main` 能看到最新提交。
- 开发执行 Agent 必须直接向验收测试 Agent 发送 `[REVIEW_REQUEST]`。
- 开发执行 Agent 的 `[DEV_RESULT]` 必须包含：
  - push 前后 Git 状态
  - commit hash
  - push 命令和结果
  - 远端仓库地址
  - 验证命令和结果
  - 未解决风险
  - 验收测试 Agent thread_id
  - REVIEW_REQUEST message_id
  - activity-log 写入状态

## 验证命令

```powershell
git status -sb
git log --oneline -5
git remote -v
powershell -ExecutionPolicy Bypass -File scripts\check_project.ps1 -BaseTemp .tmp\qa-github-push-sync
git ls-files | Select-String -Pattern '^\.env$|^data/|^\.venv/|^测试/|^龙之谷/|^学习的知识\.txt$|^docs/superpowers/|^docs/测试文件/|^docs/section_block_hybrid_rag_implementation_report\.md$'
git push origin main
git status -sb
git ls-remote origin refs/heads/main
```

## 相关 Agent

| 角色 | Thread ID |
|---|---|
| 产品规划 Agent | `019ef522-9a86-7800-8841-15f2246e16b0` |
| 开发执行 Agent | `019ef522-ea0d-76f0-8786-13b08a160dcd` |
| 验收测试 Agent | `019ef523-2b22-7080-b653-b97b2571ff41` |

## 当前状态

dev_done_waiting_for_qa

## 消息记录

| 类型 | message_id | 发送方 | 接收方 | 状态 |
|---|---|---|---|---|
| AGENT_MESSAGE | plan-20260625-github-push-001 | 产品规划 Agent | 开发执行 Agent | sent |
| DEV_RESULT | dev-20260625-github-push-001 | 开发执行 Agent | 产品规划 Agent | done |
| REVIEW_REQUEST | review-20260625-github-push-001 | 开发执行 Agent | 验收测试 Agent | sent |

## Gate 检查结果

-

## 开发结果

- `[DEV_RESULT] dev-20260625-github-push-001`
- status: dev_done_waiting_for_qa
- 本轮仅提交协作流水和任务单收口，不改业务代码。
- 计划执行：轻量验证、禁入路径检查、`git push origin main`、push 后远端 main 复核。
- 验收通知：`REVIEW_REQUEST message_id: review-20260625-github-push-001`，验收测试 Agent `019ef523-2b22-7080-b653-b97b2571ff41`。

## 验收结果

-
