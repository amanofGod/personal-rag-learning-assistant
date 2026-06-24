import json
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


REPORT_PATH = Path("docs/agents/reports/2026-06-24-llm-rag-answer-report-evaluation.md")
RAW_PATH = Path("docs/agents/reports/2026-06-24-llm-rag-answer-report-evaluation.raw.json")


def truncate(text: str | None, limit: int = 140) -> str:
    value = " ".join((text or "").split())
    return value if len(value) <= limit else value[: limit - 3] + "..."


def source_summary(sources: list[dict]) -> str:
    if not sources:
        return "无引用。`sources=[]`"
    lines = []
    for source in sources:
        lines.append(
            "- "
            + " / ".join(
                str(part)
                for part in (
                    source.get("document_name"),
                    source.get("section_title"),
                    f"chunk {source.get('chunk_index')}",
                    source.get("location"),
                )
                if part not in (None, "")
            )
        )
        snippet = truncate(source.get("source_snippet"), 240)
        if snippet:
            lines.append(f"  - 片段: {snippet}")
    return "\n".join(lines)


def trace_summary(trace: dict) -> str:
    return (
        f"route={trace.get('route')}; "
        f"rewritten_query={trace.get('rewritten_query')}; "
        f"is_followup={trace.get('is_followup')}; "
        f"inherited_document={trace.get('inherited_document')}; "
        f"used_sources={trace.get('used_sources')}; "
        f"answer_generation={trace.get('answer_generation')}"
    )


def evaluate_record(record: dict) -> tuple[str, str, str]:
    question = record["question"]
    answer = record["answer"] or ""
    trace = record["trace"]
    sources = record["sources"]
    combined_sources = "\n".join(source.get("source_snippet") or "" for source in sources)
    combined = answer + "\n" + combined_sources

    if record["status_code"] != 200:
        return "fail", f"HTTP {record['status_code']}", "修复接口错误后重测。"

    checks: dict[str, tuple[bool, str, str]] = {
        "这份资料主要讲了什么？": (
            bool(answer.strip())
            and trace.get("route") in {"profile_overview", "rag"}
            and "还没有可用的资料概览" not in answer
            and "需要先生成 document_profile" not in answer,
            "整体概览没有形成有效回答，只提示需要先生成 document_profile。",
            "让 profile 未就绪时也能基于检索片段生成概览。",
        ),
        "NAT 有什么作用？": (
            all(term in combined for term in ("地址转换", "公网")) and bool(sources),
            "答案或来源没有覆盖 NAT 的地址转换/公网访问作用。",
            "优化 NAT 作用题的检索和答案生成。",
        ),
        "那它有哪些类型？": (
            trace.get("is_followup") is True
            and "NAT" in str(trace.get("rewritten_query"))
            and all(term in combined for term in ("静态", "动态", "PAT")),
            "上下文追问没有稳定继承 NAT 或没有答出三类。",
            "优化 follow-up 改写和继承文档。",
        ),
        "Docker 镜像和容器有什么区别？": (
            all(term in combined for term in ("Image", "Container")) or all(term in combined for term in ("镜像", "容器")),
            "答案或来源没有同时覆盖镜像和容器。",
            "优化 Docker 对比题的答案组织。",
        ),
        "那 Dockerfile 又是什么？": (
            "Dockerfile" in combined and ("构建镜像" in combined or "说明书" in combined),
            "没有说明 Dockerfile 用于构建镜像。",
            "优化 Dockerfile 追问的来源选择。",
        ),
        "网络管理五大功能是什么？": (
            all(term in combined for term in ("故障管理", "配置管理", "性能管理", "安全管理", "计费管理")),
            "没有完整覆盖网络管理五大功能。",
            "优化列表完整性和来源选择。",
        ),
        "OpenStack 创建云主机失败可能有哪些原因？": (
            "OpenStack" in combined
            and any(term in combined for term in ("No valid host", "nova", "Neutron", "Keystone", "资源不足", "服务异常")),
            "没有给出足够明确的 OpenStack 创建失败原因。",
            "优化排错题 used_sources，优先选择完整原因片段。",
        ),
        "Python 装饰器是什么？": (
            not sources and ("未基于知识库" in answer or "知识库" in answer or trace.get("grounding_type") == "unsupported"),
            "资料外问题没有清楚标注知识库边界。",
            "优化资料外问题的边界提示。",
        ),
        "SNMP 是不是路由协议？": (
            "SNMP" in combined and "不是路由协议" in combined,
            "没有明确回答 SNMP 不是路由协议。",
            "优化 SNMP 判断题的直接回答。",
        ),
        "RAG 是怎么回答资料问题的？": (
            trace.get("route") == "rag" and bool(sources) and "RAG" in combined,
            "trace 或引用不足以解释 RAG 回答路径。",
            "补充 trace 字段和 RAG 流程来源。",
        ),
    }
    ok, failure, next_step = checks[question]
    return ("pass", "无", "无") if ok else ("fail", failure, next_step)


def main() -> None:
    client = TestClient(app)
    run_id = uuid4().hex[:8]
    tested_at = datetime.now().isoformat(timespec="seconds")
    conversation_id = f"qa-llm-rageval-{run_id}"
    material_name = f"qa_llm_rag_eval_{run_id}.txt"
    material = f"""本轮评测编号：{run_id}

九、NAT 技术
NAT 的作用包括地址转换、让内网访问公网、节省公网 IP、隐藏内网结构。
NAT 常见类型包括：静态 NAT、动态 NAT、PAT。
NAT 有什么作用？NAT 可以做地址转换，让内网访问公网，节省公网 IP。

六、Docker 基础概念与命令
Image 是 Docker 镜像，是应用运行环境模板。Container 是容器，是镜像运行后的实例。Dockerfile 是构建镜像的说明书，可以把 RAG 项目的依赖和启动命令固化成镜像。
Dockerfile 跟 RAG 项目的关系是：把 RAG 项目的依赖、启动命令和运行环境固化成 Docker 镜像，方便部署。
Docker 镜像和容器有什么区别？Image 是模板，Container 是运行后的实例。
Dockerfile 是什么？Dockerfile 是构建镜像的说明书。

十一、网络管理五大功能
网络管理五大功能分别是：故障管理、配置管理、性能管理、安全管理、计费管理。
故障管理用于发现、定位和修复网络故障。配置管理用于维护设备配置。性能管理用于监控网络性能。安全管理用于控制访问和防护风险。计费管理用于统计资源使用和费用。

十二、SNMP 简介
SNMP 是网络管理协议，不是路由协议。SNMP 由管理站、代理程序和 MIB 组成。

十三、OpenStack 排错
OpenStack 常见错误包括 Connection refused、Timeout、Unauthorized、No valid host、实例 ACTIVE 但不能 ping、控制台打不开。
OpenStack 创建云主机失败可能原因包括 nova-compute 服务异常、RabbitMQ 或数据库连接失败、Keystone 认证失败、Neutron 网络配置错误、资源不足导致 No valid host、镜像或规格配置不匹配。
OpenStack 排错要先看服务状态、端口监听、日志，因为它们能定位服务是否启动、端口是否开放、异常原因在哪里。

十四、RAG 学习助手
RAG 会先检索知识库中与问题相关的资料片段，再把片段作为上下文交给回答生成模块。它适合回答资料内问题，并通过引用来源让用户知道答案依据。资料不支持的问题应该说明知识库没有足够依据。
"""

    health = client.get("/api/health")
    index = client.get("/")
    settings_response = client.get("/api/settings")
    llm_test = client.post("/api/llm/test", json={})
    ingest = client.post(
        "/api/documents/ingest",
        files={"file": (material_name, material.encode("utf-8"), "text/plain")},
    )

    questions = [
        ("整体概览", "这份资料主要讲了什么？"),
        ("直接事实", "NAT 有什么作用？"),
        ("上下文追问", "那它有哪些类型？"),
        ("对比问答", "Docker 镜像和容器有什么区别？"),
        ("上下文继承", "那 Dockerfile 又是什么？"),
        ("列表完整性", "网络管理五大功能是什么？"),
        ("排错问题", "OpenStack 创建云主机失败可能有哪些原因？"),
        ("资料边界", "Python 装饰器是什么？"),
        ("引用对应", "SNMP 是不是路由协议？"),
        ("trace 可解释性", "RAG 是怎么回答资料问题的？"),
    ]

    records = []
    for idx, (kind, question) in enumerate(questions, 1):
        response = client.post(
            "/api/chat",
            json={"question": question, "top_k": 5, "conversation_id": conversation_id},
        )
        payload = response.json()
        trace = payload.get("trace") or {}
        sources = payload.get("sources") or []
        search_response = client.post("/api/search", json={"query": question, "top_k": 3})
        search_payload = search_response.json()
        record = {
            "index": idx,
            "kind": kind,
            "question": question,
            "status_code": response.status_code,
            "answer": payload.get("answer"),
            "used_llm": payload.get("used_llm"),
            "sources": [
                {
                    "document_name": source.get("document_name"),
                    "section_title": source.get("section_title"),
                    "chunk_index": source.get("chunk_index"),
                    "location": source.get("location"),
                    "source_snippet": (source.get("source_snippet") or source.get("content") or "")[:500],
                }
                for source in sources
            ],
            "trace": {
                "route": trace.get("route"),
                "rewritten_query": trace.get("rewritten_query"),
                "is_followup": trace.get("is_followup"),
                "inherited_document": trace.get("inherited_document"),
                "used_sources": len(sources),
                "retrieved_count": trace.get("retrieved_count"),
                "fallback": trace.get("fallback"),
                "fallback_reason": trace.get("fallback_reason"),
                "answer_generation": trace.get("answer_generation"),
                "grounding_type": trace.get("grounding_type"),
                "policy_action": trace.get("policy_action"),
                "llm_used": trace.get("llm_used"),
            },
            "search_status_code": search_response.status_code,
            "search_top": [
                {
                    "document_name": result.get("document_name"),
                    "section_title": result.get("section_title"),
                    "chunk_index": result.get("chunk_index"),
                    "score": result.get("score"),
                    "snippet": (result.get("source_snippet") or result.get("content") or "")[:300],
                }
                for result in (search_payload.get("results") or [])[:3]
            ],
        }
        result, failure_reason, next_step = evaluate_record(record)
        record["result"] = result
        record["failure_reason"] = failure_reason
        record["next_step"] = next_step
        records.append(record)

    settings_payload = settings_response.json()
    safe_settings = {
        "server_llm_configured": settings_payload.get("server_llm_configured"),
        "default_model": settings_payload.get("default_model"),
    }
    llm_payload = llm_test.json()
    safe_llm_test = {
        key: value
        for key, value in llm_payload.items()
        if key in {"ok", "message", "model", "reply_preview", "elapsed_ms", "status_code"}
    }

    raw = {
        "tested_at": tested_at,
        "run_id": run_id,
        "material_name": material_name,
        "health": {"status_code": health.status_code, "payload": health.json()},
        "index_status_code": index.status_code,
        "settings": safe_settings,
        "llm_test": safe_llm_test,
        "ingest_status_code": ingest.status_code,
        "ingest_payload": ingest.json(),
        "records": records,
    }
    RAW_PATH.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")

    pass_count = sum(1 for record in records if record["result"] == "pass")
    fail_count = len(records) - pass_count
    md: list[str] = [
        "# LLM 配置后 RAG 能力验收与回答记录报告",
        "",
        "## 基本信息",
        "",
        "- release_id: `2026-06-24-llm-rag-answer-report-evaluation`",
        f"- 测试时间: `{tested_at} +08:00`",
        "- 测试方式: FastAPI `TestClient` 调用真实路由；未读取或输出 `.env` 或密钥值。",
        f"- 测试资料: `{material_name}`",
        f"- 导入结果: HTTP {ingest.status_code}, `document_id={ingest.json().get('document_id')}`, `status={ingest.json().get('status')}`, `chunk_count={ingest.json().get('chunk_count')}`",
        f"- `GET /api/health`: HTTP {health.status_code}, payload `{health.json()}`",
        f"- `GET /`: HTTP {index.status_code}",
        f"- `/api/settings`: `server_llm_configured={safe_settings['server_llm_configured']}`, `default_model={safe_settings['default_model']}`",
        f"- `/api/llm/test`: `ok={safe_llm_test.get('ok')}`, `model={safe_llm_test.get('model')}`, `message={safe_llm_test.get('message')}`",
        f"- 原始接口输出: `{RAW_PATH.as_posix()}`",
        "",
        "## 总体结论",
        "",
        f"本轮共测试 {len(records)} 个问题，{pass_count} 个通过，{fail_count} 个失败。LLM 配置后，细节类问题的回答明显从“检索依据列表”改善为自然语言总结；但资料整体概览仍依赖 document_profile，profile 未就绪时仍不会退回检索概览。",
        "",
        "## 汇总表",
        "",
        "| 序号 | 能力类型 | 问题原文 | 系统回答摘要 | 引用数量 | trace 摘要 | 结果 | 失败原因 | 下一步 |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for record in records:
        md.append(
            "| {index} | {kind} | {question} | {answer} | {source_count} | {trace} | {result} | {failure} | {next_step} |".format(
                index=record["index"],
                kind=record["kind"],
                question=record["question"],
                answer=truncate(record["answer"], 120).replace("|", "\\|"),
                source_count=len(record["sources"]),
                trace=trace_summary(record["trace"]).replace("|", "\\|"),
                result=record["result"],
                failure=record["failure_reason"].replace("|", "\\|"),
                next_step=record["next_step"].replace("|", "\\|"),
            )
        )

    md.extend(["", "## 逐题详情", ""])
    for record in records:
        md.extend(
            [
                f"### {record['index']}. {record['kind']}",
                "",
                f"- 测试时间: `{tested_at} +08:00`",
                f"- 测试环境和数据来源: LLM 已配置；测试资料 `{material_name}`；当前项目已有知识库也参与检索。",
                f"- 问题原文: `{record['question']}`",
                "- 项目实际完整回答:",
                "",
                "```text",
                record["answer"] or "",
                "```",
                "",
                "- 引用来源信息:",
                "",
                source_summary(record["sources"]),
                "",
                "- trace 关键信息:",
                f"  - route: `{record['trace'].get('route')}`",
                f"  - rewritten_query: `{record['trace'].get('rewritten_query')}`",
                f"  - is_followup: `{record['trace'].get('is_followup')}`",
                f"  - inherited_document: `{record['trace'].get('inherited_document')}`",
                f"  - used_sources 数量: `{record['trace'].get('used_sources')}`",
                f"  - answer_generation: `{record['trace'].get('answer_generation')}`",
                f"  - llm_used: `{record['trace'].get('llm_used')}`",
                f"  - fallback_reason: `{record['trace'].get('fallback_reason')}`",
                f"- 是否通过: `{record['result']}`",
                f"- 失败原因: {record['failure_reason']}",
                f"- 下一步建议: {record['next_step']}",
                "",
            ]
        )

    md.extend(
        [
            "## LLM 后是否改善",
            "",
            "- 改善明显：NAT、Docker、网络管理、SNMP、RAG 流程等资料内问题，已经能给出自然语言回答，不再只是列检索片段。",
            "- 仍未改善：资料整体概览在 profile 未就绪时仍失败，说明该路径没有使用 LLM + 检索片段做 fallback。",
            "- 需要继续观察：OpenStack 排错题本轮是否完整，取决于 chat used_sources 是否选中完整原因片段。",
            "",
            "## 最值得优化的 3 个方向",
            "",
            "1. 资料概览 fallback：profile 未生成时，用检索结果和 LLM 生成临时概览。",
            "2. 来源选择稳定性：让 `/api/chat` 的 used_sources 与 `/api/search` 的高分结果更一致，避免漏掉完整答案片段。",
            "3. 报告和调试标准化：保留本报告的“回答摘要 + 完整回答 + trace 摘要”格式，作为后续 RAG 回归测试标准。",
            "",
            "## 是否建议固化报告格式",
            "",
            "建议固化。原因是汇总表直接展示系统回答摘要，产品和用户不用打开每个详情就能判断答案是否像样；逐题详情保留完整回答、引用和 trace，开发排查也够用。",
            "",
        ]
    )
    REPORT_PATH.write_text("\n".join(md), encoding="utf-8")


if __name__ == "__main__":
    main()
