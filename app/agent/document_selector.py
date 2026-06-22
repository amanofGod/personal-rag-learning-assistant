from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from typing import Any

from app.storage.database import DocumentRecord


@dataclass(frozen=True)
class DocumentSelection:
    status: str
    document_id: int | None
    document_name: str | None
    profile: dict | None
    candidates: list[dict]
    reason: str
    matched_terms: list[str]


def select_document_for_query(
    query: str,
    documents: list[DocumentRecord],
    profiles: list[dict],
    *,
    allow_single_fallback: bool = False,
) -> DocumentSelection:
    if not documents:
        return DocumentSelection("none", None, None, None, [], "no_documents", [])
    profile_by_name = {str(profile.get("document_name") or ""): profile for profile in profiles}
    scored: list[dict] = []
    for document in documents:
        profile = profile_by_name.get(document.name) or {}
        score, terms = _score_document(query, document, profile)
        if score <= 0:
            continue
        scored.append(
            {
                "document_id": document.id,
                "document_name": document.name,
                "profile": profile,
                "score": score,
                "matched_terms": terms,
                "title": profile.get("title") or document.name,
            }
        )
    if not scored:
        if allow_single_fallback and len(documents) == 1:
            document = documents[0]
            profile = profile_by_name.get(document.name) or {}
            return DocumentSelection(
                "selected",
                document.id,
                document.name,
                profile,
                [],
                "single_document_fallback",
                [],
            )
        return DocumentSelection("none", None, None, None, [], "no_document_match", [])
    scored.sort(key=lambda item: item["score"], reverse=True)
    top_score = scored[0]["score"]
    tied = [item for item in scored if item["score"] >= top_score - 0.5]
    if len(tied) > 1:
        return DocumentSelection(
            "ambiguous",
            None,
            None,
            None,
            [_candidate_payload(item) for item in tied],
            "ambiguous_document_match",
            sorted({term for item in tied for term in item["matched_terms"]}),
        )
    selected = scored[0]
    return DocumentSelection(
        "selected",
        int(selected["document_id"]),
        str(selected["document_name"]),
        selected["profile"],
        [_candidate_payload(selected)],
        "matched keywords: " + ", ".join(selected["matched_terms"]),
        selected["matched_terms"],
    )


def strong_term_hits(query: str, text: str) -> list[str]:
    query_lower = query.lower()
    text_lower = text.lower()
    return sorted(
        {
            term
            for term in STRONG_TERMS
            if term.lower() in query_lower and term.lower() in text_lower
        },
        key=len,
        reverse=True,
    )


def _score_document(query: str, document: DocumentRecord, profile: dict) -> tuple[float, list[str]]:
    haystack_terms = _document_terms(document, profile)
    query_norm = _normalize(query)
    query_lower = query.lower()
    matched: list[str] = []
    score = 0.0
    for term, weight in haystack_terms:
        if not term:
            continue
        normalized_term = _normalize(term)
        if normalized_term and normalized_term in query_norm:
            matched.append(term)
            score += weight
        elif re.search(r"[a-zA-Z]", term) and term.lower() in query_lower:
            matched.append(term)
            score += weight
    return score, _dedupe(matched)


def _document_terms(document: DocumentRecord, profile: dict) -> list[tuple[str, float]]:
    terms: list[tuple[str, float]] = []
    name = document.name
    stem = Path(name).stem
    terms.extend([(name, 8.0), (stem, 7.0)])
    for part in re.split(r"[_\-\s.]+", stem):
        if len(part) >= 2:
            terms.append((part, 3.0))
    title = str(profile.get("title") or "")
    if title:
        terms.append((title, 6.0))
        terms.extend((part, 3.0) for part in _split_title_terms(title))
    for keyword in _string_list(profile.get("keywords")):
        terms.append((keyword, 4.0))
    for alias in _domain_aliases(name, title, profile):
        terms.append((alias, 5.0))
    return terms


def _domain_aliases(name: str, title: str, profile: dict) -> list[str]:
    text = " ".join([name, title, " ".join(_string_list(profile.get("keywords")))]).lower()
    aliases: list[str] = []
    if any(term in text for term in ("openstack", "nova", "glance", "neutron", "keystone")):
        aliases.extend(["OpenStack", "Nova", "Glance", "Neutron", "Keystone", "云计算"])
    if any(term in text for term in ("backend", "后端", "python")):
        aliases.extend(["后端", "后端工程", "Python 后端", "import_jobs", "异步任务"])
    if any(term in text for term in ("linux", "docker", "git")):
        aliases.extend(["Linux", "Git", "Docker", "镜像", "容器", "systemctl", "journalctl"])
    if any(term in text for term in ("rag", "embedding", "retriever", "检索增强")):
        aliases.extend(["RAG", "知识库", "检索增强", "Embedding", "Retriever", "分块"])
    return aliases


def _split_title_terms(title: str) -> list[str]:
    return [term for term in re.split(r"[\s、，,：:与和]+", title) if len(term) >= 2]


def _normalize(text: str) -> str:
    return "".join(str(text).lower().split())


def _string_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        key = item.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(_canonical_term(item))
    return result


def _canonical_term(term: str) -> str:
    canonical = {
        "openstack": "OpenStack",
        "docker": "Docker",
        "rag": "RAG",
        "nova": "Nova",
        "glance": "Glance",
        "neutron": "Neutron",
        "keystone": "Keystone",
        "linux": "Linux",
        "git": "Git",
    }
    return canonical.get(term.lower(), term)


def _candidate_payload(item: dict) -> dict:
    return {
        "document_id": item["document_id"],
        "document_name": item["document_name"],
        "title": item.get("title") or item["document_name"],
        "matched_terms": item["matched_terms"],
        "score": item["score"],
    }


STRONG_TERMS = {
    "import_jobs",
    "document_chunks",
    "cancel_requested",
    "job_id",
    "/api/documents/import-jobs/{job_id}/cancel",
    "nova",
    "glance",
    "neutron",
    "keystone",
    "docker",
    "image",
    "container",
    "embedding",
    "retriever",
    "ss",
    "curl",
    "systemctl",
    "journalctl",
}
