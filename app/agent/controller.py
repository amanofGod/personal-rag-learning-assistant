from __future__ import annotations

from dataclasses import dataclass

from app.agent.grounding import GroundingDecision, judge_grounding
from app.agent.policy import AnswerPolicy, choose_answer_policy
from app.agent.router import RouteDecision, route_question
from app.retrieval.search import SearchResult


@dataclass(frozen=True)
class AgentDecision:
    route: RouteDecision
    grounding: GroundingDecision | None
    policy: AnswerPolicy | None

    @property
    def route_name(self) -> str:
        if self.route.intent_type == "knowledge_question":
            return "rag"
        return self.route.intent_type


def plan_answer(question: str, answer_mode: str, results: list[SearchResult] | None = None) -> AgentDecision:
    route = route_question(question)
    if route.intent_type != "knowledge_question":
        return AgentDecision(route=route, grounding=None, policy=None)
    grounding = judge_grounding(question, results or [])
    policy = choose_answer_policy(answer_mode, grounding)
    return AgentDecision(route=route, grounding=grounding, policy=policy)
