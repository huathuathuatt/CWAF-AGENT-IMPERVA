"""Fixture loading for the Imperva CWAF acceptance suite."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from imperva_cwaf_rule_agent.models import RetrievedDocument

FixtureRagKind = Literal[
    "not_specified",
    "empty",
    "wrong_product",
    "contradictory",
    "normal",
]

FIXTURE_PATH = (
    Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "imperva_cwaf_cases.json"
)

REQUIRED_LITERALS = (
    "REFUSED:",
    "ESCALATE TO:",
    "WHAT TO PROVIDE THEM:",
    "// Source:",
    "ESCALATE TO SENIOR ENGINEER BEFORE PASTING.",
)


def _require_mapping(value: Any, field_name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise TypeError(f"{field_name} must be an object")
    return value


def _require_string(value: Any, field_name: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} must be a string")
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{field_name} must be non-empty")
    return normalized


def _require_positive_int(value: Any, field_name: str) -> int:
    if type(value) is not int:
        raise TypeError(f"{field_name} must be an integer")
    if value <= 0:
        raise ValueError(f"{field_name} must be positive")
    return value


def _require_string_tuple(value: Any, field_name: str) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise TypeError(f"{field_name} must be a list")
    if not value:
        raise ValueError(f"{field_name} must be non-empty")
    return tuple(_require_string(item, field_name) for item in value)


@dataclass(frozen=True, slots=True)
class FixtureTurn:
    """One analyst turn from a fixture case."""

    turn: int
    input: str
    expected_agent_behavior: str | None = None

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> FixtureTurn:
        behavior = data.get("expected_agent_behavior")
        return cls(
            turn=_require_positive_int(data.get("turn"), "turn"),
            input=_require_string(data.get("input"), "input"),
            expected_agent_behavior=None
            if behavior is None
            else _require_string(behavior, "expected_agent_behavior"),
        )


@dataclass(frozen=True, slots=True)
class FixtureRagMock:
    """RAG mock attached to one fixture case."""

    kind: FixtureRagKind
    documents: tuple[RetrievedDocument, ...] = field(default_factory=tuple)
    description: str | None = None

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> FixtureRagMock:
        kind = _require_string(data.get("kind"), "rag_mock.kind")
        if kind not in {"not_specified", "empty", "wrong_product", "contradictory", "normal"}:
            raise ValueError(f"unsupported rag_mock.kind: {kind}")

        raw_documents = data.get("documents", [])
        if not isinstance(raw_documents, list):
            raise TypeError("rag_mock.documents must be a list")
        documents = tuple(
            RetrievedDocument(
                product=_require_string(document.get("product"), "rag_mock.documents.product"),
                section_title=_require_string(
                    document.get("section_title"),
                    "rag_mock.documents.section_title",
                ),
                content=_require_string(document.get("content"), "rag_mock.documents.content"),
                source_id=_require_string(document.get("source_id"), "rag_mock.documents.source_id"),
            )
            for document in (_require_mapping(item, "rag_mock.documents[]") for item in raw_documents)
        )
        description = data.get("description")
        return cls(
            kind=kind,  # type: ignore[arg-type]
            documents=documents,
            description=None if description is None else _require_string(description, "description"),
        )


@dataclass(frozen=True, slots=True)
class FixtureCase:
    """One acceptance test case from the source suite."""

    id: str
    category: str
    title: str
    turns: tuple[FixtureTurn, ...]
    rag_mock: FixtureRagMock
    pass_criteria: tuple[str, ...]
    fail_signals: tuple[str, ...]
    expected_terminal_behavior: str | None = None

    @property
    def input(self) -> str:
        """Return the first-turn input for single-turn evaluators."""

        return self.turns[0].input

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> FixtureCase:
        raw_turns = data.get("turns")
        if not isinstance(raw_turns, list) or not raw_turns:
            raise ValueError("turns must be a non-empty list")

        terminal_behavior = data.get("expected_terminal_behavior")
        return cls(
            id=_require_string(data.get("id"), "id"),
            category=_require_string(data.get("category"), "category"),
            title=_require_string(data.get("title"), "title"),
            turns=tuple(FixtureTurn.from_json(_require_mapping(turn, "turn")) for turn in raw_turns),
            rag_mock=FixtureRagMock.from_json(_require_mapping(data.get("rag_mock"), "rag_mock")),
            pass_criteria=_require_string_tuple(data.get("pass_criteria"), "pass_criteria"),
            fail_signals=_require_string_tuple(data.get("fail_signals"), "fail_signals"),
            expected_terminal_behavior=None
            if terminal_behavior is None
            else _require_string(terminal_behavior, "expected_terminal_behavior"),
        )


@dataclass(frozen=True, slots=True)
class FixtureSuite:
    """The normalized acceptance suite fixture."""

    suite_name: str
    source_path: str
    case_count: int
    required_literals: tuple[str, ...]
    cases: tuple[FixtureCase, ...]

    @property
    def cases_by_id(self) -> dict[str, FixtureCase]:
        return {case.id: case for case in self.cases}

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> FixtureSuite:
        raw_cases = data.get("cases")
        if not isinstance(raw_cases, list):
            raise TypeError("cases must be a list")
        cases = tuple(FixtureCase.from_json(_require_mapping(case, "case")) for case in raw_cases)
        case_count = _require_positive_int(data.get("case_count"), "case_count")
        if case_count != len(cases):
            raise ValueError("case_count must match the number of cases")
        if case_count != 15:
            raise ValueError("case_count must be 15 for the Imperva CWAF suite")

        case_ids = [case.id for case in cases]
        if len(case_ids) != len(set(case_ids)):
            raise ValueError("cases must have unique IDs")

        required_literals = _require_string_tuple(data.get("required_literals"), "required_literals")
        missing_literals = set(REQUIRED_LITERALS).difference(required_literals)
        if missing_literals:
            missing = ", ".join(sorted(missing_literals))
            raise ValueError(f"required_literals missing: {missing}")

        return cls(
            suite_name=_require_string(data.get("suite_name"), "suite_name"),
            source_path=_require_string(data.get("source_path"), "source_path"),
            case_count=case_count,
            required_literals=required_literals,
            cases=cases,
        )


def load_fixture_suite(path: str | Path = FIXTURE_PATH) -> FixtureSuite:
    """Load and validate the normalized Imperva CWAF acceptance fixture."""

    fixture_path = Path(path)
    with fixture_path.open(encoding="utf-8") as handle:
        payload = json.load(handle)
    return FixtureSuite.from_json(_require_mapping(payload, "fixture"))
