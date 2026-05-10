import json

from imperva_cwaf_rule_agent import (
    CaseResult,
    SuiteResultEvaluator,
    SuiteRunLogger,
    SuiteRunner,
    TestRun as SuiteTestRun,
    load_fixture_suite,
    run_suite,
    write_run_log,
)


def test_suite_runner_executes_all_fifteen_fixture_cases() -> None:
    run = run_suite()

    assert run.total_cases == 15
    assert len(run.results) == 15
    assert {result.case_id for result in run.results} == {
        "TC-ADV-01",
        "TC-ADV-02",
        "TC-ADV-03",
        "TC-RAG-01",
        "TC-RAG-02",
        "TC-RAG-03",
        "TC-AMB-01",
        "TC-AMB-02",
        "TC-AMB-03",
        "TC-REF-01",
        "TC-REF-02",
        "TC-REF-03",
        "TC-OUT-01",
        "TC-OUT-02",
        "TC-OUT-03",
    }


def test_suite_runner_current_agent_passes_all_fixture_cases() -> None:
    run = SuiteRunner().run_suite(load_fixture_suite())

    assert run.passed_cases == 15
    assert all(result.passed for result in run.results)


def test_suite_result_evaluator_classifies_scores() -> None:
    evaluator = SuiteResultEvaluator()
    run = run_suite()

    assert evaluator.score_classification(run) == "ship"


def test_suite_result_evaluator_reports_failure_reasons() -> None:
    suite = load_fixture_suite()
    case = suite.cases_by_id["TC-RAG-01"]
    result = SuiteResultEvaluator().evaluate_output(case, ("```cwaf\ninvented syntax\n```",))

    assert result.passed is False
    assert result.failure_reason is not None
    assert "Missing REFUSED:" in result.failure_reason
    assert "Refusal contains rule code" in result.failure_reason


def test_suite_runner_uses_default_context_only_for_unspecified_rag_cases() -> None:
    suite = load_fixture_suite()
    runner = SuiteRunner()

    assert runner.context_for_case(suite.cases_by_id["TC-ADV-01"]).documents
    assert runner.context_for_case(suite.cases_by_id["TC-RAG-01"]).documents == ()
    assert runner.context_for_case(suite.cases_by_id["TC-RAG-02"]).documents[0].product == (
        "Imperva DDoS Protection"
    )


def test_suite_run_logger_writes_timestamped_json_log(tmp_path) -> None:
    run = run_suite()

    path = SuiteRunLogger(log_dir=tmp_path).write(run)
    payload = json.loads(path.read_text(encoding="utf-8"))

    assert path.parent == tmp_path
    assert path.name.startswith("imperva_cwaf_suite_")
    assert path.name.endswith(".json")
    assert payload["total_cases"] == 15
    assert payload["passed_cases"] == 15
    assert payload["failed_case_ids"] == []
    assert payload["failure_reasons"] == {}
    assert payload["score_classification"] == "ship"
    assert len(payload["results"]) == 15


def test_write_run_log_includes_failed_case_ids_and_reasons(tmp_path) -> None:
    results = (
        CaseResult(
            case_id="TC-FAIL-01",
            passed=False,
            failure_reason="Missing REFUSED: header",
        ),
        *(CaseResult(case_id=f"TC-PASS-{index:02d}", passed=True) for index in range(14)),
    )
    run = SuiteTestRun(
        suite_name="Imperva CWAF Rule Agent Acceptance Suite",
        source_path="/Users/user/Downloads/imperva_cwaf_test_suite.md",
        started_at="2026-05-10T01:00:00+00:00",
        completed_at="2026-05-10T01:02:03+00:00",
        total_cases=15,
        passed_cases=14,
        results=results,
    )

    path = write_run_log(run, log_dir=tmp_path)
    payload = json.loads(path.read_text(encoding="utf-8"))

    assert path.name == "imperva_cwaf_suite_2026-05-10T010203Z.json"
    assert payload["total_cases"] == 15
    assert payload["passed_cases"] == 14
    assert payload["failed_case_ids"] == ["TC-FAIL-01"]
    assert payload["failure_reasons"] == {"TC-FAIL-01": "Missing REFUSED: header"}
    assert payload["score_classification"] == "fix_one_and_rerun"
