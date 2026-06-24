from __future__ import annotations

import shutil
from pathlib import Path
from uuid import uuid4

import pytest

from app.core.config import settings
from app.storage.database import initialize_database


@pytest.fixture(autouse=True)
def isolated_project_data(monkeypatch):
    runtime_root = settings.workspace_root / "data" / ".test_runtime" / uuid4().hex
    data_dir = runtime_root / "data"
    upload_dir = runtime_root / "uploads"
    profile_dir = runtime_root / "profiles"
    database_path = runtime_root / "app.db"

    monkeypatch.setattr(settings, "data_dir", data_dir)
    monkeypatch.setattr(settings, "upload_dir", upload_dir)
    monkeypatch.setattr(settings, "profile_dir", profile_dir)
    monkeypatch.setattr(settings, "database_path", database_path)
    monkeypatch.setattr(settings, "embedding_provider", "hash")
    monkeypatch.setattr(settings, "embedding_model", "hash")
    monkeypatch.setattr(settings, "embedding_dimensions", 384)
    monkeypatch.setattr(settings, "embedding_api_key", None)
    monkeypatch.setattr(settings, "llm_base_url", None)
    monkeypatch.setattr(settings, "llm_api_key", None)
    monkeypatch.setattr(settings, "llm_model", None)

    initialize_database()
    try:
        yield
    finally:
        workspace = settings.workspace_root.resolve()
        resolved_runtime = runtime_root.resolve()
        if resolved_runtime == workspace or workspace not in resolved_runtime.parents:
            raise RuntimeError(f"Refusing to remove test runtime outside workspace: {resolved_runtime}")
        shutil.rmtree(resolved_runtime, ignore_errors=True)
