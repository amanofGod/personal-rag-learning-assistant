# 版本任务单

## release_id

2026-06-24-repo-closeout-small-quality-fixes

## 版本目标

- 收口近期已通过验收的仓库治理、RAG 报告和测试隔离成果。
- 修复展示观感和基础安全上的小问题：中文乱码、上传文件名安全、文件大小限制、README API Key 本地保存风险说明。
- 形成一次本地 commit，方便后续继续做 RAG 功能优化。

## 背景判断

- `tests/`、`docs/agents/`、`scripts/`、`AGENTS.md` 已不再被 `.gitignore` 忽略，旧反馈中的第 1 条已经基本解决。
- 当前仍有已完成但未收口的文件：
  - RAG 能力报告和 raw 输出。
  - LLM 后 RAG 报告和 raw 输出。
  - 测试隔离修复：`tests/conftest.py`、`tests/test_api.py`。
  - 多个 `docs/agents/releases/*.md` 和 `docs/agents/activity-log.md`。
- 当前仍有不属于本轮、需要保持不提交的无关 docs 内容：
  - `docs/section_block_hybrid_rag_implementation_report.md`
  - `docs/superpowers/`
  - `docs/测试文件/`

## 本次做

- 修复代码中已发现的中文乱码：
  - 至少覆盖 `app/main.py` 中默认学习资料文件名和 scan-folder 错误提示。
  - 继续扫描 `app/**/*.py`、`frontend/**/*.js` 中常见乱码特征，并修复确认属于乱码的内容。
- 修复上传文件名安全：
  - 上传入口必须使用安全文件名，例如 `Path(filename).name`。
  - 不允许通过上传文件名写出 `settings.upload_dir`。
- 增加上传/导入文件大小限制：
  - 限制值应放在配置中，默认值保守合理。
  - 超出限制时返回明确中文错误。
  - 至少覆盖网页上传和本地/批量导入时读取文件前后的风险点。
- README 增加安全说明：
  - 浏览器持久保存 API Key 只建议本地个人使用。
  - 不建议部署到公网。
  - 如果部署到公网，应避免在浏览器 localStorage 持久保存 API Key。
- 收口已通过验收的文档和报告：
  - `docs/agents/releases/2026-06-24-rag-capability-evaluation.md`
  - `docs/agents/releases/2026-06-24-llm-rag-answer-report-evaluation.md`
  - `docs/agents/releases/2026-06-24-test-isolation-llm-config.md`
  - `docs/agents/reports/` 中本轮已生成的报告、raw 和评测脚本
  - `docs/agents/activity-log.md`
  - `tests/conftest.py`
  - `tests/test_api.py`
- 执行本地 commit，建议提交信息：
  - `Close out RAG reports and small quality fixes`

## 本次不做

- 不执行 `git push`。
- 不修改 `.env`。
- 不打印 API key、token、密码。
- 不删除文件或目录。
- 不新增 CI/CD 配置。
- 不拆 `app/main.py`。
- 不修复资料概览 fallback。
- 不迁移领域硬编码。
- 不提交以下无关内容：
  - `docs/section_block_hybrid_rag_implementation_report.md`
  - `docs/superpowers/`
  - `docs/测试文件/`
- 不安装新依赖。
- 不修改数据库 schema 或迁移数据。

## 验收标准

- 常见乱码扫描不再命中需要修复的乱码内容：
  - `Select-String -Path app\**\*.py,frontend\**\*.js -Pattern "鏂|瀛|绠|涓|缂|勭"`
- 上传文件名不能导致路径穿越：
  - 使用 `../evil.txt` 或类似文件名导入时，保存路径仍位于 `settings.upload_dir` 内。
- 超过文件大小限制的上传/导入会被拒绝，并返回明确错误。
- README 明确说明浏览器持久保存 API Key 的本地使用边界和公网风险。
- 后端测试通过：
  - `.\.venv\Scripts\python.exe -m pytest tests -q --basetemp .tmp\qa-pytest-closeout`
- 前端 JS 检查通过：
  - `node --check frontend\src\app.js`
- 本地 commit 存在，commit 中包含本轮应收口文件和小修复。
- commit 中不包含 `.env`、`data/`、`.venv/`、`测试/`、`龙之谷/`、`学习的知识.txt`。
- commit 中不包含明确排除的无关 docs 内容：
  - `docs/section_block_hybrid_rag_implementation_report.md`
  - `docs/superpowers/`
  - `docs/测试文件/`
- 开发执行 Agent 必须直接向验收测试 Agent 发送 `[REVIEW_REQUEST]`。
- 开发执行 Agent 的 `[DEV_RESULT]` 必须包含修改文件、commit hash、验证命令和结果、未解决风险、验收测试 Agent thread_id、`REVIEW_REQUEST message_id`、activity-log 写入状态。

## 验证命令

```powershell
Select-String -Path app\**\*.py,frontend\**\*.js -Pattern "鏂|瀛|绠|涓|缂|勭"
.\.venv\Scripts\python.exe -m pytest tests -q --basetemp .tmp\qa-pytest-closeout
node --check frontend\src\app.js
git status --short
git show --name-only --oneline -1
git show --name-only --format='' HEAD | Select-String -Pattern '^\.env$|^data/|^\.venv/|^测试/|^龙之谷/|^学习的知识\.txt$|^docs/superpowers/|^docs/测试文件/|^docs/section_block_hybrid_rag_implementation_report\.md$'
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
| AGENT_MESSAGE | plan-20260624-closeout-001 | 产品规划 Agent | 开发执行 Agent | sent |

## Gate 检查结果

-

## 开发结果

-

## 验收结果

-
