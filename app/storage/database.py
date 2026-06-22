from dataclasses import dataclass
import hashlib
import json
import sqlite3
from pathlib import Path

from app.core.config import ensure_project_dirs, settings


@dataclass(frozen=True)
class DocumentRecord:
    id: int
    name: str
    source_path: str
    md5: str
    status: str
    chunk_count: int
    created_at: str
    file_size: int | None = None
    modified_time: float | None = None


@dataclass(frozen=True)
class ChunkRecord:
    id: int
    document_id: int
    document_name: str
    chunk_index: int
    content: str
    embedding: list[float]
    metadata: dict | None = None


def connect() -> sqlite3.Connection:
    ensure_project_dirs()
    connection = sqlite3.connect(settings.database_path)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database() -> None:
    with connect() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                source_path TEXT NOT NULL,
                md5 TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL,
                chunk_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id INTEGER NOT NULL,
                chunk_index INTEGER NOT NULL,
                content TEXT NOT NULL,
                embedding TEXT NOT NULL,
                metadata TEXT NOT NULL DEFAULT '{}',
                FOREIGN KEY(document_id) REFERENCES documents(id)
            )
            """
        )
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(chunks)").fetchall()}
        if "metadata" not in columns:
            connection.execute("ALTER TABLE chunks ADD COLUMN metadata TEXT NOT NULL DEFAULT '{}'")
        document_columns = {row["name"] for row in connection.execute("PRAGMA table_info(documents)").fetchall()}
        if "file_size" not in document_columns:
            connection.execute("ALTER TABLE documents ADD COLUMN file_size INTEGER")
        if "modified_time" not in document_columns:
            connection.execute("ALTER TABLE documents ADD COLUMN modified_time REAL")


def file_md5(content: bytes) -> str:
    return hashlib.md5(content).hexdigest()


def upsert_document(
    name: str,
    source_path: Path,
    md5: str,
    *,
    file_size: int | None = None,
    modified_time: float | None = None,
) -> tuple[int, bool]:
    initialize_database()
    with connect() as connection:
        existing = connection.execute("SELECT id FROM documents WHERE source_path = ?", (str(source_path),)).fetchone()
        if existing:
            connection.execute(
                """
                UPDATE documents
                SET name = ?, md5 = ?, status = ?, file_size = ?, modified_time = ?
                WHERE id = ?
                """,
                (name, md5, "processing", file_size, modified_time, int(existing["id"])),
            )
            return int(existing["id"]), False
        existing = connection.execute("SELECT id FROM documents WHERE md5 = ?", (md5,)).fetchone()
        if existing:
            return int(existing["id"]), False
        cursor = connection.execute(
            """
            INSERT INTO documents (name, source_path, md5, status, file_size, modified_time)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (name, str(source_path), md5, "processing", file_size, modified_time),
        )
        return int(cursor.lastrowid), True


def replace_chunks(document_id: int, chunks: list[tuple]) -> None:
    with connect() as connection:
        connection.execute("DELETE FROM chunks WHERE document_id = ?", (document_id,))
        connection.executemany(
            "INSERT INTO chunks (document_id, chunk_index, content, embedding, metadata) VALUES (?, ?, ?, ?, ?)",
            [
                _serialize_chunk_row(document_id, chunk)
                for chunk in chunks
            ],
        )
        connection.execute(
            "UPDATE documents SET status = ?, chunk_count = ? WHERE id = ?",
            ("ready", len(chunks), document_id),
        )


def mark_document_failed(document_id: int) -> None:
    with connect() as connection:
        connection.execute("UPDATE documents SET status = ? WHERE id = ?", ("failed", document_id))


def get_document(document_id: int) -> DocumentRecord | None:
    initialize_database()
    with connect() as connection:
        row = connection.execute(
            "SELECT id, name, source_path, md5, status, chunk_count, created_at, file_size, modified_time FROM documents WHERE id = ?",
            (document_id,),
        ).fetchone()
    if not row:
        return None
    return DocumentRecord(
        id=int(row["id"]),
        name=str(row["name"]),
        source_path=str(row["source_path"]),
        md5=str(row["md5"]),
        status=str(row["status"]),
        chunk_count=int(row["chunk_count"]),
        created_at=str(row["created_at"]),
        file_size=int(row["file_size"]) if row["file_size"] is not None else None,
        modified_time=float(row["modified_time"]) if row["modified_time"] is not None else None,
    )


def delete_document(document_id: int) -> DocumentRecord | None:
    document = get_document(document_id)
    if not document:
        return None
    with connect() as connection:
        connection.execute("DELETE FROM chunks WHERE document_id = ?", (document_id,))
        connection.execute("DELETE FROM documents WHERE id = ?", (document_id,))
    return document


def list_documents() -> list[DocumentRecord]:
    initialize_database()
    with connect() as connection:
        rows = connection.execute(
            "SELECT id, name, source_path, md5, status, chunk_count, created_at, file_size, modified_time FROM documents ORDER BY id DESC"
        ).fetchall()
    return [
        DocumentRecord(
            id=int(row["id"]),
            name=str(row["name"]),
            source_path=str(row["source_path"]),
            md5=str(row["md5"]),
            status=str(row["status"]),
            chunk_count=int(row["chunk_count"]),
            created_at=str(row["created_at"]),
            file_size=int(row["file_size"]) if row["file_size"] is not None else None,
            modified_time=float(row["modified_time"]) if row["modified_time"] is not None else None,
        )
        for row in rows
    ]


def get_document_by_source_path(source_path: Path) -> DocumentRecord | None:
    initialize_database()
    with connect() as connection:
        row = connection.execute(
            """
            SELECT id, name, source_path, md5, status, chunk_count, created_at, file_size, modified_time
            FROM documents
            WHERE source_path = ?
            """,
            (str(source_path),),
        ).fetchone()
    if not row:
        return None
    return DocumentRecord(
        id=int(row["id"]),
        name=str(row["name"]),
        source_path=str(row["source_path"]),
        md5=str(row["md5"]),
        status=str(row["status"]),
        chunk_count=int(row["chunk_count"]),
        created_at=str(row["created_at"]),
        file_size=int(row["file_size"]) if row["file_size"] is not None else None,
        modified_time=float(row["modified_time"]) if row["modified_time"] is not None else None,
    )


def get_document_by_md5(md5: str) -> DocumentRecord | None:
    initialize_database()
    with connect() as connection:
        row = connection.execute(
            """
            SELECT id, name, source_path, md5, status, chunk_count, created_at, file_size, modified_time
            FROM documents
            WHERE md5 = ?
            """,
            (md5,),
        ).fetchone()
    if not row:
        return None
    return DocumentRecord(
        id=int(row["id"]),
        name=str(row["name"]),
        source_path=str(row["source_path"]),
        md5=str(row["md5"]),
        status=str(row["status"]),
        chunk_count=int(row["chunk_count"]),
        created_at=str(row["created_at"]),
        file_size=int(row["file_size"]) if row["file_size"] is not None else None,
        modified_time=float(row["modified_time"]) if row["modified_time"] is not None else None,
    )


def document_has_stale_index(document_id: int) -> bool:
    initialize_database()
    with connect() as connection:
        rows = connection.execute(
            "SELECT metadata FROM chunks WHERE document_id = ?",
            (document_id,),
        ).fetchall()
    if not rows:
        return True
    for row in rows:
        metadata = json.loads(str(row["metadata"] or "{}"))
        element_type = metadata.get("element_type")
        if element_type == "knowledge_block":
            return True
        if element_type in {"paragraph", "list_block", "table_row", "link_text"} and not metadata.get("source_snippet"):
            return True
        if _embedding_metadata_is_stale(metadata):
            return True
    return False


def _embedding_metadata_is_stale(metadata: dict) -> bool:
    expected_provider = settings.embedding_provider
    expected_model = settings.embedding_model
    expected_dimensions = settings.embedding_dimensions
    if expected_provider == "dashscope" and not settings.embedding_api_key:
        expected_provider = "hash"
        expected_model = "hash"
        expected_dimensions = 384
    return (
        metadata.get("embedding_provider") != expected_provider
        or metadata.get("embedding_model") != expected_model
        or metadata.get("embedding_dimensions") != expected_dimensions
    )


def list_chunks() -> list[ChunkRecord]:
    initialize_database()
    with connect() as connection:
        rows = connection.execute(
            """
            SELECT c.id, c.document_id, d.name AS document_name, c.chunk_index, c.content, c.embedding, c.metadata
            FROM chunks c
            JOIN documents d ON d.id = c.document_id
            WHERE d.status = 'ready'
              AND d.name NOT LIKE 'rag_test_result%'
              AND d.name NOT LIKE '%测试问题清单%'
            ORDER BY c.id ASC
            """
        ).fetchall()
    return [
        ChunkRecord(
            id=int(row["id"]),
            document_id=int(row["document_id"]),
            document_name=str(row["document_name"]),
            chunk_index=int(row["chunk_index"]),
            content=str(row["content"]),
            embedding=json.loads(str(row["embedding"])),
            metadata=json.loads(str(row["metadata"] or "{}")),
        )
        for row in rows
    ]


def _serialize_chunk_row(document_id: int, chunk: tuple) -> tuple:
    if len(chunk) == 3:
        chunk_index, content, embedding = chunk
        metadata = {}
    else:
        chunk_index, content, embedding, metadata = chunk
    return (document_id, chunk_index, content, json.dumps(embedding), json.dumps(metadata, ensure_ascii=False))
