<div align="center">

# Personal Learning RAG Assistant

**面向个人学习资料的本地优先 RAG 问答系统**

导入自己的文档，获得基于资料的回答、可追溯引用与完整检索过程。

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)
![Frontend](https://img.shields.io/badge/Frontend-Vanilla%20JS-F7DF1E?logo=javascript&logoColor=111)
![Storage](https://img.shields.io/badge/Storage-SQLite-003B57?logo=sqlite&logoColor=white)
![Mode](https://img.shields.io/badge/Mode-Local--first-2E7D32)

</div>

## 项目简介

Personal Learning RAG Assistant 是一个面向个人学习场景的轻量 RAG 项目。它可以导入学习资料，保留章节、列表和表格等结构信息，通过混合检索找到相关证据，再生成尽量忠于资料的回答。

项目不只返回答案，还会展示引用位置、原文片段和检索 trace，帮助判断问题究竟出在“没有检索到”，还是“模型没有答好”。即使没有配置大模型 API，也可以使用本地 hash embedding 和检索依据式回答运行完整流程。

## 功能亮点

- **结构化文档解析**：支持 `.txt`、`.docx`，识别标题、正文、编号列表和表格行。
- **混合检索**：组合向量相似度、关键词匹配和结构分数。
- **轻量 Agentic RAG**：通过 router、rewriter、grounding、policy、controller 组织问答决策。
- **多轮上下文追问**：将“那它有哪些类型？”改写成完整检索问题，并继承相关文档范围。
- **资料支撑判断**：区分直接支持、可推导、弱相关和不支持，减少强行引用。
- **可追溯引用**：回答返回文件名、章节、片段编号、来源位置和原文片段。
- **检索调试面板**：展示 route、rewritten query、匹配分数、命中词和 used sources。
- **文档管理**：支持批量导入、MD5 去重、重复文档检查、重新构建索引和资料概览生成。
- **资料概览 fallback**：`document_profile` 未就绪时，改用检索片段 + LLM 或本地模板生成临时概览。
- **无 API 降级运行**：未配置外部模型时仍可完成导入、检索和本地回答。

## 为什么不只是一个聊天壳

这个项目把一次学习问答拆成了可观察的决策链：

```mermaid
flowchart LR
    A[导入学习资料] --> B[结构化解析]
    B --> C[Chunk + Metadata]
    C --> D[Embedding 与索引]
    Q[用户问题] --> E[路由与追问改写]
    E --> F[混合检索]
    D --> F
    F --> G[资料支撑判断]
    G --> H[回答策略]
    H --> I[LLM 或本地降级回答]
    I --> J[答案 + 引用 + Trace]
```

核心设计目标：

1. 资料支持时，回答必须带可核对的来源。
2. 资料不足时，明确说明边界，不把邻近内容硬拼成答案。
3. 上下文追问先改写成完整问题，再进入检索链路。
4. 检索结果和最终引用分开保留，方便调试来源筛选。

## 技术栈

| 层级 | 技术 |
|---|---|
| API | FastAPI、Pydantic |
| 文档解析 | Python 标准库、OOXML 解析 |
| 检索 | 本地 hash embedding / DashScope embedding、关键词检索、余弦相似度 |
| 模型调用 | OpenAI-compatible Chat Completions API |
| 存储 | SQLite、JSON document profiles |
| 前端 | HTML、CSS、Vanilla JavaScript |

## 快速开始

### 1. 克隆项目

```powershell
git clone https://github.com/amanofGod/personal-rag-learning-assistant.git
cd personal-rag-learning-assistant
```

### 2. 创建虚拟环境

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

如果要运行测试和开发检查：

```powershell
python -m pip install -r requirements-dev.txt
```

### 3. 启动服务

```powershell
python -m uvicorn app.main:app --reload
```

打开：

- 应用界面：<http://127.0.0.1:8000/>
- API 文档：<http://127.0.0.1:8000/docs>
- 健康检查：<http://127.0.0.1:8000/api/health>

首次启动会自动创建本地 `data/` 目录和 SQLite 数据库。它们已被 `.gitignore` 排除，不会提交到仓库。

## Docker 本地演示

Docker 入口用于本地演示和面试复现，不是生产部署方案。

```powershell
docker build -t personal-rag-learning-assistant .
docker run --rm -p 8000:8000 personal-rag-learning-assistant
```

验证：

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
```

如果只在本地个人电脑演示，也可以显式传入本地 `.env`：

```powershell
docker run --rm -p 8000:8000 --env-file .env personal-rag-learning-assistant
```

`.dockerignore` 已排除 `.env`、`data/`、`.venv/`、缓存、前端依赖和个人资料，避免把密钥、数据库或上传文件打进镜像。

## 模型与 Embedding 配置

不配置任何 API key 时，系统自动使用本地 hash embedding，并返回检索依据式回答。

需要自然语言生成或更强 embedding 时，复制环境变量示例：

```powershell
Copy-Item .env.example .env
```

`.env` 示例：

```dotenv
LLM_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=your-api-key-here
LLM_MODEL=gpt-4o-mini

EMBEDDING_PROVIDER=dashscope
EMBEDDING_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
EMBEDDING_MODEL=text-embedding-v4
EMBEDDING_DIMENSIONS=1024
DASHSCOPE_API_KEY=your-dashscope-api-key-here
```

也可以在网页的“模型设置”中临时填写 OpenAI-compatible 配置。浏览器配置不会写入项目文件。

> [!IMPORTANT]
> 不要提交 `.env`、API key、数据库、上传资料或索引文件。项目默认已通过 `.gitignore` 排除这些内容。
> 浏览器持久保存 API Key 只适合本地个人电脑使用，不建议把这种模式部署到公网。若要公网部署，应关闭或改造前端 `localStorage` 持久保存 API Key 的能力，改用服务端安全配置和访问控制。

## 使用流程

1. 上传 `.txt` 或 `.docx` 学习资料，或者扫描并批量导入本地文件夹。
2. 等待文档完成解析、切片和索引。
3. 在同一个学习助手入口提问，无需手动选择回答模式。
4. 查看回答下方的来源位置和原文片段。
5. 需要排查效果时，打开右侧处理过程与检索调试信息。

示例问题：

```text
这份资料主要讲了什么？
NAT 有什么作用？
那它有哪些常见类型？
RIP 和 OSPF 有什么区别？
这个为什么需要路由引入？
```

## 自动路由与回答策略

```text
资料整体问题    -> document_profile
资料细节问题    -> RAG 检索
上下文追问      -> 改写为完整问题后检索
资料可推导问题  -> RAG + 推理边界说明
资料外问题      -> 普通回答，并标注未基于资料
歧义问题        -> 先向用户澄清
```

Grounding 类型：

| 类型 | 含义 |
|---|---|
| `rag_direct` | 资料直接支持答案 |
| `rag_inferred` | 可以依据资料进行有限推导 |
| `weak_context` | 只有弱相关证据 |
| `unsupported` | 资料不支持该问题 |

## 主要 API

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/health` | 健康检查 |
| `GET` | `/api/documents` | 文档列表 |
| `POST` | `/api/documents/ingest` | 上传并导入文档 |
| `POST` | `/api/documents/scan-folder` | 扫描本地文件夹 |
| `POST` | `/api/documents/import-batch` | 创建批量导入任务 |
| `POST` | `/api/documents/{id}/reindex` | 重新解析并构建索引 |
| `POST` | `/api/search` | 独立检索调试 |
| `POST` | `/api/chat` | 学习助手问答 |

完整请求模型和返回字段请查看 FastAPI 自动文档：<http://127.0.0.1:8000/docs>。

## 开发脚本

```powershell
.\scripts\run_dev.ps1
.\scripts\run_tests.ps1
.\scripts\check_project.ps1
.\.venv\Scripts\python.exe scripts\run_eval.py --cases tests\eval_cases.json --output docs\agents\reports\latest-rag-eval.md
```

脚本作用：

| 脚本 | 说明 |
|---|---|
| `scripts/run_dev.ps1` | 启动 FastAPI 开发服务 |
| `scripts/run_tests.ps1` | 运行后端测试 |
| `scripts/check_project.ps1` | 执行乱码扫描、后端测试、前端 JS 语法检查和 Git 状态检查 |
| `scripts/run_eval.py` | 运行本地隔离 RAG 评测并生成 Markdown/raw JSON 报告 |

## RAG 评测

项目内置一个展示级评测集：

- `tests/eval_cases.json`：评测问题和预期 schema
- `tests/fixtures/rag_eval_material.txt`：评测资料夹具
- `scripts/run_eval.py`：隔离运行评测并生成报告

运行：

```powershell
.\.venv\Scripts\python.exe scripts\run_eval.py --cases tests\eval_cases.json --output docs\agents\reports\latest-rag-eval.md
```

输出：

```text
docs/agents/reports/latest-rag-eval.md
docs/agents/reports/latest-rag-eval.raw.json
```

评测默认使用本地 hash embedding，不读取 `.env` 密钥值，不依赖真实外部 LLM 或 embedding 服务。报告包含 5 个总指标：

| 指标 | 含义 |
|---|---|
| 检索命中率 | 需要基于资料回答的问题是否返回了来源 |
| 引用正确率 | sources 是否命中预期章节或资料片段 |
| 资料外问题拒答率 | 资料外问题是否没有伪造知识库引用 |
| 追问改写成功率 | 多轮追问是否改写到预期主题 |
| 总通过率 | 每题综合判定通过比例 |

逐题详情会保留问题原文、系统回答摘要、完整回答、sources、trace、判定结果、失败原因和下一步建议。

## 验证情况

最近一次完整验证：

```text
pytest: 120 passed
frontend syntax check: passed
```

覆盖能力包括：

- 文档上传、解析、切片、索引和批量导入
- RAG 问答、来源引用、检索 trace
- 上下文追问改写和文档范围继承
- 资料边界判断与普通聊天降级
- `document_profile` 概览和 profile 未就绪 fallback
- 上传路径安全、文件大小限制和测试隔离

## 项目结构

```text
personal-rag-learning-assistant/
├── README.md
├── Dockerfile
├── requirements.txt
├── requirements-dev.txt
├── .env.example
├── .gitignore
├── .dockerignore
├── app/
│   ├── agent/          # 路由、改写、支撑判断与回答策略
│   ├── chat/           # 模型调用、提示词与回答生成
│   ├── core/           # 配置与项目路径
│   ├── documents/      # 文档解析、切片、导入与资料概览
│   ├── retrieval/      # Embedding 与混合检索
│   ├── storage/        # SQLite 数据访问
│   └── main.py         # FastAPI 接口与主问答流程
├── frontend/
│   ├── src/
│   │   ├── app.js
│   │   └── styles.css
│   └── index.html
├── scripts/            # 本地开发和验证脚本
│   ├── run_eval.py
│   ├── run_dev.ps1
│   ├── run_tests.ps1
│   └── check_project.ps1
├── tests/              # 自动化回归测试与 RAG 评测集
│   ├── eval_cases.json
│   └── fixtures/
└── docs/               # 评测报告、版本任务单和协作记录
```

## 数据与隐私

- 上传文件、索引、数据库和 document profiles 默认保存在本地 `data/`。
- 项目不会把真实 API key 写入仓库。
- 只有在配置外部 LLM 或 embedding 服务时，相关请求才会发送给对应服务商。
- 从外部文件夹批量导入时，系统只读取支持的文件，不修改原始资料。

## 当前边界

- 当前正式支持 `.txt` 和 `.docx`；PDF、Markdown、PPTX 尚未支持。
- 对话状态保存在当前进程内，服务重启后不会保留。
- 内置规则适合个人学习和本地演示，不等同于生产级多租户服务。
- 未内置用户鉴权、任务队列和分布式向量数据库。

## Roadmap

- [ ] 支持 PDF、Markdown 和 PPTX
- [ ] 持久化问答历史与会话状态
- [ ] 引入可选 reranker
- [ ] 领域关键词和路由规则配置化
- [ ] 增加 API 鉴权与多用户隔离
- [ ] 增加 Docker Compose 部署方案
- [ ] 增加 CI/CD 自动测试
- [ ] 拆分前后端模块边界
- [ ] 扩展自动化 RAG 评测集

## 适合谁

- 希望把课程资料、复习笔记变成可问答知识库的学习者
- 想理解完整 RAG 数据流，而不只调用一个聊天接口的开发者
- 需要观察检索、来源筛选和回答策略的 RAG 初学者

---

如果这个项目对你有帮助，可以点一个 Star。更重要的是：拿自己的资料跑一遍，然后从 trace 里看看系统为什么这样回答。
