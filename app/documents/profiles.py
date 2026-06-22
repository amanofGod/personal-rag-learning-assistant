from __future__ import annotations

import json
from typing import Any

import httpx

from app.core.config import settings
from app.documents.parsers import DocumentElement
from app.storage.database import DocumentRecord


PROFILE_SCHEMA_VERSION = 1


def pending_profile(document_id: int, message: str = "需要配置大模型 API 后生成资料概览。") -> dict:
    return {
        "schema_version": PROFILE_SCHEMA_VERSION,
        "document_id": document_id,
        "status": "pending",
        "message": message,
    }


def failed_profile(document_id: int, message: str) -> dict:
    return {
        "schema_version": PROFILE_SCHEMA_VERSION,
        "document_id": document_id,
        "status": "failed",
        "message": message,
    }


def profile_path(document_id: int) -> Any:
    return settings.profile_dir / f"{document_id}.json"


def save_document_profile(document_id: int, profile: dict) -> dict:
    settings.profile_dir.mkdir(parents=True, exist_ok=True)
    normalized = {
        "schema_version": PROFILE_SCHEMA_VERSION,
        "document_id": document_id,
        **profile,
    }
    profile_path(document_id).write_text(json.dumps(normalized, ensure_ascii=False, indent=2), encoding="utf-8")
    return normalized


def load_document_profile(document_id: int) -> dict:
    path = profile_path(document_id)
    if not path.exists():
        return pending_profile(document_id)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return failed_profile(document_id, "资料概览文件读取失败。")


def delete_document_profile(document_id: int) -> None:
    path = profile_path(document_id)
    try:
        path.unlink()
    except FileNotFoundError:
        return


def list_ready_profiles(documents: list[DocumentRecord]) -> list[dict]:
    profiles = []
    for document in documents:
        profile = load_document_profile(document.id)
        if profile.get("status") == "ready":
            profile["document_name"] = document.name
            profiles.append(profile)
    return profiles


def list_document_profiles(documents: list[DocumentRecord]) -> list[dict]:
    profiles = []
    for document in documents:
        profile = load_document_profile(document.id)
        profile["document_name"] = document.name
        profiles.append(profile)
    return profiles


async def generate_document_profile(
    *,
    document_id: int,
    filename: str,
    elements: list[DocumentElement],
    base_url: str | None,
    api_key: str | None,
    model: str | None,
) -> dict:
    if not base_url or not api_key or not model:
        return pending_profile(document_id)

    source_text = "\n".join(element.content for element in elements if element.content.strip())
    clipped_text = source_text[:12000]
    messages = [
        {
            "role": "system",
            "content": (
                "你是学习资料分析助手。请基于用户提供的学习资料生成 document_profile。"
                "只能输出 JSON，不要输出 Markdown。possible_exam_points 必须是根据资料推测的学习/考试关注点。"
            ),
        },
        {
            "role": "user",
            "content": (
                f"文件名：{filename}\n\n"
                f"资料内容：\n{clipped_text}\n\n"
                "请输出 JSON，字段必须包含："
                "title, summary, outline, core_points, keywords, study_points, possible_exam_points。"
                "outline/core_points/keywords/study_points/possible_exam_points 都用字符串数组。"
            ),
        },
    ]
    endpoint = base_url.rstrip("/") + "/chat/completions"
    async with httpx.AsyncClient(timeout=90) as client:
        for use_response_format in (True, False):
            try:
                response = await client.post(
                    endpoint,
                    headers={"Authorization": f"Bearer {api_key}"},
                    json=_profile_request_payload(
                        model=model,
                        messages=messages,
                        use_response_format=use_response_format,
                    ),
                )
                response.raise_for_status()
                payload = response.json()
                content = payload["choices"][0]["message"]["content"]
                parsed = _loads_profile_json(content)
                return _normalize_ready_profile(document_id, parsed)
            except (httpx.HTTPError, KeyError, IndexError, TypeError, json.JSONDecodeError):
                continue
        return failed_profile(document_id, "大模型生成资料概览失败，可在配置模型后重新导入或后续重新生成。")


def _profile_request_payload(*, model: str, messages: list[dict], use_response_format: bool) -> dict:
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.1,
    }
    if use_response_format:
        payload["response_format"] = {"type": "json_object"}
    return payload


def _loads_profile_json(content: str) -> dict:
    text = content.strip()
    if text.startswith("```"):
        text = text.removeprefix("```json").removeprefix("```").strip()
        if text.endswith("```"):
            text = text[:-3].strip()
    return json.loads(text)


def _normalize_ready_profile(document_id: int, profile: dict) -> dict:
    return {
        "schema_version": PROFILE_SCHEMA_VERSION,
        "document_id": document_id,
        "status": "ready",
        "title": str(profile.get("title") or "未命名资料"),
        "summary": str(profile.get("summary") or ""),
        "outline": _string_list(profile.get("outline")),
        "core_points": _string_list(profile.get("core_points")),
        "keywords": _string_list(profile.get("keywords")),
        "study_points": _string_list(profile.get("study_points")),
        "possible_exam_points": _string_list(profile.get("possible_exam_points")),
        "note": "possible_exam_points 是系统根据资料推测的学习/考试关注点，不代表老师明确划重点。",
    }


def _string_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []
