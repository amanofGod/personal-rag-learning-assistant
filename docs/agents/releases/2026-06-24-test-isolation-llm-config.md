# 版本任务单

## release_id

2026-06-24-test-isolation-llm-config

## 版本目标

- 修复 LLM/DashScope 配置存在时后端测试命令超时的问题。
- 确保测试套件默认隔离真实外部 LLM/embedding 服务，验证命令在固定时间内完成。

## 背景判断

- LLM 已配置为 MIMO，embedding 已配置为 DashScope。
- 验收测试 Agent 在 `2026-06-24-llm-rag-answer-report-evaluation` 中发现：
  - RAG 报告交付通过。
  - `node --check frontend\src\app.js` 通过。
  - `.\.venv\Scripts\python.exe -m pytest tests -q --basetemp .tmp\qa-pytest-llm-rag-eval` 连续两次超时，第二次 5 分钟仍未结束。
- 初步判断：测试套件在真实 `.env` 存在时可能走到了真实 LLM/DashScope 外部调用，导致耗时不可控。

## 本次做

- 定位 pytest 超时原因。
- 调整测试隔离策略，使测试默认不依赖真实外部 LLM/DashScope。
- 可选实现方向：
  - 在测试配置中强制使用项目内临时数据目录。
  - 在测试环境强制使用 hash embedding 或 fake embedding。
  - monkeypatch LLM/embedding 外部调用。
  - 明确测试环境变量优先级，避免真实 `.env` 影响单元测试。
- 保留真实 LLM 连接测试能力，但不要让完整 pytest 默认调用真实外部服务。
- 按协作规范追加 `docs/agents/activity-log.md`。

## 本次不做

- 不修改 `.env`。
- 不打印 API key、token、密码。
- 不删除文件或目录。
- 不提交 commit。
- 不执行 `git push`。
- 不修改数据库 schema 或迁移数据。
- 不安装新依赖。
- 不修复资料概览 fallback；该问题另起产品功能任务。

## 验收标准

- `.\.venv\Scripts\python.exe -m pytest tests -q --basetemp .tmp\qa-pytest-llm-rag-eval` 在当前 LLM/DashScope 配置存在时通过，并在合理时间内完成。
- 测试过程中不调用真实 LLM/DashScope 外部服务，或仅在明确标记的连接测试中调用。
- 现有后端测试数量不应因为绕过而大幅减少。
- `node --check frontend\src\app.js` 通过。
- 不泄露 `.env` 中任何密钥。
- 开发执行 Agent 必须直接向验收测试 Agent 发送 `[REVIEW_REQUEST]`。
- 开发执行 Agent 的 `[DEV_RESULT]` 必须包含修改文件、验证命令和结果、未解决风险、验收测试 Agent thread_id、`REVIEW_REQUEST message_id`、activity-log 写入状态。

## 验证命令

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q --basetemp .tmp\qa-pytest-llm-rag-eval
node --check frontend\src\app.js
git status --short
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
| AGENT_MESSAGE | plan-20260624-testiso-001 | 产品规划 Agent | 开发执行 Agent | sent |
| DEV_RESULT | dev-20260624-testiso-001 | 开发执行 Agent | 产品规划 Agent | done |
| REVIEW_REQUEST | review-20260624-testiso-001 | 开发执行 Agent | 验收测试 Agent | sent |
| GATE_CHECK | gate-20260624-testiso-001 | 产品规划 Agent | 产品规划 Agent | pass |
| QA_RESULT | qa-20260624-testiso-001 | 验收测试 Agent | 产品规划 Agent / 开发执行 Agent | pass |

## Gate 检查结果

```text
[GATE_CHECK]
message_id: gate-20260624-testiso-001
parent_message_id: dev-20260624-testiso-001
release_id: 2026-06-24-test-isolation-llm-config
from: 产品规划 Agent
to: 产品规划 Agent / 开发执行 Agent
status: pass

检查项:
| 检查项 | 结果 | 证据 | 失败处理 |
|---|---|---|---|
| 存在版本任务单 | pass | `docs/agents/releases/2026-06-24-test-isolation-llm-config.md` | 无 |
| 开发结果包含修改文件 | pass | `tests/conftest.py`、`tests/test_api.py`、`docs/agents/activity-log.md` | 无 |
| 开发结果包含验证命令和结果 | pass | 单测回归 1 passed；完整 pytest 115 passed in 5.18s；node --check 通过 | 无 |
| 已直接通知验收测试 Agent | pass | REVIEW_REQUEST message_id: `review-20260624-testiso-001` | 无 |
| 验收测试 Agent thread_id 正确 | pass | DEV_RESULT: `019ef523-2b22-7080-b653-b97b2571ff41`；registry.md 登记值一致 | 无 |
| 已写入 activity-log.md | pass | activity-log.md 有 `dev-20260624-testiso-001` 行 | 无 |

下一步:
- pass: 进入 waiting_qa
[/GATE_CHECK]
```

## 开发结果

- `[DEV_RESULT] dev-20260624-testiso-001`
- status: done
- root cause：`tests/conftest.py` 的 autouse fixture 只隔离 embedding，没有清空 `settings.llm_base_url/settings.llm_api_key/settings.llm_model`，真实 `.env` 的 server LLM 配置影响部分 `/api/chat` 测试。
- 修改文件：`tests/conftest.py`、`tests/test_api.py`、`docs/agents/activity-log.md`
- 修复内容：测试 fixture 默认清空 server LLM 配置；新增回归测试 `test_tests_disable_server_llm_config_from_real_env`。
- 验证结果：完整后端测试 `115 passed, 2 warnings in 5.18s`；前端 JS 检查通过。
- 验收通知：已发送给验收测试 Agent `019ef523-2b22-7080-b653-b97b2571ff41`，`REVIEW_REQUEST message_id: review-20260624-testiso-001`。

## 验收结果

- `[QA_RESULT] qa-20260624-testiso-001`
- status: pass
- 结论：通过。测试隔离修复有效：在当前真实 LLM/DashScope 配置存在的情况下，完整 pytest 不再超时，指定命令独立运行通过，后端测试数量为 115，前端 JS 检查通过。
- 证据：完整 pytest `115 passed in 7.44s`；回归测试 `1 passed in 0.32s`；`node --check frontend\src\app.js` 通过。
