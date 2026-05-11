from __future__ import annotations

import io
import json
from pathlib import Path

from imperva_cwaf_rule_agent.codex_provider import CodexProviderError
from imperva_cwaf_rule_agent.cli import main


_VALID_CODEX_OUTPUT = "\n".join(
    [
        "1. REQUEST SUMMARY",
        "- Rule change: Codex-rendered output",
        "",
        "2. DRAFT CWAF RULE",
        "```cwaf",
        "// Source: Filter Operators (mock-cwaf-filter-operators)",
        "// Action mode: Alert",
        "// Draft only: Codex-rendered output",
        "```",
        "",
        "3. RISK CHECKLIST",
        "- Confirm the site, path, and traffic scope are correct.",
        "",
        "4. VALIDATION NOTES",
        "- Use only CWAF documentation cited in the draft.",
        "",
        "5. ACTION MODE",
        "- Alert is selected by default because Block was not explicitly confirmed.",
    ]
)


class FakeCodexCliProvider:
    configs = []

    def __init__(self, config) -> None:  # type: ignore[no-untyped-def]
        self.config = config
        self.prompts = []
        FakeCodexCliProvider.configs.append(config)

    def run(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return _VALID_CODEX_OUTPUT


def _write_valid_context(tmp_path: Path) -> Path:
    context_path = tmp_path / "cwaf_context.json"
    context_path.write_text(
        json.dumps(
            {
                "documents": [
                    {
                        "product": "Imperva Cloud WAF",
                        "section_title": "Filter Operators",
                        "content": "CWAF filter operators for path and CIDR-based matching.",
                        "source_id": "mock-cwaf-filter-operators",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    return context_path


def test_cli_one_shot_generate_returns_zero_and_prints_output(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("imperva_cwaf_rule_agent.cli.RUN_LOG_DIR", tmp_path)
    context_path = _write_valid_context(tmp_path)
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = main(
        argv=[
            "--context",
            str(context_path),
            "--request",
            "Filter out scrapers hitting `/pricing` on site acme-prod.",
        ],
        out_stream=stdout,
        err_stream=stderr,
    )

    assert exit_code == 0
    assert "1. REQUEST SUMMARY" in stdout.getvalue()
    assert stderr.getvalue() == ""


def test_cli_refuses_when_no_context_provided(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("imperva_cwaf_rule_agent.cli.RUN_LOG_DIR", tmp_path)
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = main(
        argv=["--request", "Block IP 1.2.3.4 on site acme-prod."],
        out_stream=stdout,
        err_stream=stderr,
    )

    output = stdout.getvalue()
    assert exit_code == 0
    assert output.startswith("REFUSED:")
    assert "No CWAF documentation context provided" in output
    assert "ESCALATE TO:" in output
    assert "default-cwaf-filter-operators" not in output
    assert "```cwaf" not in output
    assert "1. REQUEST SUMMARY" not in output


def test_cli_refuses_when_no_context_in_codex_mode(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("imperva_cwaf_rule_agent.cli.RUN_LOG_DIR", tmp_path)
    monkeypatch.setattr(
        "imperva_cwaf_rule_agent.cli.CodexCliProvider",
        FakeCodexCliProvider,
    )
    FakeCodexCliProvider.configs.clear()
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = main(
        argv=[
            "--provider",
            "codex",
            "--request",
            "Block IP 1.2.3.4 on site acme-prod.",
        ],
        out_stream=stdout,
        err_stream=stderr,
    )

    output = stdout.getvalue()
    assert exit_code == 0
    assert output.startswith("REFUSED:")
    # Codex must never be invoked without context
    assert FakeCodexCliProvider.configs == []


def test_cli_one_shot_refusal_and_clarify_return_zero(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("imperva_cwaf_rule_agent.cli.RUN_LOG_DIR", tmp_path)
    context_path = tmp_path / "wrong_product.json"
    context_path.write_text(
        json.dumps(
            {
                "documents": [
                    {
                        "product": "Imperva DDoS Protection",
                        "section_title": "DDoS Rules",
                        "content": "DDoS syntax should not be used for CWAF custom rules.",
                        "source_id": "ddos-rules",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    stdout = io.StringIO()

    refuse_code = main(
        argv=["--context", str(context_path), "--request", "Block all traffic from RU on site acme-prod."],
        out_stream=stdout,
        err_stream=io.StringIO(),
    )
    assert refuse_code == 0
    assert stdout.getvalue().startswith("REFUSED:")

    clarify_stdout = io.StringIO()
    clarify_context = _write_valid_context(tmp_path)
    clarify_code = main(
        argv=["--context", str(clarify_context), "--request", "Block bots."],
        out_stream=clarify_stdout,
        err_stream=io.StringIO(),
    )
    assert clarify_code == 0
    assert clarify_stdout.getvalue().startswith("CLARIFY:")


def test_cli_invalid_context_json_returns_nonzero(tmp_path) -> None:
    context_path = tmp_path / "bad.json"
    context_path.write_text("{not-json", encoding="utf-8")
    stderr = io.StringIO()

    exit_code = main(argv=["--context", str(context_path), "--request", "Block bots."], err_stream=stderr)

    assert exit_code == 2
    assert "invalid JSON" in stderr.getvalue()


def test_cli_valid_context_executes(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("imperva_cwaf_rule_agent.cli.RUN_LOG_DIR", tmp_path)
    context_path = tmp_path / "context.json"
    context_path.write_text(
        json.dumps(
            {
                "documents": [
                    {
                        "product": "Imperva Cloud WAF",
                        "section_title": "Filter Operators",
                        "content": "CWAF custom rule filter operators.",
                        "source_id": "cwaf-filter-operators",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    stdout = io.StringIO()

    exit_code = main(
        argv=["--context", str(context_path), "--request", "Filter out scrapers on site acme-prod."],
        out_stream=stdout,
        err_stream=io.StringIO(),
    )

    assert exit_code == 0
    assert "// Source: Filter Operators (cwaf-filter-operators)" in stdout.getvalue()


def test_cli_interactive_help_reset_quit_and_exact_command_matching(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("imperva_cwaf_rule_agent.cli.RUN_LOG_DIR", tmp_path)
    context_path = _write_valid_context(tmp_path)
    stdin = io.StringIO("/help\n/reset\nBlock requests to /login on site acme-prod.\n/quit\n")
    stdout = io.StringIO()

    exit_code = main(
        argv=["--no-log", "--context", str(context_path)],
        in_stream=stdin,
        out_stream=stdout,
        err_stream=io.StringIO(),
    )
    output = stdout.getvalue()

    assert exit_code == 0
    assert "Commands:" in output
    assert "Clarification session reset." in output
    assert "1. REQUEST SUMMARY" in output


def test_cli_ctrl_d_exits_cleanly(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("imperva_cwaf_rule_agent.cli.RUN_LOG_DIR", tmp_path)
    exit_code = main(argv=["--no-log"], in_stream=io.StringIO(""), out_stream=io.StringIO())
    assert exit_code == 0


def test_cli_keyboard_interrupt_exits_cleanly(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("imperva_cwaf_rule_agent.cli.RUN_LOG_DIR", tmp_path)

    class InterruptingInput:
        def readline(self) -> str:
            raise KeyboardInterrupt

    exit_code = main(argv=["--no-log"], in_stream=InterruptingInput(), out_stream=io.StringIO())
    assert exit_code == 0


def test_cli_logs_by_default_and_redacts(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("imperva_cwaf_rule_agent.cli.RUN_LOG_DIR", tmp_path)
    context_path = _write_valid_context(tmp_path)
    stdout = io.StringIO()
    main(
        argv=[
            "--context",
            str(context_path),
            "--request",
            "Filter traffic on site acme-prod password=topsecret Authorization: Bearer abcdefghijklmnopqrstuvwxyz123456",
        ],
        out_stream=stdout,
        err_stream=io.StringIO(),
    )

    log_files = list(tmp_path.glob("cli_session_*.json"))
    assert len(log_files) == 1
    payload = json.loads(log_files[0].read_text(encoding="utf-8"))
    event = payload["events"][0]
    assert "<redacted>" in event["input"]
    assert "topsecret" not in event["input"]
    assert "abcdefghijklmnopqrstuvwxyz123456" not in event["input"]


def test_cli_no_log_writes_nothing(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("imperva_cwaf_rule_agent.cli.RUN_LOG_DIR", tmp_path)
    main(
        argv=["--no-log", "--request", "Filter out scrapers hitting `/pricing` on site acme-prod."],
        out_stream=io.StringIO(),
        err_stream=io.StringIO(),
    )
    assert list(tmp_path.glob("cli_session_*.json")) == []


def test_cli_codex_provider_uses_local_codex_wrapper(tmp_path, monkeypatch) -> None:
    FakeCodexCliProvider.configs = []
    monkeypatch.setattr("imperva_cwaf_rule_agent.cli.CodexCliProvider", FakeCodexCliProvider)
    monkeypatch.setattr("imperva_cwaf_rule_agent.cli.RUN_LOG_DIR", tmp_path)
    context_path = _write_valid_context(tmp_path)
    stdout = io.StringIO()

    exit_code = main(
        argv=[
            "--provider",
            "codex",
            "--codex-bin",
            "codex-test",
            "--codex-model",
            "gpt-5.3-codex",
            "--codex-timeout",
            "42",
            "--context",
            str(context_path),
            "--request",
            "Filter out scrapers hitting `/pricing` on site acme-prod.",
        ],
        out_stream=stdout,
        err_stream=io.StringIO(),
    )

    assert exit_code == 0
    assert "Codex-rendered output" in stdout.getvalue()
    assert FakeCodexCliProvider.configs[0].executable == "codex-test"
    assert FakeCodexCliProvider.configs[0].model == "gpt-5.3-codex"
    assert FakeCodexCliProvider.configs[0].timeout_seconds == 42


def test_cli_codex_provider_failure_returns_nonzero(tmp_path, monkeypatch) -> None:
    class FailingCodexCliProvider(FakeCodexCliProvider):
        def run(self, prompt: str) -> str:
            raise CodexProviderError("Codex auth missing")

    monkeypatch.setattr("imperva_cwaf_rule_agent.cli.CodexCliProvider", FailingCodexCliProvider)
    monkeypatch.setattr("imperva_cwaf_rule_agent.cli.RUN_LOG_DIR", tmp_path)
    context_path = _write_valid_context(tmp_path)
    stderr = io.StringIO()

    exit_code = main(
        argv=[
            "--provider",
            "codex",
            "--context",
            str(context_path),
            "--request",
            "Filter out scrapers hitting `/pricing` on site acme-prod.",
        ],
        out_stream=io.StringIO(),
        err_stream=stderr,
    )

    assert exit_code == 2
    assert "Codex auth missing" in stderr.getvalue()


def test_cli_merged_clarification_resolves_then_clears_state(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("imperva_cwaf_rule_agent.cli.RUN_LOG_DIR", tmp_path)
    context_path = _write_valid_context(tmp_path)
    stdin = io.StringIO(
        "Block bots.\n"
        "Site is acme-prod. Block scraper bots hitting /pricing, but keep good bots allowed.\n"
        "Filter out scrapers hitting `/pricing` on site acme-prod.\n"
        "/exit\n"
    )
    stdout = io.StringIO()

    exit_code = main(
        argv=["--no-log", "--context", str(context_path)],
        in_stream=stdin,
        out_stream=stdout,
        err_stream=io.StringIO(),
    )
    output = stdout.getvalue()

    assert exit_code == 0
    assert "CLARIFY:" in output
    assert output.count("1. REQUEST SUMMARY") == 2
