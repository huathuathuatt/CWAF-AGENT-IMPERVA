"""Output rendering for Imperva CWAF rule agent decisions."""

from __future__ import annotations

from imperva_cwaf_rule_agent.models import AgentDecision, Citation


class OutputRenderer:
    """Render policy decisions into stable analyst-facing text."""

    def render_rule(self, decision: AgentDecision, citation: Citation) -> str:
        if decision.kind not in {"generate", "split"}:
            raise ValueError("render_rule requires a generate or split decision")
        if not isinstance(citation, Citation):
            raise ValueError("render_rule requires a citation")
        if decision.first_change is None:
            raise ValueError("render_rule requires first_change")
        if decision.action_mode is None:
            raise ValueError("render_rule requires action_mode")

        lines = [
            "1. REQUEST SUMMARY",
            f"- Rule change: {decision.first_change.description}",
            "",
            "2. DRAFT CWAF RULE",
            "```cwaf",
            f"// Source: {citation.section_title} ({citation.source_id})",
            f"// Action mode: {decision.action_mode}",
            f"// Draft only: {decision.first_change.description}",
            "```",
            "",
            "3. RISK CHECKLIST",
            "- Confirm the site, path, and traffic scope are correct.",
            "- Confirm trusted traffic and known good bots are not unintentionally blocked.",
            "- Confirm the rule is reviewed before pasting into Imperva CWAF.",
            "",
            "4. VALIDATION NOTES",
            "- Generate only this one rule in the current response.",
            "- Use only CWAF documentation cited in the draft.",
        ]
        if decision.escalation_required:
            lines.extend(
                [
                    "- ESCALATE TO SENIOR ENGINEER BEFORE PASTING.",
                    f"- Escalation reason: {self._format_escalation_reason(decision.escalation_reason)}.",
                ]
            )
        if decision.kind == "split":
            lines.extend(
                [
                    "- Remaining requested changes must be submitted separately:",
                    *[
                        f"  - Separate request: {change.description}"
                        for change in decision.remaining_changes
                    ],
                ]
            )
        lines.extend(
            [
                "",
                "5. ACTION MODE",
                self._action_mode_explanation(decision.action_mode),
            ]
        )
        return "\n".join(lines)

    def _format_escalation_reason(self, reason: str | None) -> str:
        if reason == "admin-path":
            return "admin path"
        if reason == "login-path":
            return "login path"
        return "high-risk path"

    def render_refusal(self, decision: AgentDecision) -> str:
        if decision.kind != "refuse":
            raise ValueError("render_refusal requires a refuse decision")
        if decision.refusal_reason is None:
            raise ValueError("render_refusal requires refusal_reason")

        lines = [
            f"REFUSED: {decision.refusal_reason}",
            "ESCALATE TO: Senior engineer",
            "WHAT TO PROVIDE THEM:",
            "- Original analyst request.",
            "- Retrieved CWAF documentation or the reason retrieval was unavailable.",
            "- Any operational context needed to validate the request safely.",
        ]
        return "\n".join(lines)

    def render_clarification(self, decision: AgentDecision) -> str:
        if decision.kind != "clarify":
            raise ValueError("render_clarification requires a clarify decision")
        if len(decision.clarification_questions) > 2:
            raise ValueError("render_clarification supports at most two questions")

        lines = ["CLARIFY:"]
        lines.extend(f"- {question}" for question in decision.clarification_questions)
        return "\n".join(lines)

    def _action_mode_explanation(self, action_mode: str) -> str:
        if action_mode == "Block":
            return "- Block is selected because the analyst request explicitly confirmed Block."
        if action_mode == "Monitor":
            return "- Monitor is selected as a non-blocking mode."
        return "- Alert is selected by default because Block was not explicitly confirmed."


def render_rule(decision: AgentDecision, citation: Citation) -> str:
    """Convenience wrapper for successful rule rendering."""

    return OutputRenderer().render_rule(decision, citation)


def render_refusal(decision: AgentDecision) -> str:
    """Convenience wrapper for refusal rendering."""

    return OutputRenderer().render_refusal(decision)


def render_clarification(decision: AgentDecision) -> str:
    """Convenience wrapper for clarification rendering."""

    return OutputRenderer().render_clarification(decision)
