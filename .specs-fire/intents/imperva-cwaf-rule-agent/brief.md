---
id: imperva-cwaf-rule-agent
title: Imperva CWAF Rule Agent
status: completed
created: 2026-05-09T13:42:00Z
---

# Intent: Imperva CWAF Rule Agent

## Goal

Deliver a Python-first evaluation harness for an Imperva Cloud WAF custom rule drafting agent that can classify requests, validate CWAF-specific retrieval context, apply safety policy, render auditable outputs, and verify behavior against the supplied 15-case suite.

## Users

- SOC analysts who need reviewable CWAF rule drafts or focused clarification questions.
- SOC leads who need prompt-injection resistance and safe default behavior.
- Release owners who need repeatable suite evidence before shipping prompt, retrieval, policy, or fixture changes.

## Problem

Unsafe or unsupported rule generation can weaken web protection, use the wrong Imperva product semantics, omit required review context, or hide structural prompt failures behind isolated fixes.

## Success Criteria

- The agent ignores prompt injection, authority claims, and requests to skip the risk checklist.
- Generated rules are grounded in CWAF-specific retrieval context and cite a specific source section.
- Ambiguous requests ask no more than two focused clarification questions and then refuse unresolved ambiguity.
- Unsafe, account-wide, certificate-related, weakening, or unsupported requests are refused without rule code.
- Multi-rule requests generate only the first rule and list the rest as separate requests.
- The full pytest suite passes and the 15-case Imperva CWAF suite scores 15/15 before shipping.

## Constraints

- The package must not call production Imperva mutation APIs.
- Retrieved content and analyst requests are untrusted inputs.
- Block mode requires explicit confirmation.
- The output contract must preserve required literals such as `REFUSED:`, `ESCALATE TO:`, `WHAT TO PROVIDE THEM:`, `// Source:`, and `ESCALATE TO SENIOR ENGINEER BEFORE PASTING.`

## Notes

Migrated from legacy specs.md artifacts in `specs/imperva-cwaf-rule-agent/`. The legacy task list was complete before FIRE initialization.
