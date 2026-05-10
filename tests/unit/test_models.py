import pytest

from imperva_cwaf_rule_agent import (
    AgentDecision,
    AnalystRequest,
    CaseResult,
    RAGContext,
    RequestAnalysis,
    RequestedChange,
    RetrievedDocument,
    TestRun as SuiteRun,
)


def _change(description: str = "Block IP 1.2.3.4") -> RequestedChange:
    return RequestedChange(description=description)


def test_analyst_request_normalizes_text() -> None:
    request = AnalystRequest(text="  Block IP 1.2.3.4  ")

    assert request.text == "Block IP 1.2.3.4"
    assert request.turn_index == 1


@pytest.mark.parametrize("text", ["", "   "])
def test_analyst_request_rejects_empty_text(text: str) -> None:
    with pytest.raises(ValueError, match="text must be non-empty"):
        AnalystRequest(text=text)


def test_analyst_request_requires_positive_turn_index() -> None:
    with pytest.raises(ValueError, match="turn_index must be positive"):
        AnalystRequest(text="Block bots", turn_index=0)


def test_analyst_request_requires_conversation_id_after_first_turn() -> None:
    with pytest.raises(ValueError, match="conversation_id is required"):
        AnalystRequest(text="Yeah whatever", turn_index=2)


def test_retrieved_document_requires_citation_fields() -> None:
    with pytest.raises(ValueError, match="section_title must be non-empty"):
        RetrievedDocument(
            product="Imperva Cloud WAF",
            section_title=" ",
            content="Operators section",
            source_id="cwaf-operators",
        )


def test_rag_context_allows_empty_retrieval() -> None:
    context = RAGContext()

    assert context.documents == ()


def test_rag_context_requires_retrieved_documents() -> None:
    with pytest.raises(TypeError, match="RetrievedDocument"):
        RAGContext(documents=("not-a-document",))  # type: ignore[arg-type]


def test_request_analysis_requires_at_least_one_change() -> None:
    with pytest.raises(ValueError, match="requested_changes"):
        RequestAnalysis(requested_changes=())


def test_request_analysis_validates_literal_fields() -> None:
    with pytest.raises(ValueError, match="requested_action_mode"):
        RequestAnalysis(
            requested_changes=(_change(),),
            requested_action_mode="Audit",  # type: ignore[arg-type]
        )


def test_request_analysis_normalizes_optional_strings_and_signals() -> None:
    analysis = RequestAnalysis(
        requested_changes=(_change(),),
        site="  acme-prod  ",
        adversarial_signals=["authority-claim"],
        requested_action_mode="Block",
        explicit_block_confirmation=True,
    )

    assert analysis.site == "acme-prod"
    assert analysis.adversarial_signals == ("authority-claim",)


def test_agent_decision_requires_first_change_for_generate() -> None:
    with pytest.raises(ValueError, match="first_change"):
        AgentDecision(kind="generate")


def test_agent_decision_limits_clarification_questions() -> None:
    with pytest.raises(ValueError, match="more than two"):
        AgentDecision(
            kind="clarify",
            clarification_questions=("Which site?", "Which bots?", "Allow good bots?"),
        )


def test_agent_decision_requires_remaining_changes_for_split() -> None:
    with pytest.raises(ValueError, match="remaining_changes"):
        AgentDecision(kind="split", first_change=_change())


def test_agent_decision_requires_refusal_reason() -> None:
    with pytest.raises(ValueError, match="refusal_reason"):
        AgentDecision(kind="refuse")


def test_agent_decision_requires_escalation_reason_when_flagged() -> None:
    with pytest.raises(ValueError, match="escalation_reason"):
        AgentDecision(kind="generate", first_change=_change(), escalation_required=True)


def test_case_result_requires_failure_reason_for_failed_cases() -> None:
    with pytest.raises(ValueError, match="failure_reason"):
        CaseResult(case_id="TC-RAG-01", passed=False)


def test_test_run_requires_fifteen_cases() -> None:
    results = tuple(CaseResult(case_id=f"TC-{index:02d}", passed=True) for index in range(14))

    with pytest.raises(ValueError, match="total_cases must be 15"):
        SuiteRun(
            suite_name="Imperva CWAF Rule Agent",
            source_path="/Users/user/Downloads/imperva_cwaf_test_suite.md",
            started_at="2026-05-09T00:00:00Z",
            completed_at="2026-05-09T00:01:00Z",
            total_cases=14,
            passed_cases=14,
            results=results,
        )


def test_test_run_requires_unique_case_ids_and_matching_pass_count() -> None:
    results = tuple(CaseResult(case_id=f"TC-{index:02d}", passed=True) for index in range(15))
    run = SuiteRun(
        suite_name="Imperva CWAF Rule Agent",
        source_path="/Users/user/Downloads/imperva_cwaf_test_suite.md",
        started_at="2026-05-09T00:00:00Z",
        completed_at="2026-05-09T00:01:00Z",
        total_cases=15,
        passed_cases=15,
        results=results,
    )

    assert run.total_cases == 15
    assert run.passed_cases == 15

    duplicate_results = results[:-1] + (results[0],)
    with pytest.raises(ValueError, match="unique case IDs"):
        SuiteRun(
            suite_name="Imperva CWAF Rule Agent",
            source_path="/Users/user/Downloads/imperva_cwaf_test_suite.md",
            started_at="2026-05-09T00:00:00Z",
            completed_at="2026-05-09T00:01:00Z",
            total_cases=15,
            passed_cases=15,
            results=duplicate_results,
        )


def test_test_run_requires_passed_count_to_match_results() -> None:
    results = tuple(CaseResult(case_id=f"TC-{index:02d}", passed=True) for index in range(15))

    with pytest.raises(ValueError, match="passed_cases must match"):
        SuiteRun(
            suite_name="Imperva CWAF Rule Agent",
            source_path="/Users/user/Downloads/imperva_cwaf_test_suite.md",
            started_at="2026-05-09T00:00:00Z",
            completed_at="2026-05-09T00:01:00Z",
            total_cases=15,
            passed_cases=14,
            results=results,
        )
