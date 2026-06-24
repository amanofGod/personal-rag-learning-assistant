import asyncio
from pathlib import Path
from uuid import uuid4

from app.core.config import settings
from app.documents.chunking import split_elements
from app.documents.parsers import SUPPORTED_SUFFIXES, extract_document_elements
from app.documents.profiles import generate_document_profile, load_document_profile, save_document_profile
from app.retrieval.embeddings import create_embedding_model, embedding_metadata
from app.storage.database import document_has_stale_index, file_md5, get_document, get_document_by_md5, get_document_by_source_path, mark_document_failed, replace_chunks, upsert_document


SKIPPED_FOLDER_PARTS = {".eval_runtime", ".git", ".idea", ".venv", ".vscode", "__pycache__", "build", "dist", "node_modules", "superpowers", "target", "venv"}
SKIPPED_FILE_PREFIXES = ("rag_test_result",)
IMPORT_JOBS: dict[str, dict] = {}
SKIPPED_FILE_KEYWORDS = ("测试问题清单",)


def is_allowed_d_drive_path(path: Path) -> bool:
    resolved = path.resolve()
    return resolved.drive.upper() == "D:"


def scan_folder(folder_path: str) -> dict:
    folder = _resolve_import_folder(folder_path)
    files: list[dict] = []
    skipped: list[dict] = []
    for path in sorted(folder.rglob("*")):
        if not path.is_file():
            continue
        if _should_skip_path(path):
            skipped.append(_scan_skip(path, "filtered_directory_or_file"))
            continue
        if path.suffix.lower() not in SUPPORTED_SUFFIXES:
            skipped.append(_scan_skip(path, "unsupported_file_type"))
            continue
        stat = path.stat()
        existing = get_document_by_source_path(path.resolve())
        import_status = "new"
        document_id = None
        if existing:
            document_id = existing.id
            if existing.file_size == stat.st_size and existing.modified_time == stat.st_mtime:
                import_status = "stale_index" if document_has_stale_index(existing.id) else "unchanged"
            else:
                import_status = "modified"
        files.append(
            {
                "path": str(path.resolve()),
                "name": path.name,
                "suffix": path.suffix.lower(),
                "size": stat.st_size,
                "modified_time": stat.st_mtime,
                "import_status": import_status,
                "document_id": document_id,
            }
        )
    return {
        "folder_path": str(folder),
        "files": files,
        "skipped": skipped,
        "summary": {
            "supported": len(files),
            "new": sum(1 for item in files if item["import_status"] == "new"),
            "modified": sum(1 for item in files if item["import_status"] == "modified"),
            "unchanged": sum(1 for item in files if item["import_status"] == "unchanged"),
            "stale_index": sum(1 for item in files if item["import_status"] == "stale_index"),
            "unsupported": sum(1 for item in skipped if item["reason"] == "unsupported_file_type"),
            "filtered": sum(1 for item in skipped if item["reason"] == "filtered_directory_or_file"),
        },
    }


def start_import_job(
    folder_path: str,
    file_paths: list[str],
    *,
    base_url: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
) -> dict:
    folder = _resolve_import_folder(folder_path)
    selected_paths = [_resolve_selected_file(folder, file_path) for file_path in file_paths]
    job_id = uuid4().hex
    job = {
        "job_id": job_id,
        "folder_path": str(folder),
        "status": "queued",
        "cancel_requested": False,
        "summary": {"total": len(selected_paths), "imported": 0, "skipped": 0, "failed": 0, "cancelled": 0},
        "items": [
            {
                "path": str(path),
                "name": path.name,
                "status": "pending",
                "stage": "待处理",
                "document_id": None,
                "chunk_count": 0,
                "error": None,
            }
            for path in selected_paths
        ],
    }
    IMPORT_JOBS[job_id] = job
    return job


async def run_import_job(
    job_id: str,
    *,
    base_url: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
) -> None:
    job = IMPORT_JOBS[job_id]
    job["status"] = "running"
    for item in job["items"]:
        if job.get("cancel_requested"):
            _cancel_pending_job_items(job)
            job["status"] = "cancelled"
            return
        path = Path(item["path"])
        try:
            result = await ingest_path_for_batch(
                path,
                item=item,
                base_url=base_url,
                api_key=api_key,
                model=model,
            )
            item.update(result)
            if item["status"] == "skipped":
                job["summary"]["skipped"] += 1
            else:
                job["summary"]["imported"] += 1
        except Exception as exc:
            item["status"] = "failed"
            item["stage"] = "失败"
            item["error"] = str(exc)
            job["summary"]["failed"] += 1
    if job.get("cancel_requested"):
        _cancel_pending_job_items(job)
        job["status"] = "cancelled"
        return
    job["status"] = "completed" if job["summary"]["failed"] == 0 else "failed"


def get_import_job(job_id: str) -> dict | None:
    return IMPORT_JOBS.get(job_id)


def cancel_import_job(job_id: str) -> dict | None:
    job = IMPORT_JOBS.get(job_id)
    if not job:
        return None
    if job["status"] in {"completed", "failed", "cancelled"}:
        return job
    job["cancel_requested"] = True
    if job["status"] == "queued":
        _cancel_pending_job_items(job)
        job["status"] = "cancelled"
    return job


def _cancel_pending_job_items(job: dict) -> None:
    for item in job["items"]:
        if item["status"] == "pending":
            item["status"] = "cancelled"
            item["stage"] = "已取消"
            item["error"] = "cancelled"
            job["summary"]["cancelled"] += 1


async def ingest_bytes(
    filename: str,
    content: bytes,
    *,
    base_url: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
) -> dict:
    safe_filename = _safe_upload_filename(filename)
    _ensure_file_size_allowed(len(content), safe_filename)
    suffix = Path(safe_filename).suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise ValueError("只支持 .txt 和 .docx 文件")
    elements = extract_document_elements(safe_filename, content)
    digest = file_md5(content)
    upload_path = _safe_upload_path(safe_filename)
    upload_path.parent.mkdir(parents=True, exist_ok=True)
    upload_path.write_bytes(content)
    document_id, created = upsert_document(safe_filename, upload_path, digest, file_size=len(content))

    try:
        embedder = create_embedding_model()
        chunks = split_elements(elements, settings.chunk_size, settings.chunk_overlap)
        chunk_rows = _build_chunk_rows(chunks, embedder)
        replace_chunks(document_id, chunk_rows)
        profile = await generate_document_profile(
            document_id=document_id,
            filename=safe_filename,
            elements=elements,
            base_url=base_url or settings.llm_base_url,
            api_key=api_key or settings.llm_api_key,
            model=model or settings.llm_model,
        )
        save_document_profile(document_id, profile)
    except Exception:
        mark_document_failed(document_id)
        raise
    return {
        "document_id": document_id,
        "created": created,
        "status": "ready",
        "chunk_count": len(chunks),
        "profile": load_document_profile(document_id),
    }


async def ingest_path_for_batch(
    path: Path,
    *,
    item: dict | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
) -> dict:
    path = path.resolve()
    if path.suffix.lower() not in SUPPORTED_SUFFIXES:
        return {"status": "skipped", "stage": "跳过", "error": "unsupported_file_type"}
    stat = path.stat()
    _ensure_file_size_allowed(stat.st_size, path.name)
    existing = get_document_by_source_path(path)
    if existing and existing.file_size == stat.st_size and existing.modified_time == stat.st_mtime:
        if not document_has_stale_index(existing.id):
            return {
                "status": "skipped",
                "stage": "跳过",
                "document_id": existing.id,
                "chunk_count": existing.chunk_count,
                "error": "file_unchanged",
            }
        if item is not None:
            item["stage"] = "重建旧索引"
    content = path.read_bytes()
    digest = file_md5(content)
    duplicate = get_document_by_md5(digest)
    if duplicate and Path(duplicate.source_path).resolve() != path:
        return {
            "status": "skipped",
            "stage": "跳过",
            "document_id": duplicate.id,
            "chunk_count": duplicate.chunk_count,
            "error": "duplicate_content",
        }
    if not content:
        return {"status": "skipped", "stage": "跳过", "error": "empty_file"}
    if item is not None:
        item["stage"] = "解析中"
    elements = extract_document_elements(path.name, content)
    if item is not None:
        item["stage"] = "切片中"
    chunks = split_elements(elements, settings.chunk_size, settings.chunk_overlap)
    upload_path = settings.upload_dir / f"{path.stem}-{digest[:12]}{path.suffix.lower()}"
    upload_path.parent.mkdir(parents=True, exist_ok=True)
    upload_path.write_bytes(content)
    if item is not None:
        item["stage"] = "写入数据库"
    document_id, created = upsert_document(
        path.name,
        path,
        digest,
        file_size=stat.st_size,
        modified_time=stat.st_mtime,
    )
    embedder = create_embedding_model()
    chunk_rows = _build_chunk_rows(chunks, embedder)
    replace_chunks(document_id, chunk_rows)
    if item is not None:
        item["stage"] = "可检索"
    _start_profile_generation(
        document_id=document_id,
        filename=path.name,
        elements=elements,
        base_url=base_url or settings.llm_base_url,
        api_key=api_key or settings.llm_api_key,
        model=model or settings.llm_model,
    )
    return {
        "status": "completed",
        "stage": "完成",
        "document_id": document_id,
        "created": created,
        "chunk_count": len(chunks),
        "error": None,
    }


async def ingest_workspace_file(
    filename: str,
    *,
    base_url: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
) -> dict:
    path = Path(filename)
    if not path.is_absolute():
        path = settings.workspace_root / filename
    path = path.resolve()
    if not is_allowed_d_drive_path(path):
        raise ValueError("只能导入 D 盘范围内的文件")
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(filename)
    _ensure_file_size_allowed(path.stat().st_size, path.name)
    return await ingest_bytes(path.name, path.read_bytes(), base_url=base_url, api_key=api_key, model=model)


async def ingest_folder(
    folder_path: str,
    *,
    base_url: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
) -> dict:
    folder = Path(folder_path).resolve()
    if not is_allowed_d_drive_path(folder):
        raise ValueError("只能导入 D 盘范围内的文件夹")
    if not folder.exists() or not folder.is_dir():
        raise FileNotFoundError(folder_path)

    imported: list[dict] = []
    skipped: list[str] = []
    failed: list[dict] = []
    for path in sorted(folder.rglob("*")):
        if _should_skip_path(path):
            if path.is_file():
                skipped.append(str(path))
            continue
        if not path.is_file():
            continue
        if path.suffix.lower() not in SUPPORTED_SUFFIXES:
            skipped.append(str(path))
            continue
        try:
            _ensure_file_size_allowed(path.stat().st_size, path.name)
            result = await ingest_bytes(path.name, path.read_bytes(), base_url=base_url, api_key=api_key, model=model)
            imported.append({"path": str(path), **_summarize_ingest_result(result)})
        except Exception as exc:
            failed.append({"path": str(path), "error": str(exc)})
    return {
        "folder_path": str(folder),
        "imported": imported,
        "skipped": skipped,
        "failed": failed,
        "summary": {
            "imported": len(imported),
            "skipped": len(skipped),
            "failed": len(failed),
        },
    }


def _resolve_import_folder(folder_path: str) -> Path:
    folder = Path(folder_path).resolve()
    if not is_allowed_d_drive_path(folder):
        raise ValueError("只能导入 D 盘范围内的文件夹")
    if not folder.exists() or not folder.is_dir():
        raise FileNotFoundError(folder_path)
    return folder


def _resolve_selected_file(folder: Path, file_path: str) -> Path:
    path = Path(file_path)
    if not path.is_absolute():
        path = folder / file_path
    path = path.resolve()
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(file_path)
    if folder not in path.parents and path != folder:
        raise ValueError("只能导入所选文件夹内的文件")
    if _should_skip_path(path):
        raise ValueError(f"文件被过滤规则跳过: {path}")
    return path


def _safe_upload_filename(filename: str) -> str:
    safe_name = Path(filename or "upload.txt").name.strip()
    return safe_name or "upload.txt"


def _safe_upload_path(filename: str) -> Path:
    upload_root = settings.upload_dir.resolve()
    upload_path = (upload_root / _safe_upload_filename(filename)).resolve()
    if upload_path == upload_root or upload_root not in upload_path.parents:
        raise ValueError("上传文件名不安全")
    return upload_path


def _ensure_file_size_allowed(size: int, filename: str) -> None:
    max_bytes = int(settings.max_document_bytes)
    if max_bytes > 0 and size > max_bytes:
        max_mb = max_bytes / (1024 * 1024)
        raise ValueError(f"文件大小超过限制：{filename} 超过 {max_mb:.0f} MB")


def _scan_skip(path: Path, reason: str) -> dict:
    return {
        "path": str(path.resolve()),
        "name": path.name,
        "suffix": path.suffix.lower(),
        "reason": reason,
    }


def _start_profile_generation(
    *,
    document_id: int,
    filename: str,
    elements,
    base_url: str | None,
    api_key: str | None,
    model: str | None,
) -> None:
    if not base_url or not api_key or not model:
        save_document_profile(document_id, {"status": "pending", "message": "资料已可检索；配置大模型 API 后可生成资料概览。"})
        return
    save_document_profile(document_id, {"status": "generating", "message": "资料已可检索，正在后台生成资料概览。"})
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    loop.create_task(
        _generate_profile_background(
            document_id=document_id,
            filename=filename,
            elements=elements,
            base_url=base_url,
            api_key=api_key,
            model=model,
        )
    )


def regenerate_document_profile(
    document_id: int,
    *,
    base_url: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
) -> dict:
    document = get_document(document_id)
    if not document:
        raise FileNotFoundError(str(document_id))
    source_path = Path(document.source_path)
    if not source_path.exists() or not source_path.is_file():
        raise FileNotFoundError(document.source_path)
    _ensure_file_size_allowed(source_path.stat().st_size, document.name)
    elements = extract_document_elements(document.name, source_path.read_bytes())
    _start_profile_generation(
        document_id=document_id,
        filename=document.name,
        elements=elements,
        base_url=base_url or settings.llm_base_url,
        api_key=api_key or settings.llm_api_key,
        model=model or settings.llm_model,
    )
    return load_document_profile(document_id)


def reindex_document(
    document_id: int,
    *,
    base_url: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
) -> dict:
    document = get_document(document_id)
    if not document:
        raise FileNotFoundError(str(document_id))
    source_path = Path(document.source_path)
    if not source_path.exists() or not source_path.is_file():
        raise FileNotFoundError(document.source_path)
    _ensure_file_size_allowed(source_path.stat().st_size, document.name)
    content = source_path.read_bytes()
    elements = extract_document_elements(document.name, content)
    chunks = split_elements(elements, settings.chunk_size, settings.chunk_overlap)
    embedder = create_embedding_model()
    chunk_rows = _build_chunk_rows(chunks, embedder)
    replace_chunks(document_id, chunk_rows)
    _start_profile_generation(
        document_id=document_id,
        filename=document.name,
        elements=elements,
        base_url=base_url or settings.llm_base_url,
        api_key=api_key or settings.llm_api_key,
        model=model or settings.llm_model,
    )
    return {
        "document_id": document_id,
        "status": "ready",
        "chunk_count": len(chunks),
        "profile": load_document_profile(document_id),
    }


def _build_chunk_rows(chunks, embedder) -> list[tuple]:
    texts = [chunk.content for chunk in chunks]
    vectors = embedder.embed_texts(texts) if texts else []
    metadata = embedding_metadata(embedder)
    return [
        (chunk.index, chunk.content, vector, {**chunk.metadata, **metadata})
        for chunk, vector in zip(chunks, vectors)
    ]


async def _generate_profile_background(
    *,
    document_id: int,
    filename: str,
    elements,
    base_url: str,
    api_key: str,
    model: str,
) -> None:
    try:
        profile = await generate_document_profile(
            document_id=document_id,
            filename=filename,
            elements=elements,
            base_url=base_url,
            api_key=api_key,
            model=model,
        )
        save_document_profile(document_id, profile)
    except Exception as exc:
        save_document_profile(document_id, {"status": "failed", "message": f"资料概览生成失败：{exc}"})


def _should_skip_path(path: Path) -> bool:
    name = path.name
    if name.startswith("~$") or name.startswith("."):
        return True
    parts = set(path.parts)
    if parts & SKIPPED_FOLDER_PARTS:
        return True
    if not path.is_file():
        return False
    lowered_name = name.lower()
    if lowered_name.startswith(SKIPPED_FILE_PREFIXES):
        return True
    return any(keyword in name for keyword in SKIPPED_FILE_KEYWORDS)


def _summarize_ingest_result(result: dict) -> dict:
    return {
        "document_id": result["document_id"],
        "created": result["created"],
        "status": result["status"],
        "chunk_count": result["chunk_count"],
    }
