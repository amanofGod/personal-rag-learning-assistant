# 个人学习助手 RAG

这是一个面向个人学习资料的 RAG 问答项目。用户可以导入 `.txt` / `.md` / `.docx` / `.pptx` 学习资料，系统会切片、向量化、检索相关片段，并基于资料生成回答和引用来源。

## 当前版本

V2：后端 RAG 问答 + 前端学习工作台。

已实现：

- 导入 `学习的知识.txt`
- 上传 `.txt` / `.md` / `.docx` / `.pptx`
- 批量导入 D 盘文件夹内的学习资料
- 文档 MD5 去重
- 文档解析 metadata：章节标题、PPT 幻灯片编号、元素类型
- 文本清洗与 chunk 切片
- 按标题/段落优先的结构化 chunk 切片
- 调用大模型生成 `document_profile`：摘要、核心知识点、关键词、学习点、可能考试点
- 本地向量检索 + 关键词混合检索
- 最低相关度过滤，避免明显无关资料硬匹配
- 一个学习助手入口，后台自动路由到资料概览、RAG、普通回答或澄清问题
- `/api/search` 检索调试
- `/api/chat` 问答接口
- 回答引用来源
- 静态前端工作台

没有配置大模型 API key 时，系统会返回检索依据式回答，保证项目可以本地演示。配置 OpenAI-compatible API 后，`/api/chat` 会调用大模型生成自然语言回答。

## 运行

```powershell
cd D:\kf\xiangmu
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

打开：

```text
http://127.0.0.1:8000
```

接口文档：

```text
http://127.0.0.1:8000/docs
```

## 配置大模型

有两种方式。

### 方式一：网页里临时填写

打开首页，点击右上角“模型设置”，填写：

```text
供应商
Base URL
Model
API Key
```

这个配置只保存在当前浏览器会话里，不写入 `.env`、数据库或项目文件。适合本地演示和调试。

### 方式二：项目环境变量

复制 `.env.example` 为 `.env`，然后填入自己的密钥。

```text
LLM_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=your-api-key-here
LLM_MODEL=gpt-4o-mini
```

不要把真实 `.env` 或 API key 发给别人，也不要提交到公开仓库。

## 核心流程

```text
学习资料
  -> 文档去重
  -> 文档元素解析
  -> 保留标题/幻灯片等 metadata
  -> 结构化 chunk 切片
  -> embedding
  -> 同时生成 document_profile（需要大模型 API）
  -> 用户提问
  -> 后台自动路由
  -> document_profile / 混合检索 / 普通回答 / 澄清问题
  -> 生成回答
  -> 返回引用来源
```

## 检索调试

开启“显示右侧检索调试面板”后，检索结果会展示：

```text
final_score
vector_score
keyword_score
matched_terms
来源 metadata
```

这可以用来判断一次 RAG 问答到底是“检索没搜到”，还是“模型生成没答好”。

## 学习助手自动路由

用户界面只保留一个“学习助手”。后台会自动判断问题应该走哪条路径：

```text
文档整体问题    -> document_profile
文档细节问题    -> RAG 检索
上下文追问      -> 先改写成完整问题，再继续路由
资料可推导问题  -> RAG + 推理说明
资料外通用问题  -> 普通回答，并标注未基于资料
不明确问题      -> 先问澄清
```

导入资料时，系统会先建立 RAG 索引；如果配置了 OpenAI-compatible 大模型 API，还会生成 `document_profile`：

```text
title
summary
outline
core_points
keywords
study_points
possible_exam_points
```

`possible_exam_points` 是系统根据资料推测的学习/考试关注点，不代表老师明确划重点。没有配置模型或生成失败时，文档仍会导入成功，资料概览状态会显示为“待生成”或“生成失败”。

每次回答的“处理过程”里会显示：

```text
route
profile_used
route_reason
retrieval_action
grounding_type
policy_action
```

用于说明本次问题走的是资料概览、RAG 检索、普通回答，还是澄清问题。

## 轻量 Agentic RAG

后端加入了轻量 Agent 决策层，不引入复杂框架，主要由五部分组成：

```text
router      判断问题类型
rewriter    根据最近对话改写上下文追问
grounding   判断资料支撑程度
policy      选择回答策略
controller  串联 profile、路由、改写、检索、支撑判断和策略
```

资料支撑类型：

```text
rag_direct    资料直接支持
rag_inferred  基于资料概念可推导
weak_context  资料弱相关
unsupported   资料不支持
```

处理过程里会显示：

```text
route
profile_used
grounding_type
evidence_quality
policy_action
route_reason
grounding_reason
retrieval_action
original_query
rewritten_query
rewrite_reason
```

这用于解决两个问题：

- 资料没有原句但可推导时，不要死板拒答。
- 资料无关时，不要硬凑成基于资料的答案。
- 用户追问“这个为什么要引入”时，如果上一轮明确在聊 RIP/OSPF 或 TCP/UDP，就先改写成完整问题再检索；如果上下文不明确，就先问清楚，不乱猜。

可以这样验证上下文追问：

```text
RIP 和 OSPF 为什么要互相引入？
这个为什么要引入？
```

第二问的处理过程里应显示 `retrieval_action = rewrite_and_search`，`rewritten_query = RIP 和 OSPF 为什么需要双向路由引入？`。

如果直接问：

```text
这个为什么要引入？
```

系统应走 `clarify` 路由，先问“这个”指的是什么，而不是随便拿一段资料回答。

## 主要接口

```text
GET  /api/health
GET  /api/documents
POST /api/documents/ingest
POST /api/documents/ingest-local
POST /api/documents/ingest-folder
POST /api/search
POST /api/chat
```

## 导入考试复习资料

首页左侧有“批量导入文件夹”。可以填入：

```text
D:\good job\大三下\网络测试与评价\小课复习\小课复习
```

点击“导入文件夹”后，系统会递归读取其中的 `.txt`、`.md`、`.docx`、`.pptx` 文件。`~$` 开头的 Office 临时文件会跳过，不会修改原始资料。

导入后可以这样验证：

```text
网络测试与评价有哪些常见复习重点？
RIP 和 OSPF 的区别是什么？
路由引入一般解决什么问题？
```

## 下一步

- 支持 PDF 和旧版 `.doc` / `.ppt`
- 增加问答历史
- 增加更强的 embedding 模型
- 用 Docker Compose 接 MongoDB / Elasticsearch
- 增加 API Token 鉴权
