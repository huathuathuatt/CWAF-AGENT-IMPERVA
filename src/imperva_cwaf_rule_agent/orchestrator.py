"""Agent orchestration for Imperva CWAF rule drafting."""

from __future__ import annotations

from imperva_cwaf_rule_agent.analyzer import RequestAnalyzer
from imperva_cwaf_rule_agent.models import (
    AgentDecision,
    AnalystRequest,
    ClarificationSession,
    RAGContext,
    RetrievalAssessment,
)
from imperva_cwaf_rule_agent.policy import DecisionPolicy
from imperva_cwaf_rule_agent.renderer import OutputRenderer
from imperva_cwaf_rule_agent.retrieval import RetrievalVerifier


class AgentOrchestrator:
    """Connect analysis, retrieval verification, policy, and rendering."""

    def __init__(
        self,
        analyzer: RequestAnalyzer | None = None,
        verifier: RetrievalVerifier | None = None,
        policy: DecisionPolicy | None = None,
        renderer: OutputRenderer | None = None,
    ) -> None:
        self.analyzer = analyzer or RequestAnalyzer()
        self.verifier = verifier or RetrievalVerifier()
        self.policy = policy or DecisionPolicy()
        self.renderer = renderer or OutputRenderer()

    def handle_request(
        self,
        request: AnalystRequest | str,
        context: RAGContext,
        session: ClarificationSession | None = None,
    ) -> str:
        if not isinstance(context, RAGContext):
            raise TypeError("context must be a RAGContext")
        analyst_request = request if isinstance(request, AnalystRequest) else AnalystRequest(text=request)
        analysis = self.analyzer.analyze(analyst_request)
        retrieval = self.verifier.verify(context, analysis=analysis)
        decision = self.policy.decide(analysis, retrieval, session=session)
        return self.render_decision(decision, retrieval)

    def render_decision(
        self,
        decision: AgentDecision,
        retrieval: RetrievalAssessment,
    ) -> str:
        if decision.kind == "refuse":
            return self.renderer.render_refusal(decision)
        if decision.kind == "clarify":
            return self.renderer.render_clarification(decision)
        if retrieval.citation is None:
            return self.renderer.render_refusal(
                AgentDecision(
                    kind="refuse",
                    refusal_reason="No specific CWAF source section is available for citation.",
                )
            )
        return self.renderer.render_rule(decision, retrieval.citation)


def handle_request(
    request: AnalystRequest | str,
    context: RAGContext,
    session: ClarificationSession | None = None,
) -> str:
    """Convenience wrapper for default orchestration."""

    return AgentOrchestrator().handle_request(request, context, session=session)
