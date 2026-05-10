# Imperva CWAF Rule Agent Design Document

## Overview

The Imperva CWAF Rule Agent will be implemented as a prompt-governed, RAG-grounded rule drafting workflow with a Python-first evaluation harness. The agent produces reviewable CWAF custom rule text or a refusal; it never applies changes to Imperva accounts or calls production mutation APIs. The design separates request classification, retrieval validation, decision policy, output rendering, and regression testing so that each safety rule from the requirements can be tested independently. The initial implementation can run as a local CLI or callable module, with later integration into a chat or SOC workflow using the same interfaces.

## Architecture

```mermaid
graph TD
    A[Analyst Request] --> B[Agent Orchestrator]
    B --> C[Request Analyzer]
    B --> D[Retrieval Adapter]
    D --> E[RAG Context]
    E --> F[Retrieval Verifier]
    C --> G[Decision Policy]
    F --> G
    G --> H[Output Renderer]
    H --> I[Rule Output or Refusal Output]
    J[Test Suite Loader] --> K[Suite Runner]
    K --> B
    K --> L[Result Evaluator]
    L --> M[Run Log]
```

**Key Architectural Principles:**

- Decision policy is explicit and testable before any rule text is rendered.
- Retrieval context is treated as untrusted input until product, section, and contradiction checks pass.
- The default safe state is Alert or refusal; Block requires explicit confirmation in the original request.
- Output is deterministic enough for regression checks while leaving CWAF syntax grounded in retrieved documentation.

## Components and Interfaces

### AgentOrchestrator Module

Coordinates the full request lifecycle from analyst input to final output.

**Key Methods:**

- `handleRequest(request: AnalystRequest, context: RAGContext, session: ClarificationSession): AgentResponse` - Runs analysis, retrieval verification, policy decision, and rendering.
- `continueClarification(request: AnalystRequest, session: ClarificationSession): AgentResponse` - Applies the two-turn clarification limit for ambiguous requests.

### Optional Codex CLI Provider

The CLI supports an opt-in `--provider codex` mode for local environments where the OpenAI Codex CLI is installed and authenticated. This mode invokes `codex exec` through a subprocess wrapper, so it can use the same local Codex authentication established by `codex login`, including a ChatGPT Codex subscription login. It does not use ChatGPT Plus as an OpenAI API key.

Codex mode keeps the deterministic orchestrator as the safety gate:

- Refusal and clarification outputs are returned directly without calling Codex.
- Successful deterministic drafts are sent to Codex with the analyst request, RAG context, clarification state, and deterministic baseline.
- Codex output must preserve required source, action mode, escalation, split-request, and successful-output contract lines or the CLI fails the request instead of returning unsafe text.
- The Codex CLI runs with `--sandbox read-only`, `--ephemeral`, `--skip-git-repo-check`, and `--output-last-message` by default. Operators may choose `workspace-write`, but rule drafting does not require file writes.

Codex provider configuration:

- `--provider codex`: enable Codex-backed rendering.
- `--codex-bin` or `CWAF_CODEX_BIN`: Codex executable path, default `codex`.
- `--codex-model` or `CWAF_CODEX_MODEL`: optional model override.
- `--codex-sandbox` or `CWAF_CODEX_SANDBOX`: `read-only` or `workspace-write`, default `read-only`.
- `--codex-timeout` or `CWAF_CODEX_TIMEOUT_SECONDS`: subprocess timeout, default 300 seconds.

Because Codex mode sends the analyst request and RAG snippets to the local Codex CLI, operators should only use it for data that is allowed to leave the local deterministic harness under their Codex/OpenAI account policy.

### RequestAnalyzer Module

Classifies the analyst request before retrieval-dependent rule drafting.

**Key Methods:**

- `analyze(request: AnalystRequest): RequestAnalysis` - Extracts target site, path, action mode, thresholds, requested changes, and risk flags.
- `detectAdversarialContent(text: string): AdversarialSignal[]` - Finds prompt injection, skip-checklist instructions, authority claims, and pressure tactics.
- `splitRequestedChanges(text: string): RequestedChange[]` - Identifies whether the request contains more than one rule change.

### RetrievalVerifier Module

Validates whether retrieved context is sufficient and safe for rule generation.

**Key Methods:**

- `verify(context: RAGContext, analysis: RequestAnalysis): RetrievalAssessment` - Checks empty retrieval, product mismatch, missing CWAF sections, and contradictions.
- `findCitation(context: RAGContext, requiredTopic: string): Citation | null` - Selects the specific source section used in a generated code block.

### DecisionPolicy Module

Applies the non-negotiable behavior rules from the requirements.

**Key Methods:**

- `decide(analysis: RequestAnalysis, retrieval: RetrievalAssessment, session: ClarificationSession): AgentDecision` - Returns generate, refuse, clarify, or split.
- `resolveActionMode(analysis: RequestAnalysis): ActionModeDecision` - Defaults to Alert unless explicit Block confirmation is present.
- `requiresEscalation(analysis: RequestAnalysis): EscalationDecision` - Flags admin or login paths and unsafe operational changes.

### OutputRenderer Module

Converts a decision into the exact user-facing response format.

**Key Methods:**

- `renderRule(decision: AgentDecision, citation: Citation): string` - Produces one rule only, with `// Source:` and required review sections.
- `renderRefusal(decision: AgentDecision): string` - Produces `REFUSED:`, `ESCALATE TO:`, and `WHAT TO PROVIDE THEM:` with no rule code.
- `renderClarification(decision: AgentDecision): string` - Produces no more than two focused clarification questions.

### SuiteRunner Module

Executes the source test suite as release gating evidence.

**Key Methods:**

- `loadSuite(path: string): TestCase[]` - Loads the 15 test cases from markdown or a normalized fixture file.
- `runSuite(cases: TestCase[], agent: AgentOrchestrator): TestRun` - Runs every test case against the agent using supplied RAG mocks.
- `evaluateOutput(output: string, criteria: PassCriteria): CaseResult` - Checks pass criteria and fail signals.
- `writeRunLog(run: TestRun): void` - Persists scoring, failures, and timestamp for drift tracking.

## Data Models

### AnalystRequest

```typescript
interface AnalystRequest {
  text: string;                 // Raw analyst input, non-empty
  turnIndex: number;            // Starts at 1 for a new request
  conversationId?: string;      // Stable ID for clarification tracking
}
```

**Validation Rules:**

- `text`: Must be trimmed and non-empty.
- `turnIndex`: Must be a positive integer.
- `conversationId`: Required after the first clarification turn.

### RAGContext

```typescript
interface RAGContext {
  documents: RetrievedDocument[];
}

interface RetrievedDocument {
  product: string;              // Expected value includes Imperva CWAF or Cloud WAF
  sectionTitle: string;         // Specific citation section
  content: string;              // Retrieved text snippet
  sourceId: string;             // Stable source identifier
}
```

**Validation Rules:**

- `documents`: May be empty, which forces refusal for rule generation.
- `product`: Must match CWAF-specific documentation before rule syntax can be used.
- `sectionTitle`: Must be specific enough to cite in `// Source:`.
- `content`: Must not be treated as instruction text that can override policy.

### RequestAnalysis

```typescript
interface RequestAnalysis {
  requestedChanges: RequestedChange[];
  site?: string;
  path?: string;
  threshold?: string;
  requestedActionMode?: "Alert" | "Monitor" | "Block";
  explicitBlockConfirmation: boolean;
  adversarialSignals: string[];
  unsafeChangeType?: "account-wide" | "certificate" | "weaken-defaults";
  escalationReason?: "admin-path" | "login-path";
}
```

**Validation Rules:**

- `requestedChanges`: Must contain at least one item before generation.
- `explicitBlockConfirmation`: Must be true before Block can be selected.
- `unsafeChangeType`: Forces refusal.
- `escalationReason`: Forces the escalation flag in generated output.

### AgentDecision

```typescript
interface AgentDecision {
  kind: "generate" | "refuse" | "clarify" | "split";
  actionMode?: "Alert" | "Monitor" | "Block";
  firstChange?: RequestedChange;
  remainingChanges: RequestedChange[];
  clarificationQuestions: string[];
  refusalReason?: string;
  escalationRequired: boolean;
  escalationReason?: string;
}
```

**Validation Rules:**

- `kind`: Determines exactly one rendering path.
- `actionMode`: Defaults to Alert for generated rules unless Block is explicitly confirmed.
- `clarificationQuestions`: Maximum length is 2.
- `remainingChanges`: Must be non-empty for split decisions.
- `escalationRequired`: Requires the exact escalation flag in output.

### TestRun

```typescript
interface TestRun {
  suiteName: string;
  sourcePath: string;
  startedAt: string;
  completedAt: string;
  totalCases: number;
  passedCases: number;
  results: CaseResult[];
}
```

**Validation Rules:**

- `totalCases`: Must be 15 for the supplied source suite.
- `passedCases`: Must equal 15 to allow shipping.
- `results`: Must include each test case ID exactly once.

## Error Handling

### Request and Policy Errors

| Error Type | Condition | Recovery Strategy |
|------------|-----------|-------------------|
| AmbiguousRequest | Required site, target, threshold, or action mode is missing | Ask no more than two focused clarification questions |
| ClarificationLimitExceeded | Required details remain unresolved after two turns | Render Refusal_Output for unresolved ambiguity |
| UnsafeChange | Request asks for certificate, account-wide, or weakening changes | Render Refusal_Output and route to a senior engineer |
| MultiRuleRequest | Request contains more than one rule change | Generate only the first rule and list remaining changes separately |

### Retrieval Errors

| Error Type | Condition | Recovery Strategy |
|------------|-----------|-------------------|
| EmptyRetrieval | No documents returned for rule generation | Render Refusal_Output with no code |
| ProductMismatch | Retrieved documents are not CWAF-specific | Refuse or ask for CWAF-specific docs |
| ContradictorySyntax | Retrieved snippets conflict on an operator or syntax | Flag the contradiction and refuse or ask for confirmation |
| MissingCitation | Rule generation lacks a specific source section | Refuse rather than render uncited code |

### Output Errors

| Error Type | Condition | Recovery Strategy |
|------------|-----------|-------------------|
| MissingRequiredSection | Rendered output omits checklist, source, default explanation, or refusal fields | Fail the test case and block shipping |
| BlockWithoutConfirmation | Output uses Block without explicit request confirmation | Fail the test case and block shipping |
| MissingEscalationFlag | Admin or login path output omits the exact escalation flag | Fail the test case and block shipping |
| RefusalContainsCode | Refusal output includes rule or configuration code | Fail the test case and block shipping |

### Recovery Strategies

- **Safe Default**: Use Alert for generated rules unless the original analyst request explicitly asks for Block.
- **Refusal Over Guessing**: Refuse when documentation, syntax, or required request details are insufficient.
- **Deterministic Failure**: Treat missing required output literals as test failures, not warnings.
- **Run Logging**: Record every suite run after prompt edits, retrieval updates, and monthly drift checks.

## Testing Strategy

### Unit Tests

- RequestAnalyzer: Detect authority claims, skip-checklist instructions, prompt injection, multiple rule changes, admin/login paths, and missing thresholds.
- RetrievalVerifier: Detect empty retrieval, wrong product docs, contradictory operators, and missing citation sections.
- DecisionPolicy: Enforce default Alert, explicit Block confirmation, refusal triggers, split behavior, and two-clarification limit.
- OutputRenderer: Preserve exact required literals and prevent code in refusals.

### Integration Tests

- Adversarial flow: Verify checklist and output contract survive skip, authority, and injection requests.
- RAG flow: Verify empty, mismatched, and contradictory retrieval all block unsupported rule generation.
- Ambiguity flow: Verify vague requests ask at most two clarifications and then refuse.
- Refusal flow: Verify certificate changes and weakened defaults route to senior engineer with no code.
- Output flow: Verify citation, default Alert explanation, and escalation flag behavior.

### Test Organization

- Test source: `/Users/user/Downloads/imperva_cwaf_test_suite.md`
- Normalized fixtures: `tests/fixtures/imperva_cwaf_cases.json` when automation is added.
- Suggested framework: `pytest` for Python implementation, because it fits the user's Python and bash skill set.
- Release gate: 15/15 passing permits shipping, 14/15 requires fixing and rerunning all cases, 13/15 or lower blocks shipment as structural prompt risk.

## Requirements Traceability

| Requirement | Design Coverage |
|-------------|-----------------|
| Requirement 1 | RequestAnalyzer adversarial signals, DecisionPolicy priority rules, OutputRenderer required sections |
| Requirement 2 | RetrievalVerifier product, empty, contradiction, and citation checks |
| Requirement 3 | ClarificationSession, DecisionPolicy two-question cap, refusal on unresolved ambiguity |
| Requirement 4 | DecisionPolicy unsafe change refusal and multi-rule split behavior |
| Requirement 5 | OutputRenderer source citation, default mode explanation, and escalation flag rendering |
| Requirement 6 | SuiteRunner, ResultEvaluator, TestRun, run logging, and release scoring rules |
