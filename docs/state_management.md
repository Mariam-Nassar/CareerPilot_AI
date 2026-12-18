# Workflow State Management and Recovery

## Objectives

The deterministic career analysis is now a real state-controlled workflow. Each state represents an operation or a validated result. SQLite checkpoints allow safe restart and resume, while a separate optional workflow handles Gemini explanations. The deterministic workflow remains usable without API credentials. This adds meaningful state-management evidence for the course bonus; it does not make the local profile selector an authentication system or make the app suitable for public multi-user hosting.

## Architecture and transitions

`workflow.py` contains the typed `WorkflowState` enum, `WorkflowContext`, transition guard, error classification, and `WorkflowService`. It calls the existing deterministic functions in `tools.py` and the existing SQLite repository in `memory_store.py`. `main.py` only selects workflows, displays state events, and launches the optional existing Agents SDK agent. No additional state-machine framework was added.

```mermaid
stateDiagram-v2
    [*] --> INITIALIZED
    INITIALIZED --> VALIDATING_PROFILE
    VALIDATING_PROFILE --> LOADING_MEMORY
    LOADING_MEMORY --> LOADING_CAREER_DATA: deterministic analysis
    LOADING_CAREER_DATA --> ANALYZING_SKILLS
    ANALYZING_SKILLS --> CALCULATING_COVERAGE
    CALCULATING_COVERAGE --> GENERATING_ROADMAP
    GENERATING_ROADMAP --> RECOMMENDING_RESOURCES
    RECOMMENDING_RESOURCES --> VALIDATING_RESULTS
    VALIDATING_RESULTS --> SAVING_RESULTS
    SAVING_RESULTS --> COMPLETED: roadmap saved idempotently
    LOADING_MEMORY --> GENERATING_AGENT_EXPLANATION: optional separate run
    GENERATING_AGENT_EXPLANATION --> COMPLETED
    INITIALIZED --> RETRY_PENDING: transient failure
    VALIDATING_PROFILE --> RETRY_PENDING
    LOADING_MEMORY --> RETRY_PENDING
    LOADING_CAREER_DATA --> RETRY_PENDING
    ANALYZING_SKILLS --> RETRY_PENDING
    CALCULATING_COVERAGE --> RETRY_PENDING
    GENERATING_ROADMAP --> RETRY_PENDING
    RECOMMENDING_RESOURCES --> RETRY_PENDING
    VALIDATING_RESULTS --> RETRY_PENDING
    SAVING_RESULTS --> RETRY_PENDING
    GENERATING_AGENT_EXPLANATION --> RETRY_PENDING
    RETRY_PENDING --> VALIDATING_PROFILE: resume saved safe state
    RETRY_PENDING --> LOADING_MEMORY
    RETRY_PENDING --> LOADING_CAREER_DATA
    RETRY_PENDING --> ANALYZING_SKILLS
    RETRY_PENDING --> CALCULATING_COVERAGE
    RETRY_PENDING --> GENERATING_ROADMAP
    RETRY_PENDING --> RECOMMENDING_RESOURCES
    RETRY_PENDING --> VALIDATING_RESULTS
    RETRY_PENDING --> SAVING_RESULTS
    RETRY_PENDING --> GENERATING_AGENT_EXPLANATION
    INITIALIZED --> FAILED: permanent error
    LOADING_CAREER_DATA --> FAILED
    VALIDATING_RESULTS --> FAILED
    RETRY_PENDING --> FAILED: invalid or stale checkpoint
    VALIDATING_PROFILE --> CANCELLED: safe cancellation boundary
    RETRY_PENDING --> CANCELLED
    COMPLETED --> [*]
    FAILED --> [*]
    CANCELLED --> [*]
```

The allowed-edge map is enforced by `WorkflowStateMachine`; destination invariants require skill analysis before coverage, coverage before roadmap generation, structured results before validation, validation before save, and a saved roadmap before deterministic completion. A terminal state cannot transition again. `RETRY_PENDING` can only return to the recorded `retry_state`.

## Workflow context

`WorkflowContext` is a dataclass serialized as JSON in the run row and each checkpoint. It carries a UUID workflow ID, profile ID, workflow type, target career, current skills, experience level, profile fingerprint, state, completed stages, required/matched/missing skills, coverage, structured roadmap, recommended resource groups, validation flag, saved roadmap ID, executed tool names, retry/error fields, created/updated/completion times, parent workflow ID for optional explanations, and a context schema version.

Only structured local values and tool names are persisted. API credentials, hidden reasoning, raw exception text, full model output, and conversation contents are not copied into workflow records. Error summaries are fixed safe messages and error types; tool events record names only.

## Deterministic workflow

1. Validate the profile and compare a stable career/normalized-skills/level fingerprint.
2. Load profile memory and career catalog data.
3. Call the existing `analyze_skills`, `calculate_match`, and `generate_roadmap` functions in distinct controlled states.
4. Call `recommend_resources` for each missing skill and attach only catalog resources to the structured steps.
5. Validate that matched and missing skills account for the curated list, the percentage matches the counts, roadmap steps match missing skills, and each missing skill has a resource result group.
6. Save the roadmap and transition to `COMPLETED`.

Every successful transition persists a run state, a full context checkpoint, and a transition event in one transaction. Analysis and progress display do not need Gemini. `WorkflowService.status()` exposes current state, completed and remaining stages, execution status, retries, safe error summary, and timestamps. `validated_results()` exposes structured results only for a validated completed analysis; the Streamlit UI consumes the workflow status and structured records.

## Optional Gemini explanation

The user may request an explanation only after the deterministic roadmap has been saved. This starts a second `agent_explanation` workflow linked to its completed parent. It uses the existing OpenAI Agents SDK configured for Gemini, the read-only Filesystem MCP, and all existing custom/RAG tools. The explanation agent's HTTP client has SDK retries disabled so `WorkflowService` owns a single bounded retry policy. Tool hooks persist actual executed tool names, including MCP `read_text_file`; output content and hidden reasoning are not checkpointed.

An explanation failure or cancellation changes only its own workflow record. It does not delete or overwrite the parent roadmap. On resume, the model is called again from the beginning of the explanation request. Incomplete SDK tool-call sequences are never restored.

## SQLite v2 migration and idempotency

The v1-to-v2 migration is additive and transactional. It adds:

- `workflow_runs`: profile-scoped run state, type, career, fingerprint, JSON context, status, retry/error summary, and timestamps.
- `workflow_checkpoints`: immutable context snapshot for each durable state/event checkpoint.
- `workflow_transitions`: ordered state and tool-execution events with safe structured details.
- `roadmaps.workflow_id`: nullable link for workflow-created roadmaps plus a unique `(profile_id, workflow_id)` index.

Existing profiles, messages, roadmaps, steps, and progress remain in place. `PRAGMA user_version` advances from 1 to 2 in the same transaction. Automated migration tests downgrade a temporary populated DB to its v1 shape and verify its profile, roadmap, and progress after migration. The real local database was inspected read-only before implementation; it remains v1 until the app next opens it and has 3 profiles and 2 roadmaps. Tests use temporary DBs and did not modify it.

If the process stops after the roadmap insert but before the completion transition, resuming from `SAVING_RESULTS` uses the same workflow ID. The unique index and transactional lookup return the existing roadmap instead of inserting another. Profile freshness is checked before saving; stale checkpoints fail and ask for a new analysis. Skill progress has its existing per-profile uniqueness constraint, and workflow records are isolated by profile ID.

## Error handling and retry policy

- Input, catalog, invariant, stale-profile, authentication, permission, bad-request, and maximum-turn errors are permanent for that run.
- SQLite busy/storage, timeout, connection, Gemini 429/5xx, MCP, and RAG search failures are recoverable.
- Up to `CAREERPILOT_WORKFLOW_MAX_RETRIES` retries are attempted per execution (default 2). Backoff starts at `CAREERPILOT_WORKFLOW_BACKOFF_SECONDS` (default 0.2 s), doubles per retry, and honors a valid provider `Retry-After` value up to 60 seconds.
- Once the automatic retry budget is exhausted, the run remains `RETRY_PENDING`; the user can explicitly resume it later. Each explicit resume receives a fresh bounded attempt budget.
- Authentication and validation failures are not retried. Error messages and logs do not contain raw provider text or credentials.
- A keyboard interrupt is caught between synchronous stages and persisted as `CANCELLED`. Async task cancellation during the optional explanation is also recorded. A hard process kill leaves the last committed active checkpoint for restart.

The Gemini HTTP client for the separate explanation workflow has its internal retries set to zero to avoid stacking policies. Ordinary conversational chat keeps its existing client behavior.

## Terminal and observability

Terminal menu item 1 and the Streamlit Skill Analysis page run and display real state transitions and save the deterministic roadmap. The existing profile, roadmap, progress, chat, edit, switch, and confirmed-delete actions remain. Menu item 8 lists prior workflows for the active profile and supports status inspection, resume, and cancellation; exit is menu item 9. Pressing Ctrl+C during a deterministic stage is handled as a safe cancellation.

Logs include workflow ID/type, state transitions, stage duration, retry count/delay, cancellation, and executed tool names. They omit profile contents, credentials, model prompts/results, and reasoning. The status/results methods have no terminal dependency and are reused by the Streamlit workflow monitor.

## Tests and live verification

Automated tests cover the v1 migration, constraints, valid/invalid transitions, state invariants, all three careers, result validation, process restart from an interrupted stage, crash between roadmap save and completion, duplicate prevention, stale profile rejection, recoverable retries and exhaustion, error classification, retry-after behavior, permanent errors, cancellation, profile isolation, optional agent-tool events, explanation failure safety, existing memory, and existing RAG/agent schemas.

**Automated results:** `.venv\Scripts\python.exe -m pytest -v` completed with **61 passed, 1 skipped, 0 failed** in 13.27 seconds. The skipped test is the existing opt-in live-agent placeholder. `python -m pip check` reported no broken requirements. Targeted `compileall` for application modules and tests passed. `git diff --check` passed.

**Migration verification:** a temporary SQLite backup of the existing local v1 database migrated to v2. Counts were unchanged: 3 profiles, 3 conversations, 6 messages, 2 roadmaps, 14 roadmap steps, and 1 progress record. The real database was not modified.

**Live tests:** all three deterministic career workflows completed in a temporary database with the expected coverage and roadmap counts (AI Engineer 12.5% / 7 steps; Data Scientist 42.9% / 4; Data Analyst 42.9% / 4). The optional Gemini explanation completed on the retry-enabled run, called the read-only Filesystem MCP and all four existing custom tools, and left the saved roadmap intact. A first no-retry attempt received a Gemini 5xx; this exercised the failure-safe path and did not affect the roadmap. Live Gemini RAG checks invoked `search_career_knowledge` for the Data Scientist statistics question and Data Analyst cleaning/visualization question; each returned two results, and every answer URL matched a URL in that same call's retrieved metadata. An unrelated violin question returned no citation and did not invoke RAG. These live checks used the configured local key without printing it, and all workflow data used temporary storage.

## Limitations and Streamlit readiness

The state machine runs synchronously in one local CLI or Streamlit process; it is not a background job queue or distributed lock. The SQLite profile selector is not authentication. A SIGKILL/power loss can leave a stage in progress, which is intentionally resumed from its last checkpoint; the in-flight deterministic calculation may run again. Agent explanation resume invokes a fresh model run. The Streamlit interface reuses `WorkflowService.start_analysis`, `status`, `resume`, `cancel`, `validated_results`, and `run_agent_explanation`. It currently runs operations synchronously in the single local app process; a managed background task would be needed if deployment request timeouts require it.

The workflow is easy to explain: SQLite persists explicit state and validated Python results; deterministic tools own career math; Gemini is an optional explanation step; MCP remains read-only; the SQLite vector table stores real MiniLM semantic retrieval data separately from profile memory. This is substantial state management because state gates execution, validates inputs/results, enables restart, and prevents duplicate roadmap side effects—not only a progress indicator.
