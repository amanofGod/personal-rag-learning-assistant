from __future__ import annotations

from dataclasses import dataclass

from app.agent.grounding import GroundingDecision


@dataclass(frozen=True)
class AnswerPolicy:
    action: str
    prompt_style: str
    can_use_general_llm: bool
    notice: str | None
    reason: str


def choose_answer_policy(answer_mode: str, grounding: GroundingDecision) -> AnswerPolicy:
    if grounding.grounding_type == "rag_direct":
        return AnswerPolicy(
            action="answer_with_sources",
            prompt_style="direct",
            can_use_general_llm=False,
            notice=None,
            reason="资料直接支持答案，使用 RAG 引用回答",
        )
    if grounding.grounding_type == "rag_inferred":
        return AnswerPolicy(
            action="answer_with_sources",
            prompt_style="inferred",
            can_use_general_llm=False,
            notice="资料中没有直接写明，以下是基于资料概念的推导。",
            reason="资料可以支持推导，回答时必须标注推导性质",
        )
    if grounding.grounding_type == "weak_context":
        if answer_mode == "strict_knowledge":
            return AnswerPolicy(
                action="answer_weak_context",
                prompt_style="strict_weak",
                can_use_general_llm=False,
                notice="资料弱相关，但不足以支撑完整答案。",
                reason="严格知识库模式下不使用通用知识补足弱证据",
            )
        return AnswerPolicy(
            action="answer_general",
            prompt_style="general",
            can_use_general_llm=True,
            notice="本回答未基于知识库引用。",
            reason="资料只有弱相关线索，学习助手模式下转为普通回答，避免错误引用",
        )
    if answer_mode in {"learning_assistant", "open_chat"}:
        return AnswerPolicy(
            action="answer_general",
            prompt_style="general",
            can_use_general_llm=True,
            notice="本回答未基于知识库引用。",
            reason="学习助手在资料不支持时允许调用大模型通用能力，并标注未基于资料",
        )
    return AnswerPolicy(
        action="answer_unsupported",
        prompt_style="unsupported",
        can_use_general_llm=False,
        notice="知识库没有足够相关内容。",
        reason="资料不支持回答，不能伪装成基于资料",
    )
