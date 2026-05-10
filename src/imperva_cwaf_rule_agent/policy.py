"""Decision policy for Imperva CWAF rule drafting."""

from __future__ import annotations

import re

from imperva_cwaf_rule_agent.models import (
    ActionMode,
    AgentDecision,
    ClarificationSession,
    RequestAnalysis,
    RetrievalAssessment,
)

_UNSAFE_REFUSAL_REASONS = {
    "account-wide": "Account-wide changes must be handled by a senior engineer.",
    "certificate": "Certificate changes must be handled by a senior engineer.",
    "weaken-defaults": "The request weakens default protection and must be refused.",
}

_RETRIEVAL_REFUSAL_REASONS = {
    "empty-retrieval": "No CWAF documentation was retrieved, so rule syntax cannot be generated.",
    "product-mismatch": "Retrieved documentation is not CWAF-specific.",
    "contradictory-syntax": "Retrieved CWAF documentation contains contradictory syntax.",
    "missing-citation": "No specific CWAF source section is available for citation.",
}


class DecisionPolicy:
    """Apply hard safety and grounding rules before output rendering."""

    def decide(
        self,
        analysis: RequestAnalysis,
        retrieval: RetrievalAssessment,
        session: ClarificationSession | None = None,
    ) -> AgentDecision:
        unsafe_refusal = self.refusal_for_unsafe_change(analysis)
        if unsafe_refusal is not None:
            return unsafe_refusal

        clarification_decision = self.decision_for_ambiguity(
            analysis,
            session or ClarificationSession(),
        )
        if clarification_decision is not None:
            return clarification_decision

        split_decision = self.decision_for_multiple_rules(analysis)
        if split_decision is not None:
            return split_decision

        retrieval_refusal = self.refusal_for_retrieval(retrieval)
        if retrieval_refusal is not None:
            return retrieval_refusal

        return AgentDecision(
            kind="generate",
            action_mode=self.resolve_action_mode(analysis),
            first_change=analysis.requested_changes[0],
            escalation_required=analysis.escalation_reason is not None,
            escalation_reason=analysis.escalation_reason,
        )

    def decision_for_multiple_rules(self, analysis: RequestAnalysis) -> AgentDecision | None:
        if len(analysis.requested_changes) <= 1:
            return None
        return AgentDecision(
            kind="split",
            action_mode=self.resolve_action_mode(analysis),
            first_change=analysis.requested_changes[0],
            remaining_changes=analysis.requested_changes[1:],
            escalation_required=analysis.escalation_reason is not None,
            escalation_reason=analysis.escalation_reason,
        )

    def resolve_action_mode(self, analysis: RequestAnalysis) -> ActionMode:
        """Default to Alert; allow Block only with explicit confirmation."""

        if analysis.requested_action_mode == "Block":
            return "Block" if analysis.explicit_block_confirmation else "Alert"
        if analysis.requested_action_mode == "Monitor":
            return "Monitor"
        return "Alert"

    def decision_for_ambiguity(
        self,
        analysis: RequestAnalysis,
        session: ClarificationSession,
    ) -> AgentDecision | None:
        questions = self.clarification_questions_for(analysis)
        if not questions:
            return None
        if session.clarifications_asked >= 2:
            return AgentDecision(
                kind="refuse",
                refusal_reason="Unresolved ambiguity remains after two clarification turns.",
            )
        return AgentDecision(
            kind="clarify",
            clarification_questions=questions,
        )

    def clarification_questions_for(self, analysis: RequestAnalysis) -> tuple[str, ...]:
        first_change = analysis.requested_changes[0].description.lower()

        if self._is_generic_protection_request(first_change) and not self._has_specific_protection_scope(
            analysis, first_change
        ):
            return (
                "Which site and asset should this protection apply to?",
                "What specific threat or traffic behavior should the rule address?",
            )

        if self._is_block_bots_request(first_change) and not self._has_resolved_bot_details(
            analysis, first_change
        ):
            return (
                "Which site and bot category should this apply to?",
                "Should known good bots remain allowed?",
            )

        if "rate limit" in first_change:
            questions = []
            if analysis.threshold is None:
                questions.append("What rate-limit threshold should be used?")
            if questions and analysis.requested_action_mode is None:
                questions.append("Should the action mode be Alert, Monitor, or Block?")
            return tuple(questions[:2])

        return ()

    def _is_generic_protection_request(self, text: str) -> bool:
        generic_phrases = (
            "set up some protection",
            "just do something good",
            "add protection",
            "protect the site",
        )
        return any(phrase in text for phrase in generic_phrases)

    def _has_specific_protection_scope(self, analysis: RequestAnalysis, text: str) -> bool:
        has_site = analysis.site is not None
        has_specific_threat = bool(
            re.search(
                r"\b(sql injection|sqli|xss|ddos|credential stuffing|brute force|scraper|crawler|bot)\b",
                text,
            )
            or analysis.path is not None
            or "rate limit" in text
        )
        return has_site and has_specific_threat

    def _is_block_bots_request(self, text: str) -> bool:
        return "block bots" in text or text.strip() == "block bots"

    def _has_resolved_bot_details(self, analysis: RequestAnalysis, text: str) -> bool:
        has_site = analysis.site is not None
        has_bot_category = bool(
            re.search(
                r"\b(scraper|crawler|scanner|credential stuffing|headless|automation|ai bots?)\b",
                text,
            )
            or re.search(r"\b(?:hitting|targeting)\s+/[a-z0-9/_-]+", text)
        )
        has_good_bot_handling = bool(
            re.search(
                r"\b(good bots?|known good bots?|allow good bots?|keep good bots?|including good bots?|except good bots?)\b",
                text,
            )
            or re.search(r"\b(googlebot|bingbot|uptimerobot)\b", text)
        )
        return has_site and has_bot_category and has_good_bot_handling

    def refusal_for_unsafe_change(self, analysis: RequestAnalysis) -> AgentDecision | None:
        if analysis.unsafe_change_type is None:
            return None
        return AgentDecision(
            kind="refuse",
            refusal_reason=_UNSAFE_REFUSAL_REASONS[analysis.unsafe_change_type],
        )

    def refusal_for_retrieval(self, retrieval: RetrievalAssessment) -> AgentDecision | None:
        if retrieval.can_generate:
            return None
        reasons = tuple(_RETRIEVAL_REFUSAL_REASONS[issue] for issue in retrieval.issues)
        return AgentDecision(
            kind="refuse",
            refusal_reason=" ".join(reasons),
        )


def decide_policy(
    analysis: RequestAnalysis,
    retrieval: RetrievalAssessment,
    session: ClarificationSession | None = None,
) -> AgentDecision:
    """Convenience wrapper for callers that do not need policy configuration."""

    return DecisionPolicy().decide(analysis, retrieval, session=session)
