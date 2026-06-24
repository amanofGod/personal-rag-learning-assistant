# 版本任务单

## release_id

2026-06-24-rag-capability-evaluation

## 版本目标

- 让验收测试 Agent 独立验证当前 RAG 项目的真实问答能力。
- 从本轮开始，RAG 类验收必须把“测试问题”和“项目实际回答”写入测试报告，便于后续对比能力变化。

## 当前已完成基础

- Git 仓库已存在，并已关联远端。
- Git 治理成果已本地提交：`3f19df6 Track project governance and tests`。
- `.gitignore`、`AGENTS.md`、`docs/agents/`、`scripts/`、`tests/` 已进入本地 commit。
- 未执行 `git push`。

## 本次做

- 验收测试 Agent 独立运行项目能力验证。
- 生成 RAG 能力测试报告：
  - `docs/agents/reports/2026-06-24-rag-capability-evaluation.md`
- 报告必须逐题记录：
  - 测试时间
  - 测试环境和数据来源
  - 问题原文
  - 项目实际回答
  - 引用来源信息
  - trace 关键信息，包括 route、rewritten_query、is_followup、inherited_document、used_sources 数量
  - 是否通过
  - 失败原因
  - 下一步建议
- 记录总体结论：
  - 当前 RAG 能力强项
  - 当前 RAG 能力弱项
  - 下一步最值得优化的 3 个方向

## 推荐测试问题

验收测试 Agent 可以根据实际知识库资料调整，但至少覆盖以下能力类型：

1. 资料整体概览：这份资料主要讲了什么？
2. 直接事实问答：NAT 有什么作用？
3. 上下文追问：那它有哪些类型？
4. 对比问答：Docker 镜像和容器有什么区别？
5. 上下文继承：那 Dockerfile 又是什么？
6. 列表完整性：网络管理五大功能是什么？
7. 排错类问题：OpenStack 创建云主机失败可能有哪些原因？
8. 资料边界：问一个资料明显不支持的问题，检查系统是否会说明边界。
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

- 测试报告文件存在：`docs/agents/reports/2026-06-24-rag-capability-evaluation.md`。
- 报告至少包含 8 个 RAG 问答样本。
- 每个样本必须包含“问题原文”和“项目实际回答”。
- 每个样本必须包含引用来源或明确说明无引用。
- 每个样本必须包含 trace 关键信息或明确说明接口未返回。
- 报告必须列出通过/失败/原因/下一步。
- QA_RESULT 必须总结当前项目最值得优化的 3 个方向。

## 验证命令

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
node --check frontend\src\app.js
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

接口检查：

```text
http://127.0.0.1:8000/api/health
http://127.0.0.1:8000/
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
| REVIEW_REQUEST | review-20260624-rageval-001 | 产品规划 Agent | 验收测试 Agent | sent |
| QA_RESULT | qa-20260624-rageval-001 | 验收测试 Agent | 产品规划 Agent | pass |

## Gate 检查结果

- 本轮是测试验收任务，不经过开发执行 Agent。

## 开发结果

- 无业务开发。

## 验收结果

- `[QA_RESULT] qa-20260624-rageval-001`
- status: pass
- 报告路径：`docs/agents/reports/2026-06-24-rag-capability-evaluation.md`
- 原始接口输出：`docs/agents/reports/2026-06-24-rag-capability-evaluation.raw.json`
- 评测脚本：`docs/agents/reports/rag_capability_eval_runner.py`
- 能力结论：当前 RAG 项目基础能力可用，但不是“完整好用”。10 个样本中 8 个通过、2 个失败。
- 失败点：
  - 资料概览在 `document_profile` 未生成时不能退回检索回答。
  - OpenStack 排错题 `/api/search` 命中更完整片段，但 `/api/chat` 最终 `used_sources` 没选中，导致回答不完整。
- 最值得优化的 3 个方向：
  1. 资料概览 fallback。
  2. Chat 来源选择一致性。
  3. 无 LLM 模式答案质量。
