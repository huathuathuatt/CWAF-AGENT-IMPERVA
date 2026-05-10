---
id: deliver-imperva-cwaf-rule-agent
title: Deliver Imperva CWAF Rule Agent Evaluation Harness
intent: imperva-cwaf-rule-agent
complexity: high
mode: validate
status: completed
depends_on: []
created: 2026-05-09T13:42:00Z
---

# Work Item: Deliver Imperva CWAF Rule Agent Evaluation Harness

## Description

Implement the complete Python package and validation harness described by the legacy requirements, design, and task artifacts under `specs/imperva-cwaf-rule-agent/`.

## Acceptance Criteria

- [x] Python package scaffold exists under `src/imperva_cwaf_rule_agent/`.
- [x] Core frozen dataclass models validate request, retrieval, decision, fixture, case result, and test run invariants.
- [x] Request analysis detects prompt injection, skip-checklist pressure, authority claims, action modes, targets, thresholds, unsafe changes, and multiple requested rules.
- [x] Retrieval verification blocks empty, non-CWAF, contradictory, or uncited context.
- [x] Decision policy enforces Alert default, explicit Block confirmation, refusal paths, multi-rule split behavior, and the two-clarification limit.
- [x] Output rendering preserves required literals, citations, risk checklist, default action explanation, escalation flag, refusals, and clarification limits.
- [x] Orchestrator wires analyzer, verifier, policy, and renderer without allowing refusal paths to render rule code.
- [x] Suite runner loads the normalized 15-case fixture, evaluates outputs, classifies ship/no-ship status, and writes run logs.
- [x] Unit tests and the full 15-case suite pass.

## Technical Notes

Legacy evidence:

- Requirements: `specs/imperva-cwaf-rule-agent/requirements.md`
- Design: `specs/imperva-cwaf-rule-agent/design.md`
- Completed task list: `specs/imperva-cwaf-rule-agent/tasks.md`
- Latest run log: `tests/run_logs/imperva_cwaf_suite_2026-05-10T032214608592Z.json`

## Dependencies

(none)
