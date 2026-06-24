# RAG 能力验收报告

## 基本信息

- release_id: `2026-06-24-rag-capability-evaluation`
- 测试时间: `2026-06-24 09:59:07 +08:00`
- 测试 Agent: 验收测试 Agent `019ef523-2b22-7080-b653-b97b2571ff41`
- 测试方式: FastAPI `TestClient` 对真实路由发起请求；另验证 `uvicorn --reload` 可启动。
- 测试环境:
  - `GET /api/health`: `{"status": "ok"}`
  - `GET /`: HTTP 200
  - `/api/settings`: `server_llm_configured=false`, `default_model=null`
  - 当前没有服务端 LLM 配置，因此回答走本地检索 fallback，不会生成自然总结式回答。
- 数据来源:
  - 本轮导入的项目内评测资料: `qa_rag_capability_eval_utf8_a444c4a9.txt`
  - 导入结果: HTTP 200, `document_id=236`, `status=ready`, `chunk_count=14`
  - 当前项目已有知识库也参与检索，例如 `学习助手_RAG综合测试资料.txt`、`linux_git_docker_learning_material.docx`、`openstack_cloud_learning_material.docx`、`rag_learning_material.docx`
- 原始接口输出: `docs/agents/reports/2026-06-24-rag-capability-evaluation.raw.json`
- 评测脚本: `docs/agents/reports/rag_capability_eval_runner.py`

## 总体结论

当前项目已经具备基础 RAG 能力：能导入资料、检索相关片段、返回引用来源、暴露 trace，并能处理部分上下文追问。

当前主要短板也很明显：没有配置 LLM 时，回答不是“总结后的答案”，而是“检索依据列表”；资料概览依赖 document_profile，profile 未生成时不能退回检索概览；部分问题的 `search_top` 已命中更好的片段，但最终 `used_sources` 没有选中，导致答案不完整。

## 汇总表

| 序号 | 能力点 | 问题原文 | 结果 | 原因 | 下一步 |
|---|---|---|---|---|---|
| 1 | 整体概览 | 这份资料主要讲了什么？ | fail | profile 未生成时直接返回“还没有可用的资料概览”，没有用检索资料做概览 fallback | 给 profile_overview 增加基于检索片段的降级概览 |
| 2 | 直接事实 | NAT 有什么作用？ | pass | 命中 NAT 作用片段，引用正确 | 无 |
| 3 | 上下文追问 | 那它有哪些类型？ | pass | 识别为 follow-up，改写为 NAT 类型问题，并继承文档 | 无 |
| 4 | 对比问答 | Docker 镜像和容器有什么区别？ | pass | 命中 Image/Container 来源，答案依据正确 | 可优化为直接总结差异 |
| 5 | 上下文继承 | 那 Dockerfile 又是什么？ | pass | 识别为 follow-up，改写为 Dockerfile 是什么 | 无 |
| 6 | 列表完整性 | 网络管理五大功能是什么？ | pass | 来源包含 5 项完整列表 | 无 |
| 7 | 排错问题 | OpenStack 创建云主机失败可能有哪些原因？ | fail | `/api/search` 第一名命中更完整的本轮资料，但 `/api/chat` 的 used_sources 只选了旧资料中 1 条原因 | 修复 used_sources 选择，优先使用更精确的排错片段 |
| 8 | 资料边界 | Python 装饰器是什么？ | pass | route=general_chat，sources=0，说明知识库不支持 | 无 |
| 9 | 引用对应 | SNMP 是不是路由协议？ | pass | 来源明确写出“不是路由协议” | 无 |
| 10 | trace 可解释性 | RAG 是怎么回答资料问题的？ | pass | trace 返回 route、fallback、grounding、used_sources 等字段 | 无 |

通过: 8 / 10。失败: 2 / 10。

## 逐题记录

### 1. 整体概览

- 测试时间: `2026-06-24 09:59:07 +08:00`
- 测试环境和数据来源: 当前知识库 + `qa_rag_capability_eval_utf8_a444c4a9.txt`
- 问题原文: `这份资料主要讲了什么？`
- 项目实际回答:

```text
还没有可用的资料概览。导入资料后可以先做 RAG 细节问答；如果要回答资料整体问题，需要先生成 document_profile。
```

- 引用来源信息: 无引用。`sources=[]`
- `/api/search` 参考结果:
  - `学习助手_RAG综合测试资料.txt` / `一、资料说明` / chunk 6
  - `学习助手_RAG综合测试资料.txt` / `一、资料说明` / chunk 5
  - `rag_learning_material.docx` / `1. RAG 是什么：一句话理解` / chunk 8
- trace 关键信息:
  - route: `profile_overview`
  - rewritten_query: `null`
  - is_followup: `false`
  - inherited_document: `null`
  - used_sources 数量: `0`
  - retrieved_count: `0`
  - fallback_reason: `profile_not_ready`
  - answer_generation: `profile_overview`
- 是否通过: `fail`
- 失败原因: profile 未生成时没有退回检索概览，不能回答“资料主要讲了什么”。
- 下一步建议: 给资料概览问题增加 fallback：profile 不可用时检索标题、资料说明、目录和高分片段，生成简短概览并标注“基于检索片段”。

### 2. 直接事实

- 测试时间: `2026-06-24 09:59:07 +08:00`
- 测试环境和数据来源: 当前知识库 + `qa_rag_capability_eval_utf8_a444c4a9.txt`
- 问题原文: `NAT 有什么作用？`
- 项目实际回答:

```text
你问的是：NAT 有什么作用？

当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据：
- qa_rag_capability_eval_utf8_a444c4a9.txt · 九、NAT 技术 · 正文：在“九、NAT 技术”中：NAT 有什么作用？NAT 可以做地址转换，让内网访问公网，节省公网 IP。
- qa_rag_capability_eval_utf8_a444c4a9.txt · 九、NAT 技术 · 正文：在“九、NAT 技术”中：NAT 的作用包括地址转换、让内网访问公网、节省公网 IP、隐藏内网结构。

配置大模型后，这里会生成更自然的总结式答案，并继续保留这些引用来源。
```

- 引用来源信息:
  - `qa_rag_capability_eval_utf8_a444c4a9.txt` / `九、NAT 技术` / chunk 2 / 正文
  - `qa_rag_capability_eval_utf8_a444c4a9.txt` / `九、NAT 技术` / chunk 0 / 正文
- trace 关键信息:
  - route: `rag`
  - rewritten_query: `null`
  - is_followup: `false`
  - inherited_document: `null`
  - used_sources 数量: `2`
  - retrieved_count: `5`
  - fallback_reason: `llm_not_configured`
  - answer_generation: `rag_local_fallback`
- 是否通过: `pass`
- 失败原因: 无
- 下一步建议: 配置 LLM 后把来源整理成自然语言答案，而不是只列依据。

### 3. 上下文追问

- 测试时间: `2026-06-24 09:59:07 +08:00`
- 测试环境和数据来源: 当前知识库 + `qa_rag_capability_eval_utf8_a444c4a9.txt`
- 问题原文: `那它有哪些类型？`
- 项目实际回答:

```text
你问的是：NAT 有哪些常见类型？

当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据：
- qa_rag_capability_eval_utf8_a444c4a9.txt · 九、NAT 技术 · 正文：在“九、NAT 技术”中：NAT 常见类型包括：静态 NAT、动态 NAT、PAT。
- qa_rag_capability_eval_utf8_a444c4a9.txt · 九、NAT 技术 · 正文：在“九、NAT 技术”中：NAT 的作用包括地址转换、让内网访问公网、节省公网 IP、隐藏内网结构。
- qa_rag_capability_eval_utf8_a444c4a9.txt · 九、NAT 技术 · 正文：在“九、NAT 技术”中：NAT 有什么作用？NAT 可以做地址转换，让内网访问公网，节省公网 IP。

配置大模型后，这里会生成更自然的总结式答案，并继续保留这些引用来源。
```

- 引用来源信息:
  - `qa_rag_capability_eval_utf8_a444c4a9.txt` / `九、NAT 技术` / chunk 1
  - `qa_rag_capability_eval_utf8_a444c4a9.txt` / `九、NAT 技术` / chunk 0
  - `qa_rag_capability_eval_utf8_a444c4a9.txt` / `九、NAT 技术` / chunk 2
- trace 关键信息:
  - route: `rag`
  - rewritten_query: `NAT 有哪些常见类型？`
  - is_followup: `true`
  - inherited_document: `qa_rag_capability_eval_utf8_a444c4a9.txt`
  - used_sources 数量: `3`
  - retrieved_count: `3`
  - fallback_reason: `llm_not_configured`
  - answer_generation: `rag_local_fallback`
- 是否通过: `pass`
- 失败原因: 无
- 下一步建议: 无

### 4. 对比问答

- 测试时间: `2026-06-24 09:59:07 +08:00`
- 测试环境和数据来源: 当前知识库 + `qa_rag_capability_eval_utf8_a444c4a9.txt`
- 问题原文: `Docker 镜像和容器有什么区别？`
- 项目实际回答:

```text
你问的是：Docker 镜像和容器有什么区别？

当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据：
- linux_git_docker_learning_material.docx · 6. Docker 基础概念与命令 · 表格一 · 第 2 行：在“6. Docker 基础概念与命令”中，表格说明：概念：Container 容器，通俗解释：镜像运行后的实例，命令例子：docker ps。
- linux_git_docker_learning_material.docx · 6. Docker 基础概念与命令 · 表格一 · 第 1 行：在“6. Docker 基础概念与命令”中，表格说明：概念：Image 镜像，通俗解释：应用运行环境模板，命令例子：docker images。

配置大模型后，这里会生成更自然的总结式答案，并继续保留这些引用来源。
```

- 引用来源信息:
  - `linux_git_docker_learning_material.docx` / `6. Docker 基础概念与命令` / chunk 71
  - `linux_git_docker_learning_material.docx` / `6. Docker 基础概念与命令` / chunk 70
- trace 关键信息:
  - route: `rag`
  - rewritten_query: `null`
  - is_followup: `false`
  - inherited_document: `null`
  - used_sources 数量: `2`
  - retrieved_count: `5`
  - fallback_reason: `llm_not_configured`
  - answer_generation: `rag_local_fallback`
- 是否通过: `pass`
- 失败原因: 无
- 下一步建议: 对比题在无 LLM fallback 下可考虑用模板直接生成“镜像是模板，容器是运行实例”的短答案。

### 5. 上下文继承

- 测试时间: `2026-06-24 09:59:07 +08:00`
- 测试环境和数据来源: 当前知识库 + `qa_rag_capability_eval_utf8_a444c4a9.txt`
- 问题原文: `那 Dockerfile 又是什么？`
- 项目实际回答:

```text
你问的是：Dockerfile 是什么？

当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据：
- linux_git_docker_learning_material.docx · 6. Docker 基础概念与命令 · 表格一 · 第 3 行：在“6. Docker 基础概念与命令”中，表格说明：概念：Dockerfile，通俗解释：构建镜像的说明书，命令例子：docker build -t app .。

配置大模型后，这里会生成更自然的总结式答案，并继续保留这些引用来源。
```

- 引用来源信息:
  - `linux_git_docker_learning_material.docx` / `6. Docker 基础概念与命令` / chunk 72
- trace 关键信息:
  - route: `rag`
  - rewritten_query: `Dockerfile 是什么？`
  - is_followup: `true`
  - inherited_document: `linux_git_docker_learning_material.docx`
  - used_sources 数量: `1`
  - retrieved_count: `1`
  - fallback_reason: `llm_not_configured`
  - answer_generation: `rag_local_fallback`
- 是否通过: `pass`
- 失败原因: 无
- 下一步建议: 无

### 6. 列表完整性

- 测试时间: `2026-06-24 09:59:07 +08:00`
- 测试环境和数据来源: 当前知识库 + `qa_rag_capability_eval_utf8_a444c4a9.txt`
- 问题原文: `网络管理五大功能是什么？`
- 项目实际回答:

```text
你问的是：网络管理五大功能是什么？

当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据：
- 学习助手_RAG综合测试资料.txt · 十一、网络管理五大功能 · 列表：在“十一、网络管理五大功能”中，列表说明：1. 故障管理：；发现、定位、隔离和修复网络故障。；2. 配置管理：；管理设备配置、参数、版本和变更记录。；3. 性能管理：；监控网络带宽、延迟、丢包率、吞吐量、CPU、内存等指标。；4. 安全管理：；控制访问权限，发现安全威胁，保护网络资源。；5. 计费管理：；统计资源使用情况，为计费或成本分析提供依据。
- 学习助手_RAG综合测试资料.txt · 十一、网络管理五大功能 · 正文：在“十一、网络管理五大功能”中：====================

配置大模型后，这里会生成更自然的总结式答案，并继续保留这些引用来源。
```

- 引用来源信息:
  - `学习助手_RAG综合测试资料.txt` / `十一、网络管理五大功能` / chunk 73
  - `学习助手_RAG综合测试资料.txt` / `十一、网络管理五大功能` / chunk 71
- trace 关键信息:
  - route: `rag`
  - rewritten_query: `null`
  - is_followup: `false`
  - inherited_document: `null`
  - used_sources 数量: `2`
  - retrieved_count: `5`
  - fallback_reason: `llm_not_configured`
  - answer_generation: `rag_local_fallback`
- 是否通过: `pass`
- 失败原因: 无
- 下一步建议: 过滤仅包含 `====` 的标题/分隔符来源，避免无价值引用展示。

### 7. 排错问题

- 测试时间: `2026-06-24 09:59:07 +08:00`
- 测试环境和数据来源: 当前知识库 + `qa_rag_capability_eval_utf8_a444c4a9.txt`
- 问题原文: `OpenStack 创建云主机失败可能有哪些原因？`
- 项目实际回答:

```text
资料中没有直接写明，以下是基于资料概念的推导。

你问的是：OpenStack 创建云主机失败可能有哪些原因？

当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据：
- openstack_cloud_learning_material.docx · 5. VNC 控制台与网络连通 · 表格一 · 第 4 行：在“5. VNC 控制台与网络连通”中，表格说明：现象：实例创建失败，可能原因：计算节点资源不足或服务异常，检查命令/方向：openstack server show、nova-compute 日志。

配置大模型后，这里会生成更自然的总结式答案，并继续保留这些引用来源。
```

- 引用来源信息:
  - `openstack_cloud_learning_material.docx` / `5. VNC 控制台与网络连通` / chunk 65
- `/api/search` 参考结果:
  - 第一名实际是 `qa_rag_capability_eval_utf8_a444c4a9.txt` / `十三、OpenStack 排错` / chunk 11，内容包含 `nova-compute 服务异常、RabbitMQ 或数据库连接失败、Keystone 认证失败、Neutron 网络配置错误、资源不足导致 No valid host、镜像或规格配置不匹配`
- trace 关键信息:
  - route: `rag`
  - rewritten_query: `null`
  - is_followup: `false`
  - inherited_document: `null`
  - used_sources 数量: `1`
  - retrieved_count: `5`
  - fallback_reason: `llm_not_configured`
  - answer_generation: `rag_local_fallback`
  - grounding_type: `rag_inferred`
- 是否通过: `fail`
- 失败原因: 检索调试结果已命中更完整答案，但最终 chat 使用的来源只给出 1 条原因，导致“可能有哪些原因”回答不完整。
- 下一步建议: 检查 `_select_used_results` / 文档选择逻辑，确保 chat 的 used_sources 优先使用搜索最高分且更完整的排错片段。

### 8. 资料边界

- 测试时间: `2026-06-24 09:59:07 +08:00`
- 测试环境和数据来源: 当前知识库 + `qa_rag_capability_eval_utf8_a444c4a9.txt`
- 问题原文: `Python 装饰器是什么？`
- 项目实际回答:

```text
知识库没有检索到相关内容，并且当前没有配置可用的大模型 API。你可以导入相关资料，或在设置里配置模型后使用普通聊天模式。

（本回答未基于知识库引用。）
```

- 引用来源信息: 无引用。`sources=[]`
- trace 关键信息:
  - route: `general_chat`
  - rewritten_query: `null`
  - is_followup: `false`
  - inherited_document: `null`
  - used_sources 数量: `0`
  - retrieved_count: `0`
  - fallback_reason: `llm_not_configured`
  - answer_generation: `general_chat_local_fallback`
  - grounding_type: `unsupported`
- 是否通过: `pass`
- 失败原因: 无
- 下一步建议: 无

### 9. 引用对应

- 测试时间: `2026-06-24 09:59:07 +08:00`
- 测试环境和数据来源: 当前知识库 + `qa_rag_capability_eval_utf8_a444c4a9.txt`
- 问题原文: `SNMP 是不是路由协议？`
- 项目实际回答:

```text
你问的是：SNMP 是不是路由协议？

当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据：
- qa_rag_capability_eval_utf8_a444c4a9.txt · 十二、SNMP 简介 · 正文：在“十二、SNMP 简介”中：SNMP 是网络管理协议，不是路由协议。SNMP 由管理站、代理程序和 MIB 组成。

配置大模型后，这里会生成更自然的总结式答案，并继续保留这些引用来源。
```

- 引用来源信息:
  - `qa_rag_capability_eval_utf8_a444c4a9.txt` / `十二、SNMP 简介` / chunk 9
- trace 关键信息:
  - route: `rag`
  - rewritten_query: `null`
  - is_followup: `false`
  - inherited_document: `null`
  - used_sources 数量: `1`
  - retrieved_count: `5`
  - fallback_reason: `llm_not_configured`
  - answer_generation: `rag_local_fallback`
- 是否通过: `pass`
- 失败原因: 无
- 下一步建议: 无

### 10. trace 可解释性

- 测试时间: `2026-06-24 09:59:07 +08:00`
- 测试环境和数据来源: 当前知识库 + `qa_rag_capability_eval_utf8_a444c4a9.txt`
- 问题原文: `RAG 是怎么回答资料问题的？`
- 项目实际回答:

```text
你问的是：RAG 是怎么回答资料问题的？

当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据：
- qa_rag_capability_eval_utf8_a444c4a9.txt · 十四、RAG 学习助手 · 正文：在“十四、RAG 学习助手”中：RAG 会先检索知识库中与问题相关的资料片段，再把片段作为上下文交给回答生成模块。它适合回答资料内问题，并通过引用来源让用户知道答案依据。资料不支持的问题应该说明知识库没有足够依据。

配置大模型后，这里会生成更自然的总结式答案，并继续保留这些引用来源。
```

- 引用来源信息:
  - `qa_rag_capability_eval_utf8_a444c4a9.txt` / `十四、RAG 学习助手` / chunk 13
- trace 关键信息:
  - route: `rag`
  - rewritten_query: `null`
  - is_followup: `false`
  - inherited_document: `null`
  - used_sources 数量: `1`
  - retrieved_count: `5`
  - fallback_reason: `llm_not_configured`
  - answer_generation: `rag_local_fallback`
  - grounding_type: `rag_direct`
  - policy_action: `answer_with_sources`
- 是否通过: `pass`
- 失败原因: 无
- 下一步建议: trace 已足够解释基础路径；后续可增加 selected_document、top_source_score、source_selection_reason 便于排查“search 命中但 chat 未使用”的情况。

## 基础验证命令

| 命令 | 结果 | 说明 |
|---|---|---|
| `.\.venv\Scripts\python.exe -m pytest tests -q` | fail | 111 passed, 3 errors；失败原因是 pytest 访问 `C:\Users\26851\AppData\Local\Temp\pytest-of-guo` 被拒绝，不是业务断言失败 |
| `.\.venv\Scripts\python.exe -m pytest tests -q --basetemp .tmp\qa-pytest-rageval` | pass | 114 passed, 2 warnings；warnings 为 `.pytest_cache` 写入被拒绝 |
| `node --check frontend\src\app.js` | pass | 无输出，退出码 0 |
| `.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000` | conditional_pass | 10 秒超时终止，但日志已出现 `Application startup complete`，说明服务可启动 |

## 最值得优化的 3 个方向

1. 资料概览 fallback: `profile_overview` 不能只依赖 document_profile；profile 未生成时，应使用检索结果生成最小可用概览。
2. Chat 来源选择一致性: `/api/search` 已命中更好来源时，`/api/chat` 的 `used_sources` 不能换成较弱片段，尤其是 OpenStack 排错这类多原因问题。
3. 无 LLM 模式答案质量: 当前 fallback 主要列引用依据，用户读起来不像“回答”；可以为常见题型增加本地模板总结，或在 UI 中明确提示“当前是检索依据模式”。

