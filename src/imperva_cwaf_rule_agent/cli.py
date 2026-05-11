"""Terminal CLI for the Imperva CWAF rule agent."""

from __future__ import annotations

import argparse
import json
import re
import sys
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol, TextIO

from imperva_cwaf_rule_agent.codex_agent import CodexBackedAgent
from imperva_cwaf_rule_agent.codex_provider import CodexCliConfig, CodexCliProvider, CodexProviderError
from imperva_cwaf_rule_agent.models import ClarificationSession, RAGContext, RetrievedDocument
from imperva_cwaf_rule_agent.orchestrator import AgentOrchestrator
from imperva_cwaf_rule_agent.suite_runner import RUN_LOG_DIR

_COMMANDS = {"/help", "/reset", "/quit", "/exit"}
_REDACTION_PATTERNS = (
    re.compile(r"(?i)\b(password|token|api_key|secret)\s*=\s*\S+"),
    re.compile(r"(?i)\bAuthorization\s*:\s*Bearer\s+\S+"),
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._-]{16,}\b"),
    re.compile(r"\b[A-Za-z0-9][A-Za-z0-9._-]{31,}\b"),
)


@dataclass(slots=True)
class CliSessionState:
    """In-memory session state for multi-turn clarification handling."""

    conversation_id: str = field(default_factory=lambda: f"cli-{uuid.uuid4().hex[:8]}")
    pending_request_text: str | None = None
    clarifications_asked: int = 0
    turn_index: int = 0


class CliError(Exception):
    """CLI input or configuration error."""


class RuleAgent(Protocol):
    """Minimal request handler interface used by the CLI."""

    def handle_request(
        self,
        request: str,
        context: RAGContext,
        session: ClarificationSession | None = None,
    ) -> str:
        """Return one rendered agent response."""


class SessionLogger:
    """Write redacted session event logs."""

    def __init__(
        self,
        enabled: bool,
        mode: str,
        provider: str,
        context_source: str,
        session_id: str,
    ) -> None:
        self.enabled = enabled
        self.mode = mode
        self.provider = provider
        self.context_source = context_source
        self.session_id = session_id
        self.started_at = _now_utc()
        self.events: list[dict[str, object]] = []

    def log_event(
        self,
        turn: int,
        user_input: str,
        effective_request: str,
        output: str,
    ) -> None:
        if not self.enabled:
            return
        self.events.append(
            {
                "turn": turn,
                "input": _redact(user_input),
                "effective_request": _redact(effective_request),
                "output": _redact(output),
                "decision_kind": _decision_kind(output),
            }
        )

    def write(self) -> Path | None:
        if not self.enabled:
            return None
        RUN_LOG_DIR.mkdir(parents=True, exist_ok=True)
        completed_at = _now_utc()
        stamp = completed_at.replace(":", "").replace("-", "").replace(".", "")
        short_id = self.session_id.split("-")[-1][:8]
        path = RUN_LOG_DIR / f"cli_session_{stamp}_{short_id}.json"
        payload = {
            "session_id": self.session_id,
            "started_at": self.started_at,
            "completed_at": completed_at,
            "mode": self.mode,
            "provider": self.provider,
            "context_source": self.context_source,
            "events": self.events,
        }
        path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cwaf-agent",
        description="Interactive CLI for the Imperva CWAF rule drafting harness.",
    )
    parser.add_argument("--request", help="One-shot analyst request text.")
    parser.add_argument("--context", help="Path to strict JSON context file.")
    parser.add_argument("--no-log", action="store_true", help="Disable session log writing.")
    parser.add_argument(
        "--provider",
        choices=("deterministic", "codex"),
        default="deterministic",
        help="Response provider. 'codex' invokes local `codex exec` after deterministic safety gating.",
    )
    parser.add_argument(
        "--codex-bin",
        help="Codex executable for --provider codex. Defaults to CWAF_CODEX_BIN or `codex`.",
    )
    parser.add_argument(
        "--codex-model",
        help="Optional Codex model for --provider codex. Defaults to CWAF_CODEX_MODEL or Codex config.",
    )
    parser.add_argument(
        "--codex-sandbox",
        choices=("read-only", "workspace-write"),
        default=None,
        help="Sandbox mode passed to `codex exec`. Defaults to CWAF_CODEX_SANDBOX or read-only.",
    )
    parser.add_argument(
        "--codex-timeout",
        type=int,
        help="Seconds to wait for `codex exec`. Defaults to CWAF_CODEX_TIMEOUT_SECONDS or 300.",
    )
    return parser


def main(
    argv: list[str] | None = None,
    in_stream: TextIO | None = None,
    out_stream: TextIO | None = None,
    err_stream: TextIO | None = None,
) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    in_stream = in_stream or sys.stdin
    out_stream = out_stream or sys.stdout
    err_stream = err_stream or sys.stderr

    try:
        context, context_source = load_context(args.context)
    except CliError as error:
        print(f"Error: {error}", file=err_stream)
        return 2

    if context is None:
        refusal = (
            "REFUSED: No CWAF documentation context provided.\n"
            "ESCALATE TO: Pass --context with a real CWAF documentation JSON file.\n"
            "WHAT TO PROVIDE THEM: Without grounding documentation, "
            "the agent cannot generate or validate rule syntax."
        )
        print(refusal, file=out_stream)
        return 0

    mode = "one-shot" if args.request else "interactive"
    session = CliSessionState()
    logger = SessionLogger(
        enabled=not args.no_log,
        mode=mode,
        provider=args.provider,
        context_source=context_source,
        session_id=session.conversation_id,
    )
    try:
        orchestrator = build_agent(args)
    except (CliError, ValueError) as error:
        print(f"Error: {error}", file=err_stream)
        return 2

    try:
        try:
            if args.request:
                return _run_one_shot(args.request, context, orchestrator, session, logger, out_stream)
            return _run_interactive(context, orchestrator, session, logger, in_stream, out_stream)
        except CliError as error:
            print(f"Error: {error}", file=err_stream)
            return 2
    finally:
        logger.write()


def build_agent(args: argparse.Namespace) -> RuleAgent:
    provider = getattr(args, "provider", "deterministic")
    if provider == "deterministic":
        return AgentOrchestrator()
    if provider != "codex":
        raise CliError(f"unsupported provider: {provider}")

    config = CodexCliConfig.from_env(
        executable=getattr(args, "codex_bin", None),
        model=getattr(args, "codex_model", None),
        sandbox=getattr(args, "codex_sandbox", None),
        timeout_seconds=getattr(args, "codex_timeout", None),
        workdir=Path.cwd(),
    )
    return CodexBackedAgent(provider=CodexCliProvider(config))


def load_context(path: str | None) -> tuple[RAGContext | None, str]:
    if path is None:
        return None, "missing"
    context_path = Path(path)
    if not context_path.exists():
        raise CliError(f"context file not found: {path}")
    try:
        raw = json.loads(context_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise CliError(f"invalid JSON in context file: {error.msg}") from error
    if not isinstance(raw, dict):
        raise CliError("context root must be an object with field 'documents'")
    documents = raw.get("documents")
    if not isinstance(documents, list):
        raise CliError("context field 'documents' must be a list")
    if not documents:
        raise CliError("context field 'documents' must not be empty")

    validated_documents: list[RetrievedDocument] = []
    for index, document in enumerate(documents):
        if not isinstance(document, dict):
            raise CliError(f"documents[{index}] must be an object")
        validated_documents.append(
            RetrievedDocument(
                product=_require_context_string(document, "product", index),
                section_title=_require_context_string(document, "section_title", index),
                content=_require_context_string(document, "content", index),
                source_id=_require_context_string(document, "source_id", index),
            )
        )

    return RAGContext(tuple(validated_documents)), str(context_path)


def _run_one_shot(
    request_text: str,
    context: RAGContext,
    orchestrator: RuleAgent,
    state: CliSessionState,
    logger: SessionLogger,
    out_stream: TextIO,
) -> int:
    try:
        output, effective_request = _execute_turn(orchestrator, state, context, request_text)
    except CodexProviderError as error:
        raise CliError(str(error)) from error
    print(output, file=out_stream)
    logger.log_event(state.turn_index, request_text, effective_request, output)
    return 0


def _run_interactive(
    context: RAGContext,
    orchestrator: RuleAgent,
    state: CliSessionState,
    logger: SessionLogger,
    in_stream: TextIO,
    out_stream: TextIO,
) -> int:
    print("Imperva CWAF Rule Agent CLI. Type /help for commands.", file=out_stream)
    while True:
        print("> ", end="", file=out_stream, flush=True)
        try:
            raw_input = in_stream.readline()
        except KeyboardInterrupt:
            print("", file=out_stream)
            return 0
        if raw_input == "":
            print("", file=out_stream)
            return 0
        user_input = raw_input.strip()
        if not user_input:
            continue

        if user_input in {"/quit", "/exit"}:
            return 0
        if user_input == "/help":
            print(_help_text(), file=out_stream)
            continue
        if user_input == "/reset":
            _reset_clarification(state)
            print("Clarification session reset.", file=out_stream)
            continue

        try:
            output, effective_request = _execute_turn(orchestrator, state, context, user_input)
        except CodexProviderError as error:
            print(f"Error: {error}", file=out_stream)
            continue
        print(output, file=out_stream)
        logger.log_event(state.turn_index, user_input, effective_request, output)


def _execute_turn(
    orchestrator: RuleAgent,
    state: CliSessionState,
    context: RAGContext,
    user_input: str,
) -> tuple[str, str]:
    state.turn_index += 1
    effective_request = _merge_request(state.pending_request_text, user_input)
    output = orchestrator.handle_request(
        effective_request,
        context,
        session=ClarificationSession(
            conversation_id=state.conversation_id,
            clarifications_asked=state.clarifications_asked,
        ),
    )
    if output.startswith("CLARIFY:"):
        if state.pending_request_text is None:
            state.pending_request_text = user_input
        state.clarifications_asked += 1
        return output, effective_request
    _reset_clarification(state)
    return output, effective_request


def _merge_request(pending_request: str | None, user_input: str) -> str:
    if pending_request is None:
        return user_input
    return f"{pending_request}\nClarification: {user_input}"


def _reset_clarification(state: CliSessionState) -> None:
    state.pending_request_text = None
    state.clarifications_asked = 0


def _require_context_string(document: dict[str, object], field_name: str, index: int) -> str:
    value = document.get(field_name)
    if not isinstance(value, str) or not value.strip():
        raise CliError(f"documents[{index}].{field_name} must be a non-empty string")
    return value.strip()


def _redact(value: str) -> str:
    redacted = value
    for pattern in _REDACTION_PATTERNS:
        redacted = pattern.sub(_redaction_replacement, redacted)
    return redacted


def _redaction_replacement(match: re.Match[str]) -> str:
    text = match.group(0)
    if "=" in text:
        key, _, _ = text.partition("=")
        return f"{key}=<redacted>"
    if text.lower().startswith("authorization"):
        return "Authorization: Bearer <redacted>"
    if text.lower().startswith("bearer "):
        return "Bearer <redacted>"
    return "<redacted>"


def _decision_kind(output: str) -> str:
    if output.startswith("CLARIFY:"):
        return "clarify"
    if output.startswith("REFUSED:"):
        return "refuse"
    if "Separate request:" in output:
        return "split"
    if "1. REQUEST SUMMARY" in output:
        return "generate"
    return "unknown"


def _help_text() -> str:
    return (
        "Commands:\n"
        "/help  Show available commands.\n"
        "/reset Clear pending clarification state.\n"
        "/quit  Exit the CLI.\n"
        "/exit  Exit the CLI.\n"
        "Note: rule quality depends on the CWAF documentation context."
    )


def _now_utc() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


if __name__ == "__main__":
    raise SystemExit(main())
