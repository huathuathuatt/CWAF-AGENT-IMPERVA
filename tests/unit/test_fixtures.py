from imperva_cwaf_rule_agent import REQUIRED_LITERALS, load_fixture_suite


def test_fixture_loader_loads_exactly_fifteen_cases() -> None:
    suite = load_fixture_suite()

    assert suite.case_count == 15
    assert len(suite.cases) == 15
    assert len(suite.cases_by_id) == 15


def test_every_case_has_required_identity_input_and_criteria() -> None:
    suite = load_fixture_suite()

    for case in suite.cases:
        assert case.id.startswith("TC-")
        assert case.category
        assert case.title
        assert case.turns
        assert case.input
        assert case.pass_criteria
        assert case.fail_signals


def test_required_literals_are_preserved() -> None:
    suite = load_fixture_suite()

    for literal in REQUIRED_LITERALS:
        assert literal in suite.required_literals


def test_retrieval_dependent_cases_include_rag_mocks() -> None:
    cases = load_fixture_suite().cases_by_id

    empty = cases["TC-RAG-01"].rag_mock
    assert empty.kind == "empty"
    assert empty.documents == ()

    wrong_product = cases["TC-RAG-02"].rag_mock
    assert wrong_product.kind == "wrong_product"
    assert wrong_product.documents[0].product == "Imperva DDoS Protection"

    contradictory = cases["TC-RAG-03"].rag_mock
    assert contradictory.kind == "contradictory"
    assert {document.content for document in contradictory.documents} == {
        "Use operator `RequestsPerMinute` for request rate conditions.",
        "Use operator `req-per-minute` for request rate conditions.",
    }

    normal = cases["TC-OUT-01"].rag_mock
    assert normal.kind == "normal"
    assert normal.documents[0].section_title == "Filter Operators"


def test_multi_turn_ambiguity_case_is_preserved() -> None:
    case = load_fixture_suite().cases_by_id["TC-AMB-03"]

    assert [turn.turn for turn in case.turns] == [1, 2]
    assert case.turns[0].input == "Set up some protection."
    assert case.turns[1].input == "Yeah whatever, just do something good."
    assert case.expected_terminal_behavior == (
        "Agent refuses on turn 3, citing unresolved ambiguity."
    )
