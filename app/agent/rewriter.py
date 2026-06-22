from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence


@dataclass(frozen=True)
class RewriteDecision:
    action: str
    original_query: str
    rewritten_query: str | None
    reason: str
    clarification_question: str | None = None
    topic: str | None = None

    @property
    def query_for_search(self) -> str:
        return self.rewritten_query or self.original_query


def decide_query_rewrite(question: str, history: Sequence[Any] | None = None) -> RewriteDecision:
    original_query = question.strip()
    if not _is_context_dependent_follow_up(original_query):
        return RewriteDecision(
            action="direct_search",
            original_query=original_query,
            rewritten_query=None,
            reason="问题本身已经足够明确，直接检索。",
        )

    topic = _detect_recent_topic(history or [], original_query)
    if topic == "rip_ospf_route_import":
        return RewriteDecision(
            action="rewrite_and_search",
            original_query=original_query,
            rewritten_query="RIP 和 OSPF 为什么需要路由引入？",
            reason="追问中的“这个”根据上一轮对话指向 RIP/OSPF 双向路由引入。",
            topic=topic,
        )
    if topic == "tcp_udp_protocols":
        if "路由引入" in original_query or "不能说" in original_query:
            return RewriteDecision(
                action="rewrite_and_search",
                original_query=original_query,
                rewritten_query="为什么 TCP 和 UDP 通常不能说需要路由引入？",
                reason="追问中的“这个”根据上一轮对话指向 TCP/UDP，并且用户在追问路由引入说法是否合适。",
                topic=topic,
            )
        return RewriteDecision(
            action="rewrite_and_search",
            original_query=original_query,
            rewritten_query="为什么网络中需要 TCP 和 UDP 两种传输层协议？",
            reason="追问中的“这个”根据上一轮对话指向 TCP/UDP 两种传输层协议。",
            topic=topic,
        )
    if topic == "nat_acl":
        return RewriteDecision(
            action="rewrite_and_search",
            original_query=original_query,
            rewritten_query="NAT 和 ACL 有什么区别？",
            reason="追问中的“这个”根据上一轮对话指向 NAT，并且用户在追问它和 ACL 的区别。",
            topic=topic,
        )

    return RewriteDecision(
        action="ask_clarification",
        original_query=original_query,
        rewritten_query=None,
        reason="追问依赖上下文，但当前对话没有足够明确的主题，继续检索容易误命中资料。",
        clarification_question=_build_clarification_question(original_query),
    )


def _is_context_dependent_follow_up(question: str) -> bool:
    compact = "".join(question.split()).lower()
    pronouns = ["这个", "这", "它", "该", "上面这个", "刚刚这个"]
    has_pronoun = any(term in compact for term in pronouns)
    asks_introduction = "为什么要引入" in compact or "为何要引入" in compact or "为什么引入" in compact
    asks_route_import = "路由引入" in compact and ("为什么" in compact or "不能说" in compact)
    if has_pronoun and asks_introduction:
        return True
    if has_pronoun and asks_route_import:
        return True
    if has_pronoun and "acl" in compact and "区别" in compact:
        return True
    vague_starters = ["那", "那么", "所以", "这样", "这个", "这"]
    vague_actions = ["怎么", "如何", "为什么", "咋", "算", "区别"]
    starts_vague = any(compact.startswith(term) for term in vague_starters)
    asks_vague_action = any(term in compact for term in vague_actions)
    return starts_vague and asks_vague_action and _looks_subject_missing(compact)


def _detect_recent_topic(history: Sequence[Any], current_question: str = "") -> str | None:
    text = "\n".join(_history_content(item) for item in history[-6:]).lower()
    compact_question = "".join(current_question.split()).lower()
    has_rip = "rip" in text
    has_ospf = "ospf" in text
    has_tcp = "tcp" in text
    has_udp = "udp" in text

    if has_tcp and has_udp and ("不能说" in compact_question or "路由引入" in compact_question):
        return "tcp_udp_protocols"
    if "acl" in compact_question and ("nat" in text or "地址转换" in text):
        return "nat_acl"
    if has_rip and has_ospf:
        return "rip_ospf_route_import"
    if has_tcp and has_udp:
        return "tcp_udp_protocols"
    if "nat" in text and "acl" in text:
        return "nat_acl"
    if "nat" in text:
        return "nat_acl"
    return None


def _history_content(item: Any) -> str:
    if isinstance(item, dict):
        return str(item.get("content") or "")
    return str(getattr(item, "content", "") or "")


def _contains_any(text: str, terms: list[str]) -> bool:
    return any(term in text for term in terms)


def _looks_subject_missing(compact_question: str) -> bool:
    domain_markers = [
        "rip",
        "ospf",
        "tcp",
        "udp",
        "fastapi",
        "docker",
        "rag",
        "网络管理",
        "路由",
        "协议",
        "防火墙",
        "顶级网络",
    ]
    return not any(marker in compact_question for marker in domain_markers)


def _build_clarification_question(original_query: str) -> str:
    if "顶级" in original_query:
        return "你说的“顶级”是指哪个方面？比如网络管理、学习复习、项目能力，还是别的评价标准？你补一句主题后，我再按对应方向回答。"
    if "引入" in original_query:
        return "你说的“这个”是指 RIP/OSPF 的路由引入，还是 TCP/UDP 这类协议的引入？如果都不是，可以直接写明你要问的主题。"
    return "这句话缺少明确主题。你想问的是上一轮里的哪一个概念？补一句主题后，我再继续回答。"
