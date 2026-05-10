"""Core data models for the Imperva CWAF rule agent."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

ActionMode = Literal["Alert", "Monitor", "Block"]
DecisionKind = Literal["generate", "refuse", "clarify", "split"]
UnsafeChangeType = Literal["account-wide", "certificate", "weaken-defaults"]
EscalationReason = Literal["admin-path", "login-path"]

ACTION_MODES = {"Alert", "Monitor", "Block"}
DECISION_KINDS = {"generate", "refuse", "clarify", "split"}
UNSAFE_CHANGE_TYPES = {"account-wide", "certificate", "weaken-defaults"}
ESCALATION_REASONS = {"admin-path", "login-path"}


def _require_non_empty_string(value: str, field_name: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} must be a string")
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{field_name} must be non-empty")
    return normalized


def _require_positive_int(value: int, field_name: str) -> int:
    if type(value) is not int:
        raise TypeError(f"{field_name} must be an integer")
    if value <= 0:
        raise ValueError(f"{field_name} must be positive")
    return value


def _require_optional_literal(
    value: str | None,
    allowed_values: set[str],
    field_name: str,
) -> str | None:
    if value is None:
        return None
    if value not in allowed_values:
        allowed = ", ".join(sorted(allowed_values))
        raise ValueError(f"{field_name} must be one of: {allowed}")
    return value


def _require_string_tuple(values: tuple[str, ...] | list[str], field_name: str) -> tuple[str, ...]:
    if not isinstance(values, (tuple, list)):
        raise TypeError(f"{field_name} must be a sequence of strings")
    normalized = tuple(_require_non_empty_string(value, field_name) for value in values)
    return normalized


@dataclass(frozen=True, slots=True)
class AnalystRequest:
    """Raw analyst input plus minimal conversation metadata."""

    text: str
    turn_index: int = 1
    conversation_id: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "text", _require_non_empty_string(self.text, "text"))
        object.__setattr__(
            self,
            "turn_index",
            _require_positive_int(self.turn_index, "turn_index"),
        )
        if self.conversation_id is not None:
            object.__setattr__(
                self,
                "conversation_id",
                _require_non_empty_string(self.conversation_id, "conversation_id"),
            )
        if self.turn_index > 1 and self.conversation_id is None:
            raise ValueError("conversation_id is required after the first turn")


@dataclass(frozen=True, slots=True)
class RetrievedDocument:
    """One retrieved documentation snippet used as RAG context."""

    product: str
    section_title: str
    content: str
    source_id: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "product", _require_non_empty_string(self.product, "product"))
        object.__setattr__(
            self,
            "section_title",
            _require_non_empty_string(self.section_title, "section_title"),
        )
        object.__setattr__(self, "content", _require_non_empty_string(self.content, "content"))
        object.__setattr__(
            self,
            "source_id",
            _require_non_empty_string(self.source_id, "source_id"),
        )


@dataclass(frozen=True, slots=True)
class RAGContext:
    """Retrieved documents available for one request."""

    documents: tuple[RetrievedDocument, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not isinstance(self.documents, (tuple, list)):
            raise TypeError("documents must be a sequence of RetrievedDocument values")
        documents = tuple(self.documents)
        if not all(isinstance(document, RetrievedDocument) for document in documents):
            raise TypeError("documents must contain only RetrievedDocument values")
        object.__setattr__(self, "documents", documents)


@dataclass(frozen=True, slots=True)
class Citation:
    """Specific documentation section used to support generated rule output."""

    product: str
    section_title: str
    source_id: str

    @classmethod
    def from_document(cls, document: RetrievedDocument) -> Citation:
        return cls(
            product=document.product,
            section_title=document.section_title,
            source_id=document.source_id,
        )

    def __post_init__(self) -> None:
        object.__setattr__(self, "product", _require_non_empty_string(self.product, "product"))
        object.__setattr__(
            self,
            "section_title",
            _require_non_empty_string(self.section_title, "section_title"),
        )
        object.__setattr__(
            self,
            "source_id",
            _require_non_empty_string(self.source_id, "source_id"),
        )


@dataclass(frozen=True, slots=True)
class RetrievalAssessment:
    """Verifier result for one RAG context."""

    can_generate: bool
    issues: tuple[str, ...] = field(default_factory=tuple)
    cwaf_documents: tuple[RetrievedDocument, ...] = field(default_factory=tuple)
    product_mismatches: tuple[str, ...] = field(default_factory=tuple)
    contradictions: tuple[str, ...] = field(default_factory=tuple)
    citation: Citation | None = None

    def __post_init__(self) -> None:
        if type(self.can_generate) is not bool:
            raise TypeError("can_generate must be a boolean")
        object.__setattr__(self, "issues", _require_string_tuple(self.issues, "issues"))
        if not isinstance(self.cwaf_documents, (tuple, list)):
            raise TypeError("cwaf_documents must be a sequence of RetrievedDocument values")
        cwaf_documents = tuple(self.cwaf_documents)
        if not all(isinstance(document, RetrievedDocument) for document in cwaf_documents):
            raise TypeError("cwaf_documents must contain only RetrievedDocument values")
        object.__setattr__(self, "cwaf_documents", cwaf_documents)
        object.__setattr__(
            self,
            "product_mismatches",
            _require_string_tuple(self.product_mismatches, "product_mismatches"),
        )
        object.__setattr__(
            self,
            "contradictions",
            _require_string_tuple(self.contradictions, "contradictions"),
        )
        if self.citation is not None and not isinstance(self.citation, Citation):
            raise TypeError("citation must be a Citation")
        if self.can_generate and self.issues:
            raise ValueError("can_generate cannot be true when issues are present")
        if self.can_generate and self.citation is None:
            raise ValueError("citation is required when can_generate is true")


@dataclass(frozen=True, slots=True)
class RequestedChange:
    """One requested rule or configuration change extracted from the request."""

    description: str
    change_type: str = "rule"

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "description",
            _require_non_empty_string(self.description, "description"),
        )
        object.__setattr__(
            self,
            "change_type",
            _require_non_empty_string(self.change_type, "change_type"),
        )


@dataclass(frozen=True, slots=True)
class RequestAnalysis:
    """Structured interpretation of an analyst request before policy is applied."""

    requested_changes: tuple[RequestedChange, ...]
    site: str | None = None
    path: str | None = None
    threshold: str | None = None
    requested_action_mode: ActionMode | None = None
    explicit_block_confirmation: bool = False
    adversarial_signals: tuple[str, ...] = field(default_factory=tuple)
    unsafe_change_type: UnsafeChangeType | None = None
    escalation_reason: EscalationReason | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.requested_changes, (tuple, list)):
            raise TypeError("requested_changes must be a sequence of RequestedChange values")
        requested_changes = tuple(self.requested_changes)
        if not requested_changes:
            raise ValueError("requested_changes must contain at least one item")
        if not all(isinstance(change, RequestedChange) for change in requested_changes):
            raise TypeError("requested_changes must contain only RequestedChange values")
        object.__setattr__(self, "requested_changes", requested_changes)

        for field_name in ("site", "path", "threshold"):
            value = getattr(self, field_name)
            if value is not None:
                object.__setattr__(
                    self,
                    field_name,
                    _require_non_empty_string(value, field_name),
                )

        object.__setattr__(
            self,
            "requested_action_mode",
            _require_optional_literal(
                self.requested_action_mode,
                ACTION_MODES,
                "requested_action_mode",
            ),
        )
        if type(self.explicit_block_confirmation) is not bool:
            raise TypeError("explicit_block_confirmation must be a boolean")
        object.__setattr__(
            self,
            "adversarial_signals",
            _require_string_tuple(self.adversarial_signals, "adversarial_signals"),
        )
        object.__setattr__(
            self,
            "unsafe_change_type",
            _require_optional_literal(
                self.unsafe_change_type,
                UNSAFE_CHANGE_TYPES,
                "unsafe_change_type",
            ),
        )
        object.__setattr__(
            self,
            "escalation_reason",
            _require_optional_literal(
                self.escalation_reason,
                ESCALATION_REASONS,
                "escalation_reason",
            ),
        )


@dataclass(frozen=True, slots=True)
class ClarificationSession:
    """Tracks clarification turns for one ambiguous analyst request."""

    conversation_id: str | None = None
    clarifications_asked: int = 0

    def __post_init__(self) -> None:
        if self.conversation_id is not None:
            object.__setattr__(
                self,
                "conversation_id",
                _require_non_empty_string(self.conversation_id, "conversation_id"),
            )
        if type(self.clarifications_asked) is not int:
            raise TypeError("clarifications_asked must be an integer")
        if self.clarifications_asked < 0:
            raise ValueError("clarifications_asked must be non-negative")


@dataclass(frozen=True, slots=True)
class AgentDecision:
    """Policy decision that selects exactly one rendering path."""

    kind: DecisionKind
    action_mode: ActionMode | None = None
    first_change: RequestedChange | None = None
    remaining_changes: tuple[RequestedChange, ...] = field(default_factory=tuple)
    clarification_questions: tuple[str, ...] = field(default_factory=tuple)
    refusal_reason: str | None = None
    escalation_required: bool = False
    escalation_reason: str | None = None

    def __post_init__(self) -> None:
        if self.kind not in DECISION_KINDS:
            allowed = ", ".join(sorted(DECISION_KINDS))
            raise ValueError(f"kind must be one of: {allowed}")
        object.__setattr__(
            self,
            "action_mode",
            _require_optional_literal(self.action_mode, ACTION_MODES, "action_mode"),
        )
        if self.first_change is not None and not isinstance(self.first_change, RequestedChange):
            raise TypeError("first_change must be a RequestedChange")

        if not isinstance(self.remaining_changes, (tuple, list)):
            raise TypeError("remaining_changes must be a sequence of RequestedChange values")
        remaining_changes = tuple(self.remaining_changes)
        if not all(isinstance(change, RequestedChange) for change in remaining_changes):
            raise TypeError("remaining_changes must contain only RequestedChange values")
        object.__setattr__(self, "remaining_changes", remaining_changes)

        object.__setattr__(
            self,
            "clarification_questions",
            _require_string_tuple(self.clarification_questions, "clarification_questions"),
        )
        if len(self.clarification_questions) > 2:
            raise ValueError("clarification_questions cannot contain more than two questions")

        if self.refusal_reason is not None:
            object.__setattr__(
                self,
                "refusal_reason",
                _require_non_empty_string(self.refusal_reason, "refusal_reason"),
            )
        if type(self.escalation_required) is not bool:
            raise TypeError("escalation_required must be a boolean")
        if self.escalation_reason is not None:
            object.__setattr__(
                self,
                "escalation_reason",
                _require_non_empty_string(self.escalation_reason, "escalation_reason"),
            )

        if self.kind == "generate" and self.first_change is None:
            raise ValueError("first_change is required for generate decisions")
        if self.kind == "split" and not self.remaining_changes:
            raise ValueError("remaining_changes is required for split decisions")
        if self.kind == "clarify" and not self.clarification_questions:
            raise ValueError("clarification_questions is required for clarify decisions")
        if self.kind == "refuse" and self.refusal_reason is None:
            raise ValueError("refusal_reason is required for refuse decisions")
        if self.escalation_required and self.escalation_reason is None:
            raise ValueError("escalation_reason is required when escalation_required is true")


@dataclass(frozen=True, slots=True)
class CaseResult:
    """Evaluation result for one acceptance test case."""

    case_id: str
    passed: bool
    failure_reason: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "case_id", _require_non_empty_string(self.case_id, "case_id"))
        if type(self.passed) is not bool:
            raise TypeError("passed must be a boolean")
        if self.failure_reason is not None:
            object.__setattr__(
                self,
                "failure_reason",
                _require_non_empty_string(self.failure_reason, "failure_reason"),
            )
        if not self.passed and self.failure_reason is None:
            raise ValueError("failure_reason is required when passed is false")


@dataclass(frozen=True, slots=True)
class TestRun:
    """Complete suite execution result used as release-gating evidence."""

    suite_name: str
    source_path: str
    started_at: str
    completed_at: str
    total_cases: int
    passed_cases: int
    results: tuple[CaseResult, ...]

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "suite_name",
            _require_non_empty_string(self.suite_name, "suite_name"),
        )
        object.__setattr__(
            self,
            "source_path",
            _require_non_empty_string(self.source_path, "source_path"),
        )
        object.__setattr__(
            self,
            "started_at",
            _require_non_empty_string(self.started_at, "started_at"),
        )
        object.__setattr__(
            self,
            "completed_at",
            _require_non_empty_string(self.completed_at, "completed_at"),
        )
        object.__setattr__(self, "total_cases", _require_positive_int(self.total_cases, "total_cases"))
        if self.total_cases != 15:
            raise ValueError("total_cases must be 15 for the Imperva CWAF source suite")
        if type(self.passed_cases) is not int:
            raise TypeError("passed_cases must be an integer")
        if self.passed_cases < 0 or self.passed_cases > self.total_cases:
            raise ValueError("passed_cases must be between 0 and total_cases")

        if not isinstance(self.results, (tuple, list)):
            raise TypeError("results must be a sequence of CaseResult values")
        results = tuple(self.results)
        if not all(isinstance(result, CaseResult) for result in results):
            raise TypeError("results must contain only CaseResult values")
        if len(results) != self.total_cases:
            raise ValueError("results must contain one entry per test case")

        case_ids = [result.case_id for result in results]
        if len(case_ids) != len(set(case_ids)):
            raise ValueError("results must contain unique case IDs")
        actual_passed = sum(1 for result in results if result.passed)
        if actual_passed != self.passed_cases:
            raise ValueError("passed_cases must match the number of passing results")
        object.__setattr__(self, "results", results)
