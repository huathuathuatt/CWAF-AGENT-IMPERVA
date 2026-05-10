from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from imperva_cwaf_rule_agent.codex_agent import CodexBackedAgent, CodexOutputValidator
from imperva_cwaf_rule_agent.codex_provider import CodexCliConfig, CodexCliProvider, CodexProviderError
from imperva_cwaf_rule_agent.models import RAGContext, RetrievedDocument


class FakeProvider:
    def __init__(self, output: str | None = None) -> None:
        self.output = output
        self.prompts: list[str] = []

    def run(self, prompt: str) -> str:
        self.prompts.append(prompt)
        if self.output is None:
            raise AssertionError("provider should not have been called")
        return self.output


def _cwaf_context() -> RAGContext:
    return RAGContext(
        (
            RetrievedDocument(
                product="Imperva Cloud WAF",
                section_title="Filter Operators",
                content="CWAF custom rule filter operators.",
                source_id="mock-cwaf-filter-operators",
            ),
        )
    )


def _baseline_output() -> str:
    return CodexBackedAgent(provider=FakeProvider(None)).baseline.handle_request(
        "Filter out scrapers hitting `/pricing` on site acme-prod.",
        _cwaf_context(),
    )


def test_codex_backed_agent_returns_deterministic_refusals_without_calling_codex() -> None:
    agent = CodexBackedAgent(provider=FakeProvider(None))

    output = agent.handle_request(
        "Disable the built-in SQL injection check on site acme-prod.",
        _cwaf_context(),
    )

    assert output.startswith("REFUSED:")


def test_codex_backed_agent_delegates_successful_rule_output_to_provider() -> None:
    baseline = _baseline_output()
    provider = FakeProvider(baseline)
    agent = CodexBackedAgent(provider=provider)  # type: ignore[arg-type]

    output = agent.handle_request(
        "Filter out scrapers hitting `/pricing` on site acme-prod.",
        _cwaf_context(),
    )

    assert output == baseline
    assert len(provider.prompts) == 1
    assert "deterministic_safety_baseline" in provider.prompts[0]
    assert "CWAF custom rule filter operators." in provider.prompts[0]


def test_codex_backed_agent_rejects_candidate_that_drops_required_baseline_line() -> None:
    invalid_output = _baseline_output().replace("// Source: Filter Operators (mock-cwaf-filter-operators)", "")
    agent = CodexBackedAgent(provider=FakeProvider(invalid_output))  # type: ignore[arg-type]

    with pytest.raises(CodexProviderError, match="required baseline line missing"):
        agent.handle_request(
            "Filter out scrapers hitting `/pricing` on site acme-prod.",
            _cwaf_context(),
        )


def test_codex_output_validator_requires_successful_contract() -> None:
    baseline = _baseline_output()

    with pytest.raises(CodexProviderError, match="required successful-output sections"):
        CodexOutputValidator().validate(baseline, "not the CWAF contract")


def test_codex_cli_provider_builds_safe_exec_command(tmp_path: Path) -> None:
    config = CodexCliConfig(
        executable="codex-test",
        model="gpt-5.3-codex",
        sandbox="read-only",
        timeout_seconds=10,
        workdir=tmp_path,
    )
    provider = CodexCliProvider(config)

    command = provider.command(tmp_path / "last.txt")

    assert command == [
        "codex-test",
        "exec",
        "--sandbox",
        "read-only",
        "--skip-git-repo-check",
        "--ephemeral",
        "--cd",
        str(tmp_path),
        "--output-last-message",
        str(tmp_path / "last.txt"),
        "--model",
        "gpt-5.3-codex",
        "-",
    ]


def test_codex_cli_provider_reads_output_last_message(tmp_path: Path) -> None:
    calls: list[dict[str, object]] = []

    def runner(command, **kwargs):  # type: ignore[no-untyped-def]
        calls.append({"command": command, **kwargs})
        output_path = Path(command[command.index("--output-last-message") + 1])
        output_path.write_text("final message\n", encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, stdout="progress", stderr="")

    provider = CodexCliProvider(
        CodexCliConfig(executable="codex-test", timeout_seconds=10, workdir=tmp_path),
        runner=runner,
    )

    assert provider.run("prompt") == "final message"
    assert calls[0]["input"] == "prompt"
    assert calls[0]["capture_output"] is True
    assert calls[0]["timeout"] == 10


def test_codex_cli_provider_reports_missing_binary(tmp_path: Path) -> None:
    def runner(command, **kwargs):  # type: ignore[no-untyped-def]
        raise FileNotFoundError(command[0])

    provider = CodexCliProvider(
        CodexCliConfig(executable="missing-codex", timeout_seconds=10, workdir=tmp_path),
        runner=runner,
    )

    with pytest.raises(CodexProviderError, match="Codex CLI not found"):
        provider.run("prompt")
