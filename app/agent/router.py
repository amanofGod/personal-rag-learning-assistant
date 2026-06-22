from __future__ import annotations

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class RouteDecision:
    intent_type: str
    need_retrieval: bool
    reason: str


def route_question(question: str) -> RouteDecision:
    normalized = question.strip().lower()
    if _matches_any(normalized, SYSTEM_PATTERNS):
        return RouteDecision("system_question", False, "用户询问系统、模型或连接状态")
    if _matches_any(normalized, UTILITY_PATTERNS):
        return RouteDecision("utility_question", False, "用户询问当前时间、日期或简单工具问题")
    study_plan_terms = _matched_study_plan_terms(normalized)
    if study_plan_terms:
        return RouteDecision(
            "study_plan_question",
            False,
            f"matched_study_plan_pattern: {', '.join(study_plan_terms)}",
        )
    if _matches_any(normalized, PROFILE_PATTERNS):
        return RouteDecision("document_profile_question", False, "用户询问资料整体概览、重点、复习建议或可能考试点")
    if _matches_any(normalized, GENERAL_CHAT_PATTERNS):
        return RouteDecision("general_chat", False, "用户请求普通聊天或创作，不需要知识库检索")
    return RouteDecision("knowledge_question", True, "默认按学习资料细节问题处理")


def _matches_any(text: str, patterns: list[str]) -> bool:
    return any(re.search(pattern, text) for pattern in patterns)


def _matched_study_plan_terms(text: str) -> list[str]:
    strong_terms = [
        "复习计划",
        "复习",
        "备考",
        "考前",
        "冲刺",
        "只剩",
        "30分钟",
        "30 分钟",
        "三十分钟",
        "一小时",
        "1小时",
        "1 小时",
        "先看什么",
        "重点看哪里",
        "怎么安排",
    ]
    matched = [term for term in strong_terms if term in text]
    if "学习" in text and not matched:
        return []
    has_exam_or_review = any(term in matched for term in ("复习计划", "复习", "备考", "考前", "冲刺"))
    has_time_or_plan = any(
        term in matched
        for term in ("只剩", "30分钟", "30 分钟", "三十分钟", "一小时", "1小时", "1 小时", "先看什么", "重点看哪里", "怎么安排")
    )
    if has_exam_or_review and has_time_or_plan:
        return matched
    if "这份资料" in text and any(term in matched for term in ("复习计划", "复习", "怎么安排")):
        return matched
    return []


SYSTEM_PATTERNS = [
    r"你是.*(模型|大模型|ai|助手|系统)",
    r"你叫?什么",
    r"你是谁",
    r"你能做什么",
    r"当前.*(模型|大模型)",
    r"现在.*(模型|大模型)",
    r"用了?什么.*模型",
    r"api.*(配置|成功|状态)",
    r"模型.*(配置|连接|状态)",
    r"(这个系统|当前系统|你这个系统|本系统).*(状态|正常)",
    r"服务正常吗",
]

UTILITY_PATTERNS = [
    r"现在几点",
    r"几点了",
    r"当前时间",
    r"现在时间",
    r"今天几号",
    r"今天日期",
]

PROFILE_PATTERNS = [
    r"(这份|这个|这些|文档|资料|学习资料).*(主要讲|讲什么|总结|概览|摘要|大纲|目录|重点|知识点|考点|考试|复习)",
    r"(主要讲|总结|概览|摘要).*(这份|这个|这些|文档|资料|学习资料)",
    r"(有哪些|有什么).*(重点|知识点|考点|考试点|学习点|复习点)",
    r"(怎么|如何).*(复习|学习).*(这份|这个|这些|文档|资料|学习资料)",
    r"(可能|大概).*(考|考试|出题)",
]

GENERAL_CHAT_PATTERNS = [
    r"写一首",
    r"讲个笑话",
    r"陪我聊",
    r"闲聊",
]
