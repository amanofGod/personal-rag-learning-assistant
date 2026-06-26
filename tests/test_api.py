from fastapi.testclient import TestClient
import asyncio
import httpx
import json
from pathlib import Path
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from app.main import app, _build_profile_answer, _expand_query_for_search, _select_used_results, _serialize_result
from app.core.config import settings
from app.agent.document_selector import DocumentSelection
from app.agent.query_normalizer import split_multi_questions
from app.chat.service import _build_rag_system_prompt, _format_source_location
from app.documents.service import cancel_import_job, run_import_job, start_import_job
from app.documents.profiles import save_document_profile
from app.storage.database import ChunkRecord, replace_chunks


def _ingest_rag_test_document(client: TestClient) -> None:
    client.post(
        "/api/documents/ingest",
        files={
            "file": (
                f"rag-test-{uuid4().hex}.txt",
                b"RAG retrieves related chunks before asking the model to answer.",
                "text/plain",
            )
        },
    )


def _ingest_unique_text(client: TestClient, text: str) -> None:
    client.post(
        "/api/documents/ingest",
        files={
            "file": (
                f"agent-test-{uuid4().hex}.txt",
                text.encode("utf-8"),
                "text/plain",
            )
        },
    )


def _minimal_docx_bytes(body_xml: str) -> bytes:
    from io import BytesIO

    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        archive.writestr(
            "word/document.xml",
            f"""
            <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
              <w:body>
                {body_xml}
              </w:body>
            </w:document>
            """,
        )
    return buffer.getvalue()


def _docx_paragraph(text: str, *, style: str | None = None) -> str:
    style_xml = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f"<w:p>{style_xml}<w:r><w:t>{text}</w:t></w:r></w:p>"


def _docx_table(rows: list[list[str]]) -> str:
    row_xml = []
    for row in rows:
        cells = "".join(f"<w:tc><w:p><w:r><w:t>{cell}</w:t></w:r></w:p></w:tc>" for cell in row)
        row_xml.append(f"<w:tr>{cells}</w:tr>")
    return f"<w:tbl>{''.join(row_xml)}</w:tbl>"


class FakeLlmResponse:
    def __init__(self, content: str):
        self.content = content

    def raise_for_status(self):
        return None

    def json(self):
        return {"choices": [{"message": {"content": self.content}}]}


def _poll_import_job(client: TestClient, job_id: str, attempts: int = 20) -> dict:
    for _ in range(attempts):
        response = client.get(f"/api/documents/import-jobs/{job_id}")
        assert response.status_code == 200
        payload = response.json()
        if payload["status"] in {"completed", "failed"}:
            return payload
    return payload


def test_health_endpoint_reports_ok():
    client = TestClient(app)

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_tests_use_isolated_project_local_database():
    database_path = settings.database_path.resolve()

    assert settings.workspace_root.resolve() in database_path.parents
    assert ".test_runtime" in database_path.parts
    assert database_path.name == "app.db"


def test_tests_disable_server_llm_config_from_real_env():
    has_llm_base_url = bool(settings.llm_base_url)
    has_llm_api_key = bool(settings.llm_api_key)
    has_llm_model = bool(settings.llm_model)

    assert settings.embedding_provider == "hash"
    assert settings.embedding_api_key is None
    assert has_llm_base_url is False
    assert has_llm_api_key is False
    assert has_llm_model is False


def test_index_uses_cache_busted_app_script_and_legacy_mode_fallback():
    client = TestClient(app)

    response = client.get("/")

    assert response.status_code == 200
    html = response.text
    assert '/assets/app.js?v=' in html
    assert 'id="chatAnswerModeSelect"' in html
    assert 'id="answerModeSelect"' in html
    assert 'hidden' in html


def test_search_endpoint_accepts_empty_knowledge_base():
    client = TestClient(app)

    response = client.post("/api/search", json={"query": "RAG 是什么？", "top_k": 3})

    assert response.status_code == 200
    assert response.json()["query"] == "RAG 是什么？"
    assert "results" in response.json()


def test_search_endpoint_exposes_structure_trace_for_knowledge_blocks():
    client = TestClient(app)
    _ingest_unique_text(
        client,
        """九、NAT 技术
NAT 的作用：
1. 将私有地址转换为公网地址。
2. 让内网主机能够访问互联网。
常见 NAT 类型：
1. 静态 NAT：一个私有地址固定映射到一个公网地址。
2. 动态 NAT：私有地址从公网地址池中动态选择地址进行转换。
3. PAT：多个私有地址通过不同端口复用同一个公网地址。""",
    )

    response = client.post("/api/search", json={"query": "NAT 有什么作用？有哪些类型？", "top_k": 10})

    assert response.status_code == 200
    results = response.json()["results"]
    result_types = [result["metadata"].get("element_type") for result in results]
    assert "list_block" in result_types, result_types
    assert all("structure_score" in result for result in results)
    combined = "\n".join(result["content"] for result in results)
    assert "将私有地址转换为公网地址" in combined
    assert "静态 NAT" in combined
    assert "PAT" in combined


def test_scan_folder_lists_supported_files_and_filters_heavy_directories():
    source_dir = settings.data_dir / "scan-source"
    source_dir.mkdir(parents=True)
    (source_dir / "lesson.txt").write_text("NAT 复习资料", encoding="utf-8")
    (source_dir / "notes.docx").write_bytes(_minimal_docx_bytes(_docx_paragraph("SNMP 不是路由协议")))
    (source_dir / "unsupported.pdf").write_text("pdf", encoding="utf-8")
    (source_dir / "node_modules").mkdir()
    (source_dir / "node_modules" / "ignored.txt").write_text("should skip", encoding="utf-8")
    (source_dir / ".git").mkdir()
    (source_dir / ".git" / "ignored.md").write_text("should skip", encoding="utf-8")
    client = TestClient(app)

    response = client.post("/api/documents/scan-folder", json={"folder_path": str(source_dir)})

    assert response.status_code == 200
    payload = response.json()
    assert payload["summary"]["supported"] == 2
    assert payload["summary"]["unsupported"] == 1
    assert payload["summary"]["filtered"] == 2
    file_names = {Path(item["path"]).name for item in payload["files"]}
    assert file_names == {"lesson.txt", "notes.docx"}
    assert all(item["import_status"] == "new" for item in payload["files"])


def test_import_batch_tracks_job_and_skips_unchanged_files_on_second_run():
    source_dir = settings.data_dir / "batch-source"
    source_dir.mkdir(parents=True)
    first = source_dir / "lesson.txt"
    second = source_dir / "notes.docx"
    first.write_text("NAT 的作用：地址转换。", encoding="utf-8")
    second.write_bytes(_minimal_docx_bytes(_docx_paragraph("SNMP 的组成：管理站、代理、MIB。")))
    client = TestClient(app)

    scan = client.post("/api/documents/scan-folder", json={"folder_path": str(source_dir)}).json()
    response = client.post(
        "/api/documents/import-batch",
        json={"folder_path": str(source_dir), "files": [item["path"] for item in scan["files"]]},
    )

    assert response.status_code == 200
    job = _poll_import_job(client, response.json()["job_id"])
    assert job["status"] == "completed"
    assert job["summary"]["imported"] == 2
    assert job["summary"]["failed"] == 0
    assert {item["status"] for item in job["items"]} == {"completed"}
    documents = client.get("/api/documents").json()["documents"]
    assert len(documents) == 2
    assert all(document["status"] == "ready" for document in documents)
    assert all(document["profile"]["status"] in {"pending", "generating"} for document in documents)

    second_scan = client.post("/api/documents/scan-folder", json={"folder_path": str(source_dir)}).json()
    assert second_scan["summary"]["unchanged"] == 2
    response = client.post(
        "/api/documents/import-batch",
        json={"folder_path": str(source_dir), "files": [item["path"] for item in second_scan["files"]]},
    )
    second_job = _poll_import_job(client, response.json()["job_id"])
    assert second_job["status"] == "completed"
    assert second_job["summary"]["skipped"] == 2
    assert {item["status"] for item in second_job["items"]} == {"skipped"}


def test_import_batch_rebuilds_unchanged_file_when_existing_chunks_are_stale():
    source_dir = settings.data_dir / "stale-index-source"
    source_dir.mkdir(parents=True)
    source_file = source_dir / "backend_engineering_learning_material.docx"
    source_file.write_bytes(
        _minimal_docx_bytes(
            _docx_paragraph("5. 异步任务、日志与异常处理", style="Heading1")
            + _docx_paragraph("文档导入、向量化、批量清理等任务通常比较慢，不适合在 HTTP 请求里一直等待。")
            + _docx_table(
                [
                    ["任务类型", "是否适合异步", "原因"],
                    ["PDF 解析 + 分块 + 向量化", "适合", "耗时长，可能失败，需要进度"],
                ]
            )
        )
    )
    client = TestClient(app)

    first_scan = client.post("/api/documents/scan-folder", json={"folder_path": str(source_dir)}).json()
    first_import = client.post(
        "/api/documents/import-batch",
        json={"folder_path": str(source_dir), "files": [item["path"] for item in first_scan["files"]]},
    )
    first_job = _poll_import_job(client, first_import.json()["job_id"])
    document_id = first_job["items"][0]["document_id"]
    replace_chunks(
        document_id,
        [
            (
                0,
                "旧索引：API 设计、数据库、异步任务全部混在一个大段落里。",
                [0.0] * settings.embedding_dimensions,
                {"element_type": "knowledge_block", "section_title": "配置、日志、依赖注入"},
            )
        ],
    )

    stale_scan = client.post("/api/documents/scan-folder", json={"folder_path": str(source_dir)}).json()
    assert stale_scan["files"][0]["import_status"] == "stale_index"

    second_import = client.post(
        "/api/documents/import-batch",
        json={"folder_path": str(source_dir), "files": [item["path"] for item in stale_scan["files"]]},
    )
    second_job = _poll_import_job(client, second_import.json()["job_id"])

    assert second_job["summary"]["imported"] == 1
    assert second_job["summary"]["skipped"] == 0
    assert second_job["items"][0]["status"] == "completed"
    search = client.post("/api/search", json={"query": "为什么文档导入任务适合异步处理？", "top_k": 5}).json()
    table_source = next(result for result in search["results"] if result["metadata"].get("element_type") == "table_row")
    assert table_source["metadata"]["section_title"] == "5. 异步任务、日志与异常处理"
    assert table_source["source_snippet"] == "PDF 解析 + 分块 + 向量化｜适合｜耗时长，可能失败，需要进度"


def test_import_batch_skips_duplicate_content_even_when_source_path_differs():
    client = TestClient(app)
    content = "学习助手_RAG综合测试资料 duplicate content"
    client.post(
        "/api/documents/ingest",
        files={
            "file": (
                "学习助手_RAG综合测试资料.txt",
                content.encode("utf-8"),
                "text/plain",
            )
        },
    )
    source_dir = settings.data_dir / "duplicate-source"
    source_dir.mkdir(parents=True)
    duplicate_path = source_dir / "学习助手_RAG综合测试资料.txt"
    duplicate_path.write_text(content, encoding="utf-8")

    scan = client.post("/api/documents/scan-folder", json={"folder_path": str(source_dir)}).json()
    response = client.post(
        "/api/documents/import-batch",
        json={"folder_path": str(source_dir), "files": [item["path"] for item in scan["files"]]},
    )
    job = _poll_import_job(client, response.json()["job_id"])

    assert job["status"] == "completed"
    assert job["summary"]["imported"] == 0
    assert job["summary"]["skipped"] == 1
    assert job["items"][0]["status"] == "skipped"
    assert job["items"][0]["error"] == "duplicate_content"
    documents = client.get("/api/documents").json()["documents"]
    assert len(documents) == 1


def test_cancel_import_job_marks_remaining_items_cancelled():
    source_dir = settings.data_dir / "cancel-import-source"
    source_dir.mkdir(parents=True)
    first = source_dir / "first.txt"
    second = source_dir / "second.txt"
    first.write_text("first import candidate", encoding="utf-8")
    second.write_text("second import candidate", encoding="utf-8")

    job = start_import_job(str(source_dir), [str(first), str(second)])
    cancelled = cancel_import_job(job["job_id"])
    asyncio.run(run_import_job(job["job_id"]))

    assert cancelled is not None
    assert job["status"] == "cancelled"
    assert job["summary"]["cancelled"] == 2
    assert {item["status"] for item in job["items"]} == {"cancelled"}


def test_duplicate_document_cleanup_requires_confirmation_and_deletes_selected_duplicate():
    source_a = settings.data_dir / "duplicate-a"
    source_b = settings.data_dir / "duplicate-b"
    source_a.mkdir(parents=True)
    source_b.mkdir(parents=True)
    first = source_a / "same-name.txt"
    second = source_b / "same-name.txt"
    first.write_text("first duplicate-name document", encoding="utf-8")
    second.write_text("second duplicate-name document", encoding="utf-8")
    client = TestClient(app)

    for source_dir, path in ((source_a, first), (source_b, second)):
        scan = client.post("/api/documents/scan-folder", json={"folder_path": str(source_dir)}).json()
        response = client.post(
            "/api/documents/import-batch",
            json={"folder_path": str(source_dir), "files": [str(path)]},
        )
        assert response.status_code == 200
        _poll_import_job(client, response.json()["job_id"])

    documents = client.get("/api/documents").json()["documents"]
    assert len(documents) == 2
    delete_id = documents[0]["id"]
    save_document_profile(delete_id, {"status": "ready", "title": "duplicate profile"})
    assert (settings.profile_dir / f"{delete_id}.json").exists()

    duplicate_response = client.get("/api/documents/duplicates")
    assert duplicate_response.status_code == 200
    duplicate_payload = duplicate_response.json()
    assert duplicate_payload["summary"]["groups"] == 1
    assert duplicate_payload["groups"][0]["duplicate_type"] == "filename"
    assert {document["name"] for document in duplicate_payload["groups"][0]["documents"]} == {"same-name.txt"}

    rejected = client.post(
        "/api/documents/duplicates/cleanup",
        json={"document_ids": [delete_id], "confirm": False},
    )
    assert rejected.status_code == 400

    cleanup = client.post(
        "/api/documents/duplicates/cleanup",
        json={"document_ids": [delete_id], "confirm": True},
    )

    assert cleanup.status_code == 200
    assert cleanup.json()["deleted"] == [delete_id]
    remaining = client.get("/api/documents").json()["documents"]
    assert len(remaining) == 1
    assert remaining[0]["id"] != delete_id
    assert not (settings.profile_dir / f"{delete_id}.json").exists()


def test_regenerate_profile_endpoint_sets_pending_when_model_is_not_configured():
    client = TestClient(app)
    ingest_response = client.post(
        "/api/documents/ingest",
        files={"file": ("profile-regenerate.txt", b"profile regenerate content", "text/plain")},
    )
    document_id = ingest_response.json()["document_id"]
    save_document_profile(document_id, {"status": "failed", "message": "old failure"})

    response = client.post(f"/api/documents/{document_id}/profile/regenerate", json={})

    assert response.status_code == 200
    payload = response.json()
    assert payload["document_id"] == document_id
    assert payload["profile"]["status"] == "pending"
    assert "API" in payload["profile"]["message"]


def test_chat_does_not_echo_per_request_api_key():
    client = TestClient(app)

    response = client.post(
        "/api/chat",
        json={
            "question": "RAG 是什么？",
            "top_k": 1,
            "llm_config": {"api_key": "secret-key-for-test"},
        },
    )

    assert response.status_code == 200
    assert "secret-key-for-test" not in response.text


def test_learning_assistant_routes_system_question_without_rag():
    client = TestClient(app)

    response = client.post(
        "/api/chat",
        json={
            "question": "你是什么大模型？",
            "top_k": 3,
            "llm_config": {
                "base_url": "https://example.invalid/v1",
                "api_key": "secret-key-for-test",
                "model": "test-model",
            },
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["used_llm"] is False
    assert payload["sources"] == []
    assert payload["trace"]["route"] == "system_question"
    assert payload["trace"]["mode"] == "learning_assistant"
    assert "test-model" in payload["answer"]
    assert "未基于知识库引用" not in payload["answer"]
    assert "secret-key-for-test" not in response.text


def test_study_plan_questions_use_llm_with_ready_document_profile(monkeypatch):
    async def fake_generate_profile(*args, **kwargs):
        return {
            "status": "ready",
            "title": "网络综合复习资料",
            "summary": "这份资料覆盖 RIP/OSPF、NAT、SNMP、TCP/UDP 等网络考试内容。",
            "outline": ["路由协议", "地址转换", "网络管理"],
            "core_points": ["RIP 和 OSPF 的区别", "NAT 的作用与类型", "SNMP 的组成"],
            "keywords": ["RIP", "OSPF", "NAT", "SNMP"],
            "study_points": ["掌握 RIP 与 OSPF 的区别", "理解 NAT 的作用和三种类型", "记住 SNMP 的三个组成"],
            "possible_exam_points": ["可能考 NAT 的作用", "可能考 SNMP 是否路由协议"],
        }

    async def fake_post(*args, **kwargs):
        messages = kwargs["json"]["messages"]
        user_content = messages[-1]["content"]
        if "30 分钟" in user_content:
            return FakeLlmResponse("30 分钟计划：先看 NAT，再看 SNMP，最后用 RIP/OSPF 自测。")
        if "一小时" in user_content:
            return FakeLlmResponse("一小时计划：先系统复习 RIP/OSPF，再复习 NAT，最后复盘 SNMP。")
        return FakeLlmResponse("完整复习计划：第一轮看 RIP/OSPF，第二轮看 NAT，第三轮看 SNMP。")

    monkeypatch.setattr("app.documents.service.generate_document_profile", fake_generate_profile)
    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    client = TestClient(app)
    client.post(
        "/api/documents/ingest",
        files={
            "file": (
                f"study-plan-{uuid4().hex}.txt",
                "RIP OSPF NAT SNMP TCP UDP 复习资料。".encode("utf-8"),
                "text/plain",
            )
        },
    )

    answers = []
    for question in (
        "我只剩 30 分钟复习，应该怎么安排？",
        "考前一小时我应该先看什么？",
        "帮我安排一下这份资料的复习计划。",
    ):
        response = client.post(
            "/api/chat",
            json={
                "question": question,
                "top_k": 3,
                "llm_config": {
                    "base_url": "https://example.com/v1",
                    "api_key": "test-key",
                    "model": "test-model",
                },
            },
        )

        assert response.status_code == 200
        payload = response.json()
        trace = payload["trace"]
        assert payload["sources"] == []
        assert trace["route"] == "profile_generation"
        assert trace["profile_used"] is True
        assert trace["answer_generation"] == "llm_from_document_profile"
        assert trace["llm_used"] is True
        assert trace["profile_source"]
        assert "matched_study_plan_pattern" in trace["route_reason"]
        assert "NAT" in payload["answer"]
        assert "SNMP" in payload["answer"]
        assert "未基于知识库引用" not in payload["answer"]
        answers.append(payload["answer"])
    assert len(set(answers)) == 3


def test_profile_generation_normalizes_markdown_symbols(monkeypatch):
    async def fake_generate_profile(*args, **kwargs):
        return {
            "status": "ready",
            "title": "网络复习资料",
            "summary": "资料覆盖 NAT 和 SNMP。",
            "outline": ["NAT", "SNMP"],
            "core_points": ["NAT 类型", "SNMP 组成"],
            "keywords": ["NAT", "SNMP"],
            "study_points": ["复习 NAT", "复习 SNMP"],
            "possible_exam_points": ["可能考 NAT"],
        }

    async def fake_post(*args, **kwargs):
        return FakeLlmResponse(
            "### 30分钟冲刺\n\n---\n\n- **0-10分钟**：先看 **NAT**。\n- **10-20分钟**：再看 **SNMP**。"
        )

    monkeypatch.setattr("app.documents.service.generate_document_profile", fake_generate_profile)
    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    client = TestClient(app)
    client.post(
        "/api/documents/ingest",
        files={
            "file": (
                f"plain-answer-{uuid4().hex}.txt",
                "NAT SNMP 复习资料。".encode("utf-8"),
                "text/plain",
            )
        },
    )

    response = client.post(
        "/api/chat",
        json={
            "question": "我只剩 30 分钟复习，应该怎么安排？",
            "top_k": 3,
            "llm_config": {
                "base_url": "https://example.com/v1",
                "api_key": "test-key",
                "model": "test-model",
            },
        },
    )

    assert response.status_code == 200
    answer = response.json()["answer"]
    assert "###" not in answer
    assert "**" not in answer
    assert "---" not in answer
    assert "- " not in answer
    assert "30分钟冲刺" in answer
    assert "NAT" in answer
    assert "SNMP" in answer


def test_study_plan_uses_local_profile_template_without_api_key(monkeypatch):
    async def fake_generate_profile(*args, **kwargs):
        return {
            "status": "ready",
            "title": "网络综合复习资料",
            "summary": "这份资料覆盖 RIP/OSPF、NAT、SNMP。",
            "outline": ["路由协议", "地址转换", "网络管理"],
            "core_points": ["RIP 和 OSPF 的区别", "NAT 的作用与类型", "SNMP 的组成"],
            "keywords": ["RIP", "OSPF", "NAT", "SNMP"],
            "study_points": ["掌握 RIP 与 OSPF 的区别", "理解 NAT 的作用和三种类型"],
            "possible_exam_points": ["可能考 NAT 的作用"],
        }

    monkeypatch.setattr("app.documents.service.generate_document_profile", fake_generate_profile)
    client = TestClient(app)
    client.post(
        "/api/documents/ingest",
        files={
            "file": (
                f"study-plan-local-{uuid4().hex}.txt",
                "RIP OSPF NAT SNMP 复习资料。".encode("utf-8"),
                "text/plain",
            )
        },
    )

    response = client.post("/api/chat", json={"question": "我只剩 30 分钟复习，应该怎么安排？", "top_k": 3})

    assert response.status_code == 200
    payload = response.json()
    trace = payload["trace"]
    assert trace["route"] == "profile_generation"
    assert trace["answer_generation"] == "local_template_from_document_profile"
    assert trace["llm_used"] is False
    assert "30 分钟复习安排" in payload["answer"]


def test_study_plan_without_documents_routes_to_general_chat():
    client = TestClient(app)

    response = client.post("/api/chat", json={"question": "我只剩 30 分钟复习，应该怎么安排？", "top_k": 3})

    assert response.status_code == 200
    payload = response.json()
    assert payload["sources"] == []
    assert payload["trace"]["route"] == "general_chat"
    assert payload["trace"]["profile_used"] is False
    assert payload["trace"]["answer_generation"] == "general_chat_local_fallback"
    assert payload["trace"]["llm_used"] is False
    assert payload["answer"].count("本回答未基于知识库引用") == 1
    assert "基于资料概览生成" not in payload["answer"]


def test_strict_knowledge_mode_keeps_system_question_in_rag_route():
    client = TestClient(app)

    response = client.post(
        "/api/chat",
        json={
            "question": "你是什么大模型？",
            "top_k": 3,
            "answer_mode": "strict_knowledge",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["trace"]["route"] == "rag"
    assert payload["trace"]["mode"] == "strict_knowledge"


def test_open_chat_mode_uses_general_chat_route_when_no_sources():
    client = TestClient(app)

    response = client.post(
        "/api/chat",
        json={
            "question": "unmatched_ascii_topic_zzzz 是什么？",
            "top_k": 3,
            "answer_mode": "open_chat",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["trace"]["route"] == "general_chat"
    assert payload["trace"]["mode"] == "open_chat"
    assert payload["trace"]["fallback_reason"] == "llm_not_configured"


def test_learning_assistant_routes_time_question_without_rag():
    client = TestClient(app)

    response = client.post(
        "/api/chat",
        json={
            "question": "现在几点？",
            "top_k": 3,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["sources"] == []
    assert payload["trace"]["route"] == "utility_question"
    assert payload["trace"]["fallback"] is False
    assert "现在是" in payload["answer"]


def test_strict_knowledge_mode_keeps_time_question_in_rag_route():
    client = TestClient(app)

    response = client.post(
        "/api/chat",
        json={
            "question": "现在几点？",
            "top_k": 3,
            "answer_mode": "strict_knowledge",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["trace"]["route"] == "rag"
    assert payload["trace"]["mode"] == "strict_knowledge"


def test_llm_test_requires_connection_fields():
    client = TestClient(app)

    response = client.post("/api/llm/test", json={})

    assert response.status_code == 200
    payload = response.json()
    assert payload["ok"] is False
    assert "Base URL" in payload["message"]


def test_llm_test_does_not_echo_api_key(monkeypatch):
    async def fail_post(*args, **kwargs):
        raise httpx.ConnectError("network unavailable")

    monkeypatch.setattr(httpx.AsyncClient, "post", fail_post)
    client = TestClient(app)

    response = client.post(
        "/api/llm/test",
        json={
            "base_url": "https://example.invalid/v1",
            "api_key": "secret-key-for-test",
            "model": "test-model",
        },
    )

    assert response.status_code == 200
    assert response.json()["ok"] is False
    assert "secret-key-for-test" not in response.text


def test_chat_response_includes_rag_trace():
    client = TestClient(app)
    _ingest_rag_test_document(client)

    response = client.post("/api/chat", json={"question": "RAG 是什么？", "top_k": 3})

    assert response.status_code == 200
    trace = response.json()["trace"]
    assert trace["top_k"] == 3
    assert "retrieved_count" in trace
    assert "used_llm" in trace
    assert "answer_generation" in trace
    assert "llm_used" in trace
    assert "profile_source" in trace
    assert trace["fallback"] is True
    assert trace["fallback_reason"] == "llm_not_configured"
    assert isinstance(trace["elapsed_ms"], int)
    assert isinstance(trace["sources"], list)


def test_docx_table_rows_keep_section_table_and_row_metadata():
    client = TestClient(app)
    content = _minimal_docx_bytes(
        _docx_paragraph("5. 异步任务、日志与异常处理", style="Heading1")
        + _docx_paragraph("文档导入、向量化、批量清理等任务通常比较慢，不适合在 HTTP 请求里一直等待。")
        + _docx_table(
            [
                ["任务类型", "是否适合异步", "原因"],
                ["PDF 解析 + 分块 + 向量化", "适合", "耗时长，可能失败，需要进度"],
                ["生成文本摘要", "不一定", "速度快，可同步完成"],
            ]
        )
    )

    ingest = client.post(
        "/api/documents/ingest",
        files={"file": ("backend_engineering_learning_material.docx", content, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert ingest.status_code == 200

    response = client.post("/api/chat", json={"question": "为什么文档导入任务适合异步处理？", "top_k": 3})

    assert response.status_code == 200
    payload = response.json()
    table_source = next(source for source in payload["sources"] if source["metadata"].get("element_type") == "table_row")
    metadata = table_source["metadata"]
    assert metadata["section_title"] == "5. 异步任务、日志与异常处理"
    assert metadata["table_index_in_section"] == 1
    assert metadata["row_index"] == 1
    assert metadata["column_headers"] == ["任务类型", "是否适合异步", "原因"]
    assert metadata["source_snippet"] == "PDF 解析 + 分块 + 向量化｜适合｜耗时长，可能失败，需要进度"
    assert metadata["retrieval_text"].startswith("在“5. 异步任务、日志与异常处理”中，表格说明")
    assert "表格说明" in table_source["content"]
    assert "PDF 解析 + 分块 + 向量化" in table_source["content"]


def test_document_elements_endpoint_returns_parser_debug_elements():
    client = TestClient(app)
    content = _minimal_docx_bytes(
        _docx_paragraph("5. 异步任务、日志与异常处理", style="Heading1")
        + _docx_paragraph("文档导入、向量化、批量清理等任务通常比较慢，不适合在 HTTP 请求里一直等待。")
        + _docx_table(
            [
                ["任务类型", "是否适合异步", "原因"],
                ["PDF 解析 + 分块 + 向量化", "适合", "耗时长，可能失败，需要进度"],
            ]
        )
    )
    ingest = client.post(
        "/api/documents/ingest",
        files={"file": ("backend_engineering_learning_material.docx", content, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    document_id = ingest.json()["document_id"]

    response = client.get(f"/api/documents/{document_id}/elements")

    assert response.status_code == 200
    payload = response.json()
    assert payload["document_id"] == document_id
    assert payload["parser_version"] == "docx_struct_v2"
    paragraph = next(element for element in payload["elements"] if element["element_type"] == "paragraph")
    assert paragraph["section_title"] == "5. 异步任务、日志与异常处理"
    assert paragraph["location"] == "正文 1"
    assert paragraph["source_snippet"].startswith("文档导入、向量化")
    table_row = next(element for element in payload["elements"] if element["element_type"] == "table_row")
    assert table_row["location"] == "表格一 · 第 1 行"
    assert table_row["source_snippet"] == "PDF 解析 + 分块 + 向量化｜适合｜耗时长，可能失败，需要进度"
    assert table_row["column_headers"] == ["任务类型", "是否适合异步", "原因"]


def test_reindex_document_endpoint_rebuilds_chunks_from_source_file():
    client = TestClient(app)
    content = _minimal_docx_bytes(
        _docx_paragraph("5. 异步任务、日志与异常处理", style="Heading1")
        + _docx_paragraph("文档导入、向量化、批量清理等任务通常比较慢，不适合在 HTTP 请求里一直等待。")
        + _docx_table(
            [
                ["任务类型", "是否适合异步", "原因"],
                ["PDF 解析 + 分块 + 向量化", "适合", "耗时长，可能失败，需要进度"],
            ]
        )
    )
    ingest = client.post(
        "/api/documents/ingest",
        files={"file": ("backend_engineering_learning_material.docx", content, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    document_id = ingest.json()["document_id"]
    replace_chunks(
        document_id,
        [
            (
                0,
                "旧索引：API 设计、数据库、异步任务全部混在一个大段落里。",
                [0.0] * settings.embedding_dimensions,
                {"element_type": "paragraph", "section_title": "配置、日志、依赖注入"},
            )
        ],
    )

    response = client.post(f"/api/documents/{document_id}/reindex", json={})

    assert response.status_code == 200
    payload = response.json()
    assert payload["document_id"] == document_id
    assert payload["status"] == "ready"
    assert payload["parser_version"] == "docx_struct_v2"
    assert payload["chunk_count"] >= 2
    elements = client.get(f"/api/documents/{document_id}/elements").json()["elements"]
    table_row = next(element for element in elements if element["element_type"] == "table_row")
    assert table_row["section_title"] == "5. 异步任务、日志与异常处理"
    assert table_row["source_snippet"] == "PDF 解析 + 分块 + 向量化｜适合｜耗时长，可能失败，需要进度"


def test_chat_used_sources_prefer_same_section_evidence():
    client = TestClient(app)
    content = _minimal_docx_bytes(
        _docx_paragraph("3. API 设计与请求响应规范", style="Heading1")
        + _docx_paragraph("上传文档接口可以返回 job_id，前端轮询进度。")
        + _docx_paragraph("5. 异步任务、日志与异常处理", style="Heading1")
        + _docx_paragraph("文档导入、向量化、批量清理等任务通常比较慢，不适合在 HTTP 请求里一直等待。")
        + _docx_table(
            [
                ["任务类型", "是否适合异步", "原因"],
                ["PDF 解析 + 分块 + 向量化", "适合", "耗时长，可能失败，需要进度"],
                ["上传小文本并保存", "不一定", "速度快，可同步完成"],
            ]
        )
        + _docx_paragraph("6. 权限、安全与配置管理", style="Heading1")
        + _docx_paragraph("部署时要考虑启动命令、端口、防火墙、反向代理和日志目录。")
    )
    ingest = client.post(
        "/api/documents/ingest",
        files={"file": ("backend_engineering_learning_material.docx", content, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert ingest.status_code == 200

    response = client.post("/api/chat", json={"question": "为什么文档导入任务适合异步处理？", "top_k": 5})

    assert response.status_code == 200
    payload = response.json()
    assert payload["sources"]
    assert len(payload["sources"]) <= 3
    sections = {source["metadata"].get("section_title") for source in payload["sources"]}
    assert sections == {"5. 异步任务、日志与异常处理"}
    element_types = {source["metadata"].get("element_type") for source in payload["sources"]}
    assert "table_row" in element_types
    assert "paragraph" in element_types
    assert all("部署" not in source["source_snippet"] for source in payload["sources"])


def test_source_location_distinguishes_paragraph_list_and_table_row():
    table_source = ChunkRecord(
        id=1,
        document_id=1,
        document_name="backend_engineering_learning_material.docx",
        chunk_index=3,
        content="retrieval text",
        embedding=[],
        metadata={
            "section_title": "5. 异步任务、日志与异常处理",
            "element_type": "table_row",
            "table_index_in_section": 1,
            "row_index": 2,
        },
    )
    list_source = ChunkRecord(
        id=2,
        document_id=1,
        document_name="backend_engineering_learning_material.docx",
        chunk_index=4,
        content="1. NAT 用于地址转换\n2. NAT 可以节省公网 IP",
        embedding=[],
        metadata={
            "section_title": "NAT 的作用",
            "element_type": "list_block",
        },
    )

    assert _format_source_location(table_source) == "backend_engineering_learning_material.docx · 5. 异步任务、日志与异常处理 · 表格一 · 第 2 行"
    assert _format_source_location(list_source) == "backend_engineering_learning_material.docx · NAT 的作用 · 列表"


def test_why_question_prompt_requires_explanation_strategy():
    prompt = _build_rag_system_prompt("why_explain", None)

    assert "自然段" in prompt
    assert "原因和影响" in prompt
    assert "不要强制使用固定标题" in prompt
    assert "不要逐字摘抄" in prompt


def test_async_import_query_expansion_does_not_force_import_jobs_table_terms():
    expanded = _expand_query_for_search("为什么文档导入任务适合异步处理？")

    assert "PDF 解析" in expanded
    assert "分块" in expanded
    assert "向量化" in expanded
    assert "import_jobs" not in expanded
    assert "cancel_requested" not in expanded


def test_import_jobs_query_expansion_keeps_table_terms_when_user_names_table():
    expanded = _expand_query_for_search("后端项目为什么要用 import_jobs 表？")

    assert "import_jobs" in expanded
    assert "cancel_requested" in expanded


def test_openstack_troubleshooting_query_expansion_covers_common_errors():
    expanded = _expand_query_for_search("OpenStack 常见错误有哪些？")

    for term in (
        "服务状态检查",
        "日志排错",
        "systemctl status",
        "ss -ntlp",
        "journalctl",
        "Connection refused",
        "Timeout",
        "Unauthorized",
        "No valid host",
        "实例创建失败",
        "不能 ping",
        "控制台打不开",
    ):
        assert term in expanded


def test_serialized_sources_include_display_location_and_original_text():
    chunk = ChunkRecord(
        id=1,
        document_id=1,
        document_name="backend_engineering_learning_material.docx",
        chunk_index=3,
        content="在章节中，表格说明：任务类型：PDF 解析 + 分块 + 向量化，是否适合异步：适合，原因：耗时长，可能失败，需要进度。",
        embedding=[],
        metadata={
            "section_title": "5. 异步任务、日志与异常处理",
            "element_type": "table_row",
            "table_index_in_section": 1,
            "row_index": 1,
            "source_snippet": "PDF 解析 + 分块 + 向量化｜适合｜耗时长，可能失败，需要进度",
        },
    )
    from app.retrieval.search import SearchResult

    result = SearchResult(chunk=chunk, score=0.9, vector_score=0.2, keyword_score=1.0, structure_score=0.5, matched_terms=[])

    serialized = _serialize_result(result)

    assert serialized["location"] == "backend_engineering_learning_material.docx · 5. 异步任务、日志与异常处理 · 表格一 · 第 1 行"
    assert serialized["source_snippet"] == "PDF 解析 + 分块 + 向量化｜适合｜耗时长，可能失败，需要进度"


def test_used_sources_keep_supporting_sources_in_anchor_section_for_why_question():
    from app.retrieval.search import SearchResult

    table_source = ChunkRecord(
        id=1,
        document_id=1,
        document_name="backend_engineering_learning_material.docx",
        chunk_index=1,
        content="在“5. 异步任务、日志与异常处理”中，表格说明：PDF 解析 + 分块 + 向量化适合异步。",
        embedding=[],
        metadata={
            "section_title": "5. 异步任务、日志与异常处理",
            "element_type": "table_row",
            "table_index_in_section": 1,
            "row_index": 1,
        },
    )
    off_section_high_score = ChunkRecord(
        id=2,
        document_id=1,
        document_name="backend_engineering_learning_material.docx",
        chunk_index=2,
        content="在“3. API 设计与请求响应规范”中：上传文档接口返回 job_id，前端轮询进度。",
        embedding=[],
        metadata={"section_title": "3. API 设计与请求响应规范", "element_type": "paragraph", "paragraph_index": 1},
    )
    same_section_paragraph = ChunkRecord(
        id=3,
        document_id=1,
        document_name="backend_engineering_learning_material.docx",
        chunk_index=3,
        content="在“5. 异步任务、日志与异常处理”中：文档导入、向量化任务通常比较慢，不适合在 HTTP 请求里一直等待。",
        embedding=[],
        metadata={"section_title": "5. 异步任务、日志与异常处理", "element_type": "paragraph", "paragraph_index": 1},
    )
    same_section_extra = ChunkRecord(
        id=4,
        document_id=1,
        document_name="backend_engineering_learning_material.docx",
        chunk_index=4,
        content="在“5. 异步任务、日志与异常处理”中：日志至少要记录任务开始、进度、完成、失败。",
        embedding=[],
        metadata={"section_title": "5. 异步任务、日志与异常处理", "element_type": "paragraph", "paragraph_index": 2},
    )
    selection = DocumentSelection("none", None, None, None, [], "no_document_match", [])
    results = [
        SearchResult(table_source, 0.8, 0.2, 1.0, 0.5, []),
        SearchResult(off_section_high_score, 0.95, 0.4, 1.0, 0.2, []),
        SearchResult(same_section_paragraph, 0.7, 0.2, 0.8, 0.3, []),
        SearchResult(same_section_extra, 0.65, 0.2, 0.8, 0.3, []),
    ]

    selected = _select_used_results(results, selection, query="为什么文档导入任务适合异步处理？")

    assert len(selected) == 2
    assert [result.chunk.metadata["section_title"] for result in selected] == [
        "5. 异步任务、日志与异常处理",
        "5. 异步任务、日志与异常处理",
    ]


def test_used_sources_exclude_overview_blocks_when_direct_nat_section_exists():
    from app.retrieval.search import SearchResult

    overview = ChunkRecord(
        id=1,
        document_id=1,
        document_name="学习助手_RAG综合测试资料.txt",
        chunk_index=1,
        content="学习重点：NAT 的作用和类型。",
        embedding=[],
        metadata={"section_title": "十四、本资料学习重点", "element_type": "list_block"},
    )
    review_order = ChunkRecord(
        id=2,
        document_id=1,
        document_name="学习助手_RAG综合测试资料.txt",
        chunk_index=2,
        content="如果时间有限，可以按以下顺序复习：然后理解 NAT、防火墙、ACL 的作用。",
        embedding=[],
        metadata={"section_title": "如果时间有限，可以按以下顺序复习：", "element_type": "list_block"},
    )
    direct = ChunkRecord(
        id=3,
        document_id=1,
        document_name="学习助手_RAG综合测试资料.txt",
        chunk_index=3,
        content="NAT 的作用：将私有地址转换为公网地址；让内网主机访问互联网；节省公网 IP。",
        embedding=[],
        metadata={"section_title": "九、NAT 技术", "element_type": "list_block", "block_type": "purpose"},
    )
    selection = DocumentSelection("none", None, None, None, [], "no_document_match", [])

    selected = _select_used_results(
        [
            SearchResult(overview, 0.8, 0.7, 0.2, 0.1, ["nat"]),
            SearchResult(review_order, 0.7, 0.6, 0.2, 0.1, ["nat"]),
            SearchResult(direct, 0.6, 0.5, 0.3, 0.45, ["nat"]),
        ],
        selection,
        query="NAT 有什么作用？",
    )

    assert selected
    assert {result.chunk.metadata["section_title"] for result in selected} == {"九、NAT 技术"}


def test_used_sources_for_error_question_exclude_component_rows():
    from app.retrieval.search import SearchResult

    error_row = ChunkRecord(
        id=1,
        document_id=1,
        document_name="openstack_cloud_learning_material.docx",
        chunk_index=1,
        content="实例创建失败｜计算节点资源不足或服务异常｜openstack server show、nova-compute 日志",
        embedding=[],
        metadata={"section_title": "5. VNC 控制台与网络连通", "element_type": "table_row", "row_index": 4},
    )
    horizon_row = ChunkRecord(
        id=2,
        document_id=1,
        document_name="openstack_cloud_learning_material.docx",
        chunk_index=2,
        content="Horizon｜Web 控制台｜图形化管理资源",
        embedding=[],
        metadata={"section_title": "1. OpenStack 总体认识", "element_type": "table_row", "row_index": 6},
    )
    glance_row = ChunkRecord(
        id=3,
        document_id=1,
        document_name="openstack_cloud_learning_material.docx",
        chunk_index=3,
        content="Glance｜镜像仓库｜保存 CentOS、Ubuntu 等系统镜像",
        embedding=[],
        metadata={"section_title": "1. OpenStack 总体认识", "element_type": "table_row", "row_index": 3},
    )
    selection = DocumentSelection("none", None, None, None, [], "no_document_match", [])

    selected = _select_used_results(
        [
            SearchResult(horizon_row, 0.9, 0.8, 0.1, 0.1, ["openstack"]),
            SearchResult(glance_row, 0.85, 0.8, 0.1, 0.1, ["openstack"]),
            SearchResult(error_row, 0.7, 0.6, 0.3, 0.2, ["openstack", "失败"]),
        ],
        selection,
        query="OpenStack 常见错误有哪些？",
    )

    assert selected
    assert len(selected) == 1
    assert selected[0].chunk.content.startswith("实例创建失败")


def test_used_sources_for_docker_difference_exclude_dockerfile_neighbor():
    from app.retrieval.search import SearchResult

    image_row = ChunkRecord(
        id=1,
        document_id=1,
        document_name="linux_git_docker_learning_material.docx",
        chunk_index=1,
        content="Image｜镜像｜应用运行环境模板",
        embedding=[],
        metadata={
            "section_title": "6. Docker 基础概念与命令",
            "element_type": "table_row",
            "row_index": 1,
            "source_snippet": "Image｜镜像｜应用运行环境模板",
        },
    )
    container_row = ChunkRecord(
        id=2,
        document_id=1,
        document_name="linux_git_docker_learning_material.docx",
        chunk_index=2,
        content="Container｜容器｜镜像运行后的实例",
        embedding=[],
        metadata={
            "section_title": "6. Docker 基础概念与命令",
            "element_type": "table_row",
            "row_index": 2,
            "source_snippet": "Container｜容器｜镜像运行后的实例",
        },
    )
    dockerfile_row = ChunkRecord(
        id=3,
        document_id=1,
        document_name="linux_git_docker_learning_material.docx",
        chunk_index=3,
        content="Dockerfile｜构建镜像的说明书",
        embedding=[],
        metadata={
            "section_title": "6. Docker 基础概念与命令",
            "element_type": "table_row",
            "row_index": 3,
            "source_snippet": "Dockerfile｜构建镜像的说明书",
        },
    )
    selection = DocumentSelection("none", None, None, None, [], "no_document_match", [])

    selected = _select_used_results(
        [
            SearchResult(dockerfile_row, 0.95, 0.8, 0.4, 0.2, ["Docker"]),
            SearchResult(container_row, 0.9, 0.8, 0.4, 0.2, ["Container"]),
            SearchResult(image_row, 0.88, 0.8, 0.4, 0.2, ["Image"]),
        ],
        selection,
        query="Docker 镜像和容器有什么区别？",
    )

    contents = [result.chunk.content for result in selected]
    assert any("Image" in content for content in contents)
    assert any("Container" in content for content in contents)
    assert not any("Dockerfile" in content for content in contents)


def test_txt_consecutive_numbered_items_are_list_block_not_titles():
    client = TestClient(app)
    text = "\n".join(
        [
            "NAT 的作用",
            "1. NAT 用于地址转换",
            "2. NAT 可以节省公网 IP",
            "3. NAT 可以隐藏内部网络结构",
        ]
    )

    response = client.post(
        "/api/documents/ingest",
        files={"file": ("nat-notes.txt", text.encode("utf-8"), "text/plain")},
    )

    assert response.status_code == 200
    search = client.post("/api/search", json={"query": "NAT 有什么作用？", "top_k": 3}).json()
    list_result = next(result for result in search["results"] if result["metadata"].get("element_type") == "list_block")
    assert "NAT 用于地址转换" in list_result["source_snippet"]
    assert "NAT 可以隐藏内部网络结构" in list_result["source_snippet"]


def test_txt_single_numbered_heading_sets_section_title():
    client = TestClient(app)
    text = "\n".join(
        [
            "5. 异步任务、日志与异常处理",
            "文档导入、向量化、批量清理等任务通常比较慢，不适合在 HTTP 请求里一直等待。",
        ]
    )

    response = client.post(
        "/api/documents/ingest",
        files={"file": ("backend-notes.txt", text.encode("utf-8"), "text/plain")},
    )

    assert response.status_code == 200
    search = client.post("/api/search", json={"query": "为什么文档导入任务适合异步处理？", "top_k": 3}).json()
    paragraph_result = next(result for result in search["results"] if result["metadata"].get("element_type") == "paragraph")
    assert paragraph_result["metadata"]["section_title"] == "5. 异步任务、日志与异常处理"


def test_upload_only_accepts_txt_and_docx():
    client = TestClient(app)

    response = client.post(
        "/api/documents/ingest",
        files={"file": ("slides.pptx", b"fake", "application/vnd.openxmlformats-officedocument.presentationml.presentation")},
    )

    assert response.status_code == 400
    assert "只支持 .txt 和 .docx 文件" in response.json()["detail"]


def test_ingest_document_succeeds_when_profile_is_pending_without_llm():
    client = TestClient(app)

    response = client.post(
        "/api/documents/ingest",
        files={
            "file": (
                f"profile-pending-{uuid4().hex}.txt",
                "RIP 和 OSPF 路由引入复习资料。".encode("utf-8"),
                "text/plain",
            )
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ready"
    assert payload["profile"]["status"] == "pending"
    assert "需要配置大模型" in payload["profile"]["message"]


def test_upload_filename_is_sanitized_inside_upload_dir():
    client = TestClient(app)

    response = client.post(
        "/api/documents/ingest",
        files={"file": ("../evil.txt", b"path traversal content", "text/plain")},
    )

    assert response.status_code == 200
    document = client.get("/api/documents").json()["documents"][0]
    source_path = Path(document["source_path"]).resolve()
    upload_dir = settings.upload_dir.resolve()
    assert upload_dir in source_path.parents
    assert source_path.name == "evil.txt"


def test_upload_rejects_files_over_configured_size(monkeypatch):
    monkeypatch.setattr(settings, "max_document_bytes", 4)
    client = TestClient(app)

    response = client.post(
        "/api/documents/ingest",
        files={"file": ("large.txt", b"12345", "text/plain")},
    )

    assert response.status_code == 400
    assert "文件大小超过限制" in response.json()["detail"]


def test_batch_import_rejects_files_over_configured_size(monkeypatch):
    monkeypatch.setattr(settings, "max_document_bytes", 4)
    folder = settings.data_dir / "oversize-import" / uuid4().hex
    folder.mkdir(parents=True, exist_ok=True)
    source = folder / "large.txt"
    source.write_text("12345", encoding="utf-8")
    client = TestClient(app)

    response = client.post(
        "/api/documents/import-batch",
        json={"folder_path": str(folder), "files": [str(source)]},
    )

    assert response.status_code == 200
    job = _poll_import_job(client, response.json()["job_id"])
    assert job["status"] == "failed"
    assert job["summary"]["failed"] == 1
    assert "文件大小超过限制" in job["items"][0]["error"]


def test_ingest_document_generates_profile_when_llm_config_is_available(monkeypatch):
    async def fake_generate_profile(*args, **kwargs):
        return {
            "status": "ready",
            "title": "路由复习资料",
            "summary": "这份资料讲 RIP 和 OSPF 路由引入。",
            "outline": ["RIP", "OSPF"],
            "core_points": ["理解路由引入目的"],
            "keywords": ["RIP", "OSPF", "路由引入"],
            "study_points": ["掌握双向路由引入"],
            "possible_exam_points": ["可能考 RIP 与 OSPF 的互通原因"],
        }

    monkeypatch.setattr("app.documents.service.generate_document_profile", fake_generate_profile)
    client = TestClient(app)

    response = client.post(
        "/api/documents/ingest",
        files={
            "file": (
                f"profile-ready-{uuid4().hex}.txt",
                "RIP 和 OSPF 路由引入复习资料。".encode("utf-8"),
                "text/plain",
            )
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["profile"]["status"] == "ready"
    assert payload["profile"]["title"] == "路由复习资料"


def test_document_overview_question_uses_document_profile(monkeypatch):
    async def fake_generate_profile(*args, **kwargs):
        return {
            "status": "ready",
            "title": "网络测试复习",
            "summary": "这份资料讲网络管理、RIP/OSPF 和防火墙配置。",
            "outline": ["网络管理", "路由协议"],
            "core_points": ["网络管理五大功能", "RIP 与 OSPF 路由引入"],
            "keywords": ["网络管理", "RIP", "OSPF"],
            "study_points": ["掌握网络管理五大功能"],
            "possible_exam_points": ["可能考网络管理五大功能"],
        }

    monkeypatch.setattr("app.documents.service.generate_document_profile", fake_generate_profile)
    client = TestClient(app)
    profile_token = uuid4().hex
    client.post(
        "/api/documents/ingest",
        files={
            "file": (
                f"profile-chat-{uuid4().hex}.txt",
                f"网络管理包含故障管理、计费管理、配置管理、性能管理和安全管理。{profile_token}".encode("utf-8"),
                "text/plain",
            )
        },
    )

    response = client.post("/api/chat", json={"question": "这份资料主要讲什么？", "top_k": 3})

    assert response.status_code == 200
    payload = response.json()
    assert payload["sources"] == []
    assert payload["trace"]["route"] == "profile_overview"
    assert payload["trace"]["answer_generation"] == "profile_overview"
    assert payload["trace"]["profile_used"] is True
    assert "网络管理" in payload["answer"]


def test_profile_answer_is_tailored_to_learning_focus_question():
    profile = {
        "status": "ready",
        "title": "网络复习资料",
        "summary": "这份资料讲网络协议。",
        "core_points": ["RIP 是距离矢量协议"],
        "study_points": ["掌握 RIP 与 OSPF 的区别"],
        "possible_exam_points": ["可能考 NAT 的作用"],
        "keywords": ["RIP", "OSPF", "NAT"],
    }

    answer, used = _build_profile_answer("这份资料的学习重点是什么？", profile)

    assert used is True
    assert "学习重点：" in answer
    assert "掌握 RIP 与 OSPF 的区别" in answer
    assert "核心知识点：" not in answer
    assert "可能考试点" not in answer


def test_profile_answer_builds_30_minute_review_plan():
    profile = {
        "status": "ready",
        "title": "网络复习资料",
        "summary": "这份资料讲网络协议。",
        "core_points": ["RIP 是距离矢量协议"],
        "study_points": ["掌握 RIP 与 OSPF 的区别", "理解 NAT 和 ACL 的作用"],
        "possible_exam_points": ["可能考 NAT 的作用"],
        "keywords": ["RIP", "OSPF", "NAT"],
    }

    answer, used = _build_profile_answer("如果我只剩 30 分钟，应该怎么复习这份资料？", profile)

    assert used is True
    assert "30 分钟复习安排" in answer
    assert "掌握 RIP 与 OSPF 的区别" in answer
    assert "关键词：" not in answer


def test_document_overview_question_selects_profile_by_mentioned_filename(monkeypatch):
    async def fake_generate_profile(*args, **kwargs):
        filename = kwargs["filename"]
        if "企业配置优化" in filename:
            return {
                "status": "ready",
                "title": "企业配置优化",
                "summary": "这份资料主要讲企业网络配置优化和网络设备配置。",
                "outline": ["企业网络", "配置优化"],
                "core_points": ["企业网络配置优化"],
                "keywords": ["企业配置优化", "网络设备"],
                "study_points": ["掌握企业配置优化流程"],
                "possible_exam_points": ["可能考企业配置优化步骤"],
            }
        return {
            "status": "ready",
            "title": "网络测试复习",
            "summary": "这份资料主要讲网络管理、RIP/OSPF 和防火墙配置。",
            "outline": ["网络管理", "路由协议"],
            "core_points": ["网络管理五大功能"],
            "keywords": ["网络管理", "RIP", "OSPF"],
            "study_points": ["掌握网络管理五大功能"],
            "possible_exam_points": ["可能考网络管理五大功能"],
        }

    monkeypatch.setattr("app.documents.service.generate_document_profile", fake_generate_profile)
    client = TestClient(app)
    target_token = uuid4().hex
    distractor_token = uuid4().hex
    target_filename = f"实验7.企业配置优化-{uuid4().hex}.txt"
    client.post(
        "/api/documents/ingest",
        files={
            "file": (
                target_filename,
                f"企业配置优化资料，讲网络设备配置和优化流程。{target_token}".encode("utf-8"),
                "text/plain",
            )
        },
    )
    client.post(
        "/api/documents/ingest",
        files={
            "file": (
                f"第9讲复习-{uuid4().hex}.txt",
                f"网络管理包含故障管理、计费管理、配置管理、性能管理和安全管理。{distractor_token}".encode("utf-8"),
                "text/plain",
            )
        },
    )

    response = client.post("/api/chat", json={"question": f"{target_filename} 这份资料主要讲什么？", "top_k": 3})

    assert response.status_code == 200
    payload = response.json()
    assert payload["trace"]["route"] == "profile_overview"
    assert payload["trace"]["profile_document_name"] == target_filename
    assert "企业配置优化" in payload["answer"]
    assert "网络测试复习" not in payload["answer"]


def test_document_overview_question_does_not_use_other_profile_when_named_document_is_pending(monkeypatch):
    client = TestClient(app)
    target_filename = f"实验7.企业配置优化待生成-{uuid4().hex}.txt"
    client.post(
        "/api/documents/ingest",
        files={
            "file": (
                target_filename,
                f"企业配置优化资料，当前不生成 profile。{uuid4().hex}".encode("utf-8"),
                "text/plain",
            )
        },
    )

    async def fake_generate_profile(*args, **kwargs):
        return {
            "status": "ready",
            "title": "企业配置优化",
            "summary": "这是另一个企业配置优化资料的概览。",
            "outline": ["另一个文档"],
            "core_points": ["另一个文档的重点"],
            "keywords": ["企业配置优化"],
            "study_points": ["另一个文档的学习点"],
            "possible_exam_points": ["另一个文档的考试点"],
        }

    monkeypatch.setattr("app.documents.service.generate_document_profile", fake_generate_profile)
    client.post(
        "/api/documents/ingest",
        files={
            "file": (
                f"实验7.企业配置优化已生成-{uuid4().hex}.txt",
                f"另一个企业配置优化资料。{uuid4().hex}".encode("utf-8"),
                "text/plain",
            )
        },
    )

    response = client.post("/api/chat", json={"question": f"{target_filename} 这份资料主要讲什么？", "top_k": 3})

    assert response.status_code == 200
    payload = response.json()
    assert payload["trace"]["route"] == "profile_overview"
    assert payload["trace"]["profile_used"] is False
    assert payload["trace"]["profile_document_name"] == target_filename
    assert payload["trace"]["answer_generation"] == "profile_overview_fallback_local"
    assert payload["trace"]["fallback_reason"].startswith("profile_overview_fallback")
    assert payload["sources"]
    assert payload["sources"][0]["document_name"] == target_filename
    assert "另一个企业配置优化资料" not in payload["answer"]


def test_document_overview_falls_back_to_retrieved_chunks_without_profile():
    client = TestClient(app)
    token = uuid4().hex
    response = client.post(
        "/api/documents/ingest",
        files={
            "file": (
                f"profile-fallback-local-{uuid4().hex}.txt",
                (
                    "资料概览 fallback 测试材料。"
                    "这份资料主要讲 RAG 的资料导入、文本分块、向量检索、引用来源和回答生成。"
                    f"唯一标记 {token}"
                ).encode("utf-8"),
                "text/plain",
            )
        },
    )
    assert response.status_code == 200

    response = client.post("/api/chat", json={"question": "这份资料主要讲了什么？", "top_k": 3})

    assert response.status_code == 200
    payload = response.json()
    trace = payload["trace"]
    assert payload["sources"]
    assert token in payload["answer"]
    assert "需要先生成 document_profile" not in payload["answer"]
    assert trace["route"] == "profile_overview"
    assert trace["profile_used"] is False
    assert trace["answer_generation"] == "profile_overview_fallback_local"
    assert trace["fallback_reason"] == "profile_overview_fallback_no_ready_profile"
    assert trace["used_source_count"] > 0
    source = payload["sources"][0]
    assert source["document_name"]
    assert source["chunk_id"] is not None
    assert source["chunk_index"] is not None
    assert source["location"]
    assert source["source_snippet"]


def test_document_overview_fallback_uses_llm_when_configured(monkeypatch):
    async def fake_post(*args, **kwargs):
        return FakeLlmResponse("这份资料主要讲 RAG 检索增强生成流程，并说明引用来源要保留。")

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    client = TestClient(app)
    token = uuid4().hex
    response = client.post(
        "/api/documents/ingest",
        files={
            "file": (
                f"profile-fallback-llm-{uuid4().hex}.txt",
                (
                    "LLM fallback 测试材料。"
                    "这份资料讲 RAG 检索增强生成、知识库片段召回和引用来源展示。"
                    f"唯一标记 {token}"
                ).encode("utf-8"),
                "text/plain",
            )
        },
    )
    assert response.status_code == 200

    response = client.post(
        "/api/chat",
        json={
            "question": "这份资料主要讲了什么？",
            "top_k": 3,
            "llm_config": {
                "base_url": "https://example.invalid/v1",
                "api_key": "secret-key-for-test",
                "model": "test-model",
            },
        },
    )

    assert response.status_code == 200
    payload = response.json()
    trace = payload["trace"]
    assert payload["sources"]
    assert payload["used_llm"] is True
    assert payload["answer"] == "这份资料主要讲 RAG 检索增强生成流程，并说明引用来源要保留。"
    assert trace["route"] == "profile_overview"
    assert trace["profile_used"] is False
    assert trace["llm_used"] is True
    assert trace["answer_generation"] == "profile_overview_fallback_with_llm"
    assert trace["fallback_reason"] is None
    assert "secret-key-for-test" not in response.text


def _ingest_ready_profile_document(client: TestClient, filename: str, text: str, profile: dict) -> int:
    response = client.post(
        "/api/documents/ingest",
        files={"file": (filename, text.encode("utf-8"), "text/plain")},
    )
    document_id = response.json()["document_id"]
    save_document_profile(document_id, {"status": "ready", **profile})
    return document_id


def test_document_profile_selector_uses_alias_keywords_and_does_not_default_to_first_profile():
    client = TestClient(app)
    _ingest_ready_profile_document(
        client,
        "rag_learning_material.txt",
        "RAG 知识库项目学习资料，讲文档导入、分块、Embedding、检索和 Prompt。",
        {
            "title": "RAG知识库项目学习资料",
            "summary": "RAG 资料摘要",
            "keywords": ["RAG", "知识库", "检索增强生成"],
            "core_points": ["RAG 流程"],
            "study_points": ["理解 RAG"],
            "possible_exam_points": [],
        },
    )
    _ingest_ready_profile_document(
        client,
        "openstack_cloud_learning_material.txt",
        "OpenStack 云计算实验学习资料，讲控制节点、计算节点、Nova、Glance、Neutron。",
        {
            "title": "OpenStack 云计算实验学习资料",
            "summary": "OpenStack 资料摘要",
            "keywords": ["OpenStack", "Nova", "Glance", "Neutron"],
            "core_points": ["OpenStack 组件"],
            "study_points": ["掌握控制节点和计算节点"],
            "possible_exam_points": [],
        },
    )

    response = client.post("/api/chat", json={"question": "这份 OpenStack 资料主要讲什么？", "top_k": 3})

    assert response.status_code == 200
    payload = response.json()
    trace = payload["trace"]
    assert trace["route"] == "profile_overview"
    assert trace["profile_document_name"] == "openstack_cloud_learning_material.txt"
    assert trace["selected_document"] == "openstack_cloud_learning_material.txt"
    assert "OpenStack" in trace["selection_reason"]
    assert "OpenStack" in payload["answer"]
    assert "RAG 资料摘要" not in payload["answer"]


def test_document_profile_selector_asks_when_profile_match_is_ambiguous():
    client = TestClient(app)
    _ingest_ready_profile_document(
        client,
        "linux_intro.txt",
        "Linux 入门资料",
        {"title": "Linux 入门", "summary": "Linux 入门摘要", "keywords": ["Linux"], "core_points": [], "study_points": [], "possible_exam_points": []},
    )
    _ingest_ready_profile_document(
        client,
        "linux_advanced.txt",
        "Linux 大师资料",
        {"title": "Linux 大师", "summary": "Linux 大师摘要", "keywords": ["Linux"], "core_points": [], "study_points": [], "possible_exam_points": []},
    )

    response = client.post("/api/chat", json={"question": "这份 Linux 资料主要讲什么？", "top_k": 3})

    assert response.status_code == 200
    payload = response.json()
    trace = payload["trace"]
    assert payload["sources"] == []
    assert trace["route"] == "profile_clarify"
    assert trace["selected_document"] is None
    assert "Linux 入门" in payload["answer"]
    assert "Linux 大师" in payload["answer"]


def test_learning_material_service_status_question_does_not_route_to_system_question():
    client = TestClient(app)
    _ingest_unique_text(client, "OpenStack 排错要先看服务状态、端口监听和日志，因为它们能定位服务是否启动、端口是否开放、异常原因在哪里。")

    response = client.post("/api/chat", json={"question": "OpenStack 排错为什么要先看服务状态、端口监听、日志？", "top_k": 3})

    assert response.status_code == 200
    payload = response.json()
    assert payload["trace"]["route"] == "rag"
    assert payload["sources"]
    assert "个人学习助手 RAG 系统" not in payload["answer"]


def test_exact_engineering_terms_are_boosted_and_recorded_in_trace():
    client = TestClient(app)
    _ingest_unique_text(
        client,
        "后端系统的核心是数据状态。import_jobs 表包含 id, status, total, done, failed, cancel_requested，用来追踪导入任务，支持取消、进度和失败统计。",
    )

    response = client.post("/api/chat", json={"question": "后端项目为什么要用 import_jobs 表？", "top_k": 3})

    assert response.status_code == 200
    payload = response.json()
    trace = payload["trace"]
    assert trace["route"] == "rag"
    assert trace["grounding_type"] == "rag_direct"
    assert trace["selected_document"]
    assert "import_jobs" in trace["strong_term_hits"]
    assert payload["sources"]
    assert "本回答未基于知识库引用" not in payload["answer"]


def test_query_normalization_removes_numbered_prefix_and_is_visible_in_trace():
    client = TestClient(app)
    _ingest_unique_text(client, "文档导入任务适合异步处理，因为解析、分块、向量化耗时较长，需要返回 job_id 并后台执行。")

    response = client.post("/api/chat", json={"question": "5. 为什么文档导入任务适合异步处理？", "top_k": 3})

    assert response.status_code == 200
    payload = response.json()
    assert payload["trace"]["normalized_query"] == "为什么文档导入任务适合异步处理？"
    assert payload["trace"]["route"] == "rag"
    assert payload["sources"]


def test_multi_question_clarification_lists_detected_subquestions_dynamically():
    client = TestClient(app)

    response = client.post(
        "/api/chat",
        json={"question": "Nova 是什么Docker 镜像是什么RAG 为什么要分块", "top_k": 3},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["trace"]["route"] == "multi_question_clarify"
    assert "Nova 是什么" in payload["answer"]
    assert "Docker 镜像是什么" in payload["answer"]
    assert "RAG 为什么要分块" in payload["answer"]


def test_relation_follow_up_is_not_split_as_multi_question():
    assert split_multi_questions("那这个跟 RAG 是什么关系呢") == []
    assert split_multi_questions("它和 RAG 有什么关系？") == []


def test_agentic_rag_marks_direct_grounding_for_supported_question():
    client = TestClient(app)
    _ingest_unique_text(client, "RIP 和 OSPF 双向路由引入是为了让两个运行不同路由协议的网络互相通信。")

    response = client.post(
        "/api/chat",
        json={"question": "RIP 和 OSPF 为什么要双向路由引入？", "top_k": 3},
    )

    assert response.status_code == 200
    trace = response.json()["trace"]
    assert trace["route"] == "rag"
    assert trace["grounding_type"] == "rag_direct"
    assert trace["evidence_quality"] == "high"
    assert trace["policy_action"] == "answer_with_sources"


def test_follow_up_about_rip_ospf_is_rewritten_from_chat_history():
    client = TestClient(app)
    _ingest_unique_text(client, "RIP 和 OSPF 双向路由引入是为了让运行不同路由协议的网络互相学习路由，实现全网互通。")

    response = client.post(
        "/api/chat",
        json={
            "question": "这个为什么要引入？",
            "top_k": 3,
            "history": [
                {"role": "user", "content": "RIP 和 OSPF 为什么要互相引入？"},
                {"role": "assistant", "content": "因为它们属于不同路由协议，需要通过路由引入实现路由信息互通。"},
            ],
        },
    )

    assert response.status_code == 200
    trace = response.json()["trace"]
    assert trace["route"] == "rag"
    assert trace["retrieval_action"] == "rewrite_and_search"
    assert trace["rewritten_query"] == "RIP 和 OSPF 为什么需要路由引入？"
    assert trace["retrieved_count"] > 0


def test_follow_up_about_tcp_udp_is_rewritten_from_chat_history():
    client = TestClient(app)
    _ingest_unique_text(client, "TCP 是面向连接的传输层协议，UDP 是无连接的传输层协议，两者用于不同的网络通信场景。")

    response = client.post(
        "/api/chat",
        json={
            "question": "这个为什么要引入？",
            "top_k": 3,
            "history": [
                {"role": "user", "content": "TCP 和 UDP 有什么区别？"},
                {"role": "assistant", "content": "TCP 面向连接，UDP 无连接。"},
            ],
        },
    )

    assert response.status_code == 200
    trace = response.json()["trace"]
    assert trace["route"] == "rag"
    assert trace["retrieval_action"] == "rewrite_and_search"
    assert trace["rewritten_query"] == "为什么网络中需要 TCP 和 UDP 两种传输层协议？"


def test_follow_up_about_rip_ospf_difference_can_rewrite_route_import_question():
    client = TestClient(app)
    _ingest_unique_text(client, "RIP 和 OSPF 需要路由引入，是因为不同路由协议默认只在各自路由域传播信息。")

    response = client.post(
        "/api/chat",
        json={
            "question": "这个为什么要引入？",
            "top_k": 3,
            "history": [
                {"role": "user", "content": "RIP 和 OSPF 有什么区别？"},
                {"role": "assistant", "content": "RIP 是距离矢量协议，OSPF 是链路状态协议。"},
            ],
        },
    )

    assert response.status_code == 200
    trace = response.json()["trace"]
    assert trace["route"] == "rag"
    assert trace["retrieval_action"] == "rewrite_and_search"
    assert trace["rewritten_query"] == "RIP 和 OSPF 为什么需要路由引入？"
    assert trace["rewrite_topic"] == "rip_ospf_route_import"


def test_follow_up_about_tcp_udp_route_import_saying_is_rewritten():
    client = TestClient(app)
    _ingest_unique_text(client, "TCP 和 UDP 是传输层协议。路由引入通常用于 RIP、OSPF 等路由协议场景。")

    response = client.post(
        "/api/chat",
        json={
            "question": "这个为什么不能说路由引入？",
            "top_k": 3,
            "history": [
                {"role": "user", "content": "TCP 和 UDP 有什么区别？"},
                {"role": "assistant", "content": "TCP 面向连接，UDP 无连接。"},
            ],
        },
    )

    assert response.status_code == 200
    trace = response.json()["trace"]
    assert trace["route"] == "rag"
    assert trace["retrieval_action"] == "rewrite_and_search"
    assert trace["rewritten_query"] == "为什么 TCP 和 UDP 通常不能说需要路由引入？"
    assert trace["rewrite_topic"] == "tcp_udp_protocols"


def test_follow_up_about_nat_and_acl_is_rewritten():
    client = TestClient(app)
    _ingest_unique_text(client, "NAT 用于地址转换，ACL 用于流量匹配和访问控制。")

    response = client.post(
        "/api/chat",
        json={
            "question": "这个和 ACL 有什么区别？",
            "top_k": 3,
            "history": [
                {"role": "user", "content": "NAT 的作用是什么？"},
                {"role": "assistant", "content": "NAT 主要用于私有地址和公网地址之间的转换。"},
            ],
        },
    )

    assert response.status_code == 200
    trace = response.json()["trace"]
    assert trace["route"] == "rag"
    assert trace["retrieval_action"] == "rewrite_and_search"
    assert trace["rewritten_query"] == "NAT 和 ACL 有什么区别？"
    assert trace["rewrite_topic"] == "nat_acl"


def test_follow_up_uses_server_conversation_state_without_browser_history():
    client = TestClient(app)
    conversation_id = f"ctx-{uuid4().hex}"
    _ingest_unique_text(
        client,
        (
            "九、NAT 技术\n"
            "NAT 用于把内网私有地址转换成公网地址，帮助内网访问互联网。\n"
            "NAT 常见类型包括静态 NAT、动态 NAT 和 PAT。"
        ),
    )

    first = client.post(
        "/api/chat",
        json={
            "question": "NAT 有什么作用？",
            "top_k": 3,
            "conversation_id": conversation_id,
        },
    )
    assert first.status_code == 200
    assert first.json()["sources"]

    second = client.post(
        "/api/chat",
        json={
            "question": "那它有哪些类型？",
            "top_k": 3,
            "conversation_id": conversation_id,
        },
    )

    assert second.status_code == 200
    payload = second.json()
    trace = payload["trace"]
    assert trace["route"] == "rag"
    assert trace["is_followup"] is True
    assert trace["retrieval_action"] == "rewrite_and_search"
    assert trace["rewritten_query"] == "NAT 有哪些常见类型？"
    assert trace["inherited_document"]
    assert "NAT" in trace["last_topic_entities"]
    assert "静态 NAT" in payload["answer"] or "PAT" in payload["answer"]


def test_compare_follow_up_keeps_previous_topic_and_explicit_target():
    client = TestClient(app)
    conversation_id = f"ctx-{uuid4().hex}"
    _ingest_unique_text(
        client,
        (
            "九、NAT 技术\n"
            "NAT 用于地址转换，把内网私有地址转换成公网地址，让内网访问互联网。\n"
            "====================\n"
            "十、防火墙与 ACL\n"
            "ACL 用于访问控制和流量匹配，根据规则允许或拒绝数据包通过。\n"
            "NAT 和 ACL 的区别：NAT 重点解决地址转换和内外网地址映射；ACL 重点控制访问权限和流量放行或拒绝。"
        ),
    )

    first = client.post(
        "/api/chat",
        json={
            "question": "NAT 有什么作用？",
            "top_k": 3,
            "conversation_id": conversation_id,
        },
    )
    assert first.status_code == 200
    assert first.json()["sources"]

    second = client.post(
        "/api/chat",
        json={
            "question": "这个和 ACL 有什么区别？",
            "top_k": 3,
            "conversation_id": conversation_id,
        },
    )

    assert second.status_code == 200
    payload = second.json()
    trace = payload["trace"]
    answer_and_sources = payload["answer"] + "\n" + "\n".join(
        source.get("source_snippet") or source.get("content") or "" for source in payload["sources"]
    )
    assert trace["route"] == "rag"
    assert trace["is_followup"] is True
    assert trace["retrieval_action"] == "rewrite_and_search"
    assert trace["rewritten_query"] == "NAT 和 ACL 有什么区别？"
    assert trace["rewritten_query"] != "ACL 和 ACL 有什么区别？"
    assert payload["sources"]
    assert "地址转换" in answer_and_sources
    assert any(term in answer_and_sources for term in ("访问控制", "控制访问权限", "允许或拒绝"))


def test_relation_follow_up_rewrites_from_conversation_state():
    client = TestClient(app)
    conversation_id = f"ctx-{uuid4().hex}"
    _ingest_unique_text(
        client,
        (
            "6. Docker 基础概念与命令\n"
            "Image 是 Docker 镜像，是应用运行环境的模板。\n"
            "Container 是镜像运行后的实例。\n"
            "Dockerfile 是构建镜像的说明书，可以把 RAG 项目的依赖和启动命令固化成镜像。"
        ),
    )

    first = client.post(
        "/api/chat",
        json={
            "question": "Dockerfile 是什么？",
            "top_k": 3,
            "conversation_id": conversation_id,
        },
    )
    assert first.status_code == 200
    assert first.json()["sources"]

    second = client.post(
        "/api/chat",
        json={
            "question": "那这个跟 RAG 是什么关系呢",
            "top_k": 3,
            "conversation_id": conversation_id,
        },
    )

    assert second.status_code == 200
    payload = second.json()
    trace = payload["trace"]
    assert trace["route"] == "rag"
    assert trace["is_followup"] is True
    assert trace["retrieval_action"] == "rewrite_and_search"
    assert trace["rewritten_query"] == "Dockerfile 跟 RAG 项目有什么关系？"
    assert "Dockerfile" in trace["last_topic_entities"]
    assert "multi_question" not in trace["route"]


def test_list_question_returns_complete_network_management_functions():
    client = TestClient(app)
    _ingest_unique_text(
        client,
        (
            "十一、网络管理五大功能\n"
            "网络管理五大功能分别是：\n"
            "1. 故障管理：发现并定位网络故障。\n"
            "2. 配置管理：维护设备配置。\n"
            "3. 性能管理：监控网络性能指标。\n"
            "4. 安全管理：控制访问和防护风险。\n"
            "5. 计费管理：统计资源使用和费用。"
        ),
    )

    response = client.post(
        "/api/chat",
        json={"question": "网络管理五大功能分别是什么？", "top_k": 3},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["trace"]["route"] == "rag"
    for keyword in ("故障管理", "配置管理", "性能管理", "安全管理", "计费管理"):
        assert keyword in payload["answer"]


def test_realistic_multiline_network_management_list_answers_all_five_functions(monkeypatch):
    monkeypatch.setattr(settings, "llm_base_url", None)
    monkeypatch.setattr(settings, "llm_api_key", None)
    monkeypatch.setattr(settings, "llm_model", None)
    client = TestClient(app)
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
    _ingest_unique_text(client, text)

    response = client.post("/api/chat", json={"question": "网络管理有多少大功能", "top_k": 5})

    assert response.status_code == 200
    payload = response.json()
    assert payload["trace"]["route"] == "rag"
    answer_and_sources = payload["answer"] + "\n" + "\n".join(
        source.get("source_snippet") or source.get("content") or "" for source in payload["sources"]
    )
    for keyword in ("故障管理", "配置管理", "性能管理", "安全管理", "计费管理"):
        assert keyword in answer_and_sources
    assert any(
        all(keyword in (source.get("source_snippet") or source.get("content") or "") for keyword in ("故障管理", "计费管理"))
        for source in payload["sources"]
    )


def test_ambiguous_follow_up_without_history_asks_for_clarification():
    client = TestClient(app)

    response = client.post(
        "/api/chat",
        json={"question": "这个为什么要引入？", "top_k": 3},
    )

    assert response.status_code == 200
    payload = response.json()
    trace = payload["trace"]
    assert payload["sources"] == []
    assert trace["route"] == "clarify"
    assert trace["retrieval_action"] == "ask_clarification"
    assert trace["retrieved_count"] == 0
    assert "你说的“这个”是指" in payload["answer"]


def test_vague_follow_up_without_history_does_not_use_weak_rag_source():
    client = TestClient(app)
    _ingest_unique_text(client, "网络管理包含故障管理、计费管理、配置管理、性能管理和安全管理五大功能。")

    response = client.post(
        "/api/chat",
        json={
            "question": "那怎么才算顶级呢",
            "top_k": 3,
            "answer_mode": "open_chat",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    trace = payload["trace"]
    assert payload["sources"] == []
    assert trace["route"] == "clarify"
    assert trace["retrieval_action"] == "ask_clarification"
    assert trace["retrieved_count"] == 0
    assert "顶级" in payload["answer"]


def test_learning_assistant_routes_unsupported_question_to_general_answer():
    client = TestClient(app)

    response = client.post(
        "/api/chat",
        json={"question": "unmatched_agentic_topic_zzzz 是什么？", "top_k": 3},
    )

    assert response.status_code == 200
    trace = response.json()["trace"]
    assert response.json()["sources"] == []
    assert trace["route"] == "general_chat"
    assert trace["grounding_type"] == "unsupported"
    assert trace["policy_action"] == "answer_general"
    assert trace["fallback_reason"] == "llm_not_configured"


def test_learning_assistant_does_not_cite_weak_title_only_agent_match():
    client = TestClient(app)
    _ingest_unique_text(client, "2. Agent 的顶级标准。")

    response = client.post(
        "/api/chat",
        json={"question": "什么样的 Agent 才算顶级？", "top_k": 3},
    )

    assert response.status_code == 200
    payload = response.json()
    trace = payload["trace"]
    assert payload["sources"] == []
    assert trace["route"] == "general_chat"
    assert trace["policy_action"] == "answer_general"


def test_general_chat_notice_is_normalized_once(monkeypatch):
    async def fake_post(*args, **kwargs):
        return FakeLlmResponse("本回答未基于知识库引用。\n\n顶级 Agent 应该能规划、调用工具并可靠完成任务。")

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    client = TestClient(app)

    response = client.post(
        "/api/chat",
        json={
            "question": "什么样的 Agent 才算顶级？",
            "top_k": 3,
            "llm_config": {
                "base_url": "https://example.invalid/v1",
                "api_key": "secret-key-for-test",
                "model": "test-model",
            },
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["sources"] == []
    assert payload["trace"]["route"] == "general_chat"
    assert payload["trace"]["answer_generation"] == "general_chat_with_llm"
    assert payload["trace"]["llm_used"] is True
    assert payload["answer"].count("本回答未基于知识库引用") == 1
    assert payload["answer"].rstrip().endswith("（本回答未基于知识库引用。）")


def test_multi_question_input_asks_user_to_split_questions():
    client = TestClient(app)
    _ingest_unique_text(client, "NAT 有地址转换作用。SNMP 不是路由协议。TCP 和 UDP 是传输层协议。")

    response = client.post(
        "/api/chat",
        json={"question": "NAT 有什么作用？SNMP 是不是路由协议？TCP 和 UDP 有什么区别？", "top_k": 3},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["sources"] == []
    assert payload["trace"]["route"] == "multi_question_clarify"
    assert payload["trace"]["answer_generation"] == "multi_question_clarify"
    assert payload["trace"]["llm_used"] is False
    assert "分开提问" in payload["answer"]


def test_rag_stability_eval_fixture_cases(monkeypatch):
    monkeypatch.setattr(settings, "llm_base_url", None)
    monkeypatch.setattr(settings, "llm_api_key", None)
    monkeypatch.setattr(settings, "llm_model", None)
    fixture_path = settings.workspace_root / "tests" / "fixtures" / "rag_eval_cases.json"
    cases = json.loads(fixture_path.read_text(encoding="utf-8"))
    assert len(cases) >= 12

    client = TestClient(app)
    conversation_id = f"eval-{uuid4().hex}"
    material = "\n".join(
        [
            "九、NAT 技术",
            "NAT 的作用包括地址转换、让内网访问公网、节省公网 IP、隐藏内网结构。",
            "NAT 常见类型包括：静态 NAT、动态 NAT、PAT。",
            "NAT 有什么作用？NAT 可以做地址转换，让内网访问公网，节省公网 IP。",
            "四、RIP 和 OSPF 的区别",
            "RIP 是距离矢量路由协议，使用跳数作为度量。OSPF 是链路状态路由协议，使用 Cost 作为度量。",
            "RIP 和 OSPF 有什么区别？RIP 是距离矢量协议，OSPF 是链路状态协议；RIP 看跳数，OSPF 看 Cost。",
            "五、RIP 和 OSPF 路由引入",
            "RIP 和 OSPF 属于不同路由协议，默认不能互相学习路由，需要通过路由引入或重分发实现网络互通。",
            "RIP 和 OSPF 为什么需要路由引入？因为它们属于不同路由协议，需要路由引入或重分发来实现互通。",
            "六、Docker 基础概念与命令",
            "Image 是 Docker 镜像，是应用运行环境模板。Container 是容器，是镜像运行后的实例。Dockerfile 是构建镜像的说明书，可以把 RAG 项目的依赖和启动命令固化成镜像。",
            "Dockerfile 跟 RAG 项目的关系是：把 RAG 项目的依赖、启动命令和运行环境固化成 Docker 镜像，方便部署。",
            "Docker 镜像和容器有什么区别？Image 是模板，Container 是运行后的实例。",
            "Dockerfile 是什么？Dockerfile 是构建镜像的说明书。",
            "十二、SNMP 简介",
            "SNMP 是网络管理协议，不是路由协议。SNMP 由管理站、代理程序和 MIB 组成。",
            "SNMP 是什么？SNMP 是网络管理协议，由管理站、代理程序和 MIB 组成，不是路由协议。",
            "十一、网络管理五大功能",
            "网络管理五大功能分别是：故障管理、配置管理、性能管理、安全管理、计费管理。",
            "十三、OpenStack 排错",
            "OpenStack 常见错误包括 Connection refused、Timeout、Unauthorized、No valid host、实例 ACTIVE 但不能 ping、控制台打不开。",
            "OpenStack 排错要先看服务状态、端口监听、日志，因为它们能定位服务是否启动、端口是否开放、异常原因在哪里。",
            "OpenStack 常见错误有哪些？包括 Connection refused、Timeout、Unauthorized、No valid host。",
        ]
    )
    ingest_response = client.post(
        "/api/documents/ingest",
        files={"file": ("rag_stability_eval_material.txt", material.encode("utf-8"), "text/plain")},
    )
    assert ingest_response.status_code == 200

    failures = []
    for case in cases:
        response = client.post(
            "/api/chat",
            json={
                "question": case["question"],
                "top_k": 3,
                "conversation_id": conversation_id,
            },
        )
        payload = response.json()
        trace = payload["trace"]
        if trace["route"] != case["expected_route"]:
            failures.append(f"{case['question']}: route {trace['route']} != {case['expected_route']}")
        if case["should_have_sources"] and not payload["sources"]:
            failures.append(f"{case['question']}: missing sources")
        if trace["is_followup"] != case["should_be_followup"]:
            failures.append(f"{case['question']}: is_followup {trace['is_followup']} != {case['should_be_followup']}")
        if case["expected_rewritten_query"] is not None and trace["rewritten_query"] != case["expected_rewritten_query"]:
            failures.append(
                f"{case['question']}: rewritten {trace['rewritten_query']} != {case['expected_rewritten_query']}"
            )
        answer = payload["answer"]
        for keyword in case["expected_keywords"]:
            if keyword not in answer:
                failures.append(f"{case['question']}: missing keyword {keyword}; answer={answer}")
    assert failures == [], "\n".join(failures)


def test_learning_assistant_does_not_cite_negative_scope_match():
    client = TestClient(app)
    _ingest_unique_text(client, "注意：本资料不包含 Python 装饰器的内容，也不包含服装搭配建议。")

    response = client.post(
        "/api/chat",
        json={"question": "Python 装饰器是什么？", "top_k": 3},
    )

    assert response.status_code == 200
    payload = response.json()
    trace = payload["trace"]
    assert payload["sources"] == []
    assert trace["route"] == "general_chat"
    assert trace["grounding_type"] == "unsupported"
    assert trace["policy_action"] == "answer_general"


def test_chat_falls_back_when_llm_connection_fails(monkeypatch):
    async def fail_post(*args, **kwargs):
        raise httpx.ConnectError("network unavailable")

    monkeypatch.setattr(httpx.AsyncClient, "post", fail_post)
    client = TestClient(app)
    _ingest_rag_test_document(client)

    response = client.post(
        "/api/chat",
        json={
            "question": "RAG 是什么？",
            "top_k": 1,
            "llm_config": {
                "base_url": "https://example.invalid/v1",
                "api_key": "secret-key-for-test",
                "model": "test-model",
            },
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["used_llm"] is False
    assert payload["trace"]["fallback"] is True
    assert payload["trace"]["fallback_reason"] == "llm_connection_failed"
    assert "大模型调用失败" in payload["answer"]
    assert "secret-key-for-test" not in response.text


def test_delete_document_endpoint_exists_for_knowledge_base_management():
    client = TestClient(app)

    ingest_response = client.post(
        "/api/documents/ingest",
        files={"file": ("delete-me.txt", b"temporary document for delete endpoint", "text/plain")},
    )
    document_id = ingest_response.json()["document_id"]

    delete_response = client.delete(f"/api/documents/{document_id}")
    documents_response = client.get("/api/documents")

    assert delete_response.status_code == 200
    assert document_id not in [document["id"] for document in documents_response.json()["documents"]]


def test_ingest_folder_endpoint_imports_supported_files():
    folder = settings.data_dir / "test-folder-imports" / uuid4().hex
    folder.mkdir(parents=True, exist_ok=True)
    doc_path = folder / "命令.docx"
    with ZipFile(doc_path, "w", ZIP_DEFLATED) as archive:
        archive.writestr(
            "word/document.xml",
            """
            <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
              <w:body><w:p><w:r><w:t>网络命令复习资料</w:t></w:r></w:p></w:body>
            </w:document>
            """,
        )
    (folder / "~$临时.docx").write_bytes(b"temporary")

    client = TestClient(app)
    response = client.post("/api/documents/ingest-folder", json={"folder_path": str(folder)})

    assert response.status_code == 200
    payload = response.json()
    assert payload["summary"]["imported"] == 1
    assert payload["summary"]["skipped"] == 1
    assert payload["summary"]["failed"] == 0
    assert payload["imported"][0]["status"] == "ready"
    assert "chunk_count" in payload["imported"][0]
    assert "profile" not in payload["imported"][0]


def test_ingest_folder_skips_generated_project_artifacts():
    folder = settings.data_dir / "test-folder-imports" / uuid4().hex
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "学习资料.txt").write_text("SNMP 通常包含管理站、代理程序和管理信息库 MIB。", encoding="utf-8")
    (folder / "rag_test_result_with_expected.txt").write_text("这是评测报告，不应导入知识库。", encoding="utf-8")
    (folder / "学习助手_RAG测试问题清单.txt").write_text("这是测试问题清单，不应导入知识库。", encoding="utf-8")
    runtime_uploads = folder / ".eval_runtime" / "20260613" / "uploads"
    runtime_uploads.mkdir(parents=True, exist_ok=True)
    (runtime_uploads / "cached_eval_upload.txt").write_text("这是评测临时上传文件，不应导入知识库。", encoding="utf-8")
    superpowers = folder / "superpowers"
    superpowers.mkdir(parents=True, exist_ok=True)
    (superpowers / "plan.md").write_text("这是 agent 工作计划，不应导入知识库。", encoding="utf-8")

    client = TestClient(app)
    response = client.post("/api/documents/ingest-folder", json={"folder_path": str(folder)})

    assert response.status_code == 200
    payload = response.json()
    assert payload["summary"]["imported"] == 1
    assert payload["summary"]["skipped"] == 4
    assert payload["summary"]["failed"] == 0
    assert payload["imported"][0]["path"].endswith("学习资料.txt")


def test_frontend_folder_import_uses_scan_and_job_polling():
    script = (settings.workspace_root / "frontend" / "src" / "app.js").read_text(encoding="utf-8")
    html = (settings.workspace_root / "frontend" / "index.html").read_text(encoding="utf-8")

    assert "AbortController" in script
    assert "/api/documents/scan-folder" in script
    assert "/api/documents/import-batch" in script
    assert "/api/documents/import-jobs/" in script
    assert "/api/documents/import-jobs/${activeImportJobId}/cancel" in script
    assert "pollImportJob" in script
    assert '"Failed" : finalJob?.status === "cancelled" ? "Cancelled" : "Completed"' in script
    assert 'duplicate_content: "Duplicate content"' in script
    assert 'file_unchanged: "File unchanged"' in script
    assert 'id="folderScanDialog"' in html
    assert 'id="folderScanImportBtn"' in html
    assert 'id="cancelImportJobBtn"' in html


def test_frontend_profile_answer_displays_profile_source():
    script = (settings.workspace_root / "frontend" / "src" / "app.js").read_text(encoding="utf-8")

    assert "Generated from document profile" in script
    assert "createProfileSourceDetails" in script


def test_frontend_document_management_exposes_duplicates_and_profile_regeneration():
    script = (settings.workspace_root / "frontend" / "src" / "app.js").read_text(encoding="utf-8")
    html = (settings.workspace_root / "frontend" / "index.html").read_text(encoding="utf-8")

    assert "/api/documents/duplicates" in script
    assert "/api/documents/duplicates/cleanup" in script
    assert "/api/documents/${documentId}/profile/regenerate" in script
    assert "/api/documents/${documentId}/reindex" in script
    assert "重新构建索引" in script
    assert "Profile: generating" in script
    assert "Status:" in script
    assert 'id="duplicatesBtn"' in html
    assert 'id="duplicateDialog"' in html


def test_frontend_answer_shows_source_locations_without_debug_scores():
    script = (settings.workspace_root / "frontend" / "src" / "app.js").read_text(encoding="utf-8")

    assert "return answer;" in script
    assert "来源位置" in script
    assert "查看原文片段" in script
    assert "source.location || formatSourceLocation(source)" in script
    assert "details.open = true;" in script
    assert "final ${source.score}" not in script
    assert "vector ${source.vector_score" not in script
    assert "keyword ${source.keyword_score" not in script


def test_frontend_sends_conversation_id_for_server_side_context():
    script = (settings.workspace_root / "frontend" / "src" / "app.js").read_text(encoding="utf-8")

    assert "conversationStorageKey" in script
    assert "conversation_id: conversationId" in script


def test_rag_prompt_tells_model_not_to_write_citations():
    prompt = _build_rag_system_prompt("direct", None)

    assert "引用来源由系统自动追加" in prompt
    assert "不要自己写引用" in prompt
    assert "回答后用简短文字提示引用来源" not in prompt


def test_rag_prompt_styles_cover_direct_inferred_weak_and_why():
    direct = _build_rag_system_prompt("direct", None)
    inferred = _build_rag_system_prompt("inferred", "资料中没有直接写明。")
    weak = _build_rag_system_prompt("weak_context", "资料只提供弱相关线索。")
    why = _build_rag_system_prompt("why_explain", None)

    assert "引用来源由系统自动追加" in direct
    assert "资料中没有直接写明" in inferred
    assert "合理推导" in inferred
    assert "资料只弱相关" in weak
    assert "补充部分不是资料结论" in weak
    assert "原因和影响" in why
    assert "自然段" in why


def test_rag_prompt_builder_has_single_definition():
    service_path = settings.workspace_root / "app" / "chat" / "service.py"
    source = service_path.read_text(encoding="utf-8")

    assert source.count("def _build_rag_system_prompt(") == 1
