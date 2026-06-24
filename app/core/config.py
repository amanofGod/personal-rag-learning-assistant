from pathlib import Path
import os
from pydantic import BaseModel
from dotenv import load_dotenv


WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(WORKSPACE_ROOT / ".env")
DASHSCOPE_ENV_FILE_VALUE = os.getenv("DASHSCOPE_ENV_FILE")
DASHSCOPE_ENV_FILE = Path(DASHSCOPE_ENV_FILE_VALUE) if DASHSCOPE_ENV_FILE_VALUE else None


def _read_env_file_value(path: Path | None, key: str) -> str | None:
    if path is None or not path.exists() or not path.is_file():
        return None
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        name, value = stripped.split("=", 1)
        if name.strip() == key:
            return value.strip().strip('"').strip("'") or None
    return None


def _dashscope_api_key() -> str | None:
    return os.getenv("DASHSCOPE_API_KEY") or os.getenv("EMBEDDING_API_KEY") or _read_env_file_value(DASHSCOPE_ENV_FILE, "DASHSCOPE_API_KEY")


class Settings(BaseModel):
    app_name: str = "Personal Learning RAG Assistant"
    workspace_root: Path = WORKSPACE_ROOT
    data_dir: Path = WORKSPACE_ROOT / "data"
    upload_dir: Path = WORKSPACE_ROOT / "data" / "uploads"
    profile_dir: Path = WORKSPACE_ROOT / "data" / "profiles"
    database_path: Path = WORKSPACE_ROOT / "data" / "app.db"
    chunk_size: int = 700
    chunk_overlap: int = 120
    max_document_bytes: int = int(os.getenv("MAX_DOCUMENT_BYTES", str(20 * 1024 * 1024)))
    embedding_provider: str = os.getenv("EMBEDDING_PROVIDER", "dashscope")
    embedding_base_url: str = os.getenv("EMBEDDING_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "text-embedding-v4")
    embedding_dimensions: int = int(os.getenv("EMBEDDING_DIMENSIONS", "1024"))
    embedding_api_key: str | None = _dashscope_api_key()
    embedding_api_key_file: Path | None = DASHSCOPE_ENV_FILE
    llm_base_url: str | None = os.getenv("LLM_BASE_URL")
    llm_api_key: str | None = os.getenv("LLM_API_KEY")
    llm_model: str | None = os.getenv("LLM_MODEL")


settings = Settings()


def ensure_project_dirs() -> None:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    settings.profile_dir.mkdir(parents=True, exist_ok=True)
