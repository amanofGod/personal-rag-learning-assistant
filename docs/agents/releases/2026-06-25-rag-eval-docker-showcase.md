# 版本任务单

## release_id

2026-06-25-rag-eval-docker-showcase

## 版本目标

- 增强 GitHub / 面试展示可信度：补齐 RAG 评测集、可复现评测脚本、Docker 本地演示入口和 README 展示说明。
- 修复 `app/chat/service.py` 中重复定义的 `_build_rag_system_prompt`，保留当前实际生效行为。
- 本轮只做展示可信度增强，不拆 `app/main.py`，不做 reranker，不拆前端，不做生产部署。

## 本次范围

### 1. 展示级 RAG 评测

- 新增 `tests/eval_cases.json`，使用正常 UTF-8 中文。
- 新增 `tests/fixtures/rag_eval_material.txt` 作为评测资料夹具。
- 新增 `scripts/run_eval.py`：
  - 默认隔离运行在 `.tmp/` 临时目录。
  - 强制使用本地 hash embedding。
  - 不读取 `.env` 密钥值。
  - 不调用真实外部 LLM / embedding 服务。
  - 调用真实项目导入和问答接口。
  - 输出 Markdown 报告和同名 raw JSON。
- 报告输出：
  - `docs/agents/reports/latest-rag-eval.md`
  - `docs/agents/reports/latest-rag-eval.raw.json`

### 2. Prompt 重复定义修复

- 合并 `_build_rag_system_prompt`，只保留一个定义。
- 保留当前实际生效的 prompt 行为。
- 增加 direct / inferred / weak / why_explain 四种 prompt style 测试。

### 3. Docker 本地演示支持

- 新增 `Dockerfile`。
- 新增 `.dockerignore`，排除 `.env`、`data/`、`.venv/`、`.tmp/`、缓存、前端依赖、构建产物和个人资料路径。
- README 增加 Docker build/run/health check 说明，并明确 Docker 入口只用于本地演示，不是生产部署方案。

### 4. README 展示补充

- README 增加 RAG 评测说明。
- README 同步项目结构、开发脚本和 Docker 本地演示说明。

## 本次不做

- 不修改 `.env`。
- 不读取、打印或写入真实 API key、token、密码。
- 不删除文件或目录。
- 不执行 `git push`。
- 不新增 CI/CD。
- 不安装新依赖。
- 不修改数据库 schema 或迁移数据。
- 不做生产部署。

## 验收标准

- `tests/eval_cases.json` 是正常 UTF-8 中文，schema 符合任务单。
- `scripts/run_eval.py` 可运行，并生成 Markdown 报告和 raw JSON。
- 报告包含检索命中率、引用正确率、资料外问题拒答率、追问改写成功率、总通过率。
- 逐题详情包含问题、系统回答摘要、完整回答、sources、trace、判定结果、失败原因和下一步建议。
- 评测默认不依赖真实外部 LLM / embedding 服务，不读取 `.env` 密钥值。
- `_build_rag_system_prompt` 只剩一个定义。
- prompt style 测试通过。
- Dockerfile 和 `.dockerignore` 存在，并覆盖敏感/运行数据路径。
- Docker build 成功；如当前环境 Docker 不可用，说明原因并完成静态检查。
- README 包含 RAG 评测和 Docker 本地演示说明。
- 后端完整测试通过。
- 前端 JS 语法检查通过。
- 禁入路径没有进入 Git。

## 验证命令

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q --basetemp .tmp\qa-rag-eval-docker
node --check frontend\src\app.js
.\.venv\Scripts\python.exe scripts\run_eval.py --cases tests\eval_cases.json --output docs\agents\reports\latest-rag-eval.md
docker build -t personal-rag-learning-assistant .
docker run --rm -p 8000:8000 personal-rag-learning-assistant
git ls-files | Select-String -Pattern '^\.env$|^data/|^\.venv/|^测试/|^龙之谷/|^学习的知识\.txt$|^docs/superpowers/|^docs/测试文件/|^docs/section_block_hybrid_rag_implementation_report\.md$'
git status --short
```

Docker run 验证地址：

```text
http://127.0.0.1:8000/api/health
```

预期返回：

```json
{"status":"ok"}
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
| AGENT_MESSAGE | plan-20260625-rag-eval-docker-001 | 产品规划 Agent | 开发执行 Agent | sent |
| REVIEW_REQUEST | review-20260626-rag-eval-docker-001 | 开发执行 Agent | 验收测试 Agent | pending |
| DEV_RESULT | dev-20260626-rag-eval-docker-001 | 开发执行 Agent | 产品规划 Agent | pending |

## 开发结果

- 修改文件：
  - `README.md`
  - `.dockerignore`
  - `Dockerfile`
  - `app/chat/service.py`
  - `scripts/run_eval.py`
  - `tests/eval_cases.json`
  - `tests/fixtures/rag_eval_material.txt`
  - `tests/test_api.py`
  - `tests/test_eval_runner.py`
  - `docs/agents/reports/latest-rag-eval.md`
  - `docs/agents/reports/latest-rag-eval.raw.json`
  - `docs/agents/activity-log.md`
  - `docs/agents/releases/2026-06-25-rag-eval-docker-showcase.md`
- 验证结果：
  - `.\.venv\Scripts\python.exe -m pytest tests -q --basetemp .tmp\qa-rag-eval-docker`：124 passed。
  - `node --check frontend\src\app.js`：通过，无输出。
  - `.\.venv\Scripts\python.exe scripts\run_eval.py --cases tests\eval_cases.json --output docs\agents\reports\latest-rag-eval.md`：通过，总通过率 100%。
  - `git ls-files` 禁入路径检查：无输出。
  - `.dockerignore` 敏感路径静态检查：通过。
- Docker 验证结果：
  - `docker build -t personal-rag-learning-assistant .` 未能执行成功，原因是当前环境无法连接 Docker Desktop Linux engine：`open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified.`
  - 已完成 Dockerfile 和 `.dockerignore` 静态检查。
- 未解决风险：
  - 当前机器 Docker daemon 未运行或不可用，容器 build/run 需要在 Docker Desktop 可用环境由 QA 或用户复核。
  - 本轮不执行 `git push`。

## 验收结果

待验收测试 Agent 填写。
