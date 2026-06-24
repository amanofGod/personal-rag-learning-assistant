from pathlib import Path

from app.chat.service import build_fallback_answer
from app.agent.grounding import judge_grounding
from app.documents.chunking import build_knowledge_blocks, split_elements, split_text
from app.documents.parsers import DocumentElement, extract_document_elements
from app.retrieval.embeddings import DashScopeEmbeddingModel, HashEmbeddingModel, create_embedding_model
from app.retrieval.search import search_chunks
from app.storage.database import ChunkRecord


class FailingEmbeddingModel(HashEmbeddingModel):
    def embed(self, text: str) -> list[float]:
        raise RuntimeError("embedding service unavailable")


def test_dashscope_embedding_client_ignores_system_proxy_by_default(monkeypatch):
    captured_kwargs = {}

    class DummyClient:
        def __init__(self, **kwargs):
            captured_kwargs.update(kwargs)

    monkeypatch.setattr("app.retrieval.embeddings.httpx.Client", DummyClient)

    DashScopeEmbeddingModel(api_key="test-key", base_url="https://dashscope.example")

    assert captured_kwargs["trust_env"] is False


def test_split_text_keeps_content_and_creates_overlapping_chunks():
    text = "FastAPI Depends handles shared token validation. " * 20

    chunks = split_text(text, chunk_size=120, overlap=30)

    assert len(chunks) > 1
    assert chunks[0].index == 0
    assert "FastAPI Depends" in chunks[0].content
    assert all(chunk.content.strip() for chunk in chunks)
    assert chunks[1].start < chunks[0].end


def test_search_chunks_ranks_semantically_related_content_first():
    embedder = HashEmbeddingModel(dimensions=128)
    records = [
        ChunkRecord(
            id=1,
            document_id=1,
            document_name="学习的知识.txt",
            chunk_index=0,
            content="FastAPI 的 Depends 可以抽取 Token 验证等公共逻辑。",
            embedding=embedder.embed("FastAPI 的 Depends 可以抽取 Token 验证等公共逻辑。"),
        ),
        ChunkRecord(
            id=2,
            document_id=1,
            document_name="学习的知识.txt",
            chunk_index=1,
            content="Docker Compose 可以同时启动多个容器服务。",
            embedding=embedder.embed("Docker Compose 可以同时启动多个容器服务。"),
        ),
    ]

    results = search_chunks("FastAPI 怎么做 Token 验证？", records, embedder, top_k=2)

    assert len(results) == 1
    assert results[0].chunk.chunk_index == 0
    assert results[0].keyword_score > 0
    assert results[0].vector_score > 0
    assert "fastapi" in results[0].matched_terms


def test_search_chunks_rejects_unrelated_ascii_query_results():
    embedder = HashEmbeddingModel(dimensions=128)
    records = [
        ChunkRecord(
            id=1,
            document_id=1,
            document_name="颜色选择.txt",
            chunk_index=0,
            content="肤色与服装颜色搭配原则，具体选择要看场合、季节、体型和颜色。",
            embedding=embedder.embed("肤色与服装颜色搭配原则，具体选择要看场合、季节、体型和颜色。"),
        )
    ]

    results = search_chunks("什么是 FastAPI，具体能做些什么呢？", records, embedder, top_k=3)

    assert results == []


def test_dashscope_embedding_model_uses_text_embedding_v4_openai_compatible_api():
    calls = []

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "data": [
                    {"embedding": [0.1, 0.2, 0.3]},
                    {"embedding": [0.4, 0.5, 0.6]},
                ]
            }

    class FakeClient:
        def post(self, url, headers=None, json=None, timeout=None):
            calls.append({"url": url, "headers": headers, "json": json, "timeout": timeout})
            return FakeResponse()

    model = DashScopeEmbeddingModel(
        api_key="test-key",
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        model="text-embedding-v4",
        dimensions=1024,
        client=FakeClient(),
    )

    vectors = model.embed_texts(["文档导入", "异步任务"])

    assert vectors == [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]]
    assert calls[0]["url"] == "https://dashscope.aliyuncs.com/compatible-mode/v1/embeddings"
    assert calls[0]["headers"]["Authorization"] == "Bearer test-key"
    assert calls[0]["json"]["model"] == "text-embedding-v4"
    assert calls[0]["json"]["dimensions"] == 1024
    assert calls[0]["json"]["input"] == ["文档导入", "异步任务"]


def test_create_embedding_model_defaults_to_dashscope_text_embedding_v4_when_configured(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "embedding_provider", "dashscope")
    monkeypatch.setattr(settings, "embedding_api_key", "test-key")
    monkeypatch.setattr(settings, "embedding_api_key_file", None)
    monkeypatch.setattr(settings, "embedding_base_url", "https://dashscope.aliyuncs.com/compatible-mode/v1")
    monkeypatch.setattr(settings, "embedding_model", "text-embedding-v4")
    monkeypatch.setattr(settings, "embedding_dimensions", 1024)

    model = create_embedding_model()

    assert isinstance(model, DashScopeEmbeddingModel)
    assert model.model == "text-embedding-v4"
    assert model.dimensions == 1024


def test_search_chunks_matches_backend_async_import_question_to_table_row():
    embedder = HashEmbeddingModel(dimensions=128)
    table_content = "在“5. 异步任务、日志与异常处理”中，表格说明：任务类型：PDF 解析 + 分块 + 向量化，是否适合异步：适合，原因：耗时长，可能失败，需要进度。"
    records = [
        ChunkRecord(
            id=1,
            document_id=1,
            document_name="backend_engineering_learning_material.docx",
            chunk_index=0,
            content=table_content,
            embedding=embedder.embed(table_content),
            metadata={
                "section_title": "5. 异步任务、日志与异常处理",
                "element_type": "table_row",
                "source_snippet": "PDF 解析 + 分块 + 向量化｜适合｜耗时长，可能失败，需要进度",
            },
        ),
        ChunkRecord(
            id=2,
            document_id=1,
            document_name="backend_engineering_learning_material.docx",
            chunk_index=1,
            content="部署时要考虑启动命令、端口、防火墙、反向代理和日志目录。",
            embedding=embedder.embed("部署时要考虑启动命令、端口、防火墙、反向代理和日志目录。"),
            metadata={"section_title": "7. 测试、文档与部署", "element_type": "paragraph"},
        ),
    ]

    results = search_chunks("5. 为什么文档导入任务适合异步处理？", records, embedder, top_k=2)

    assert results
    assert results[0].chunk.chunk_index == 0
    assert "异步" in results[0].matched_terms
    assert results[0].keyword_score >= 0.3


def test_grounding_marks_title_and_body_hit_as_direct():
    embedder = HashEmbeddingModel(dimensions=128)
    title = ChunkRecord(
        id=1,
        document_id=1,
        document_name="网络复习.txt",
        chunk_index=0,
        content="RIP 和 OSPF 的区别",
        embedding=embedder.embed("RIP 和 OSPF 的区别"),
        metadata={"element_type": "title"},
    )
    body = ChunkRecord(
        id=2,
        document_id=1,
        document_name="网络复习.txt",
        chunk_index=1,
        content="RIP 是距离矢量路由协议，OSPF 是链路状态路由协议。",
        embedding=embedder.embed("RIP 是距离矢量路由协议，OSPF 是链路状态路由协议。"),
        metadata={"element_type": "paragraph"},
    )
    results = search_chunks("RIP 和 OSPF 有什么区别？", [title, body], embedder, top_k=2)

    decision = judge_grounding("RIP 和 OSPF 有什么区别？", results)

    assert decision.grounding_type == "rag_direct"
    assert decision.must_mark_inference is False


def test_grounding_marks_snmp_components_as_direct():
    embedder = HashEmbeddingModel(dimensions=128)
    content = "SNMP 通常包含三个核心组成：1. 管理站。2. 代理程序。3. 管理信息库 MIB。"
    record = ChunkRecord(
        id=1,
        document_id=1,
        document_name="网络复习.txt",
        chunk_index=0,
        content=content,
        embedding=embedder.embed(content),
        metadata={"element_type": "paragraph"},
    )
    results = search_chunks("SNMP 由哪些部分组成？", [record], embedder, top_k=1)

    decision = judge_grounding("SNMP 由哪些部分组成？", results)

    assert decision.grounding_type == "rag_direct"


def test_grounding_rejects_negative_scope_match():
    embedder = HashEmbeddingModel(dimensions=128)
    content = "注意：本资料不包含服装搭配、Agent 顶级标准、Python 装饰器、医学建议等内容。"
    record = ChunkRecord(
        id=1,
        document_id=1,
        document_name="网络复习.txt",
        chunk_index=0,
        content=content,
        embedding=embedder.embed(content),
        metadata={"element_type": "paragraph"},
    )
    results = search_chunks("Python 装饰器是什么？", [record], embedder, top_k=1)

    decision = judge_grounding("Python 装饰器是什么？", results)

    assert decision.grounding_type == "unsupported"


def test_fallback_answer_includes_sources_when_llm_is_not_configured():
    sources = [
        ChunkRecord(
            id=1,
            document_id=1,
            document_name="学习的知识.txt",
            chunk_index=3,
            content="RAG 会先检索相关文档，再把文档和问题一起交给模型回答。",
            embedding=[],
            metadata={"section_title": "RAG 流程"},
        )
    ]

    answer = build_fallback_answer("RAG 是什么？", sources)

    assert "RAG" in answer
    assert "学习的知识.txt" in answer
    assert "RAG 流程" in answer
    assert "正文" in answer


def test_split_elements_keeps_section_metadata():
    elements = [
        DocumentElement(content="实验目的", element_type="title", section_title="实验目的"),
        DocumentElement(content="掌握 RIP 和 OSPF 路由引入。", element_type="paragraph", section_title="实验目的"),
    ]

    chunks = split_elements(elements, chunk_size=120, overlap=20)

    assert len(chunks) == 1
    assert chunks[0].section_title == "实验目的"
    assert "RIP" in chunks[0].content


def test_build_knowledge_blocks_keeps_snmp_component_list_together():
    elements = [
        DocumentElement(content="十二、SNMP 简介", element_type="title", section_title="十二、SNMP 简介"),
        DocumentElement(content="SNMP，全称 Simple Network Management Protocol，是一种常见的网络管理协议。", section_title="十二、SNMP 简介"),
        DocumentElement(content="SNMP 通常包含三个核心组成：", section_title="十二、SNMP 简介"),
        DocumentElement(content="1. 管理站。", section_title="十二、SNMP 简介"),
        DocumentElement(content="2. 代理程序。", section_title="十二、SNMP 简介"),
        DocumentElement(content="3. 管理信息库 MIB。", section_title="十二、SNMP 简介"),
        DocumentElement(content="学习重点：SNMP 是网络管理中常用的监控协议，不是路由协议。", section_title="十二、SNMP 简介"),
    ]

    blocks = build_knowledge_blocks(elements)
    component_block = next(block for block in blocks if block.block_type == "component")

    assert component_block.section_title == "十二、SNMP 简介"
    assert component_block.block_title == "SNMP 通常包含三个核心组成"
    assert "管理站" in component_block.block_text
    assert "代理程序" in component_block.block_text
    assert "管理信息库 MIB" in component_block.block_text
    assert "学习重点" not in component_block.block_text


def test_split_elements_adds_block_metadata_to_chunks():
    elements = [
        DocumentElement(content="九、NAT 技术", element_type="title", section_title="九、NAT 技术"),
        DocumentElement(content="NAT 的作用：", section_title="九、NAT 技术"),
        DocumentElement(content="1. 将私有地址转换为公网地址。", section_title="九、NAT 技术"),
        DocumentElement(content="2. 让内网主机能够访问互联网。", section_title="九、NAT 技术"),
        DocumentElement(content="常见 NAT 类型：", section_title="九、NAT 技术"),
        DocumentElement(content="1. 静态 NAT：一个私有地址固定映射到一个公网地址。", section_title="九、NAT 技术"),
        DocumentElement(content="2. 动态 NAT：私有地址从公网地址池中动态选择地址进行转换。", section_title="九、NAT 技术"),
        DocumentElement(content="3. PAT：多个私有地址通过不同端口复用同一个公网地址。", section_title="九、NAT 技术"),
    ]

    chunks = split_elements(elements, chunk_size=180, overlap=20)

    purpose_chunk = next(chunk for chunk in chunks if chunk.metadata["block_type"] == "purpose")
    type_chunk = next(chunk for chunk in chunks if chunk.metadata["block_type"] == "type")
    assert purpose_chunk.metadata["block_title"] == "NAT 的作用"
    assert "私有地址转换为公网地址" in purpose_chunk.metadata["focused_text"]
    assert type_chunk.metadata["block_title"] == "常见 NAT 类型"
    assert "静态 NAT" in type_chunk.metadata["focused_text"]
    assert "动态 NAT" in type_chunk.metadata["focused_text"]
    assert "PAT" in type_chunk.metadata["focused_text"]


def test_plain_text_numbered_list_items_are_not_treated_as_titles():
    text = """四、RIP 和 OSPF 的区别

RIP 和 OSPF 的区别如下：

1. 协议类型不同：
   RIP 是距离矢量路由协议。
   OSPF 是链路状态路由协议。

2. 度量方式不同：
   RIP 使用跳数作为度量值。
   OSPF 通常使用 Cost。
"""

    elements = extract_document_elements("网络复习.txt", text.encode("utf-8"))

    assert elements[0].element_type == "title"
    assert elements[1].element_type == "paragraph"
    assert elements[2].element_type == "list_block"
    assert elements[2].section_title == "四、RIP 和 OSPF 的区别"
    assert "RIP 是距离矢量路由协议" in elements[2].source_snippet
    list_blocks = [element for element in elements if element.element_type == "list_block"]
    assert len(list_blocks) >= 1
    assert not any(element.element_type == "title" and "度量方式不同" in element.content for element in elements)
    assert any("OSPF 通常使用 Cost" in (element.source_snippet or element.content) for element in elements)


def test_plain_text_multiline_numbered_list_keeps_descriptions_in_one_block():
    text = "\n".join(
        [
            "十一、网络管理五大功能",
            "网络管理通常包括五大功能：",
            "1. 故障管理：",
            "发现、定位、隔离和修复网络故障。",
            "",
            "2. 配置管理：",
            "管理设备配置、参数、版本和变更记录。",
            "",
            "3. 性能管理：",
            "监控网络带宽、延迟、丢包率、吞吐量、CPU、内存等指标。",
            "",
            "4. 安全管理：",
            "控制访问权限，发现安全威胁，保护网络资源。",
            "",
            "5. 计费管理：",
            "统计资源使用情况，为计费或成本分析提供依据。",
        ]
    )

    elements = extract_document_elements("network-management.txt", text.encode("utf-8"))
    list_blocks = [element for element in elements if element.element_type == "list_block"]

    assert len(list_blocks) == 1
    snippet = list_blocks[0].source_snippet or list_blocks[0].content
    for keyword in ("故障管理", "配置管理", "性能管理", "安全管理", "计费管理"):
        assert keyword in snippet
    assert not any(
        element.element_type == "title" and element.content == "管理设备配置、参数、版本和变更记录。"
        for element in elements
    )


def test_search_expands_short_heading_with_following_chunks():
    embedder = HashEmbeddingModel(dimensions=128)
    records = []
    for index, content in enumerate(
        [
            "八、TCP 和 UDP 的区别\n====================\nTCP 和 UDP 的区别如下：",
            "1. TCP 面向连接，UDP 无连接。",
            "2. TCP 提供可靠传输，UDP 不保证可靠。",
            "3. TCP 开销较大，UDP 开销较小。",
        ]
    ):
        records.append(
            ChunkRecord(
                id=index + 1,
                document_id=1,
                document_name="网络复习.txt",
                chunk_index=index,
                content=content,
                embedding=embedder.embed(content),
                metadata={"element_type": "title" if index == 0 else "paragraph"},
            )
        )

    results = search_chunks("TCP 和 UDP 的区别是什么？", records, embedder, top_k=1)

    assert len(results) == 1
    assert "TCP 面向连接" in results[0].chunk.content
    assert "UDP 不保证可靠" in results[0].chunk.content
    assert results[0].chunk.metadata["context_expanded"] is True


def test_search_prefers_answer_section_over_outline_items():
    embedder = HashEmbeddingModel(dimensions=128)
    contents = [
        "本资料主要包含：RIP、OSPF、TCP、UDP、NAT、防火墙。",
        "3. 路由引入的风险和控制方法。",
        "路由引入的风险：",
        "1. 不同协议的度量值含义不同，需要做 metric 转换。",
        "2. 双向引入时可能出现路由环路。",
    ]
    records = [
        ChunkRecord(
            id=index + 1,
            document_id=1,
            document_name="网络复习.txt",
            chunk_index=index,
            content=content,
            embedding=embedder.embed(content),
            metadata={"element_type": "title" if index in {1, 2} else "paragraph"},
        )
        for index, content in enumerate(contents)
    ]

    results = search_chunks("路由引入有什么风险？", records, embedder, top_k=2)

    assert results[0].chunk.chunk_index == 2
    assert "metric 转换" in results[0].chunk.content
    assert "路由环路" in results[0].chunk.content


def test_search_risk_question_requires_risk_evidence_over_boundary_warning():
    embedder = HashEmbeddingModel(dimensions=384)
    contents = [
        "6. UDP 适合直播、语音、游戏、DNS 查询等场景。\n注意：TCP 和 UDP 是传输层协议。通常不会说“TCP 和 UDP 需要路由引入”。“路由引入”这个说法更适合 RIP、OSPF、静态路由等路由相关场景。",
        "路由引入的风险：",
        "1. 不同协议的度量值含义不同，需要做 metric 转换。",
        "2. 双向引入时可能出现路由环路。",
    ]
    records = [
        ChunkRecord(
            id=index + 1,
            document_id=1,
            document_name="网络复习.txt",
            chunk_index=index,
            content=content,
            embedding=embedder.embed(content),
            metadata={"element_type": "title" if index in {0, 1} else "paragraph"},
        )
        for index, content in enumerate(contents)
    ]

    results = search_chunks("路由引入有什么风险？", records, embedder, top_k=2)

    assert results[0].chunk.chunk_index == 1
    assert "metric 转换" in results[0].chunk.content
    assert "路由环路" in results[0].chunk.content


def test_search_prefers_exact_answer_section_over_study_focus_list():
    embedder = HashEmbeddingModel(dimensions=384)
    contents = [
        "十四、本资料学习重点\n====================\n本资料的学习重点包括：",
        "4. TCP 和 UDP 的区别。",
        "5. NAT 的作用和类型。",
        "八、TCP 和 UDP 的区别\n====================\nTCP 和 UDP 的区别如下：",
        "1. TCP 面向连接，UDP 无连接。",
        "2. TCP 提供可靠传输，UDP 不保证可靠。",
    ]
    records = [
        ChunkRecord(
            id=index + 1,
            document_id=1,
            document_name="网络复习.txt",
            chunk_index=index,
            content=content,
            embedding=embedder.embed(content),
            metadata={"element_type": "title" if index in {0, 1, 3} else "paragraph"},
        )
        for index, content in enumerate(contents)
    ]

    results = search_chunks("TCP 和 UDP 的区别是什么？", records, embedder, top_k=2)

    assert results[0].chunk.chunk_index == 3
    assert "TCP 面向连接" in results[0].chunk.content
    assert "UDP 不保证可靠" in results[0].chunk.content


def test_search_returns_focused_block_text_for_snmp_components():
    elements = [
        DocumentElement(content="十二、SNMP 简介", element_type="title", section_title="十二、SNMP 简介"),
        DocumentElement(content="SNMP 的作用：", section_title="十二、SNMP 简介"),
        DocumentElement(content="1. 获取网络设备运行状态。", section_title="十二、SNMP 简介"),
        DocumentElement(content="SNMP 通常包含三个核心组成：", section_title="十二、SNMP 简介"),
        DocumentElement(content="1. 管理站。", section_title="十二、SNMP 简介"),
        DocumentElement(content="2. 代理程序。", section_title="十二、SNMP 简介"),
        DocumentElement(content="3. 管理信息库 MIB。", section_title="十二、SNMP 简介"),
    ]
    chunks = split_elements(elements, chunk_size=40, overlap=10)
    embedder = HashEmbeddingModel(dimensions=128)
    records = [
        ChunkRecord(
            id=index + 1,
            document_id=1,
            document_name="网络复习.txt",
            chunk_index=chunk.index,
            content=chunk.content,
            embedding=embedder.embed(chunk.content),
            metadata=chunk.metadata,
        )
        for index, chunk in enumerate(chunks)
    ]

    results = search_chunks("SNMP 由哪些部分组成？", records, embedder, top_k=2)

    assert results[0].structure_score > 0
    assert results[0].chunk.metadata["block_type"] == "component"
    assert "管理站" in results[0].chunk.content
    assert "代理程序" in results[0].chunk.content
    assert "管理信息库 MIB" in results[0].chunk.content


def test_search_hits_nat_purpose_and_type_blocks_for_multi_intent_question():
    elements = [
        DocumentElement(content="九、NAT 技术", element_type="title", section_title="九、NAT 技术"),
        DocumentElement(content="NAT 的作用：", section_title="九、NAT 技术"),
        DocumentElement(content="1. 将私有地址转换为公网地址。", section_title="九、NAT 技术"),
        DocumentElement(content="2. 让内网主机能够访问互联网。", section_title="九、NAT 技术"),
        DocumentElement(content="3. 节省公网 IP 地址。", section_title="九、NAT 技术"),
        DocumentElement(content="4. 在一定程度上隐藏内网结构。", section_title="九、NAT 技术"),
        DocumentElement(content="常见 NAT 类型：", section_title="九、NAT 技术"),
        DocumentElement(content="1. 静态 NAT：一个私有地址固定映射到一个公网地址。", section_title="九、NAT 技术"),
        DocumentElement(content="2. 动态 NAT：私有地址从公网地址池中动态选择地址进行转换。", section_title="九、NAT 技术"),
        DocumentElement(content="3. PAT：多个私有地址通过不同端口复用同一个公网地址。", section_title="九、NAT 技术"),
    ]
    chunks = split_elements(elements, chunk_size=90, overlap=10)
    embedder = HashEmbeddingModel(dimensions=128)
    records = [
        ChunkRecord(
            id=index + 1,
            document_id=1,
            document_name="网络复习.txt",
            chunk_index=chunk.index,
            content=chunk.content,
            embedding=embedder.embed(chunk.content),
            metadata=chunk.metadata,
        )
        for index, chunk in enumerate(chunks)
    ]

    results = search_chunks("NAT 有什么作用？有哪些类型？", records, embedder, top_k=4)
    block_types = {result.chunk.metadata["block_type"] for result in results}
    combined = "\n".join(result.chunk.content for result in results)

    assert {"purpose", "type"} <= block_types
    assert "将私有地址转换为公网地址" in combined
    assert "静态 NAT" in combined
    assert "动态 NAT" in combined
    assert "PAT" in combined


def test_search_requires_explicit_ascii_terms_for_difference_questions():
    embedder = HashEmbeddingModel(dimensions=128)
    contents = [
        "TCP 和 UDP 的区别如下：TCP 面向连接，UDP 无连接。",
        "RIP 和 OSPF 的区别如下：RIP 使用跳数，OSPF 使用 Cost。",
        "NAT 的作用是地址转换，把内网私有地址转换成公网地址。",
        "ACL 用于访问控制和流量匹配，根据规则允许或拒绝数据包通过。",
    ]
    records = [
        ChunkRecord(
            id=index + 1,
            document_id=1,
            document_name="网络复习.txt",
            chunk_index=index,
            content=content,
            embedding=embedder.embed(content),
            metadata={"section_title": "网络复习", "element_type": "paragraph"},
        )
        for index, content in enumerate(contents)
    ]

    results = search_chunks("NAT 和 ACL 有什么区别？", records, embedder, top_k=4)
    combined = "\n".join(result.chunk.content for result in results)

    assert "NAT 的作用是地址转换" in combined
    assert "ACL 用于访问控制" in combined
    assert "TCP 和 UDP 的区别" not in combined
    assert "RIP 和 OSPF 的区别" not in combined


def test_search_falls_back_to_keyword_matching_when_query_embedding_fails():
    embedder = HashEmbeddingModel(dimensions=128)
    records = [
        ChunkRecord(
            id=1,
            document_id=1,
            document_name="网络复习.txt",
            chunk_index=0,
            content="NAT 的作用是地址转换，把内网私有地址转换成公网地址。",
            embedding=embedder.embed("NAT 的作用是地址转换，把内网私有地址转换成公网地址。"),
            metadata={"section_title": "九、NAT 技术", "element_type": "list_block", "block_type": "purpose"},
        ),
        ChunkRecord(
            id=2,
            document_id=1,
            document_name="网络复习.txt",
            chunk_index=1,
            content="ACL 用于访问控制和流量匹配，根据规则允许或拒绝数据包通过。",
            embedding=embedder.embed("ACL 用于访问控制和流量匹配，根据规则允许或拒绝数据包通过。"),
            metadata={"section_title": "十、防火墙与 ACL", "element_type": "list_block"},
        ),
    ]

    results = search_chunks("NAT 和 ACL 有什么区别？", records, FailingEmbeddingModel(dimensions=128), top_k=3)
    combined = "\n".join(result.chunk.content for result in results)

    assert results
    assert all(result.vector_score == 0.0 for result in results)
    assert "NAT 的作用是地址转换" in combined
    assert "ACL 用于访问控制" in combined


def test_grounding_marks_nat_purpose_and_type_blocks_as_direct():
    elements = [
        DocumentElement(content="九、NAT 技术", element_type="title", section_title="九、NAT 技术"),
        DocumentElement(content="NAT 的作用：", section_title="九、NAT 技术"),
        DocumentElement(content="1. 将私有地址转换为公网地址。", section_title="九、NAT 技术"),
        DocumentElement(content="2. 让内网主机能够访问互联网。", section_title="九、NAT 技术"),
        DocumentElement(content="3. 节省公网 IP 地址。", section_title="九、NAT 技术"),
        DocumentElement(content="4. 在一定程度上隐藏内网结构。", section_title="九、NAT 技术"),
        DocumentElement(content="常见 NAT 类型：", section_title="九、NAT 技术"),
        DocumentElement(content="1. 静态 NAT：一个私有地址固定映射到一个公网地址。", section_title="九、NAT 技术"),
        DocumentElement(content="2. 动态 NAT：私有地址从公网地址池中动态选择地址进行转换。", section_title="九、NAT 技术"),
        DocumentElement(content="3. PAT：多个私有地址通过不同端口复用同一个公网地址。", section_title="九、NAT 技术"),
    ]
    chunks = split_elements(elements, chunk_size=90, overlap=10)
    embedder = HashEmbeddingModel(dimensions=128)
    records = [
        ChunkRecord(
            id=index,
            document_id=1,
            document_name="网络复习.txt",
            chunk_index=index,
            content=chunk.content,
            embedding=embedder.embed(chunk.content),
            metadata=chunk.metadata,
        )
        for index, chunk in enumerate(chunks)
    ]

    results = search_chunks("NAT 有什么作用？有哪些类型？", records, embedder, top_k=4)
    decision = judge_grounding("NAT 有什么作用？有哪些类型？", results)

    assert decision.grounding_type == "rag_direct"
    assert decision.must_mark_inference is False


def test_project_stays_inside_workspace():
    workspace = Path("D:/kf/xiangmu").resolve()
    assert workspace.exists()
