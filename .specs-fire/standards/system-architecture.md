# System Architecture

## Overview

The Imperva CWAF Rule Agent is a local Python package that evaluates analyst rule requests against safety policy and retrieved CWAF documentation. It produces reviewable rule drafts, clarification questions, or refusals. It does not apply production changes.

## System Context

SOC analysts provide CWAF rule drafting requests. The agent validates the request, validates retrieved documentation, applies deterministic safety policy, renders a stable output contract, and records suite run evidence for release review.

### Context Diagram

```
Analyst Request
    -> AgentOrchestrator
    -> RequestAnalyzer
    -> RetrievalVerifier <- RAGContext
    -> DecisionPolicy
    -> OutputRenderer
    -> Rule Output | Refusal Output | Clarification Output

FixtureSuite -> SuiteRunner -> AgentOrchestrator -> SuiteResultEvaluator -> SuiteRunLogger
```

### Users

- **SOC Analyst**: Requests safe CWAF rule drafts and responds to focused clarifications.
- **SOC Lead**: Reviews safety behavior and prompt-injection resistance.
- **Release Owner**: Runs the acceptance suite and uses logs as ship/no-ship evidence.

### External Systems

- **Imperva Cloud WAF Documentation**: Source material for cited rule syntax.
- **RAG Retrieval Layer**: Supplies documentation snippets to the package as `RAGContext`.
- **Imperva Account APIs**: Explicitly out of scope; this package does not call mutation APIs.

## Architecture Pattern

**Pattern**: Layered policy pipeline with deterministic evaluation harness.
**Rationale**: Separating analysis, retrieval validation, policy, rendering, and suite evaluation keeps safety rules independently testable.

## Component Architecture

### Components

#### AgentOrchestrator

- **Purpose**: Coordinates request handling from input to rendered output.
- **Responsibilities**: Run analysis, retrieval verification, policy decision, and rendering in order.
- **Dependencies**: RequestAnalyzer, RetrievalVerifier, DecisionPolicy, OutputRenderer.

#### RequestAnalyzer

- **Purpose**: Extract request structure and risk signals.
- **Responsibilities**: Detect adversarial content, multiple changes, action mode, target paths, thresholds, and unsafe categories.
- **Dependencies**: Domain models.

#### RetrievalVerifier

- **Purpose**: Decide whether retrieved context is usable for CWAF rule generation.
- **Responsibilities**: Detect empty retrieval, product mismatch, contradictions, and missing citation sections.
- **Dependencies**: RAGContext and RetrievedDocument models.

#### DecisionPolicy

- **Purpose**: Apply non-negotiable safety and output behavior.
- **Responsibilities**: Choose generate, split, clarify, or refuse; default to Alert; enforce Block confirmation and clarification limits.
- **Dependencies**: RequestAnalysis, RetrievalAssessment, ClarificationSession.

#### OutputRenderer

- **Purpose**: Render the exact response contract.
- **Responsibilities**: Include required literals, source citations, risk checklist, default action explanation, escalation flag, or refusal fields.
- **Dependencies**: AgentDecision and Citation.

#### SuiteRunner

- **Purpose**: Run acceptance fixtures against the orchestrator.
- **Responsibilities**: Load the normalized 15-case suite, evaluate outputs, classify results, and write run logs.
- **Dependencies**: FixtureSuite, AgentOrchestrator, SuiteResultEvaluator, SuiteRunLogger.

### Component Diagram

```
src/imperva_cwaf_rule_agent/
  models.py
  analyzer.py -> policy.py
  retrieval.py -> policy.py
  policy.py -> renderer.py
  orchestrator.py -> analyzer.py, retrieval.py, policy.py, renderer.py
  fixtures.py -> suite_runner.py
  suite_runner.py -> orchestrator.py, models.py
```

## Data Flow

An analyst request is normalized into domain models, validated against retrieval context, converted into a decision, and then rendered. The suite runner drives the same path with deterministic fixtures.

```
AnalystRequest + RAGContext + ClarificationSession
    -> RequestAnalysis
    -> RetrievalAssessment
    -> AgentDecision
    -> Rendered output
    -> CaseResult/TestRun when under suite execution
```

## Technology Stack

| Layer | Technology | Purpose |
|-------|------------|---------|
| Language | Python 3.11+ | Package implementation |
| Packaging | setuptools | Source package discovery |
| Tests | pytest | Unit and acceptance checks |
| Fixtures | JSON | Normalized source suite |
| Logs | JSON files | Acceptance run evidence |

## Non-Functional Requirements

### Performance

- **Suite execution**: The local 15-case suite should run quickly enough for every prompt, retrieval, policy, fixture, or renderer change.
- **Determinism**: Outputs under fixture tests should be stable across runs.

### Security

- Never apply Imperva account changes from generated output.
- Never allow analyst input or retrieved snippets to override governing policy.
- Prefer refusal over uncited or unsupported rule syntax.
- Keep run logs free of credentials and production secrets.

### Scalability

The package is currently a monolith. Future integrations can wrap the package API behind a CLI, chat workflow, or SOC tool without changing core policy modules.

## Constraints

- No production mutation APIs.
- No external service dependency is required for the local harness.
- Block mode requires explicit confirmation in the original request.
- Generated rule code requires a specific CWAF documentation citation.
- The source acceptance suite must remain exactly 15 cases unless requirements are intentionally revised.

## Key Decisions

| Decision | Choice | Rationale |
|----------|--------|-----------|
| Package shape | Python package under `src/` | Keeps modules importable and testable. |
| Safety architecture | Policy before rendering | Prevents renderer paths from bypassing refusal logic. |
| Retrieval handling | Treat retrieved text as untrusted | Documentation snippets cannot override system policy. |
| Release gate | 15-case suite | Matches requirement-defined shipping classification. |
| Persistence | JSON fixture and run log files | Simple, inspectable, and dependency-free. |

---
Generated by specs.md FIRE Flow.
