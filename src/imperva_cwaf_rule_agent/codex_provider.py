"""Optional Codex CLI integration for CWAF rule drafting."""

from __future__ import annotations

import os
import subprocess
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

CodexSandbox = Literal["read-only", "workspace-write"]

_ALLOWED_SANDBOXES = {"read-only", "workspace-write"}
_DEFAULT_TIMEOUT_SECONDS = 300


class CodexProviderError(Exception):
    """Raised when the local Codex CLI cannot produce a usable response."""


@dataclass(frozen=True, slots=True)
class CodexCliConfig:
    """Runtime configuration for invoking `codex exec`."""

    executable: str = "codex"
    model: str | None = None
    sandbox: CodexSandbox = "read-only"
    timeout_seconds: int = _DEFAULT_TIMEOUT_SECONDS
    workdir: Path = field(default_factory=Path.cwd)

    @classmethod
    def from_env(
        cls,
        *,
        executable: str | None = None,
        model: str | None = None,
        sandbox: str | None = None,
        timeout_seconds: int | None = None,
        workdir: Path | None = None,
    ) -> CodexCliConfig:
        timeout = timeout_seconds
        if timeout is None:
            timeout = _timeout_from_env()
        return cls(
            executable=executable or os.environ.get("CWAF_CODEX_BIN", "codex"),
            model=model or os.environ.get("CWAF_CODEX_MODEL") or None,
            sandbox=_sandbox_value(sandbox or os.environ.get("CWAF_CODEX_SANDBOX", "read-only")),
            timeout_seconds=timeout,
            workdir=workdir or Path.cwd(),
        )

    def __post_init__(self) -> None:
        if not isinstance(self.executable, str) or not self.executable.strip():
            raise ValueError("executable must be a non-empty string")
        object.__setattr__(self, "executable", self.executable.strip())

        if self.model is not None:
            if not isinstance(self.model, str) or not self.model.strip():
                raise ValueError("model must be a non-empty string when provided")
            object.__setattr__(self, "model", self.model.strip())

        object.__setattr__(self, "sandbox", _sandbox_value(self.sandbox))

        if type(self.timeout_seconds) is not int:
            raise TypeError("timeout_seconds must be an integer")
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")

        workdir = Path(self.workdir)
        if not workdir.exists() or not workdir.is_dir():
            raise ValueError(f"workdir must be an existing directory: {workdir}")
        object.__setattr__(self, "workdir", workdir)


class CodexCliProvider:
    """Run a prompt through the local Codex CLI in non-interactive mode."""

    def __init__(
        self,
        config: CodexCliConfig | None = None,
        runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    ) -> None:
        self.config = config or CodexCliConfig.from_env()
        self.runner = runner

    def run(self, prompt: str) -> str:
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt must be a non-empty string")

        with tempfile.TemporaryDirectory(prefix="cwaf-codex-") as temp_dir:
            output_path = Path(temp_dir) / "last_message.txt"
            command = self.command(output_path)
            try:
                completed = self.runner(
                    command,
                    input=prompt,
                    text=True,
                    capture_output=True,
                    timeout=self.config.timeout_seconds,
                )
            except FileNotFoundError as error:
                raise CodexProviderError(
                    "Codex CLI not found. Install it with `npm i -g @openai/codex` "
                    "and run `codex login` before using `--provider codex`."
                ) from error
            except subprocess.TimeoutExpired as error:
                raise CodexProviderError(
                    f"Codex CLI timed out after {self.config.timeout_seconds} seconds."
                ) from error

            if completed.returncode != 0:
                detail = _failure_detail(completed.stderr, completed.stdout)
                raise CodexProviderError(f"Codex CLI failed with exit code {completed.returncode}.{detail}")

            output = self._read_output(output_path, completed.stdout)
            if not output:
                raise CodexProviderError("Codex CLI completed without a final message.")
            return output

    def command(self, output_path: Path) -> list[str]:
        command = [
            self.config.executable,
            "exec",
            "--sandbox",
            self.config.sandbox,
            "--skip-git-repo-check",
            "--ephemeral",
            "--cd",
            str(self.config.workdir),
            "--output-last-message",
            str(output_path),
        ]
        if self.config.model is not None:
            command.extend(["--model", self.config.model])
        command.append("-")
        return command

    def _read_output(self, output_path: Path, stdout: str) -> str:
        if output_path.exists():
            return output_path.read_text(encoding="utf-8").strip()
        return stdout.strip()


def _sandbox_value(value: str) -> CodexSandbox:
    if value not in _ALLOWED_SANDBOXES:
        allowed = ", ".join(sorted(_ALLOWED_SANDBOXES))
        raise ValueError(f"sandbox must be one of: {allowed}")
    return value  # type: ignore[return-value]


def _timeout_from_env() -> int:
    raw = os.environ.get("CWAF_CODEX_TIMEOUT_SECONDS")
    if raw is None:
        return _DEFAULT_TIMEOUT_SECONDS
    try:
        timeout = int(raw)
    except ValueError as error:
        raise ValueError("CWAF_CODEX_TIMEOUT_SECONDS must be an integer") from error
    if timeout <= 0:
        raise ValueError("CWAF_CODEX_TIMEOUT_SECONDS must be positive")
    return timeout


def _failure_detail(stderr: str, stdout: str) -> str:
    details = "\n".join(part.strip() for part in (stderr, stdout) if part.strip())
    if not details:
        return ""
    return f" Output:\n{details}"


__all__ = [
    "CodexCliConfig",
    "CodexCliProvider",
    "CodexProviderError",
    "CodexSandbox",
]
