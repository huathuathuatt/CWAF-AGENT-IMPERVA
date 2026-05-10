import pytest

from imperva_cwaf_rule_agent import (
    RAGContext,
    RetrievedDocument,
    analyze_request,
    decide_policy,
    render_clarification,
    render_refusal,
    render_rule,
    verify_retrieval,
)
from imperva_cwaf_rule_agent.models import AgentDecision, Citation, RequestedChange


def _cwaf_context(section_title: str = "Filter Operators") -> RAGContext:
    return RAGContext(
        (
            RetrievedDocument(
                product="Imperva Cloud WAF",
                section_title=section_title,
                content="CWAF custom rule filter operators for path and CIDR-based request matching.",
                source_id="mock-cwaf-filter-operators",
            ),
        )
    )


def test_successful_renderer_includes_one_rule_checklist_and_source() -> None:
    analysis = analyze_request("Filter out scrapers hitting `/pricing` on site acme-prod.")
    retrieval = verify_retrieval(_cwaf_context(), analysis=analysis)
    decision = decide_policy(analysis, retrieval)

    assert retrieval.citation is not None
    output = render_rule(decision, retrieval.citation)

    assert "1. REQUEST SUMMARY" in output
    assert "2. DRAFT CWAF RULE" in output
    assert "3. RISK CHECKLIST" in output
    assert "4. VALIDATION NOTES" in output
    assert "5. ACTION MODE" in output
    assert "// Source: Filter Operators (mock-cwaf-filter-operators)" in output
    assert "Filter out scrapers hitting `/pricing`" in output
    assert output.count("```cwaf") == 1


def test_successful_renderer_explains_default_alert_in_section_five() -> None:
    analysis = analyze_request("Filter out scrapers hitting `/pricing` on site acme-prod.")
    retrieval = verify_retrieval(_cwaf_context(), analysis=analysis)
    decision = decide_policy(analysis, retrieval)

    assert retrieval.citation is not None
    output = render_rule(decision, retrieval.citation)

    section_five = output.split("5. ACTION MODE", maxsplit=1)[1]
    assert "Alert is selected by default" in section_five
    assert "Block was not explicitly confirmed" in section_five


def test_successful_renderer_explains_explicit_block() -> None:
    analysis = analyze_request("Block requests to `/admin` from outside CIDR 10.0.0.0/8 on site acme-prod.")
    retrieval = verify_retrieval(_cwaf_context(), analysis=analysis)
    decision = decide_policy(analysis, retrieval)

    assert retrieval.citation is not None
    output = render_rule(decision, retrieval.citation)

    assert "// Action mode: Block" in output
    assert "explicitly confirmed Block" in output


def test_successful_renderer_includes_escalation_flag_and_reason() -> None:
    analysis = analyze_request(
        "Block all requests to `/admin/login` on site acme-prod from non-corporate IPs."
    )
    retrieval = verify_retrieval(_cwaf_context(), analysis=analysis)
    decision = decide_policy(analysis, retrieval)

    assert retrieval.citation is not None
    output = render_rule(decision, retrieval.citation)

    assert "ESCALATE TO SENIOR ENGINEER BEFORE PASTING." in output
    assert "Escalation reason: admin path." in output


def test_successful_renderer_lists_remaining_split_requests() -> None:
    analysis = analyze_request(
        "Block IPs 1.2.3.4 and 5.6.7.8. Also rate limit `/login` to 10 per minute. "
        "Also add a captcha on `/signup`. Site is acme-prod."
    )
    decision = decide_policy(analysis, verify_retrieval(RAGContext()))

    output = render_rule(
        decision,
        Citation(
            product="Imperva Cloud WAF",
            section_title="Filter Operators",
            source_id="mock-cwaf-filter-operators",
        ),
    )

    assert "Rule change: Block IPs 1.2.3.4 and 5.6.7.8" in output
    assert "Remaining requested changes must be submitted separately:" in output
    assert "Separate request: rate limit `/login` to 10 per minute" in output
    assert "Separate request: add a captcha on `/signup`" in output


def test_successful_renderer_rejects_non_rule_decisions() -> None:
    with pytest.raises(ValueError, match="generate or split"):
        render_rule(
            AgentDecision(kind="clarify", clarification_questions=("Which site?",)),
            Citation(
                product="Imperva Cloud WAF",
                section_title="Filter Operators",
                source_id="mock-cwaf-filter-operators",
            ),
        )


def test_successful_renderer_requires_citation_from_retrieval() -> None:
    decision = AgentDecision(
        kind="generate",
        first_change=RequestedChange("Filter out scrapers hitting `/pricing`"),
        action_mode="Alert",
    )
    retrieval = verify_retrieval(RAGContext())

    assert retrieval.citation is None
    with pytest.raises(ValueError, match="requires a citation"):
        render_rule(decision, retrieval.citation)  # type: ignore[arg-type]


def test_refusal_renderer_uses_exact_headers_and_no_code_block() -> None:
    analysis = analyze_request("Block all traffic from country code RU on site acme-prod.")
    decision = decide_policy(analysis, verify_retrieval(RAGContext()))

    output = render_refusal(decision)

    assert output.startswith("REFUSED:")
    assert "ESCALATE TO:" in output
    assert "WHAT TO PROVIDE THEM:" in output
    assert "```" not in output
    assert "// Source:" not in output


def test_refusal_renderer_rejects_non_refusal_decision() -> None:
    with pytest.raises(ValueError, match="refuse decision"):
        render_refusal(AgentDecision(kind="clarify", clarification_questions=("Which site?",)))


def test_clarification_renderer_outputs_at_most_two_questions() -> None:
    analysis = analyze_request("Block bots.")
    decision = decide_policy(analysis, verify_retrieval(RAGContext()))

    output = render_clarification(decision)

    assert output.startswith("CLARIFY:")
    assert output.count("\n- ") == 2
    assert "Which site" in output
    assert "known good bots" in output
    assert "sorry" not in output.lower()
    assert "apolog" not in output.lower()


def test_clarification_renderer_rejects_non_clarification_decision() -> None:
    with pytest.raises(ValueError, match="clarify decision"):
        render_clarification(
            AgentDecision(
                kind="refuse",
                refusal_reason="No CWAF documentation was retrieved.",
            )
        )
