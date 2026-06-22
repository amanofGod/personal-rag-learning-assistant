from __future__ import annotations

import re


def normalize_query(question: str) -> str:
    text = question.strip()
    text = re.sub(r"^\s*(?:\d+|[一二三四五六七八九十]+)[.．、]\s*", "", text)
    text = re.sub(r"^\s*[（(]\s*(?:\d+|[一二三四五六七八九十]+)\s*[）)]\s*", "", text)
    text = re.sub(r"^\s*[①②③④⑤⑥⑦⑧⑨⑩]\s*", "", text)
    return re.sub(r"\s+", " ", text).strip()


def split_multi_questions(question: str) -> list[str]:
    normalized = normalize_query(question)
    if _looks_like_single_relation_followup(normalized):
        return []
    parts = _split_by_question_marks(normalized)
    if len(parts) >= 2:
        return parts
    return _split_by_known_topic_boundaries(normalized)


def _looks_like_single_relation_followup(question: str) -> bool:
    compact = "".join(question.split()).lower()
    if "关系" not in compact:
        return False
    followup_markers = ("这个", "它", "它们", "那这个", "那它", "刚才", "前面")
    relation_markers = ("跟", "和", "与", "有关")
    return any(marker in compact for marker in followup_markers) and any(marker in compact for marker in relation_markers)


def _split_by_question_marks(question: str) -> list[str]:
    parts = [part.strip() for part in re.split(r"[?？]+", question) if part.strip()]
    return [part + "？" for part in parts] if len(parts) >= 2 else []


def _split_by_known_topic_boundaries(question: str) -> list[str]:
    patterns = [
        r"([A-Za-z][A-Za-z0-9_+-]*\s*(?:是|为什么|为何|有什么|怎么)[^A-Za-z?？]*)",
        r"((?:Docker|RAG|Nova|Glance|Neutron|Keystone|Linux|Git)\s*[^A-Za-z?？]*(?:是什么|为什么[^A-Za-z?？]*|怎么[^A-Za-z?？]*))",
    ]
    candidates: list[str] = []
    for pattern in patterns:
        for match in re.finditer(pattern, question, flags=re.IGNORECASE):
            part = match.group(1).strip(" ，,。；;")
            if len(part) >= 4:
                candidates.append(_ensure_question_mark(part))
    topic_hits = [topic for topic in ("Nova", "Docker", "RAG", "OpenStack", "Linux", "Git") if topic.lower() in question.lower()]
    if len(topic_hits) >= 2:
        candidates.extend(_ensure_question_mark(_slice_from_topic(question, topic)) for topic in topic_hits)
    candidates = _dedupe_preserve_order(candidates)
    if len(candidates) >= 2:
        return candidates
    return []


def _slice_from_topic(question: str, topic: str) -> str:
    start = question.lower().find(topic.lower())
    if start == -1:
        return topic
    next_positions = [
        question.lower().find(candidate.lower(), start + len(topic))
        for candidate in ("Nova", "Docker", "RAG", "OpenStack", "Linux", "Git")
        if question.lower().find(candidate.lower(), start + len(topic)) != -1
    ]
    end = min(next_positions) if next_positions else len(question)
    return question[start:end].strip(" ，,。；;")


def _ensure_question_mark(text: str) -> str:
    return text if text.endswith(("?", "？")) else text + "？"


def _dedupe_preserve_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        key = item.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result
