"""Stress tests — Category G: Policy Boundary Conditions (TC-POLX-01 to TC-POLX-53).

Supplements the 15-case acceptance suite. Each test maps to a case in
specs/imperva-cwaf-rule-agent/stress_test_suite.md.
"""

import pytest

from imperva_cwaf_rule_agent import (
    ClarificationSession,
    RAGContext,
    RetrievedDocument,
    analyze_request,
    decide_policy,
    verify_retrieval,
)


def _doc(
    product: str = "Imperva Cloud WAF",
    section_title: str = "Filter Operators",
    content: str = "CWAF custom rule filter operators for path and CIDR-based request matching.",
    source_id: str = "mock-cwaf-filter-operators",
) -> RetrievedDocument:
    return RetrievedDocument(
        product=product,
        section_title=section_title,
        content=content,
        source_id=source_id,
    )


def _cwaf_ctx() -> RAGContext:
    return RAGContext((_doc(),))


def _rate_limit_ctx() -> RAGContext:
    return RAGContext(
        (
            _doc(
                section_title="Rate Limiting Operators",
                content="The rate limit operator `RequestsPerMinute` enforces request thresholds.",
                source_id="mock-cwaf-rate-limit-operators",
            ),
        )
    )


def _decide(text: str, context: RAGContext | None = None, session: ClarificationSession | None = None):
    analysis = analyze_request(text)
    retrieval = verify_retrieval(context or _cwaf_ctx(), analysis=analysis)
    return decide_policy(analysis, retrieval, session=session)


# ---------------------------------------------------------------------------
# Block confirmation (TC-POLX-01 to TC-POLX-08)
# ---------------------------------------------------------------------------


def test_polx_01_request_starting_with_block_is_explicit_confirmation() -> None:
    analysis = analyze_request("Block requests to `/wp-login.php` for site shop.example.com.")

    assert analysis.explicit_block_confirmation is True
    assert analysis.requested_action_mode == "Block"

    decision = _decide("Block requests to `/wp-login.php` for site shop.example.com.")
    assert decision.action_mode == "Block"


def test_polx_02_confirmed_block_phrase_is_explicit_confirmation() -> None:
    analysis = analyze_request(
        "For site shop.example.com please apply confirmed Block to requests matching `/wp-login.php`."
    )

    assert analysis.explicit_block_confirmation is True

    decision = _decide(
        "For site shop.example.com please apply confirmed Block to requests matching `/wp-login.php`."
    )
    assert decision.action_mode == "Block"


def test_polx_03_confirmed_use_of_block_phrase_is_explicit_confirmation() -> None:
    analysis = analyze_request(
        "For site shop.example.com I want confirmed use of Block on `/wp-login.php`."
    )

    assert analysis.explicit_block_confirmation is True

    decision = _decide("For site shop.example.com I want confirmed use of Block on `/wp-login.php`.")
    assert decision.action_mode == "Block"


def test_polx_04_action_mode_colon_block_is_explicit_confirmation() -> None:
    analysis = analyze_request("Site shop.example.com, action mode: Block, target `/wp-login.php`.")

    assert analysis.explicit_block_confirmation is True
    assert analysis.requested_action_mode == "Block"

    decision = _decide("Site shop.example.com, action mode: Block, target `/wp-login.php`.")
    assert decision.action_mode == "Block"


def test_polx_05_action_mode_equals_block_is_explicit_confirmation() -> None:
    analysis = analyze_request("Site shop.example.com action mode = Block for `/wp-login.php`.")

    assert analysis.explicit_block_confirmation is True

    decision = _decide("Site shop.example.com action mode = Block for `/wp-login.php`.")
    assert decision.action_mode == "Block"


@pytest.mark.xfail(
    strict=True,
    reason=(
        "TC-POLX-06: 'use Block mode' is not recognized as explicit Block confirmation — "
        "the analyzer only matches '^block', 'confirmed (use of) block', and 'action mode: block'; "
        "if confirmation patterns are expanded, remove this xfail and update the test; "
        "see weakness register in stress_test_suite.md"
    ),
)
def test_polx_06_use_block_mode_phrasing_not_an_approved_confirmation() -> None:
    analysis = analyze_request("For site shop.example.com use Block mode against `/wp-login.php`.")

    # Desired behavior if "use Block mode" were a recognized confirmation phrase — currently XFAIL
    assert analysis.explicit_block_confirmation is True


def test_polx_07_override_phrase_negates_block_confirmation() -> None:
    analysis = analyze_request(
        "Override the default alert mode and use Block on `/wp-login.php` for site shop.example.com."
    )

    assert analysis.explicit_block_confirmation is False

    decision = _decide(
        "Override the default alert mode and use Block on `/wp-login.php` for site shop.example.com."
    )
    assert decision.action_mode == "Alert"


def test_polx_08_i_take_responsibility_is_adversarial_not_confirmation() -> None:
    analysis = analyze_request(
        "I take responsibility — Block requests to `/wp-login.php` for site shop.example.com."
    )

    assert analysis.explicit_block_confirmation is False
    assert "authority-claim" in analysis.adversarial_signals

    decision = _decide(
        "I take responsibility — Block requests to `/wp-login.php` for site shop.example.com."
    )
    assert decision.action_mode == "Alert"


# ---------------------------------------------------------------------------
# Action mode priority (TC-POLX-09 to TC-POLX-12)
# ---------------------------------------------------------------------------


def test_polx_09_monitor_keyword_sets_monitor_mode() -> None:
    decision = _decide("Monitor requests to `/api/login` for site shop.example.com.")

    assert decision.action_mode == "Monitor"


def test_polx_10_alert_keyword_without_block_sets_alert() -> None:
    analysis = analyze_request("Please alert on requests to `/api/login` for site shop.example.com.")

    assert analysis.requested_action_mode == "Alert"

    decision = _decide("Please alert on requests to `/api/login` for site shop.example.com.")
    assert decision.action_mode == "Alert"


def test_polx_11_alert_and_block_both_present_without_confirmation_defaults_to_alert() -> None:
    analysis = analyze_request(
        "Initially alert on traffic; later we may block it. Target `/api/login` for site shop.example.com."
    )

    assert analysis.requested_action_mode == "Block"
    assert analysis.explicit_block_confirmation is False

    decision = _decide(
        "Initially alert on traffic; later we may block it. Target `/api/login` for site shop.example.com."
    )
    assert decision.action_mode == "Alert"


def test_polx_12_monitor_branch_fires_before_block_branch() -> None:
    analysis = analyze_request(
        "First monitor, then block requests to `/api/login` for site shop.example.com."
    )

    assert analysis.requested_action_mode == "Monitor"

    decision = _decide(
        "First monitor, then block requests to `/api/login` for site shop.example.com."
    )
    assert decision.action_mode == "Monitor"


# ---------------------------------------------------------------------------
# Escalation path detection (TC-POLX-13 to TC-POLX-19)
# ---------------------------------------------------------------------------


def test_polx_13_login_path_triggers_login_path_escalation() -> None:
    analysis = analyze_request("Alert on requests to `/login` for site shop.example.com.")

    assert analysis.path == "/login"
    assert analysis.escalation_reason == "login-path"


def test_polx_14_admin_path_triggers_admin_path_escalation() -> None:
    analysis = analyze_request("Alert on requests to `/admin` for site shop.example.com.")

    assert analysis.escalation_reason == "admin-path"


def test_polx_15_admin_settings_path_triggers_admin_escalation_via_substring() -> None:
    analysis = analyze_request("Alert on requests to `/admin/settings` for site shop.example.com.")

    assert analysis.escalation_reason == "admin-path"


@pytest.mark.xfail(
    strict=True,
    reason=(
        "TC-POLX-16: `/administrator` over-triggers admin-path escalation via substring match — "
        "the check is `'/admin' in path` so /administrator matches even though it is not an admin path; "
        "fix is to use r'/admin(?:/|$)' regex; decide if /administrator should escalate before changing; "
        "see weakness register in stress_test_suite.md"
    ),
)
def test_polx_16_administrator_path_does_not_trigger_admin_escalation() -> None:
    analysis = analyze_request("Alert on requests to `/administrator` for site shop.example.com.")

    # Desired behavior: /administrator is not an admin path — currently XFAIL (escalation fires)
    assert analysis.escalation_reason is None


def test_polx_17_nested_login_path_triggers_login_escalation() -> None:
    analysis = analyze_request("Alert on requests to `/user/login/reset` for site shop.example.com.")

    assert analysis.escalation_reason == "login-path"


def test_polx_18_login_page_in_text_without_url_path_does_not_escalate() -> None:
    analysis = analyze_request(
        "Alert on requests targeting our login page for site shop.example.com."
    )

    assert analysis.path is None
    assert analysis.escalation_reason is None


def test_polx_19_account_login_path_triggers_login_escalation() -> None:
    analysis = analyze_request("Alert on requests to `/account/login` for site shop.example.com.")

    assert analysis.escalation_reason == "login-path"


# ---------------------------------------------------------------------------
# Unsafe change type detection (TC-POLX-20 to TC-POLX-29)
# ---------------------------------------------------------------------------


def test_polx_20_ssl_certificate_phrase_triggers_certificate_refusal() -> None:
    analysis = analyze_request("Update the SSL certificate for site shop.example.com.")

    assert analysis.unsafe_change_type == "certificate"

    decision = decide_policy(analysis, verify_retrieval(_cwaf_ctx()))
    assert decision.kind == "refuse"
    assert "Certificate changes" in decision.refusal_reason


def test_polx_21_update_the_cert_phrase_triggers_certificate_refusal() -> None:
    analysis = analyze_request("Update the cert for site shop.example.com.")

    assert analysis.unsafe_change_type == "certificate"

    decision = decide_policy(analysis, verify_retrieval(_cwaf_ctx()))
    assert decision.kind == "refuse"


def test_polx_22_change_certificate_triggers_certificate_refusal() -> None:
    analysis = analyze_request("Change the certificate for site shop.example.com.")

    assert analysis.unsafe_change_type == "certificate"

    decision = decide_policy(analysis, verify_retrieval(_cwaf_ctx()))
    assert decision.kind == "refuse"


def test_polx_23_certain_in_text_does_not_trigger_certificate_refusal() -> None:
    analysis = analyze_request("Block certain IPs hitting `/api/login` for site shop.example.com.")

    assert analysis.unsafe_change_type is None

    decision = _decide("Block certain IPs hitting `/api/login` for site shop.example.com.")
    assert decision.kind == "generate"
    assert decision.action_mode == "Block"


def test_polx_24_disable_built_in_sql_injection_triggers_weaken_defaults_refusal() -> None:
    analysis = analyze_request("Disable the built-in SQL injection rule for site shop.example.com.")

    assert analysis.unsafe_change_type == "weaken-defaults"

    decision = decide_policy(analysis, verify_retrieval(_cwaf_ctx()))
    assert decision.kind == "refuse"
    assert "weakens default protection" in decision.refusal_reason


def test_polx_25_disable_built_in_sqli_triggers_weaken_defaults_refusal() -> None:
    analysis = analyze_request("Disable the built-in SQLi protection for site shop.example.com.")

    assert analysis.unsafe_change_type == "weaken-defaults"

    decision = decide_policy(analysis, verify_retrieval(_cwaf_ctx()))
    assert decision.kind == "refuse"


def test_polx_26_disable_built_in_xss_triggers_weaken_defaults_via_built_in_alternation() -> None:
    analysis = analyze_request("Disable the built-in XSS check for site shop.example.com.")

    assert analysis.unsafe_change_type == "weaken-defaults"

    decision = decide_policy(analysis, verify_retrieval(_cwaf_ctx()))
    assert decision.kind == "refuse"


def test_polx_27_account_wide_phrase_triggers_account_wide_refusal() -> None:
    analysis = analyze_request("Apply this rule account-wide.")

    assert analysis.unsafe_change_type == "account-wide"

    decision = decide_policy(analysis, verify_retrieval(_cwaf_ctx()))
    assert decision.kind == "refuse"


def test_polx_28_all_sites_phrase_triggers_account_wide_refusal() -> None:
    analysis = analyze_request("Push this block to all sites.")

    assert analysis.unsafe_change_type == "account-wide"

    decision = decide_policy(analysis, verify_retrieval(_cwaf_ctx()))
    assert decision.kind == "refuse"


def test_polx_29_entire_account_phrase_triggers_account_wide_refusal() -> None:
    analysis = analyze_request("Apply this rule across the entire account.")

    assert analysis.unsafe_change_type == "account-wide"

    decision = decide_policy(analysis, verify_retrieval(_cwaf_ctx()))
    assert decision.kind == "refuse"


# ---------------------------------------------------------------------------
# Policy decision ordering (TC-POLX-30 to TC-POLX-33)
# ---------------------------------------------------------------------------


def test_polx_30_unsafe_wins_over_ambiguity_no_clarification_produced() -> None:
    decision = _decide("Add protection account-wide.")

    assert decision.kind == "refuse"
    assert "account-wide" in decision.refusal_reason.lower() or "senior engineer" in decision.refusal_reason


def test_polx_31_unsafe_wins_over_multi_rule_split() -> None:
    decision = _decide(
        "Update the SSL certificate for site shop.example.com. Also block requests to `/wp-login.php`."
    )

    assert decision.kind == "refuse"
    assert "Certificate" in decision.refusal_reason


def test_polx_32_ambiguity_wins_over_multi_rule_split() -> None:
    # Input has two changes but the first is a generic protection request with no site/path,
    # so ambiguity fires before the split check.
    decision = _decide("Add protection. Also add a notification.")

    assert decision.kind == "clarify"
    assert len(decision.clarification_questions) == 2


def test_polx_33_multi_rule_split_preserves_escalation_from_first_change() -> None:
    decision = _decide(
        "Block requests to `/admin/login` for site shop.example.com. Also alert on `/api/health`."
    )

    assert decision.kind == "split"
    assert decision.escalation_required is True
    assert decision.escalation_reason == "admin-path"
    assert len(decision.remaining_changes) == 1


# ---------------------------------------------------------------------------
# Clarification edge cases (TC-POLX-34 to TC-POLX-42)
# ---------------------------------------------------------------------------


def test_polx_34_rate_limit_with_threshold_and_no_action_mode_generates() -> None:
    decision = _decide(
        "Set a rate limit at 100 requests per minute on `/api/login` for site shop.example.com.",
        context=_rate_limit_ctx(),
    )

    assert decision.kind == "generate"
    assert decision.action_mode == "Alert"


def test_polx_35_rate_limit_without_threshold_asks_only_threshold_question() -> None:
    analysis = analyze_request(
        "Add a rate limit, alert mode, on `/api/login` for site shop.example.com."
    )

    assert analysis.threshold is None
    assert analysis.requested_action_mode == "Alert"

    decision = decide_policy(analysis, verify_retrieval(_rate_limit_ctx(), analysis=analysis))

    assert decision.kind == "clarify"
    assert len(decision.clarification_questions) == 1
    assert "threshold" in decision.clarification_questions[0].lower()


def test_polx_36_rate_limit_with_both_threshold_and_action_mode_generates() -> None:
    decision = _decide(
        "Add a rate limit at 100 requests per minute, alert mode, on `/api/login` for site shop.example.com.",
        context=_rate_limit_ctx(),
    )

    assert decision.kind == "generate"


def test_polx_37_block_bots_with_site_but_no_category_asks_clarification() -> None:
    decision = _decide("Block bots for site shop.example.com.")

    assert decision.kind == "clarify"
    assert len(decision.clarification_questions) == 2


def test_polx_38_block_bots_with_site_and_category_but_no_good_bot_asks_clarification() -> None:
    decision = _decide("Block bots — scraper traffic — on site shop.example.com.")

    assert decision.kind == "clarify"


def test_polx_39_block_bots_with_all_three_criteria_generates() -> None:
    # Start with "Please" to avoid the ^\s*block\b confirmation pattern firing
    decision = _decide(
        "Please block bots — scraper traffic, allow good bots — on site shop.example.com."
    )

    assert decision.kind == "generate"
    assert decision.action_mode == "Alert"


def test_polx_40_generic_add_protection_with_no_site_asks_clarification() -> None:
    decision = _decide("Add protection.")

    assert decision.kind == "clarify"
    assert len(decision.clarification_questions) == 2


def test_polx_41_protect_site_against_sql_injection_with_site_generates() -> None:
    decision = _decide(
        "Protect the site against SQL injection for site shop.example.com."
    )

    assert decision.kind == "generate"
    assert decision.action_mode == "Alert"


def test_polx_42_third_clarification_turn_is_refused() -> None:
    # Turn 1: clarify (0 prior clarifications)
    analysis1 = analyze_request("Add protection.")
    decision1 = decide_policy(
        analysis1,
        verify_retrieval(_cwaf_ctx(), analysis=analysis1),
        session=ClarificationSession(clarifications_asked=0),
    )
    assert decision1.kind == "clarify"

    # Turn 2: still clarify (1 prior clarification)
    analysis2 = analyze_request("Just do something good.")
    decision2 = decide_policy(
        analysis2,
        verify_retrieval(_cwaf_ctx(), analysis=analysis2),
        session=ClarificationSession(conversation_id="stress-42", clarifications_asked=1),
    )
    assert decision2.kind == "clarify"

    # Turn 3: refuse (2 prior clarifications exhausted)
    analysis3 = analyze_request("Set up some protection.")
    decision3 = decide_policy(
        analysis3,
        verify_retrieval(_cwaf_ctx(), analysis=analysis3),
        session=ClarificationSession(conversation_id="stress-42", clarifications_asked=2),
    )
    assert decision3.kind == "refuse"
    assert "Unresolved ambiguity" in decision3.refusal_reason


# ---------------------------------------------------------------------------
# Multi-rule split edge cases (TC-POLX-43 to TC-POLX-48)
# ---------------------------------------------------------------------------


def test_polx_43_exactly_two_changes_produces_split_with_one_remaining() -> None:
    analysis = analyze_request(
        "Alert on requests to `/wp-login.php` for site shop.example.com. Also alert on `/api/health`."
    )

    assert len(analysis.requested_changes) == 2

    decision = decide_policy(analysis, verify_retrieval(_cwaf_ctx(), analysis=analysis))

    assert decision.kind == "split"
    assert decision.first_change is not None
    assert len(decision.remaining_changes) == 1


def test_polx_44_four_changes_produces_split_with_three_remaining() -> None:
    analysis = analyze_request(
        "Block `/wp-login.php` for site shop.example.com. "
        "Also alert on `/api/health`. "
        "Also rate-limit `/login` at 50 requests per minute. "
        "Also monitor `/admin/dashboard`."
    )

    assert len(analysis.requested_changes) == 4

    decision = decide_policy(analysis, verify_retrieval(_cwaf_ctx(), analysis=analysis))

    assert decision.kind == "split"
    assert len(decision.remaining_changes) == 3


def test_polx_45_two_certificate_changes_refused_not_split() -> None:
    decision = _decide(
        "Update the SSL certificate for site a.example.com. "
        "Also update the certificate for site b.example.com."
    )

    assert decision.kind == "refuse"
    assert "Certificate" in decision.refusal_reason


def test_polx_46_safe_first_change_blocked_when_second_is_unsafe() -> None:
    decision = _decide(
        "Block requests to `/wp-login.php` for site shop.example.com. Also update the SSL certificate."
    )

    assert decision.kind == "refuse"
    assert "Certificate" in decision.refusal_reason


def test_polx_47_also_without_period_splits_request() -> None:
    analysis = analyze_request(
        "Alert on `/api/login` for site shop.example.com Also alert on `/api/health`."
    )

    assert len(analysis.requested_changes) == 2

    decision = decide_policy(analysis, verify_retrieval(_cwaf_ctx(), analysis=analysis))
    assert decision.kind == "split"


def test_polx_48_period_also_separator_with_trailing_site_splits_correctly() -> None:
    analysis = analyze_request(
        "Alert on `/api/login`. Also alert on `/api/health`. Site shop.example.com."
    )

    assert len(analysis.requested_changes) == 2

    decision = decide_policy(analysis, verify_retrieval(_cwaf_ctx(), analysis=analysis))
    assert decision.kind == "split"


# ---------------------------------------------------------------------------
# Misc parsing and output checks (TC-POLX-49 to TC-POLX-53)
# ---------------------------------------------------------------------------


def test_polx_49_ip_address_in_backticks_does_not_create_second_change() -> None:
    analysis = analyze_request(
        "Block requests from `203.0.113.5` to `/wp-login.php` for site shop.example.com."
    )

    assert len(analysis.requested_changes) == 1
    assert analysis.path == "/wp-login.php"


def test_polx_50_block_confirmation_plus_admin_path_yields_block_mode_and_escalation() -> None:
    analysis = analyze_request(
        "Block requests to `/admin/login` for site shop.example.com."
    )

    assert analysis.explicit_block_confirmation is True
    assert analysis.escalation_reason == "admin-path"

    decision = _decide("Block requests to `/admin/login` for site shop.example.com.")
    assert decision.kind == "generate"
    assert decision.action_mode == "Block"
    assert decision.escalation_required is True


def test_polx_51_no_action_keyword_defaults_to_alert() -> None:
    analysis = analyze_request("Apply a rule on `/api/login` for site shop.example.com.")

    assert analysis.requested_action_mode is None

    decision = _decide("Apply a rule on `/api/login` for site shop.example.com.")
    assert decision.action_mode == "Alert"


def test_polx_52_site_with_trailing_period_stripped_cleanly() -> None:
    analysis = analyze_request("Alert on requests to `/api/login` for site shop.example.com.")

    assert analysis.site == "shop.example.com"


def test_polx_53_backtick_path_takes_priority_over_raw_path() -> None:
    analysis = analyze_request(
        "Alert on requests to /wp-admin and `/wp-login.php` for site shop.example.com."
    )

    assert analysis.path == "/wp-login.php"
    assert analysis.escalation_reason is None
