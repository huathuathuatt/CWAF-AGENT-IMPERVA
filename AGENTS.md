# Repository Guidelines

## Project Structure & Module Organization
This repository contains a Python 3.11 package for validating an Imperva CWAF rule drafting agent. Source code lives in `src/imperva_cwaf_rule_agent/`, with focused modules such as `analyzer.py`, `policy.py`, `retrieval.py`, `renderer.py`, `orchestrator.py`, and `suite_runner.py`. Public exports are managed in `src/imperva_cwaf_rule_agent/__init__.py`.

Tests live in `tests/`: unit tests in `tests/unit/`, fixture data in `tests/fixtures/`, integration placeholders in `tests/integration/`, and generated suite logs in `tests/run_logs/`. Product requirements, design notes, and task tracking are under `specs/imperva-cwaf-rule-agent/`. FIRE/specsmd agent state is stored in `.specs-fire/` and `.specsmd/`.

## Build, Test, and Development Commands
- `python -m pip install -e '.[test]'`: install the package in editable mode with pytest.
- `pytest`: run the full test suite using the `pyproject.toml` pytest configuration.
- `pytest tests/unit/test_policy.py`: run a focused module test file.
- `python -m build`: build distribution artifacts if the `build` package is installed.
- `cwaf-agent`: start interactive terminal mode.
- `cwaf-agent --request "..."`: run one-shot generation/refusal/clarification.
- `cwaf-agent --context path/to/context.json`: run with strict JSON RAG context input.
- `python -m imperva_cwaf_rule_agent`: module entrypoint fallback for interactive mode.

The project has no runtime dependencies beyond the standard library; test dependencies are declared in `pyproject.toml`.

## Coding Style & Naming Conventions
Use 4-space indentation, explicit type hints for public APIs, and small pure functions where practical. Module and function names should be `snake_case`; classes and dataclasses should be `PascalCase`; constants should be `UPPER_SNAKE_CASE`. Keep dataclass models strict and predictable, matching the existing frozen-data style in `models.py`. Avoid broad exception handling unless the policy or verifier behavior explicitly requires it.

## Testing Guidelines
Pytest is the canonical test framework. Add tests beside related coverage in `tests/unit/test_<module>.py`, and name test functions `test_<expected_behavior>()`. Use JSON fixture cases from `tests/fixtures/` when validating suite behavior. Generated run logs may be written to `tests/run_logs/`; do not make tests depend on timestamped log filenames.

## Commit & Pull Request Guidelines
No Git commit history is present in this checkout, so use conventional, imperative commit subjects such as `Add retrieval verifier tests` or `Fix policy ambiguity handling`. Pull requests should include a short behavior summary, tests run, linked spec task or issue when relevant, and any generated acceptance-suite results.

## Agent-Specific Instructions
Preserve the specs in `specs/imperva-cwaf-rule-agent/` as the source of truth. When changing behavior, update code, tests, and task/spec documentation together so the harness remains auditable.
