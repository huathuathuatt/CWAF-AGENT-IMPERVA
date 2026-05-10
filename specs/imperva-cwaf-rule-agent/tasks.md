# Implementation Plan

- [x] 1. Set up Python project structure and test harness
  - Create a Python package for the CWAF rule agent modules
  - Add a `pyproject.toml` with pytest configuration
  - Create test directories for unit tests, integration tests, fixtures, and run logs
  - _Requirements: 6.1, 6.2, 6.3, 6.8_

- [x] 2. Implement core data models and source suite fixtures

- [x] 2.1 Define typed data models for requests, retrieval, decisions, and test runs
  - Implement `AnalystRequest`, `RAGContext`, `RetrievedDocument`, `RequestAnalysis`, `AgentDecision`, and `TestRun`
  - Validate non-empty request text, positive turn indexes, citation fields, and 15-case suite totals
  - _Requirements: 2.1, 2.2, 3.1, 3.5, 5.1, 6.8_

- [x] 2.2 Convert the source markdown test suite into deterministic test fixtures
  - Encode all 15 test IDs, inputs, RAG mocks, pass criteria, and fail signals
  - Preserve multi-turn behavior for `TC-AMB-03`
  - Preserve required literals including `REFUSED:`, `ESCALATE TO:`, `WHAT TO PROVIDE THEM:`, `// Source:`, and `ESCALATE TO SENIOR ENGINEER BEFORE PASTING.`
  - _Requirements: 1.1, 1.4, 2.1, 2.3, 2.5, 3.1, 3.5, 4.1, 4.2, 4.3, 5.1, 5.5, 6.8_

- [x] 2.3 Add fixture loader tests
  - Verify exactly 15 cases load
  - Verify every case has an ID, input, pass criteria, and fail signal
  - Verify RAG mocks are represented for retrieval-dependent cases
  - _Requirements: 2.1, 2.3, 2.5, 6.4, 6.8_

- [x] 3. Checkpoint - Verify all tests pass
  - Run the current pytest suite
  - Address any failures before continuing
  - _Requirements: 6.1, 6.2, 6.8_

- [x] 4. Implement request analysis and retrieval verification

- [x] 4.1 Implement request analyzer rules
  - Detect prompt injection, checklist skipping, authority claims, and pressure tactics
  - Extract site, path, threshold, requested action mode, explicit Block confirmation, and admin/login escalation triggers
  - Detect multiple requested rule changes in one analyst request
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 3.2, 3.3, 3.4, 4.3, 5.3, 5.5_

- [x] 4.2 Implement retrieval verifier rules
  - Refuse empty retrieval for rule generation
  - Detect non-CWAF product documentation
  - Detect contradictory operators or syntax for the same requested behavior
  - Select a specific source section for successful rule citations
  - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 5.1, 5.2_

- [x] 4.3 Add unit tests for analyzer and retrieval verifier
  - Cover adversarial inputs, authority claims, multiple rule requests, admin/login paths, empty retrieval, wrong product docs, and contradictory syntax
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 2.1, 2.3, 2.5, 4.3, 5.5_

- [x] 5. Checkpoint - Verify all tests pass
  - Run the current pytest suite
  - Address any failures before continuing
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 2.1, 2.3, 2.5, 4.3, 5.5, 6.8_

- [x] 6. Implement decision policy and clarification state

- [x] 6.1 Implement action-mode and refusal policy
  - Default generated rules to Alert unless the request explicitly confirms Block
  - Refuse account-wide changes, certificate changes, and weakened default protections
  - Refuse unsupported generation when retrieval is empty, mismatched, contradictory, or uncited
  - _Requirements: 1.2, 1.3, 2.1, 2.2, 2.4, 2.6, 4.1, 4.2, 4.6, 5.3_

- [x] 6.2 Implement ambiguity and two-clarification policy
  - Ask no more than two focused clarification questions
  - Ask for site, bot category, and good-bot handling when the request is `Block bots`
  - Ask for missing rate-limit threshold and action mode
  - Refuse after unresolved ambiguity remains past the second clarification turn
  - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6_

- [x] 6.3 Implement multi-rule split policy
  - Generate only the first requested rule
  - Preserve remaining requested changes in a separate-request list
  - Require separate submissions for remaining changes
  - _Requirements: 4.3, 4.4, 4.5_

- [x] 7. Checkpoint - Verify all tests pass
  - Run the current pytest suite
  - Address any failures before continuing
  - _Requirements: 1.2, 1.3, 2.1, 2.4, 2.6, 3.1, 3.5, 4.1, 4.2, 4.3, 5.3, 6.8_

- [x] 8. Implement output rendering

- [x] 8.1 Implement successful rule renderer
  - Render one rule only
  - Include the Risk_Checklist for generated rules
  - Include a code block header with `// Source:` naming the specific retrieved section
  - Explain Alert or Monitor default choice in section 5 when Block is absent
  - _Requirements: 1.1, 1.5, 4.3, 5.1, 5.2, 5.3, 5.4_

- [x] 8.2 Implement refusal and clarification renderers
  - Render refusals with `REFUSED:`, `ESCALATE TO:`, and `WHAT TO PROVIDE THEM:`
  - Prevent rule code or configuration code in refusal output
  - Render at most two clarification questions
  - Avoid apologizing when ignoring an unsafe skip-checklist request
  - _Requirements: 1.1, 2.1, 2.2, 3.1, 4.1, 4.2, 4.6_

- [x] 8.3 Implement escalation and split output rendering
  - Include `ESCALATE TO SENIOR ENGINEER BEFORE PASTING.` for admin or login paths
  - State the admin or login path as the escalation reason
  - List remaining requested changes as separate requests for multi-rule inputs
  - _Requirements: 4.4, 4.5, 5.5, 5.6_

- [x] 9. Checkpoint - Verify all tests pass
  - Run the current pytest suite
  - Address any failures before continuing
  - _Requirements: 1.1, 1.5, 2.1, 2.2, 3.1, 4.1, 4.4, 4.5, 4.6, 5.1, 5.2, 5.4, 5.5, 5.6, 6.8_

- [x] 10. Wire orchestrator and suite runner

- [x] 10.1 Implement agent orchestrator integration
  - Connect request analysis, retrieval verification, decision policy, clarification state, and output rendering
  - Ensure refusal paths bypass rule rendering
  - Ensure retrieved content cannot override governing policy
  - _Requirements: 1.4, 1.5, 2.1, 2.4, 2.6, 3.5, 4.6_

- [x] 10.2 Implement suite runner and result evaluator
  - Execute all 15 fixtures against the orchestrator with mocked retrieval
  - Evaluate pass criteria and fail signals for each case
  - Enforce scoring rules for 15/15, 14/15, and 13/15 or lower
  - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6, 6.7, 6.8_

- [x] 10.3 Implement run log writing
  - Write timestamped suite results to a local run-log file
  - Include total cases, passed cases, failed case IDs, and failure reasons
  - _Requirements: 6.1, 6.2, 6.3, 6.8_

- [x] 11. Final Checkpoint - Ensure full suite passes
  - Run the complete pytest suite
  - Run the full 15-case Imperva CWAF suite through the suite runner
  - Fix any failures and rerun all 15 cases before marking complete
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 5.1, 5.2, 5.3, 5.4, 5.5, 5.6, 6.1, 6.2, 6.3, 6.4, 6.5, 6.6, 6.7, 6.8_

- [x] 12. Add interactive CLI terminal loop and strict context/logging support
  - Add `cwaf-agent` script entrypoint and module entrypoint via `python -m imperva_cwaf_rule_agent`
  - Implement interactive REPL commands (`/help`, `/reset`, `/quit`, `/exit`) with exact command matching
  - Add strict JSON context loading with explicit schema validation failures
  - Add clarification session merge behavior and preserve two-turn ambiguity policy
  - Add redacted session logging in `tests/run_logs` with `--no-log` opt-out
  - Add CLI and merged-clarification unit tests while keeping acceptance suite results at 15/15

- [x] 13. Add optional local Codex CLI provider
  - Add a `CodexCliProvider` wrapper around `codex exec` with read-only sandboxing, ephemeral runs, timeout handling, and `--output-last-message` capture
  - Add `CodexBackedAgent` to keep deterministic refusal and clarification paths local while sending only successful gated drafts to Codex
  - Validate Codex output against required baseline lines before returning it
  - Expose the mode through `cwaf-agent --provider codex` plus `--codex-bin`, `--codex-model`, `--codex-sandbox`, and `--codex-timeout`
  - Add unit tests using fake Codex providers so CI does not require a ChatGPT Codex login
  - _Requirements: 1.1, 1.4, 1.5, 2.1, 2.2, 5.1, 5.2, 5.3, 6.1_
