# 版本任务单

## release_id

2026-06-25-profile-overview-fallback

## 版本目标

- 修复“这份资料主要讲了什么？”在 document_profile 未生成时无法回答的问题。
- 让资料概览问题具备 fallback：profile 可用时继续使用 profile；profile 未就绪时，使用检索片段 + LLM 生成临时概览；无 LLM 时使用本地模板生成可用概览。
- 回答必须保留引用来源和 trace，不能退回没有证据的自由发挥。

## 调研依据

- Dify 的 Knowledge Retrieval 节点做法是先检索知识库片段，再把检索结果作为上下文交给 LLM 生成回答；输出仍保留可用于下游的 retrieved chunks。
- Dify 也提供 Retrieval Testing，用于验证查询是否能召回正确知识片段。
- 本项目应吸收这两个适合当前阶段的做法：profile 不可用时，不让入口问题卡死，而是把“资料概览”退化为一次可追踪的检索 + 生成流程。

参考：
- https://docs.dify.ai/en/use-dify/nodes/knowledge-retrieval
- https://docs.dify.ai/en/use-dify/knowledge/test-retrieval

## 背景判断

- 验收测试 Agent 在 `2026-06-24-rag-capability-evaluation` 和 `2026-06-24-llm-rag-answer-report-evaluation` 中连续发现：
  - 细节类 RAG 问答已经可用。
  - LLM 配置后自然语言回答明显改善。
  - 但“这份资料主要讲了什么？”仍失败，原因是走 `profile_overview` 时只依赖 document_profile；profile 未生成时没有检索 + LLM fallback。
- 这是用户进入学习资料后的高频第一问，优先级高于拆 `app/main.py` 和领域硬编码迁移。

## 本次做

- 为资料概览类问题增加 fallback：
  - 如果匹配到 ready document_profile，继续走现有 profile overview 逻辑。
  - 如果 profile 缺失、pending、failed 或没有匹配 profile，则根据当前问题和文档选择结果执行检索。
  - 使用 top chunks 生成临时概览回答。
  - LLM 可用时，用 retrieved chunks + 用户问题生成自然语言概览。
  - LLM 不可用时，使用本地模板基于 retrieved chunks 生成概览。
- fallback 回答必须包含引用来源：
  - 至少包含文件名、chunk id/片段编号、location/display_location、原文片段。
- trace 必须能看出 fallback 行为：
  - route 或 answer_generation 能区分 `profile_overview_fallback`。
  - trace 中应包含 retrieved_sources、used_sources、profile_used=false、profile_source 状态、fallback_reason 或等价字段。
- 兼容多文档/指定文档：
  - 用户问题提到具体文件名时，优先限定该文档。
  - 未指定文档时，可从当前最相关文档/片段生成概览，避免无证据泛答。
- 增加后端回归测试：
  - profile pending 时，资料概览问题不再只提示需要生成 profile。
  - LLM 可用时，概览回答使用 RAG + LLM，并返回来源。
  - LLM 不可用时，概览回答使用本地模板，并返回来源。
  - trace 能证明进入 fallback。
- 按协作规范追加 `docs/agents/activity-log.md`。

## 本次不做

- 不修改 `.env`。
- 不打印 API key、token、密码。
- 不删除文件或目录。
- 不执行 `git push`。
- 不新增 CI/CD 配置。
- 不拆 `app/main.py`。
- 不迁移领域硬编码。
- 不改数据库 schema 或迁移既有数据。
- 不安装新依赖。
- 不重做报告格式。

## 验收标准

- “这份资料主要讲了什么？”在 profile 未就绪时能返回基于资料片段的概览回答，不再只提示需要先生成 document_profile。
- fallback 回答必须包含引用来源。
- trace 能明确看到 fallback 行为，至少包含 `profile_used=false` 以及 `answer_generation` 或 `fallback_reason` 中的 fallback 标识。
- LLM 可用时，answer_generation 显示为 LLM 参与的 RAG/profile fallback 生成路径。
- LLM 不可用时，也能用本地模板返回可用概览。
- 不影响 ready profile 的现有概览逻辑。
- 后端测试通过：
  - `.\.venv\Scripts\python.exe -m pytest tests -q --basetemp .tmp\qa-pytest-profile-fallback`
- 前端 JS 检查通过：
  - `node --check frontend\src\app.js`
- 不泄露 `.env` 中任何密钥。
- 开发执行 Agent 必须直接向验收测试 Agent 发送 `[REVIEW_REQUEST]`。
- 开发执行 Agent 的 `[DEV_RESULT]` 必须包含修改文件、验证命令和结果、未解决风险、验收测试 Agent thread_id、`REVIEW_REQUEST message_id`、activity-log 写入状态。

## 验证命令

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q --basetemp .tmp\qa-pytest-profile-fallback
node --check frontend\src\app.js
git status --short
```

建议额外手工/API 验证：

```text
POST /api/chat
问题：这份资料主要讲了什么？
预期：profile 未就绪时仍返回概览、引用来源和 fallback trace。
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
| AGENT_MESSAGE | plan-20260625-profile-fallback-001 | 产品规划 Agent | 开发执行 Agent | sent |
| DEV_RESULT | dev-20260625-profile-fallback-001 | 开发执行 Agent | 产品规划 Agent | done |
| REVIEW_REQUEST | review-20260625-profile-fallback-001 | 开发执行 Agent | 验收测试 Agent | sent |
| GATE_CHECK | gate-20260625-profile-fallback-001 | 产品规划 Agent | 产品规划 Agent | pass |
| QA_RESULT | qa-20260625-profile-fallback-001 | 验收测试 Agent | 产品规划 Agent / 开发执行 Agent | pass |

## Gate 检查结果

```text
[GATE_CHECK]
message_id: gate-20260625-profile-fallback-001
parent_message_id: dev-20260625-profile-fallback-001
release_id: 2026-06-25-profile-overview-fallback
from: 产品规划 Agent
to: 产品规划 Agent / 开发执行 Agent
status: pass

检查项:
| 检查项 | 结果 | 证据 | 失败处理 |
|---|---|---|---|
| 存在版本任务单 | pass | `docs/agents/releases/2026-06-25-profile-overview-fallback.md` | 无 |
| 开发结果包含修改文件 | pass | `app/main.py`、`tests/test_api.py`、`docs/agents/activity-log.md` | 无 |
| 开发结果包含验证命令和结果 | pass | pytest 120 passed；node --check 通过；git status 摘要已提供 | 无 |
| 已直接通知验收测试 Agent | pass | REVIEW_REQUEST message_id: `review-20260625-profile-fallback-001` | 无 |
| 验收测试 Agent thread_id 正确 | pass | DEV_RESULT: `019ef523-2b22-7080-b653-b97b2571ff41`；registry.md 登记值一致 | 无 |
| 已写入 activity-log.md | pass | activity-log.md 有 `dev-20260625-profile-fallback-001` 行 | 无 |

下一步:
- pass: 进入 waiting_qa
[/GATE_CHECK]
```

## 开发结果

- `[DEV_RESULT] dev-20260625-profile-fallback-001`
- status: done
- 修改文件：`app/main.py`、`tests/test_api.py`、`docs/agents/activity-log.md`
- 实现摘要：
  - ready document_profile 仍走原 profile_overview 逻辑。
  - profile 缺失、pending、failed 或没有 ready profile 时，资料概览问题改走检索片段 fallback。
  - fallback 返回 sources，并在 trace 中标记 `profile_used=false`、`fallback=true`、`answer_generation=profile_overview_fallback_local` 或 `profile_overview_fallback_with_llm`。
  - LLM 可用时复用现有 RAG LLM 调用生成自然语言概览；LLM 不可用时复用本地检索模板。
- 验证结果：pytest `120 passed in 6.46s`；`node --check frontend\src\app.js` 通过。
- 验收通知：已发送给验收测试 Agent `019ef523-2b22-7080-b653-b97b2571ff41`，`REVIEW_REQUEST message_id: review-20260625-profile-fallback-001`。

## 验收结果

- `[QA_RESULT] qa-20260625-profile-fallback-001`
- status: pass
- 结论：通过。资料概览 fallback 已满足本轮验收标准。
- 通过项：
  - profile ready 时仍走原 `profile_overview`，`sources=[]`。
  - profile 缺失/pending/failed/无 ready profile 时，资料概览问题会走检索片段 fallback。
  - fallback 返回 sources，并在 trace 中标记 `profile_used=false` 和 `answer_generation=profile_overview_fallback_local/with_llm`。
  - LLM 可用和 LLM 不可用两条路径均通过。
  - 指定文件名时不会误用另一份 ready profile。
  - 后端测试 `120 passed in 12.15s`。
  - 前端 JS 检查通过。
- 非阻塞问题：
  - 无阻塞问题；QA 视角曾观察到编码显示异常，本次文档收口已确认 UTF-8 读取正常。
