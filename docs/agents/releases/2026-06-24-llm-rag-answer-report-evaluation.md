# 版本任务单

## release_id

2026-06-24-llm-rag-answer-report-evaluation

## 版本目标

- 在已配置 LLM 后，重新验证 RAG 项目的真实问答能力。
- 改进测试报告格式：汇总表必须直接展示系统回答摘要，逐题详情必须保留系统完整回答。

## 背景判断

- 项目 `.env` 已按用户确认写入 LLM 配置：
  - `LLM_BASE_URL=https://token-plan-cn.xiaomimimo.com/v1`
  - `LLM_API_KEY=[secret-present]`
  - `LLM_MODEL=mimo-v2.5-pro`
- 项目当前 embedding 配置：
  - provider: `dashscope`
  - model: `text-embedding-v4`
  - dimensions: `1024`
  - api key: present
- LLM 连接测试通过：
  - `ok=True`
  - `model=mimo-v2.5-pro`
- 上一轮 RAG 能力报告已生成，但汇总表主要展示 pass/fail，不方便快速查看系统实际回答。

## 本次做

- 验收测试 Agent 独立运行 LLM 已配置状态下的 RAG 能力验证。
- 生成新报告：
  - `docs/agents/reports/2026-06-24-llm-rag-answer-report-evaluation.md`
- 报告汇总表必须包含以下列：
  - 序号
  - 能力类型
  - 问题原文
  - 系统回答摘要
  - 引用数量
  - trace 摘要
  - 结果
  - 失败原因
  - 下一步
- 每个逐题详情必须包含：
  - 测试时间
  - 测试环境和数据来源
  - 问题原文
  - 项目实际完整回答
  - 引用来源信息
  - trace 关键信息，包括 route、rewritten_query、is_followup、inherited_document、used_sources 数量、answer_generation
  - 是否通过
  - 失败原因
  - 下一步建议
- 原始接口输出保存为：
  - `docs/agents/reports/2026-06-24-llm-rag-answer-report-evaluation.raw.json`

## 推荐测试问题

至少覆盖以下 10 类：

1. 资料整体概览：这份资料主要讲了什么？
2. 直接事实问答：NAT 有什么作用？
3. 上下文追问：那它有哪些类型？
4. 对比问答：Docker 镜像和容器有什么区别？
5. 上下文继承：那 Dockerfile 又是什么？
6. 列表完整性：网络管理五大功能是什么？
7. 排错类问题：OpenStack 创建云主机失败可能有哪些原因？
8. 资料边界：问一个资料明显不支持的问题，检查系统是否说明边界。
9. 引用质量：检查来源是否和答案内容对应。
10. trace 可观察性：检查 trace 是否能解释检索和回答路径。

## 本次不做

- 不修改业务代码。
- 不修改 `.env`。
- 不删除文件或目录。
- 不提交 commit。
- 不执行 `git push`。
- 不修改数据库 schema。
- 不安装新依赖。
- 不把 API key、token、密码写入报告。

## 验收标准

- 新报告文件存在：`docs/agents/reports/2026-06-24-llm-rag-answer-report-evaluation.md`。
- 原始接口输出存在：`docs/agents/reports/2026-06-24-llm-rag-answer-report-evaluation.raw.json`。
- 报告至少包含 8 个 RAG 问答样本。
- 汇总表必须包含“问题原文”和“系统回答摘要”两列。
- 每个样本详情必须包含“问题原文”和“项目实际完整回答”。
- 每个样本必须包含引用来源或明确说明无引用。
- 每个样本必须包含 trace 关键信息或明确说明接口未返回。
- 报告必须列出通过/失败/原因/下一步。
- QA_RESULT 必须总结：
  - LLM 配置后相比上一轮是否改善。
  - 当前项目最值得优化的 3 个方向。
  - 是否建议把该报告格式固化为后续 RAG 测试标准。

## 验证命令

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q --basetemp .tmp\qa-pytest-llm-rag-eval
node --check frontend\src\app.js
```

接口检查：

```text
GET /api/health
GET /
POST /api/llm/test
POST /api/chat
POST /api/search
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
| REVIEW_REQUEST | review-20260624-llm-rageval-001 | 产品规划 Agent | 验收测试 Agent | sent |
| QA_RESULT | qa-20260624-llm-rageval-001 | 验收测试 Agent | 产品规划 Agent / 开发执行 Agent | conditional_pass |
| FOLLOWUP_FIX | 2026-06-24-test-isolation-llm-config | 开发执行 Agent / 验收测试 Agent | 产品规划 Agent | pass |

## Gate 检查结果

- 本轮是配置后测试验收任务，不经过开发执行 Agent。

## 开发结果

- 无业务开发。
- `.env` 已按用户确认配置 LLM，但不纳入 Git，不输出密钥。

## 验收结果

- `[QA_RESULT] qa-20260624-llm-rageval-001`
- status: conditional_pass
- 报告路径：`docs/agents/reports/2026-06-24-llm-rag-answer-report-evaluation.md`
- 原始接口输出：`docs/agents/reports/2026-06-24-llm-rag-answer-report-evaluation.raw.json`
- 评测脚本：`docs/agents/reports/llm_rag_answer_eval_runner.py`
- 交付结论：报告交付通过，汇总表包含“系统回答摘要”，逐题详情保留“项目实际完整回答”。
- 能力结论：10 个样本，9 pass / 1 fail。LLM 配置后 NAT、Docker、网络管理、OpenStack、SNMP、RAG 流程等细节类回答明显改善。
- 条件项：验证命令 `.\.venv\Scripts\python.exe -m pytest tests -q --basetemp .tmp\qa-pytest-llm-rag-eval` 连续两次超时，第二次 5 分钟仍未结束，不能判后端测试通过。
- 条件项处理：已通过后续任务 `2026-06-24-test-isolation-llm-config` 修复并验收通过；完整 pytest 在当前真实 LLM/DashScope 配置存在时 `115 passed in 7.44s`。
- 仍失败能力点：`这份资料主要讲了什么？` 仍返回“需要先生成 document_profile”，没有使用检索片段 + LLM 做 fallback 概览。
- 最值得优化的 3 个方向：
  1. 资料概览 fallback。
  2. 测试隔离外部服务，避免 pytest 在 LLM/DashScope 配置后依赖真实外部调用。
  3. 资料边界策略，明确 open_chat/general_chat 是否允许回答资料外问题。
