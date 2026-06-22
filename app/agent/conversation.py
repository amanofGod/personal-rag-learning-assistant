from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any


MAX_MESSAGES = 12


@dataclass
class ConversationState:
    chat_messages: list[dict[str, str]] = field(default_factory=list)
    last_user_question: str | None = None
    last_answer: str | None = None
    last_topic_entities: list[str] = field(default_factory=list)
    last_document_id: int | None = None
    last_document_name: str | None = None
    last_section_title: str | None = None
    last_sources: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)
class ConversationRewrite:
    is_followup: bool
    action: str
    query: str
    reason: str | None = None
    inherited_document_id: int | None = None
    inherited_document: str | None = None
    inherited_section: str | None = None
    last_topic_entities: list[str] = field(default_factory=list)
    clarification_question: str | None = None


_CONVERSATIONS: dict[str, ConversationState] = {}


def get_conversation_state(conversation_id: str | None) -> ConversationState | None:
    if not conversation_id:
        return None
    return _CONVERSATIONS.get(conversation_id)


def remember_exchange(
    conversation_id: str | None,
    *,
    user_question: str,
    assistant_answer: str,
    sources: list[dict[str, Any]],
) -> None:
    if not conversation_id:
        return
    state = _CONVERSATIONS.setdefault(conversation_id, ConversationState())
    state.chat_messages.extend(
        [
            {"role": "user", "content": user_question},
            {"role": "assistant", "content": assistant_answer},
        ]
    )
    state.chat_messages = state.chat_messages[-MAX_MESSAGES:]
    state.last_user_question = user_question
    state.last_answer = assistant_answer
    state.last_sources = sources[:3]

    topics = _extract_topic_entities(user_question, assistant_answer, sources)
    if topics:
        state.last_topic_entities = topics

    if sources:
        first = sources[0]
        state.last_document_id = _safe_int(first.get("document_id"))
        state.last_document_name = str(first.get("document_name") or "") or state.last_document_name
        metadata = first.get("metadata") or {}
        section_title = metadata.get("section_title")
        if section_title:
            state.last_section_title = str(section_title)


def rewrite_followup_from_state(question: str, state: ConversationState | None) -> ConversationRewrite:
    original = question.strip()
    if not _looks_like_followup(original):
        return ConversationRewrite(False, "direct_search", original)
    if not state or not state.last_topic_entities:
        return ConversationRewrite(
            True,
            "ask_clarification",
            original,
            reason="followup_without_conversation_state",
            clarification_question=(
                f"你说的“这个”是指哪个内容？我需要先确认上下文，避免误检索。"
                f"\n\n你这次的问题是：{original}"
                "\n\n可以把问题说完整一点，比如：NAT 有哪些常见类型？"
            ),
        )

    topic = _choose_followup_topic(original, state.last_topic_entities)
    rewritten = _rewrite_with_topic(original, topic)
    return ConversationRewrite(
        True,
        "rewrite_and_search",
        rewritten,
        reason=f"contains_followup_pronoun; inherited_topic:{topic}",
        inherited_document_id=state.last_document_id,
        inherited_document=state.last_document_name,
        inherited_section=state.last_section_title,
        last_topic_entities=list(state.last_topic_entities),
    )


def _choose_followup_topic(question: str, topics: list[str]) -> str:
    compact = "".join(question.split())
    if "它们" in compact:
        if "RIP" in topics and "OSPF" in topics:
            return "RIP 和 OSPF"
        if "TCP" in topics and "UDP" in topics:
            return "TCP 和 UDP"
        if "Image" in topics and "Container" in topics:
            return "Docker 镜像和容器"
    return topics[0]


def _rewrite_with_topic(question: str, topic: str) -> str:
    compact = "".join(question.split())
    relation_target = _relation_target(question)
    if relation_target:
        if relation_target.lower() == "rag":
            return f"{topic} 跟 RAG 项目有什么关系？"
        return f"{topic} 跟 {relation_target} 有什么关系？"
    explicit_topic = _explicit_topic_in_question(question)
    if explicit_topic and any(term in compact for term in ("有什么区别", "区别")):
        if explicit_topic.lower() != topic.lower():
            return f"{topic} 和 {explicit_topic} 有什么区别？"
    if explicit_topic:
        topic = explicit_topic
    if explicit_topic and any(term in compact for term in ("又是什么", "是什么")):
        return f"{explicit_topic} 是什么？"
    if any(term in compact for term in ("哪些类型", "有什么类型", "类型")):
        return f"{topic} 有哪些常见类型？"
    if any(term in compact for term in ("有什么区别", "区别")):
        cleaned = _strip_followup_pronoun(question)
        return f"{topic} {cleaned}".strip()
    if any(term in compact for term in ("为什么", "为何", "原因")):
        cleaned = _strip_followup_pronoun(question)
        return f"{topic} {cleaned}".strip()
    if any(term in compact for term in ("怎么做", "如何做", "怎么配置", "如何配置")):
        cleaned = _strip_followup_pronoun(question)
        return f"{topic} {cleaned}".strip()
    cleaned = _strip_followup_pronoun(question)
    return f"{topic} {cleaned}".strip()


def _explicit_topic_in_question(question: str) -> str | None:
    for topic in ("Dockerfile", "OpenStack", "Docker", "SNMP", "OSPF", "RIP", "TCP", "UDP", "NAT", "ACL", "RAG"):
        if topic.lower() in question.lower():
            return topic
    return None


def _relation_target(question: str) -> str | None:
    compact = "".join(question.split())
    if "关系" not in compact:
        return None
    for target in ("RAG", "OpenStack", "Dockerfile", "Docker", "SNMP", "OSPF", "RIP", "TCP", "UDP", "NAT", "ACL"):
        if target.lower() in question.lower():
            return target
    return None


def _looks_like_followup(question: str) -> bool:
    compact = "".join(question.split())
    pronouns = ("它", "它们", "这个", "这些", "那它", "那这个", "前面那个", "刚才那个")
    starters = ("那", "那么", "所以", "刚才")
    return any(term in compact for term in pronouns) or any(compact.startswith(term) for term in starters)


def _strip_followup_pronoun(question: str) -> str:
    cleaned = question.strip()
    for pattern in (
        r"^那(么)?",
        r"^所以",
        r"^刚才",
        r"它们?",
        r"这个",
        r"这些",
        r"前面那个",
        r"刚才那个",
    ):
        cleaned = re.sub(pattern, "", cleaned).strip()
    return cleaned or question.strip()


def _extract_topic_entities(question: str, answer: str, sources: list[dict[str, Any]]) -> list[str]:
    candidates = [
        "Dockerfile",
        "OpenStack",
        "import_jobs",
        "document_chunks",
        "cancel_requested",
        "job_id",
        "Docker",
        "Image",
        "Container",
        "Embedding",
        "Retriever",
        "Keystone",
        "Neutron",
        "Glance",
        "Nova",
        "SNMP",
        "RIP",
        "OSPF",
        "TCP",
        "UDP",
        "NAT",
        "ACL",
        "PAT",
        "MIB",
        "RAG",
    ]
    found: list[str] = []
    for term in _find_terms_by_position(question, candidates):
        if term not in found:
            found.append(term)

    text_parts = [answer]
    for source in sources:
        text_parts.append(str(source.get("document_name") or ""))
        text_parts.append(str(source.get("content") or ""))
        metadata = source.get("metadata") or {}
        text_parts.append(str(metadata.get("section_title") or ""))
        text_parts.append(str(metadata.get("source_snippet") or ""))
    text = "\n".join(text_parts)
    for term in _find_terms_by_position(text, candidates):
        if term not in found:
            found.append(term)
    return found[:5]


def _find_terms_by_position(text: str, candidates: list[str]) -> list[str]:
    text_lower = text.lower()
    positioned: list[tuple[int, int, str]] = []
    for order, term in enumerate(candidates):
        index = text_lower.find(term.lower())
        if index >= 0:
            positioned.append((index, order, term))
    return [term for _, _, term in sorted(positioned)]


def _safe_int(value: Any) -> int | None:
    try:
        if value is None:
            return None
        return int(value)
    except (TypeError, ValueError):
        return None
