from __future__ import annotations

import re
from pathlib import Path
from time import perf_counter
from typing import Literal

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.agent.controller import plan_answer
from app.agent.conversation import get_conversation_state, remember_exchange, rewrite_followup_from_state
from app.agent.document_selector import DocumentSelection, select_document_for_query, strong_term_hits
from app.agent.query_normalizer import normalize_query, split_multi_questions
from app.agent.rewriter import RewriteDecision, decide_query_rewrite
from app.chat.service import (
    build_system_answer,
    build_utility_answer,
    generate_answer_with_openai_compatible_api,
    generate_general_answer_with_openai_compatible_api,
    generate_profile_answer_with_openai_compatible_api,
    strip_model_citations,
    test_openai_compatible_connection,
)
from app.core.config import ensure_project_dirs, settings
from app.documents.profiles import delete_document_profile, list_document_profiles, load_document_profile
from app.documents.parsers import DocumentElement, extract_document_elements
from app.documents.service import (
    cancel_import_job,
    get_import_job,
    ingest_bytes,
    ingest_folder,
    ingest_workspace_file,
    reindex_document,
    regenerate_document_profile,
    run_import_job,
    scan_folder,
    start_import_job,
)
from app.retrieval.embeddings import create_embedding_model
from app.retrieval.search import SearchResult, search_chunks
from app.storage.database import delete_document, get_document, initialize_database, list_chunks, list_documents


ensure_project_dirs()
initialize_database()

app = FastAPI(title="Personal Learning RAG Assistant")


class SearchRequest(BaseModel):
    query: str = Field(min_length=1)
    top_k: int = Field(default=5, ge=1, le=10)


class ChatHistoryItem(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1)
    top_k: int = Field(default=5, ge=1, le=10)
    answer_mode: Literal["learning_assistant", "strict_knowledge", "open_chat"] = "learning_assistant"
    history: list[ChatHistoryItem] = Field(default_factory=list)
    llm_config: "LlmConfig | None" = None
    conversation_id: str | None = None


class LlmConfig(BaseModel):
    base_url: str | None = Field(default=None)
    api_key: str | None = Field(default=None)
    model: str | None = Field(default=None)


class LocalIngestRequest(BaseModel):
    filename: str = Field(default="学习的知识.txt", min_length=1)
    llm_config: "LlmConfig | None" = None


class FolderIngestRequest(BaseModel):
    folder_path: str = Field(min_length=1)
    llm_config: "LlmConfig | None" = None


class FolderScanRequest(BaseModel):
    folder_path: str = Field(min_length=1)


class BatchImportRequest(BaseModel):
    folder_path: str = Field(min_length=1)
    files: list[str] = Field(default_factory=list)
    llm_config: "LlmConfig | None" = None


class DuplicateCleanupRequest(BaseModel):
    document_ids: list[int] = Field(default_factory=list)
    confirm: bool = False


class ProfileRegenerateRequest(BaseModel):
    llm_config: "LlmConfig | None" = None


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/settings")
def app_settings() -> dict:
    return {
        "server_llm_configured": bool(settings.llm_base_url and settings.llm_api_key and settings.llm_model),
        "default_base_url": settings.llm_base_url,
        "default_model": settings.llm_model,
    }


@app.post("/api/llm/test")
async def test_llm_connection(config: LlmConfig) -> dict:
    return await test_openai_compatible_connection(
        base_url=config.base_url or settings.llm_base_url,
        api_key=config.api_key or settings.llm_api_key,
        model=config.model or settings.llm_model,
    )


@app.post("/api/documents/ingest")
async def ingest_document(
    file: UploadFile = File(...),
    base_url: str | None = Form(default=None),
    api_key: str | None = Form(default=None),
    model: str | None = Form(default=None),
) -> dict:
    try:
        content = await _read_upload_with_limit(file)
        return await ingest_bytes(
            file.filename or "upload.txt",
            content,
            base_url=base_url,
            api_key=api_key,
            model=model,
        )
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="文件必须是 UTF-8 编码文本") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


async def _read_upload_with_limit(file: UploadFile) -> bytes:
    limit = int(settings.max_document_bytes)
    total = 0
    chunks: list[bytes] = []
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if limit > 0 and total > limit:
            max_mb = limit / (1024 * 1024)
            raise ValueError(f"文件大小超过限制：最大允许 {max_mb:.0f} MB")
        chunks.append(chunk)
    return b"".join(chunks)


@app.post("/api/documents/ingest-local")
async def ingest_local_document(request: LocalIngestRequest) -> dict:
    try:
        llm_config = request.llm_config or LlmConfig()
        return await ingest_workspace_file(
            request.filename,
            base_url=llm_config.base_url,
            api_key=llm_config.api_key,
            model=llm_config.model,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="文件不存在") from exc
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="文件必须是 UTF-8 编码文本") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/documents/ingest-folder")
async def ingest_folder_documents(request: FolderIngestRequest) -> dict:
    try:
        llm_config = request.llm_config or LlmConfig()
        return await ingest_folder(
            request.folder_path,
            base_url=llm_config.base_url,
            api_key=llm_config.api_key,
            model=llm_config.model,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="文件夹不存在") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/documents/scan-folder")
def scan_folder_documents(request: FolderScanRequest) -> dict:
    try:
        return scan_folder(request.folder_path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="文件夹不存在") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/documents/import-batch")
async def import_batch_documents(request: BatchImportRequest, background_tasks: BackgroundTasks) -> dict:
    try:
        llm_config = request.llm_config or LlmConfig()
        job = start_import_job(
            request.folder_path,
            request.files,
            base_url=llm_config.base_url,
            api_key=llm_config.api_key,
            model=llm_config.model,
        )
        background_tasks.add_task(
            run_import_job,
            job["job_id"],
            base_url=llm_config.base_url,
            api_key=llm_config.api_key,
            model=llm_config.model,
        )
        return job
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="文件不存在或文件夹不存在") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/documents/import-jobs/{job_id}")
def import_job_status(job_id: str) -> dict:
    job = get_import_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="导入任务不存在")
    return job


@app.post("/api/documents/import-jobs/{job_id}/cancel")
def cancel_import_job_status(job_id: str) -> dict:
    job = cancel_import_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="导入任务不存在")
    return job


@app.get("/api/documents")
def documents() -> dict:
    return {
        "documents": [
            {**record.__dict__, "profile": load_document_profile(record.id)}
            for record in list_documents()
        ]
    }


@app.get("/api/documents/{document_id}/elements")
def document_elements(document_id: int) -> dict:
    document = get_document(document_id)
    if not document:
        raise HTTPException(status_code=404, detail="文档不存在")
    source_path = Path(document.source_path)
    if not source_path.exists() or not source_path.is_file():
        raise HTTPException(status_code=404, detail="文档源文件不可读取")
    try:
        content = source_path.read_bytes()
        elements = extract_document_elements(document.name, content)
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="文件必须是 UTF-8 编码文本") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    parser_version = _parser_version_for_filename(document.name)
    serialized = [
        _serialize_document_element(element, index, parser_version)
        for index, element in enumerate(elements[:100])
    ]
    return {
        "document_id": document.id,
        "document_name": document.name,
        "parser_version": parser_version,
        "total_elements": len(elements),
        "limit": 100,
        "elements": serialized,
    }


@app.get("/api/documents/duplicates")
def duplicate_documents() -> dict:
    groups = _duplicate_document_groups()
    return {
        "groups": groups,
        "summary": {
            "groups": len(groups),
            "documents": sum(len(group["documents"]) for group in groups),
        },
    }


@app.post("/api/documents/duplicates/cleanup")
def cleanup_duplicate_documents(request: DuplicateCleanupRequest) -> dict:
    if not request.confirm:
        raise HTTPException(status_code=400, detail="清理重复文档前需要确认")
    duplicate_ids = {
        document["id"]
        for group in _duplicate_document_groups()
        for document in group["documents"]
    }
    requested_ids = set(request.document_ids)
    invalid_ids = requested_ids - duplicate_ids
    if invalid_ids:
        raise HTTPException(status_code=400, detail="只能清理重复组里的文档")
    deleted: list[int] = []
    for document_id in request.document_ids:
        document = _delete_document_record(document_id)
        if document:
            deleted.append(document_id)
    return {"deleted": deleted}


@app.post("/api/documents/{document_id}/profile/regenerate")
def regenerate_profile(document_id: int, request: ProfileRegenerateRequest | None = None) -> dict:
    try:
        llm_config = (request.llm_config if request else None) or LlmConfig()
        profile = regenerate_document_profile(
            document_id,
            base_url=llm_config.base_url,
            api_key=llm_config.api_key,
            model=llm_config.model,
        )
        return {"document_id": document_id, "profile": profile}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="文档不存在或源文件不可读取") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/documents/{document_id}/reindex")
async def reindex_existing_document(document_id: int, request: ProfileRegenerateRequest | None = None) -> dict:
    try:
        llm_config = (request.llm_config if request else None) or LlmConfig()
        result = reindex_document(
            document_id,
            base_url=llm_config.base_url,
            api_key=llm_config.api_key,
            model=llm_config.model,
        )
        document = get_document(document_id)
        return {
            **result,
            "document_name": document.name if document else None,
            "parser_version": _parser_version_for_filename(document.name if document else ""),
        }
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="文档不存在或源文件不可读取") from exc
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="文件必须是 UTF-8 编码文本") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/documents/{document_id}")
def remove_document(document_id: int) -> dict:
    document = _delete_document_record(document_id)
    if not document:
        raise HTTPException(status_code=404, detail="文档不存在")
    return {"deleted": True, "document_id": document_id}


def _delete_document_record(document_id: int):
    document = delete_document(document_id)
    if not document:
        return None
    delete_document_profile(document_id)
    source_path = Path(document.source_path)
    upload_root = settings.upload_dir.resolve()
    try:
        resolved_source = source_path.resolve()
        if resolved_source.exists() and (resolved_source == upload_root or upload_root in resolved_source.parents):
            resolved_source.unlink()
    except OSError:
        pass
    return document


def _duplicate_document_groups() -> list[dict]:
    documents = list_documents()
    groups: list[dict] = []
    grouped_by_name: dict[str, list] = {}
    grouped_by_md5: dict[str, list] = {}
    for document in documents:
        grouped_by_name.setdefault(_normalize_duplicate_key(document.name), []).append(document)
        grouped_by_md5.setdefault(document.md5, []).append(document)
    seen: set[tuple[str, str]] = set()
    for duplicate_type, grouped in (("content_hash", grouped_by_md5), ("filename", grouped_by_name)):
        for key, items in grouped.items():
            if len(items) < 2:
                continue
            signature = tuple(sorted(item.id for item in items))
            seen_key = (duplicate_type, "|".join(str(item_id) for item_id in signature))
            if seen_key in seen:
                continue
            seen.add(seen_key)
            groups.append(
                {
                    "duplicate_type": duplicate_type,
                    "key": key,
                    "documents": [
                        {
                            "id": item.id,
                            "name": item.name,
                            "source_path": item.source_path,
                            "md5": item.md5,
                            "status": item.status,
                            "chunk_count": item.chunk_count,
                            "created_at": item.created_at,
                            "file_size": item.file_size,
                            "modified_time": item.modified_time,
                        }
                        for item in sorted(items, key=lambda document: document.id)
                    ],
                }
            )
    return groups


def _normalize_duplicate_key(name: str) -> str:
    return "".join(name.lower().split())


def _serialize_document_element(element: DocumentElement, index: int, parser_version: str) -> dict:
    return {
        "element_index": index,
        "element_type": element.element_type,
        "section_title": element.section_title,
        "location": _format_element_location(element),
        "source_snippet": element.source_snippet or element.content,
        "retrieval_text": element.retrieval_text or element.content,
        "paragraph_index": element.paragraph_index,
        "table_index_in_section": element.table_index_in_section,
        "row_index": element.row_index,
        "column_headers": element.column_headers,
        "url": element.url,
        "parser_version": parser_version,
    }


def _format_element_location(element: DocumentElement) -> str:
    if element.element_type == "table_row":
        table_index = _chinese_ordinal(int(element.table_index_in_section or 1))
        row_part = f" · 第 {element.row_index} 行" if element.row_index else ""
        return f"表格{table_index}{row_part}"
    if element.element_type == "list_block":
        index_part = f" {element.paragraph_index}" if element.paragraph_index else ""
        return f"列表{index_part}"
    if element.element_type == "link_text":
        index_part = f" {element.paragraph_index}" if element.paragraph_index else ""
        return f"链接{index_part}"
    if element.element_type == "title":
        return "标题"
    index_part = f" {element.paragraph_index}" if element.paragraph_index else ""
    return f"正文{index_part}"


def _parser_version_for_filename(filename: str) -> str:
    suffix = Path(filename).suffix.lower().lstrip(".") or "unknown"
    return f"{suffix}_struct_v2"


def _chinese_ordinal(number: int) -> str:
    numerals = {
        1: "一",
        2: "二",
        3: "三",
        4: "四",
        5: "五",
        6: "六",
        7: "七",
        8: "八",
        9: "九",
        10: "十",
    }
    return numerals.get(number, str(number))


@app.post("/api/search")
def search(request: SearchRequest) -> dict:
    embedder = create_embedding_model()
    results = search_chunks(request.query, list_chunks(), embedder, request.top_k)
    return {
        "query": request.query,
        "results": [_serialize_result(result) for result in results],
    }


@app.post("/api/chat")
async def chat(request: ChatRequest) -> dict:
    started_at = perf_counter()
    normalized_question = normalize_query(request.question)
    llm_config = request.llm_config or LlmConfig()
    base_url = llm_config.base_url or settings.llm_base_url
    api_key = llm_config.api_key or settings.llm_api_key
    model = llm_config.model or settings.llm_model
    conversation_state = get_conversation_state(request.conversation_id)
    conversation_rewrite = rewrite_followup_from_state(normalized_question, conversation_state)
    question_for_routing = (
        conversation_rewrite.query
        if conversation_rewrite.is_followup and conversation_rewrite.action == "rewrite_and_search"
        else normalized_question
    )
    initial_decision = plan_answer(question_for_routing, request.answer_mode)
    classified_route = initial_decision.route.intent_type
    route_reason = initial_decision.route.reason

    def build_trace(**kwargs) -> dict:
        return _build_trace(
            normalized_query=normalized_question,
            is_followup=conversation_rewrite.is_followup,
            followup_reason=conversation_rewrite.reason,
            inherited_document=conversation_rewrite.inherited_document,
            inherited_section=conversation_rewrite.inherited_section,
            last_topic_entities=conversation_rewrite.last_topic_entities,
            **kwargs,
        )

    if request.answer_mode != "strict_knowledge" and classified_route == "system_question":
        answer = build_system_answer(
            model=model,
            has_api_key=bool(api_key),
            answer_mode=request.answer_mode,
        )
        trace = build_trace(
            top_k=request.top_k,
            started_at=started_at,
            used_llm=False,
            fallback=False,
            fallback_reason=None,
            serialized_sources=[],
            route="system_question",
            mode=request.answer_mode,
            route_reason=route_reason,
            answer_generation="system_local",
            llm_used=False,
        )
        return {
            "question": request.question,
            "answer": answer,
            "used_llm": False,
            "sources": [],
            "trace": trace,
        }

    if request.answer_mode != "strict_knowledge" and classified_route == "utility_question":
        answer = build_utility_answer(request.question)
        trace = build_trace(
            top_k=request.top_k,
            started_at=started_at,
            used_llm=False,
            fallback=False,
            fallback_reason=None,
            serialized_sources=[],
            route="utility_question",
            mode=request.answer_mode,
            route_reason=route_reason,
            answer_generation="utility_local",
            llm_used=False,
        )
        return {
            "question": request.question,
            "answer": answer,
            "used_llm": False,
            "sources": [],
            "trace": trace,
        }

    if conversation_rewrite.action == "ask_clarification" and not request.history:
        trace = build_trace(
            top_k=request.top_k,
            started_at=started_at,
            used_llm=False,
            fallback=False,
            fallback_reason=None,
            serialized_sources=[],
            route="clarify",
            mode=request.answer_mode,
            route_reason=conversation_rewrite.reason or "followup_without_context",
            grounding_type="unsupported",
            evidence_quality="none",
            grounding_reason=conversation_rewrite.reason,
            policy_action="ask_clarification",
            rewrite_decision=RewriteDecision(
                action="ask_clarification",
                original_query=normalized_question,
                rewritten_query=None,
                reason=conversation_rewrite.reason or "followup_without_context",
                clarification_question=conversation_rewrite.clarification_question,
            ),
            answer_generation="clarify",
            llm_used=False,
        )
        return {
            "question": request.question,
            "answer": conversation_rewrite.clarification_question,
            "used_llm": False,
            "sources": [],
            "trace": trace,
        }

    if (
        request.answer_mode != "strict_knowledge"
        and classified_route == "knowledge_question"
        and split_multi_questions(normalized_question)
    ):
        subquestions = split_multi_questions(normalized_question)
        answer = _build_multi_question_clarification(subquestions)
        trace = build_trace(
            top_k=request.top_k,
            started_at=started_at,
            used_llm=False,
            fallback=False,
            fallback_reason=None,
            serialized_sources=[],
            route="multi_question_clarify",
            mode=request.answer_mode,
            route_reason="detected_multiple_questions",
            grounding_type="unsupported",
            evidence_quality="none",
            grounding_reason="检测到多个问题，暂不合并检索",
            policy_action="ask_split_questions",
            answer_generation="multi_question_clarify",
            llm_used=False,
        )
        return {
            "question": request.question,
            "answer": answer,
            "used_llm": False,
            "sources": [],
            "trace": trace,
        }

    if request.answer_mode != "strict_knowledge" and classified_route == "study_plan_question":
        documents = list_documents()
        profiles = list_document_profiles(documents)
        profile_selection = select_document_for_query(normalized_question, documents, profiles, allow_single_fallback=True)
        selected_profile = profile_selection.profile if profile_selection.status == "selected" else None
        if selected_profile and selected_profile.get("status") != "ready":
            selected_profile = None
        if selected_profile:
            answer, used_llm, fallback_reason = await generate_profile_answer_with_openai_compatible_api(
                normalized_question,
                selected_profile,
                base_url=base_url,
                api_key=api_key,
                model=model,
            )
            if answer:
                profile_used = True
                answer_generation = "llm_from_document_profile"
            else:
                answer, profile_used = _build_profile_answer(normalized_question, selected_profile)
                answer_generation = "local_template_from_document_profile"
            trace = build_trace(
                top_k=request.top_k,
                started_at=started_at,
                used_llm=used_llm,
                fallback=not used_llm,
                fallback_reason=fallback_reason if not used_llm else None,
                serialized_sources=[],
                route="profile_generation",
                mode=request.answer_mode,
                route_reason=route_reason,
                grounding_type="profile",
                evidence_quality="document_overview",
                grounding_reason="使用 document_profile 生成学习计划",
                policy_action="answer_from_profile",
                profile_used=True,
                profile_document_name=selected_profile.get("document_name"),
                profile_source=selected_profile.get("document_name"),
                selected_document=profile_selection.document_name,
                selection_reason=profile_selection.reason,
                selector_candidates=profile_selection.candidates,
                answer_generation=answer_generation,
                llm_used=used_llm,
            )
            return {
                "question": request.question,
                "answer": answer,
                "used_llm": used_llm,
                "sources": [],
                "trace": trace,
            }
        if not documents:
            answer, used_llm, fallback_reason = await generate_general_answer_with_openai_compatible_api(
                request.question,
                base_url=base_url,
                api_key=api_key,
                model=model,
            )
            trace = build_trace(
                top_k=request.top_k,
                started_at=started_at,
                used_llm=used_llm,
                fallback=not used_llm,
                fallback_reason=fallback_reason,
                serialized_sources=[],
                route="general_chat",
                mode=request.answer_mode,
                route_reason=f"{route_reason}; no_documents_fallback_to_general_chat",
                grounding_type="unsupported",
                evidence_quality="none",
                grounding_reason="没有导入资料，学习计划问题转为普通回答",
                policy_action="answer_general",
                answer_generation="general_chat_with_llm" if used_llm else "general_chat_local_fallback",
                llm_used=used_llm,
            )
            return {
                "question": request.question,
                "answer": answer,
                "used_llm": used_llm,
                "sources": [],
                "trace": trace,
            }
        route_reason = f"{route_reason}; profile_missing_fallback_to_rag_review_blocks"
        query_for_search = _expand_query_for_search(f"学习重点 复习建议 可能考试点 复习计划 {normalized_question}")
        embedder = create_embedding_model()
        chunks_for_search = _filter_chunks_by_selection(list_chunks(), profile_selection)
        results = search_chunks(query_for_search, chunks_for_search, embedder, request.top_k)
        retrieved_sources = [_serialize_result(result) for result in results]
        used_results = _select_used_results(results, profile_selection)
        sources = [result.chunk for result in used_results]
        serialized_sources = _assign_source_ids([_serialize_result(result) for result in used_results])
        agent_decision = plan_answer(query_for_search, request.answer_mode, results)
        grounding = agent_decision.grounding
        policy = agent_decision.policy
        if policy and policy.action == "answer_general":
            answer, used_llm, fallback_reason = await generate_general_answer_with_openai_compatible_api(
                normalized_question,
                base_url=base_url,
                api_key=api_key,
                model=model,
            )
            route = "general_chat"
            route_reason = policy.reason
            sources = []
            serialized_sources = []
            retrieved_sources = []
        elif policy and policy.action == "answer_unsupported":
            answer = (
                "知识库没有足够相关内容，不能确认这个问题的答案。"
                "你可以导入相关资料，或让系统用普通聊天方式回答。"
            )
            used_llm = False
            fallback_reason = "unsupported"
            route = "rag"
            route_reason = policy.reason
        else:
            answer, used_llm, fallback_reason = await generate_answer_with_openai_compatible_api(
                normalized_question,
                sources,
                base_url=base_url,
                api_key=api_key,
                model=model,
                prompt_style=_prompt_style_for_question(normalized_question, policy.prompt_style if policy else "direct"),
                notice=policy.notice if policy else None,
            )
            route = "rag"
            route_reason = policy.reason if policy else route_reason
        trace = build_trace(
            top_k=request.top_k,
            started_at=started_at,
            used_llm=used_llm,
            fallback=not used_llm,
            fallback_reason=fallback_reason,
            serialized_sources=serialized_sources,
            retrieved_sources=retrieved_sources,
            route=route,
            mode=request.answer_mode,
            route_reason=route_reason,
            grounding_type=grounding.grounding_type if grounding else None,
            evidence_quality=grounding.evidence_quality if grounding else None,
            grounding_reason=grounding.reason if grounding else None,
            policy_action=policy.action if policy else None,
            selected_document=profile_selection.document_name,
            selection_reason=profile_selection.reason,
            selector_candidates=profile_selection.candidates,
            strong_term_hits=_trace_strong_term_hits(query_for_search, serialized_sources),
            answer_generation=(
                "general_chat_with_llm"
                if route == "general_chat" and used_llm
                else "general_chat_local_fallback"
                if route == "general_chat"
                else "rag_with_llm"
                if used_llm
                else "rag_local_fallback"
            ),
            llm_used=used_llm,
        )
        answer = strip_model_citations(answer)
        remember_exchange(
            request.conversation_id,
            user_question=normalized_question,
            assistant_answer=answer,
            sources=serialized_sources,
        )
        return {
            "question": request.question,
            "answer": answer,
            "used_llm": used_llm,
            "sources": serialized_sources,
            "trace": trace,
        }

    if request.answer_mode != "strict_knowledge" and classified_route == "general_chat":
        answer, used_llm, fallback_reason = await generate_general_answer_with_openai_compatible_api(
            request.question,
            base_url=base_url,
            api_key=api_key,
            model=model,
        )
        trace = build_trace(
            top_k=request.top_k,
            started_at=started_at,
            used_llm=used_llm,
            fallback=not used_llm,
            fallback_reason=fallback_reason,
            serialized_sources=[],
            route="general_chat",
            mode=request.answer_mode,
            route_reason=route_reason,
            grounding_type="unsupported",
            evidence_quality="none",
            grounding_reason="普通聊天问题未进入知识库检索",
            policy_action="answer_general",
            answer_generation="general_chat_with_llm" if used_llm else "general_chat_local_fallback",
            llm_used=used_llm,
        )
        return {
            "question": request.question,
            "answer": answer,
            "used_llm": used_llm,
            "sources": [],
            "trace": trace,
        }

    if classified_route == "document_profile_question":
        documents = list_documents()
        profiles = list_document_profiles(documents)
        profile_selection = select_document_for_query(normalized_question, documents, profiles, allow_single_fallback=True)
        if profile_selection.status == "ambiguous":
            answer = _build_document_selection_clarification(profile_selection.candidates)
            trace = build_trace(
                top_k=request.top_k,
                started_at=started_at,
                used_llm=False,
                fallback=False,
                fallback_reason=None,
                serialized_sources=[],
                route="profile_clarify",
                mode=request.answer_mode,
                route_reason=f"{route_reason}; {profile_selection.reason}",
                grounding_type="unsupported",
                evidence_quality="none",
                grounding_reason="命中多份可能相关资料，需要用户先确认资料范围",
                policy_action="ask_clarification",
                profile_used=False,
                selected_document=None,
                selection_reason=profile_selection.reason,
                selector_candidates=profile_selection.candidates,
                answer_generation="profile_clarify",
                llm_used=False,
            )
            return {
                "question": request.question,
                "answer": answer,
                "used_llm": False,
                "sources": [],
                "trace": trace,
            }
        selected_profile = profile_selection.profile if profile_selection.status == "selected" else None
        if selected_profile and selected_profile.get("status") == "ready":
            answer, profile_used = _build_profile_answer(normalized_question, selected_profile)
            trace = build_trace(
                top_k=request.top_k,
                started_at=started_at,
                used_llm=False,
                fallback=False,
                fallback_reason=None,
                serialized_sources=[],
                route="profile_overview",
                mode=request.answer_mode,
                route_reason=f"{route_reason}; {profile_selection.reason}",
                grounding_type="profile",
                evidence_quality="document_overview",
                grounding_reason="使用导入时生成的 document_profile 回答资料整体问题",
                policy_action="answer_from_profile",
                profile_used=profile_used,
                profile_document_name=selected_profile.get("document_name"),
                profile_source=selected_profile.get("document_name"),
                selected_document=profile_selection.document_name,
                selection_reason=profile_selection.reason,
                selector_candidates=profile_selection.candidates,
                answer_generation="profile_overview",
                llm_used=False,
            )
            return {
                "question": request.question,
                "answer": answer,
                "used_llm": False,
                "sources": [],
                "trace": trace,
            }

        embedder = create_embedding_model()
        query_for_search = _expand_query_for_search(normalized_question)
        chunks_for_search = _filter_chunks_by_selection(list_chunks(), profile_selection)
        results = search_chunks(query_for_search, chunks_for_search, embedder, request.top_k)
        if not results and chunks_for_search:
            results = [
                SearchResult(
                    chunk=chunk,
                    score=0.0,
                    vector_score=0.0,
                    keyword_score=0.0,
                    structure_score=0.0,
                    matched_terms=[],
                )
                for chunk in chunks_for_search[: request.top_k]
            ]
        retrieved_sources = [_serialize_result(result) for result in results]
        used_results = _select_used_results(results, profile_selection, query=normalized_question)
        if not used_results and results:
            used_results = results[: min(len(results), 3)]
        sources = [result.chunk for result in used_results]
        serialized_sources = _assign_source_ids([_serialize_result(result) for result in used_results])
        answer, used_llm, generation_fallback_reason = await generate_answer_with_openai_compatible_api(
            normalized_question,
            sources,
            base_url=base_url,
            api_key=api_key,
            model=model,
            prompt_style="direct",
            notice="document_profile 未就绪，以下是基于检索片段生成的临时概览。",
        )
        fallback_reason = (
            "profile_overview_fallback_no_sources"
            if not used_results
            else "profile_overview_fallback_no_ready_profile"
        )
        if used_llm:
            trace_fallback_reason = None
        elif generation_fallback_reason in {"llm_connection_failed", "no_sources"}:
            trace_fallback_reason = f"{fallback_reason}:{generation_fallback_reason}"
        else:
            trace_fallback_reason = fallback_reason
        trace = build_trace(
            top_k=request.top_k,
            started_at=started_at,
            used_llm=used_llm,
            fallback=True,
            fallback_reason=trace_fallback_reason,
            serialized_sources=serialized_sources,
            retrieved_sources=retrieved_sources,
            route="profile_overview",
            mode=request.answer_mode,
            route_reason=f"{route_reason}; {profile_selection.reason}",
            grounding_type="retrieval_profile_fallback",
            evidence_quality="retrieved_chunks" if serialized_sources else "none",
            grounding_reason=(
                "document_profile 未就绪，改用检索片段生成临时资料概览"
                if serialized_sources
                else "document_profile 未就绪，且没有检索到可用片段"
            ),
            policy_action="answer_from_profile_fallback" if serialized_sources else "profile_fallback_no_sources",
            profile_used=False,
            profile_document_name=selected_profile.get("document_name") if selected_profile else None,
            profile_source=selected_profile.get("document_name") if selected_profile else None,
            selected_document=profile_selection.document_name or _top_source_document_name(serialized_sources),
            selection_reason=(
                profile_selection.reason
                if profile_selection.document_name
                else _top_source_selection_reason(serialized_sources, profile_selection.reason)
            ),
            selector_candidates=profile_selection.candidates,
            strong_term_hits=_trace_strong_term_hits(query_for_search, serialized_sources),
            answer_generation=(
                "profile_overview_fallback_with_llm"
                if used_llm
                else "profile_overview_fallback_local"
            ),
            llm_used=used_llm,
        )
        answer = strip_model_citations(answer)
        return {
            "question": request.question,
            "answer": answer,
            "used_llm": used_llm,
            "sources": serialized_sources,
            "trace": trace,
        }

    if conversation_rewrite.is_followup and conversation_rewrite.action == "rewrite_and_search":
        rewrite_decision = RewriteDecision(
            action="rewrite_and_search",
            original_query=normalized_question,
            rewritten_query=conversation_rewrite.query,
            reason=conversation_rewrite.reason or "conversation_state_rewrite",
            topic=conversation_rewrite.last_topic_entities[0] if conversation_rewrite.last_topic_entities else None,
        )
    else:
        rewrite_decision = decide_query_rewrite(normalized_question, request.history)
    if rewrite_decision.action == "ask_clarification":
        trace = build_trace(
            top_k=request.top_k,
            started_at=started_at,
            used_llm=False,
            fallback=False,
            fallback_reason=None,
            serialized_sources=[],
            route="clarify",
            mode=request.answer_mode,
            route_reason=rewrite_decision.reason,
            grounding_type="unsupported",
            evidence_quality="none",
            grounding_reason=rewrite_decision.reason,
            policy_action="ask_clarification",
            rewrite_decision=rewrite_decision,
            answer_generation="clarify",
            llm_used=False,
        )
        return {
            "question": request.question,
            "answer": rewrite_decision.clarification_question,
            "used_llm": False,
            "sources": [],
            "trace": trace,
        }

    answer_question = rewrite_decision.query_for_search
    query_for_search = _expand_query_for_search(answer_question)
    documents = list_documents()
    profiles = list_document_profiles(documents)
    document_selection = select_document_for_query(query_for_search, documents, profiles)
    if conversation_rewrite.inherited_document_id:
        document_selection = _selection_from_conversation(document_selection, conversation_rewrite)
    embedder = create_embedding_model()
    chunks_for_search = _filter_chunks_by_selection(list_chunks(), document_selection)
    chunks_for_search = _filter_chunks_by_inherited_section(
        chunks_for_search,
        conversation_rewrite.inherited_section,
        query_for_search,
    )
    results = search_chunks(query_for_search, chunks_for_search, embedder, request.top_k)
    retrieved_sources = [_serialize_result(result) for result in results]
    used_results = _select_used_results(results, document_selection, query=answer_question)
    sources = [result.chunk for result in used_results]
    serialized_sources = _assign_source_ids([_serialize_result(result) for result in used_results])
    agent_decision = plan_answer(query_for_search, request.answer_mode, results)
    grounding = agent_decision.grounding
    policy = agent_decision.policy

    if policy and policy.action == "answer_general":
        answer, used_llm, fallback_reason = await generate_general_answer_with_openai_compatible_api(
            answer_question,
            base_url=base_url,
            api_key=api_key,
            model=model,
        )
        route = "general_chat"
        route_reason = policy.reason
        sources = []
        serialized_sources = []
        retrieved_sources = []
    elif policy and policy.action == "answer_unsupported":
        answer = (
            "知识库没有足够相关内容，不能确认这个问题的答案。"
            "你可以导入相关资料，或让系统用普通聊天方式回答。"
        )
        used_llm = False
        fallback_reason = "unsupported"
        route = "rag"
        route_reason = policy.reason
    else:
        answer, used_llm, fallback_reason = await generate_answer_with_openai_compatible_api(
            answer_question,
            sources,
            base_url=base_url,
            api_key=api_key,
            model=model,
            prompt_style=_prompt_style_for_question(answer_question, policy.prompt_style if policy else "direct"),
            notice=policy.notice if policy else None,
        )
        route = "rag"
        route_reason = policy.reason if policy else route_reason

    trace = build_trace(
        top_k=request.top_k,
        started_at=started_at,
        used_llm=used_llm,
        fallback=not used_llm,
        fallback_reason=fallback_reason,
        serialized_sources=serialized_sources,
        retrieved_sources=retrieved_sources,
        route=route,
        mode=request.answer_mode,
        route_reason=route_reason,
        grounding_type=grounding.grounding_type if grounding else None,
        evidence_quality=grounding.evidence_quality if grounding else None,
        grounding_reason=grounding.reason if grounding else None,
        policy_action=policy.action if policy else None,
        rewrite_decision=rewrite_decision,
        selected_document=document_selection.document_name or _top_source_document_name(serialized_sources),
        selection_reason=(
            document_selection.reason
            if document_selection.document_name
            else _top_source_selection_reason(serialized_sources, document_selection.reason)
        ),
        selector_candidates=document_selection.candidates,
        strong_term_hits=_trace_strong_term_hits(query_for_search, serialized_sources),
        answer_generation=(
            "general_chat_with_llm"
            if route == "general_chat" and used_llm
            else "general_chat_local_fallback"
            if route == "general_chat"
            else "rag_with_llm"
            if used_llm
            else "rag_local_fallback"
        ),
        llm_used=used_llm,
    )
    answer = strip_model_citations(answer)
    remember_exchange(
        request.conversation_id,
        user_question=normalized_question,
        assistant_answer=answer,
        sources=serialized_sources,
    )
    return {
        "question": request.question,
        "answer": answer,
        "used_llm": used_llm,
        "sources": serialized_sources,
        "trace": trace,
    }


def _build_trace(
    *,
    normalized_query: str | None = None,
    top_k: int,
    started_at: float,
    used_llm: bool,
    fallback: bool,
    fallback_reason: str | None,
    serialized_sources: list[dict],
    route: str,
    mode: str,
    route_reason: str,
    grounding_type: str | None = None,
    evidence_quality: str | None = None,
    grounding_reason: str | None = None,
    policy_action: str | None = None,
    rewrite_decision: RewriteDecision | None = None,
    profile_used: bool = False,
    profile_document_name: str | None = None,
    profile_source: str | None = None,
    selected_document: str | None = None,
    selection_reason: str | None = None,
    selector_candidates: list[dict] | None = None,
    strong_term_hits: list[str] | None = None,
    answer_generation: str = "unknown",
    llm_used: bool | None = None,
    retrieved_sources: list[dict] | None = None,
    is_followup: bool = False,
    followup_reason: str | None = None,
    inherited_document: str | None = None,
    inherited_section: str | None = None,
    last_topic_entities: list[str] | None = None,
) -> dict:
    retrieved_sources = retrieved_sources if retrieved_sources is not None else serialized_sources
    return {
        "top_k": top_k,
        "normalized_query": normalized_query,
        "retrieved_count": len(retrieved_sources),
        "used_source_count": len(serialized_sources),
        "used_llm": used_llm,
        "fallback": fallback,
        "fallback_reason": fallback_reason,
        "elapsed_ms": int((perf_counter() - started_at) * 1000),
        "route": route,
        "mode": mode,
        "route_reason": route_reason,
        "grounding_type": grounding_type,
        "evidence_quality": evidence_quality,
        "grounding_reason": grounding_reason,
        "policy_action": policy_action,
        "profile_used": profile_used,
        "profile_document_name": profile_document_name,
        "profile_source": profile_source,
        "selected_document": selected_document,
        "selection_reason": selection_reason,
        "selector_candidates": selector_candidates or [],
        "strong_term_hits": strong_term_hits or [],
        "answer_generation": answer_generation,
        "llm_used": used_llm if llm_used is None else llm_used,
        "retrieval_action": rewrite_decision.action if rewrite_decision else "no_retrieval",
        "original_query": rewrite_decision.original_query if rewrite_decision else None,
        "rewritten_query": rewrite_decision.rewritten_query if rewrite_decision else None,
        "rewrite_reason": rewrite_decision.reason if rewrite_decision else None,
        "rewrite_topic": rewrite_decision.topic if rewrite_decision else None,
        "is_followup": is_followup,
        "followup_reason": followup_reason,
        "inherited_document": inherited_document,
        "inherited_section": inherited_section,
        "last_topic_entities": last_topic_entities or [],
        "retrieved_chunks": [
            {
                "document_name": source["document_name"],
                "chunk_index": source["chunk_index"],
                "score": source["score"],
                "vector_score": source["vector_score"],
                "keyword_score": source["keyword_score"],
                "structure_score": source["structure_score"],
                "matched_terms": source["matched_terms"],
                "location": source.get("location"),
                "source_snippet": source.get("source_snippet"),
                "metadata": source["metadata"],
            }
            for source in retrieved_sources
        ],
        "used_sources": serialized_sources,
        "sources": [
            {
                "document_name": source["document_name"],
                "chunk_index": source["chunk_index"],
                "score": source["score"],
                "vector_score": source["vector_score"],
                "keyword_score": source["keyword_score"],
                "structure_score": source["structure_score"],
                "matched_terms": source["matched_terms"],
                "metadata": source["metadata"],
            }
            for source in serialized_sources
        ],
    }


def _build_multi_question_clarification(subquestions: list[str]) -> str:
    lines = ["你这次包含多个独立问题："]
    lines.extend(f"{index}. {question}" for index, question in enumerate(subquestions, start=1))
    lines.extend(["", "为了保证检索和引用准确，建议分开提问。"])
    return "\n".join(lines)


def _build_document_selection_clarification(candidates: list[dict]) -> str:
    lines = ["我找到多份可能相关的资料，你想看哪一份？", ""]
    for index, candidate in enumerate(candidates, start=1):
        title = candidate.get("title") or candidate.get("document_name") or "未命名资料"
        name = candidate.get("document_name") or title
        lines.append(f"{index}. {title}（{name}）")
    lines.append("")
    lines.append("你可以在问题里写完整资料名，或者点明更具体的关键词。")
    return "\n".join(lines)


def _filter_chunks_by_selection(chunks: list, selection: DocumentSelection) -> list:
    if selection.status != "selected" or selection.document_id is None:
        return chunks
    filtered = [chunk for chunk in chunks if chunk.document_id == selection.document_id]
    return filtered or chunks


def _selection_from_conversation(selection: DocumentSelection, conversation_rewrite) -> DocumentSelection:
    return DocumentSelection(
        "selected",
        conversation_rewrite.inherited_document_id,
        conversation_rewrite.inherited_document or selection.document_name,
        selection.profile,
        selection.candidates,
        f"conversation_state_inherited_document: {conversation_rewrite.inherited_document}",
        selection.matched_terms,
    )


def _filter_chunks_by_inherited_section(chunks: list, inherited_section: str | None, query: str | None = None) -> list:
    if not inherited_section:
        return chunks
    if _query_shifts_away_from_inherited_section(query or "", inherited_section):
        return chunks
    filtered = [
        chunk
        for chunk in chunks
        if str((chunk.metadata or {}).get("section_title") or "") == inherited_section
    ]
    return filtered or chunks


def _query_shifts_away_from_inherited_section(query: str, inherited_section: str) -> bool:
    compact_query = "".join(query.split()).lower()
    compact_section = "".join(inherited_section.split()).lower()
    if "区别" in compact_query:
        compare_terms = (
            "dockerfile",
            "openstack",
            "container",
            "image",
            "docker",
            "snmp",
            "ospf",
            "rip",
            "tcp",
            "udp",
            "nat",
            "acl",
            "rag",
        )
        matched_terms = [term for term in compare_terms if term in compact_query]
        if len(matched_terms) >= 2 and any(term not in compact_section for term in matched_terms):
            return True
    shift_rules = (
        (("路由引入", "重分发"), ("引入", "重分发")),
        (("dockerfile",), ("docker", "dockerfile")),
        (("openstack", "排错"), ("openstack", "排错")),
        (("常见错误", "connectionrefused", "timeout", "unauthorized", "novalidhost"), ("openstack", "排错")),
    )
    for query_terms, section_terms in shift_rules:
        if any(term in compact_query for term in query_terms) and not any(term in compact_section for term in section_terms):
            return True
    return False


def _select_used_results(results: list, selection: DocumentSelection, limit: int = 3, query: str | None = None) -> list:
    if not results:
        return []
    target_document_id = selection.document_id if selection.status == "selected" else results[0].chunk.document_id
    same_document = [result for result in results if result.chunk.document_id == target_document_id]
    candidates = same_document or results
    candidates = _filter_used_source_candidates(candidates, query)
    ranked = sorted(
        candidates,
        key=lambda result: (
            _source_type_priority(result.chunk.metadata or {}),
            result.score,
        ),
        reverse=True,
    )
    anchor_section = _anchor_section_for_used_sources(ranked, query)
    if anchor_section:
        section_ranked = [
            result
            for result in ranked
            if (result.chunk.metadata or {}).get("section_title") == anchor_section
        ]
        if section_ranked:
            ranked = section_ranked
            limit = min(limit, 2)
            diversified = _diversify_sources_by_element_type(ranked, limit)
            if diversified:
                ranked = diversified
    selected = []
    seen: set[tuple] = set()
    for result in ranked:
        key = _source_dedupe_key(result)
        if key in seen:
            continue
        selected.append(result)
        seen.add(key)
        if len(selected) >= limit:
            break
    return selected


def _filter_used_source_candidates(candidates: list, query: str | None) -> list:
    if not candidates:
        return candidates
    filtered = _filter_difference_sources(candidates, query or "")
    filtered = _filter_exact_section_sources(filtered, query or "")
    filtered = _filter_error_evidence_sources(filtered, query or "")
    non_overview = [result for result in filtered if not _is_overview_source(result)]
    if non_overview and len(non_overview) < len(filtered):
        return non_overview
    return filtered


def _filter_difference_sources(candidates: list, query: str) -> list:
    compact = "".join(query.split()).lower()
    candidate_text = "\n".join(_source_evidence_text(result) for result in candidates).lower()
    has_docker_comparison_candidates = all(term in candidate_text for term in ("image", "container", "dockerfile"))
    asks_difference = "区别" in compact or "difference" in compact
    asks_image_container = ("镜像" in compact or "image" in compact) and ("容器" in compact or "container" in compact)
    if not (asks_difference or ("docker" in compact and has_docker_comparison_candidates)):
        return candidates
    if not (asks_image_container or has_docker_comparison_candidates):
        return candidates
    image_rows = []
    container_rows = []
    for result in candidates:
        text = _source_evidence_text(result).lower()
        if "dockerfile" in text:
            continue
        if _matches_docker_object(result, "image"):
            image_rows.append(result)
        if _matches_docker_object(result, "container"):
            container_rows.append(result)
    selected = _dedupe_results(image_rows[:1] + container_rows[:1])
    return selected or candidates


def _matches_docker_object(result, object_name: str) -> bool:
    text = _source_evidence_text(result).strip().lower()
    first_line = text.splitlines()[0] if text else ""
    if object_name == "image":
        if first_line.startswith("image") or first_line.startswith("镜像"):
            return True
        return ("image" in text or "镜像" in text) and "container" not in text and "容器" not in text
    if object_name == "container":
        if first_line.startswith("container") or first_line.startswith("容器"):
            return True
        return "container" in text or "容器" in text
    return False


def _dedupe_results(results: list) -> list:
    selected = []
    seen: set[tuple] = set()
    for result in results:
        key = _source_dedupe_key(result)
        if key in seen:
            continue
        selected.append(result)
        seen.add(key)
    return selected


def _filter_exact_section_sources(candidates: list, query: str) -> list:
    exact_terms = _exact_query_terms(query)
    if not exact_terms:
        return candidates
    section_matches = [
        result
        for result in candidates
        if any(term.lower() in _source_location_text(result).lower() for term in exact_terms)
    ]
    return section_matches or candidates


def _exact_query_terms(query: str) -> list[str]:
    terms: list[str] = []
    for match in re.findall(r"[A-Za-z][A-Za-z0-9_./:-]{1,}", query):
        if len(match) >= 3 or match.isupper() or "_" in match:
            terms.append(match)
    for term in (
        "import_jobs",
        "document_chunks",
        "cancel_requested",
        "job_id",
        "NAT",
        "ACL",
        "SNMP",
        "RIP",
        "OSPF",
        "TCP",
        "UDP",
        "Nova",
        "Glance",
        "Neutron",
        "Keystone",
        "Docker",
        "Embedding",
        "Retriever",
    ):
        if term.lower() in query.lower() and term not in terms:
            terms.append(term)
    return terms


def _filter_error_evidence_sources(candidates: list, query: str) -> list:
    if not any(term in query for term in ("错误", "故障", "失败", "异常", "排错", "报错")):
        return candidates
    evidence_terms = ("错误", "故障", "失败", "异常", "排错", "检查", "日志", "show", "server show", "nova-compute")
    direct = [
        result
        for result in candidates
        if any(term.lower() in _source_evidence_text(result).lower() for term in evidence_terms)
    ]
    table_rows = [result for result in direct if (result.chunk.metadata or {}).get("element_type") == "table_row"]
    if table_rows:
        return table_rows
    return direct or candidates


def _is_overview_source(result) -> bool:
    metadata = result.chunk.metadata or {}
    section_title = str(metadata.get("section_title") or "")
    block_type = str(metadata.get("block_type") or "")
    content = _source_evidence_text(result)
    overview_markers = (
        "资料学习重点",
        "本资料学习重点",
        "学习重点",
        "时间有限",
        "复习顺序",
        "可能考试点",
        "资料概览",
        "如果时间有限",
    )
    if block_type in {"review_advice", "profile", "overview"}:
        return True
    return any(marker in section_title or marker in content for marker in overview_markers)


def _source_evidence_text(result) -> str:
    metadata = result.chunk.metadata or {}
    return "\n".join(
        str(value or "")
        for value in (
            result.chunk.content,
            metadata.get("source_snippet"),
            metadata.get("retrieval_text"),
            metadata.get("section_title"),
            metadata.get("block_title"),
        )
    )


def _source_location_text(result) -> str:
    metadata = result.chunk.metadata or {}
    return "\n".join(
        str(value or "")
        for value in (
            result.chunk.document_name,
            metadata.get("section_title"),
            metadata.get("block_title"),
            metadata.get("location"),
        )
    )


def _diversify_sources_by_element_type(ranked_results: list, limit: int) -> list:
    selected = []
    seen_keys: set[tuple] = set()
    for element_type in ("table_row", "paragraph", "list_block", "link_text"):
        for result in ranked_results:
            metadata = result.chunk.metadata or {}
            if metadata.get("element_type") != element_type:
                continue
            key = _source_dedupe_key(result)
            if key in seen_keys:
                continue
            selected.append(result)
            seen_keys.add(key)
            break
        if len(selected) >= limit:
            break
    return selected


def _anchor_section_for_used_sources(ranked_results: list, query: str | None) -> str | None:
    if not ranked_results or not _question_prefers_focused_section(query or ""):
        return None
    for result in ranked_results:
        metadata = result.chunk.metadata or {}
        section_title = metadata.get("section_title")
        if section_title and metadata.get("element_type") in {"table_row", "paragraph", "list_block"}:
            return str(section_title)
    return None


def _question_prefers_focused_section(query: str) -> bool:
    return any(term in query for term in ("为什么", "为何", "原因", "适合异步", "怎么排查", "怎么处理"))


def _source_type_priority(metadata: dict) -> int:
    element_type = metadata.get("element_type")
    return {
        "table_row": 5,
        "list_block": 4,
        "paragraph": 3,
        "link_text": 2,
    }.get(str(element_type), 1)


def _source_dedupe_key(result) -> tuple:
    metadata = result.chunk.metadata or {}
    return (
        result.chunk.document_id,
        metadata.get("section_title"),
        metadata.get("element_type"),
        metadata.get("table_index_in_section"),
        metadata.get("row_index"),
        metadata.get("paragraph_index"),
        result.chunk.chunk_index,
    )


def _assign_source_ids(sources: list[dict]) -> list[dict]:
    assigned = []
    for index, source in enumerate(sources, start=1):
        item = dict(source)
        item["source_id"] = index
        assigned.append(item)
    return assigned


def _trace_strong_term_hits(query: str, serialized_sources: list[dict]) -> list[str]:
    source_text = "\n".join(str(source.get("content") or "") for source in serialized_sources)
    return strong_term_hits(query, source_text)


def _expand_query_for_search(query: str) -> str:
    compact = "".join(query.split()).lower()
    expansions: list[str] = []
    if "import_jobs" in compact or any(term in compact for term in ("任务表", "导入表", "任务状态表")):
        expansions.append("import_jobs job_id status total done failed cancel_requested")
    elif "文档导入" in compact and any(term in compact for term in ("异步", "后台", "任务")):
        expansions.append("PDF 解析 分块 向量化 后台执行 耗时长 可能失败 需要进度")
    elif "导入任务" in compact and any(term in compact for term in ("异步", "进度")):
        expansions.append("PDF 解析 分块 向量化 后台执行 耗时长 可能失败 需要进度")
    elif "openstack" in compact and any(term in compact for term in ("排错", "错误", "故障", "日志", "端口", "服务状态")):
        expansions.append(
            "服务状态检查 日志排错 systemctl status ss -ntlp journalctl tail -f "
            "Connection refused Timeout Unauthorized No valid host nova-compute "
            "实例创建失败 不能 ping 控制台打不开 端口监听 调度失败"
        )
    elif "nat" in compact and "acl" in compact and "区别" in compact:
        expansions.append("NAT 地址转换 内外网地址映射 ACL 访问控制 流量匹配 允许 拒绝")
    if not expansions:
        return query
    return f"{query} {' '.join(expansions)}"


def _prompt_style_for_question(question: str, prompt_style: str) -> str:
    if prompt_style == "direct" and any(marker in question for marker in ("为什么", "为何", "原因", "适合异步")):
        return "why_explain"
    return prompt_style


def _top_source_document_name(serialized_sources: list[dict]) -> str | None:
    if not serialized_sources:
        return None
    return str(serialized_sources[0].get("document_name") or "") or None


def _top_source_selection_reason(serialized_sources: list[dict], fallback_reason: str) -> str:
    if not serialized_sources:
        return fallback_reason
    return "selected_by_top_retrieval_result"


def _select_profile_for_question(question: str, profiles: list[dict]) -> dict | None:
    if not profiles:
        return None
    normalized_question = _normalize_profile_match_text(question)
    for profile in profiles:
        document_name = str(profile.get("document_name") or "")
        filename_candidates = [document_name, Path(document_name).stem]
        if any(
            candidate
            and (
                _normalize_profile_match_text(candidate) in normalized_question
                or normalized_question in _normalize_profile_match_text(candidate)
            )
            for candidate in filename_candidates
        ):
            return profile
    for profile in profiles:
        title = str(profile.get("title") or "")
        if title and _normalize_profile_match_text(title) in normalized_question:
            return profile
    return profiles[0]


def _select_ready_profile_for_question(question: str, profiles: list[dict]) -> dict | None:
    ready_profiles = [profile for profile in profiles if profile.get("status") == "ready"]
    return _select_profile_for_question(question, ready_profiles)


def _normalize_profile_match_text(text: str) -> str:
    return "".join(ch.lower() for ch in text if not ch.isspace())


def _build_profile_answer(question: str, profile: dict | None) -> tuple[str, bool]:
    if not profile:
        return (
            "还没有可用的资料概览。导入资料后可以先做 RAG 细节问答；如果要回答资料整体问题，需要先生成 document_profile。",
            False,
        )
    document_name = profile.get("document_name") or "这份资料"
    if profile.get("status") != "ready":
        status_text = {"pending": "待生成", "generating": "生成中", "failed": "生成失败"}.get(str(profile.get("status")), "不可用")
        return (
            f"{document_name} 还没有生成资料概览，当前状态是：{status_text}。\n\n"
            "这份文档的 RAG 细节问答仍然可以使用；如果要问资料主要讲什么、重点、可能考什么，需要先生成资料概览。",
            False,
        )

    wants_exam_points = any(term in question for term in ("考", "考试", "出题", "考点"))
    wants_study_focus = any(term in question for term in ("学习重点", "重点", "知识点", "学习点", "复习点"))
    wants_review_plan = _is_study_plan_question(question)
    title = profile.get("title") or document_name

    if wants_review_plan:
        points = _first_items(profile.get("study_points"), 5) or _first_items(profile.get("core_points"), 5)
        lines = [
            f"30 分钟复习安排：{title}",
            "",
            "建议按“先抓主干，再看易考点，最后自测”的顺序复习。",
        ]
        for index, item in enumerate(points, start=1):
            lines.append(f"{index}. {item}")
        if profile.get("possible_exam_points"):
            lines.extend(["", "最后快速过一遍可能考试点（系统根据资料推测）：", *_numbered(_first_items(profile["possible_exam_points"], 4))])
        lines.append("")
        lines.append("说明：这只是系统根据资料概览生成的复习建议，不代表老师明确划重点。")
        return "\n".join(lines), True

    lines = [f"资料概览：{title}", ""]
    if wants_exam_points:
        lines.append(profile.get("summary") or "这份资料暂无摘要。")
        if profile.get("possible_exam_points"):
            lines.extend(["", "可能考试点（系统根据资料推测）：", *_numbered(profile["possible_exam_points"])])
        lines.append("")
        lines.append("说明：可能考试点是系统根据资料推测的学习关注点，不代表老师明确划重点。")
    elif wants_study_focus:
        if profile.get("study_points"):
            lines.extend(["学习重点：", *_numbered(profile["study_points"])])
        elif profile.get("core_points"):
            lines.extend(["核心知识点：", *_numbered(profile["core_points"])])
        else:
            lines.append(profile.get("summary") or "这份资料暂无学习重点。")
    else:
        lines.append(profile.get("summary") or "这份资料暂无摘要。")
        if profile.get("core_points"):
            lines.extend(["", "核心知识点：", *_numbered(profile["core_points"])])
        if profile.get("study_points"):
            lines.extend(["", "学习重点：", *_numbered(_first_items(profile["study_points"], 6))])
        if profile.get("keywords"):
            lines.extend(["", "关键词：" + "、".join(profile["keywords"][:12])])
    return "\n".join(lines), True
def _is_study_plan_question(question: str) -> bool:
    compact = "".join(question.split())
    strong_markers = ("复习计划", "复习", "备考", "考前", "冲刺")
    planning_markers = ("30分钟", "三十分钟", "一小时", "1小时", "只剩", "先看什么", "重点看哪里", "怎么安排")
    return any(marker in compact for marker in strong_markers) and any(marker in compact for marker in planning_markers)


def _looks_like_multi_question(question: str) -> bool:
    return bool(split_multi_questions(question))


def _numbered(items: list[str]) -> list[str]:
    return [f"{index}. {item}" for index, item in enumerate(items, start=1)]


def _first_items(items: list[str] | None, count: int) -> list[str]:
    return list(items or [])[:count]


def _serialize_result(result) -> dict:
    metadata = result.chunk.metadata or {}
    source_snippet = metadata.get("source_snippet") or metadata.get("reference_text") or result.chunk.content
    return {
        "source_id": None,
        "score": round(result.score, 4),
        "vector_score": round(result.vector_score, 4),
        "keyword_score": round(result.keyword_score, 4),
        "structure_score": round(result.structure_score, 4),
        "matched_terms": result.matched_terms,
        "chunk_id": result.chunk.id,
        "document_id": result.chunk.document_id,
        "document_name": result.chunk.document_name,
        "section_title": metadata.get("section_title"),
        "element_type": metadata.get("element_type") or "paragraph",
        "chunk_index": result.chunk.chunk_index,
        "content": result.chunk.content,
        "location": _format_serialized_source_location(result.chunk),
        "source_snippet": source_snippet,
        "original_text": source_snippet,
        "metadata": metadata,
    }


def _format_serialized_source_location(chunk) -> str:
    from app.chat.service import _format_source_location

    return _format_source_location(chunk)


frontend_dir = settings.workspace_root / "frontend"
if frontend_dir.exists():
    app.mount("/assets", StaticFiles(directory=frontend_dir / "src"), name="assets")


@app.get("/")
def index() -> FileResponse:
    index_path = Path(settings.workspace_root / "frontend" / "index.html")
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="前端页面还未创建")
    return FileResponse(index_path)

