import json
from datetime import datetime
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)
run_id = uuid4().hex[:8]
conversation_id = f"qa-rageval-{run_id}"
material_name = f"qa_rag_capability_eval_utf8_{run_id}.txt"
material = """九、NAT 技术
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
    data = response.json()
    trace = data.get("trace") or {}
    sources = data.get("sources") or []
    search = client.post("/api/search", json={"query": question, "top_k": 3})
    search_payload = search.json()
    records.append(
        {
            "index": idx,
            "kind": kind,
            "question": question,
            "status_code": response.status_code,
            "answer": data.get("answer"),
            "used_llm": data.get("used_llm"),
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
            },
            "search_status_code": search.status_code,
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
    )

payload = {
    "tested_at": datetime.now().isoformat(timespec="seconds"),
    "run_id": run_id,
    "material_name": material_name,
    "ingest_status_code": ingest.status_code,
    "ingest_payload": ingest.json(),
    "health": client.get("/api/health").json(),
    "index_status_code": client.get("/").status_code,
    "settings": client.get("/api/settings").json(),
    "records": records,
}

print(json.dumps(payload, ensure_ascii=False, indent=2))
