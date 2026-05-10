"""Codex-backed CWAF rule agent wrapper."""

from __future__ import annotations

import json
from dataclasses import dataclass

from imperva_cwaf_rule_agent.codex_provider import CodexCliProvider, CodexProviderError
from imperva_cwaf_rule_agent.models import AnalystRequest, ClarificationSession, RAGContext
from imperva_cwaf_rule_agent.orchestrator import AgentOrchestrator

_SUCCESS_SECTIONS = (
    "1. REQUEST SUMMARY",
    "2. DRAFT CWAF RULE",
    "3. RISK CHECKLIST",
    "4. VALIDATION NOTES",
    "5. ACTION MODE",
)


@dataclass(frozen=True, slots=True)
class CodexOutputValidator:
    """Validate Codex output against deterministic CWAF safety decisions."""

    def validate(self, baseline: str, candidate: str) -> None:
        failures = self.failures(baseline, candidate)
        if failures:
            raise CodexProviderError("Codex output failed CWAF safety validation: " + "; ".join(failures))

    def failures(self, baseline: str, candidate: str) -> tuple[str, ...]:
        failures: list[str] = []
        if candidate.startswith("REFUSED:") or candidate.startswith("CLARIFY:"):
            failures.append("successful deterministic baseline was replaced with refusal or clarification")
        if not candidate.lstrip().startswith("1. REQUEST SUMMARY"):
            failures.append("candidate must start with the successful-output contract")
        if not all(section in candidate for section in _SUCCESS_SECTIONS):
            failures.append("required successful-output sections are missing")
        if candidate.count("```cwaf") != 1:
            failures.append("candidate must contain exactly one cwaf code block")
        if self._action_mode_lines(candidate) != self._action_mode_lines(baseline):
            failures.append("candidate action mode must exactly match the deterministic baseline")

        for line in self._required_baseline_lines(baseline):
            if line not in candidate:
                failures.append(f"required baseline line missing: {line}")
        return tuple(failures)

    def _required_baseline_lines(self, baseline: str) -> tuple[str, ...]:
        required: list[str] = []
        for line in baseline.splitlines():
            if line.startswith("// Source:"):
                required.append(line)
            elif line.startswith("// Action mode:"):
                required.append(line)
            elif "ESCALATE TO SENIOR ENGINEER BEFORE PASTING." in line:
                required.append(line)
            elif "Separate request:" in line:
                required.append(line)
        return tuple(required)

    def _action_mode_lines(self, output: str) -> tuple[str, ...]:
        return tuple(line for line in output.splitlines() if line.startswith("// Action mode:"))


class CodexBackedAgent:
    """Use deterministic policy as a safety gate, then delegate safe drafts to Codex."""

    def __init__(
        self,
        baseline: AgentOrchestrator | None = None,
        provider: CodexCliProvider | None = None,
        validator: CodexOutputValidator | None = None,
    ) -> None:
        self.baseline = baseline or AgentOrchestrator()
        self.provider = provider or CodexCliProvider()
        self.validator = validator or CodexOutputValidator()

    def handle_request(
        self,
        request: AnalystRequest | str,
        context: RAGContext,
        session: ClarificationSession | None = None,
    ) -> str:
        baseline_output = self.baseline.handle_request(request, context, session=session)
        if baseline_output.startswith("REFUSED:") or baseline_output.startswith("CLARIFY:"):
            return baseline_output

        prompt = self.prompt_for_codex(request, context, session, baseline_output)
        candidate = self.provider.run(prompt)
        self.validator.validate(baseline_output, candidate)
        return candidate

    def prompt_for_codex(
        self,
        request: AnalystRequest | str,
        context: RAGContext,
        session: ClarificationSession | None,
        baseline_output: str,
    ) -> str:
        request_text = request.text if isinstance(request, AnalystRequest) else request
        payload = {
            "analyst_request": request_text,
            "clarification_session": {
                "conversation_id": session.conversation_id if session else None,
                "clarifications_asked": session.clarifications_asked if session else 0,
            },
            "rag_context": [
                {
                    "product": document.product,
                    "section_title": document.section_title,
                    "content": document.content,
                    "source_id": document.source_id,
                }
                for document in context.documents
            ],
            "deterministic_safety_baseline": baseline_output,
        }
        return (
            "You are the Imperva CWAF Rule Agent running inside Codex CLI.\n"
            "Produce only the final analyst-facing CWAF response.\n"
            "The deterministic_safety_baseline is authoritative for safety decisions, action mode, "
            "citations, escalation flags, split-request handling, and output structure.\n"
            "You may improve wording only when it preserves every required baseline line exactly.\n"
            "If there is any uncertainty, return the deterministic_safety_baseline exactly.\n"
            "Do not apply changes to files or run commands. Do not add extra commentary.\n\n"
            f"{json.dumps(payload, indent=2, sort_keys=True)}"
        )


__all__ = [
    "CodexBackedAgent",
    "CodexOutputValidator",
]
