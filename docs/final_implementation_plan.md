## Final-release update (2026-12-18)

This document records the staged implementation plan. The final architecture supersedes its earlier ChromaDB vector-store proposal: real local MiniLM ONNX embeddings and source metadata are now stored in SQLite with career-filtered cosine retrieval. ChromaDB and its production orjson dependency path were removed; the previous local Chroma artifacts were left untouched. The fresh production dependency audit is clean. Current verified results, transient live Gemini error detail, Docker limitations, and the $0 local-demo decision are in [Stage 7 final release review](stage7_final_polish_and_deployment.md), [RAG implementation](rag_implementation.md), and [deployment guide](deployment.md).

﻿# Pathfinders Final Implementation Plan

> Historical plan: staged architecture/security proposals below reflect their original dates. For current implementation, verification and deployment status, follow the final-release update above and the linked release, RAG and deployment documents.

**Status:** RAG Stage 1, SQLite memory/progress Stage 2, workflow state/recovery Stage 3, local Streamlit UI Stage 4, and multi-agent coordination Stage 5 implemented. Public deployment remains unimplemented.
**Audit date:** 2026-12-17
**Branch:** `feature/final-implementation`  
**Working tree before Stage 5:** contained the user's existing `main.py` blank-line edit; it was preserved.

### Stage 6 implementation update (2026-12-17)

Rebranded user-facing copy to Pathfinders and added reusable compass SVG assets, refreshed Streamlit styling, grouped sidebar categories, redesigned onboarding and page content, compact roadmap/resource cards, structured next-step rendering, and visible zero-progress bars. Added current-run RAG citation capture and preservation with regression tests. Internal environment variables, data paths, collection names, Python compatibility identifiers, and SQLite schemas remain unchanged. See [ui_redesign.md](ui_redesign.md). No real user data was changed. Visual browser verification was unavailable in this environment; AppTest is behavior coverage only, with a manual responsive checklist documented.

Final Stage 6 checks: **100 passed, 1 skipped**, `pip check`, targeted compilation, and `git diff --check` passed. Streamlit home and health endpoints returned HTTP 200 using a temporary SQLite database. No browser automation or visual viewport review was performed.

### Stage 5 implementation update (2026-12-17)

Added the Gemini Supervisor and bounded Skill Analyst, Learning Planner, and Knowledge Advisor roles through strict Agents SDK function tools that run specialists with `Runner.run`. At most two distinct specialists can execute per request; deterministic profile-memory answers continue to avoid model calls. Coordinated chat events use existing SQLite workflow checkpoints, and only completed final answers enter conversation history. The terminal single-agent flow remains intact, and `CAREERPILOT_AGENT_MODE=single_agent` selects it as the Streamlit fallback. Added `tests/test_multi_agent.py`, a Streamlit workflow trace test, and [multi-agent implementation notes](multi_agent_implementation.md). Implementation environment: Python 3.13.13, OpenAI Agents SDK 0.26.2, Node.js 26.14.0.

### Stage 5 final verification (2026-12-17)

- Full suite: **94 passed, 1 skipped, 0 failed**. The skipped test is the pre-existing live-agent placeholder; separate authorized Gemini tests were run successfully.
- `python -m pip check`: **No broken requirements found**.
- Targeted `py_compile`: passed for changed application and test modules.
- `git diff --check`: passed.
- Streamlit started using a temporary SQLite path; `GET /_stcore/health` returned **HTTP 200, `ok`**. The server was stopped after verification.
- Live Gemini acceptance used a temporary SQLite profile. Skill Analyst ran both analysis tools; Learning Planner ran `recommend_resources_tool`; Knowledge Advisor ran `search_career_knowledge` and its cited URLs matched retrieved metadata; the combined request ran both Skill Analyst and Learning Planner plus the respective assigned tools. A saved-progress question bypassed Gemini and created no workflow.
- Controlled failure tests used mocks: one timeout retried and completed; retry exhaustion remained resumable without adding an assistant chat message.
- Initial branch was `feature/final-implementation` at `88b9a3f`. The existing user change in `main.py` was a BOM/blank-line-only edit and was preserved alongside the Stage 5 hook integration. No commit or push was made. Deployment was not attempted.

### Stage 4 implementation update (2026-12-16)

Added a modular eight-page Streamlit interface over the existing career tools, memory, workflows, Gemini chat, MCP, and RAG. Profile-bound session state resets on profile switch; no private profile data is globally cached. Confirmed acquired skills remain visible after leaving the active roadmap through existing `skill_progress` records. Gemini instructions now distinguish current skills, completed steps, and future prerequisites. Added Streamlit AppTest and UI service tests. The full suite reports **87 passed, 1 skipped**; dependency check and targeted compilation pass. The local server health and app shell returned HTTP 200, and a live UI-service Gemini/RAG chat returned four chunks with matching citations and restored conversation history. No visual browser session was available; desktop/mobile layout remains on the documented manual checklist. See [streamlit_implementation.md](streamlit_implementation.md).

### Stage 3 implementation update (2026-12-16)

Added a typed state machine and service for deterministic analysis, a separate optional Gemini explanation workflow, transactional SQLite v1-to-v2 migration, checkpoints/transition history, retry/resume/cancel handling, stale-profile rejection, and workflow-linked idempotent roadmap saves. Added terminal status/resume/cancel controls and `docs/state_management.md`. A temporary backup of the pre-existing local v1 database migrated with all row counts preserved (3 profiles, 3 conversations, 6 messages, 2 roadmaps, 14 roadmap steps, 1 progress record); the real database was not changed. Baseline before Stage 3: **36 passed, 1 skipped**. Final suite: **61 passed, 1 skipped**. Live deterministic workflows, Gemini explanation/MCP/custom tools, and career RAG source attribution passed; one initial no-retry Gemini request returned 5xx, followed by a successful retry-enabled run. Details are in `state_management.md`.

### Stage 2 implementation update (2026-12-16)

Added an anonymous profile selector, versioned stdlib SQLite storage for profiles/conversations/messages/roadmaps/roadmap steps/skill progress, a menu-based terminal flow, structured deterministic roadmap persistence, confirmed skill acquisition, and bounded chat restoration using completed visible user/assistant messages. Roadmap display and progress updates are deterministic and model-free. Thirteen temporary-database tests cover schema constraints, profile isolation, cascade deletion, restart/history limits, interrupted turns, roadmap/progress behavior, rollback, invalid states, locking, credential redaction, recommendation routing, and chat integration. Details: [memory implementation notes](memory_implementation.md). The full suite result is 36 passed, 1 skipped.

### Stage 1 implementation update (2026-12-16)

Added curated Markdown guides, a configurable document loader/chunker, persistent Chroma integration, the fixed `search_career_knowledge` tool, Gemini agent instructions, and real MiniLM integration tests. The tokenizer compatibility issue was fixed by pinning tokenizers 0.23.3. Production indexing created 3 documents and 34 chunks; embedding dimensions, process-restart persistence, idempotency, career filtering, and live Gemini citations passed. See [RAG implementation notes](rag_implementation.md). Current suite result: **23 passed, 1 skipped** (existing live-agent pytest placeholder).

## Executive summary

Pathfinders provides a terminal prototype and eight-page local Streamlit app for three curated career paths, four deterministic Python tools, an OpenAI Agents SDK Supervisor and three bounded Gemini specialists, read-only Filesystem MCP, semantic RAG, SQLite memory/progress, and a typed persistent workflow state machine. Deterministic analysis and saved-memory responses remain available offline. Public deployment is not part of Stage 5.

The implemented UI routes model-backed chat through one Gemini Supervisor that may call at most two distinct specialists; simple memory answers continue locally without model calls. The terminal retains the original single-agent path. Any deployment preparation remains separate: use a single service with durable SQLite and Chroma volumes and inject credentials through platform secrets.

## Repository and Git audit

- Branch: `feature/final-implementation`; initial Stage 5 HEAD: `88b9a3f Implement Streamlit web application and backend integration`.
- Initial Stage 5 status contained a user edit in `main.py`: a BOM/blank-line-only change before the module docstring. That whitespace change was preserved while adding hook support.
- Stage 5 touched `agent.py`, `main.py`, `memory_store.py`, `workflow.py`, `ui/services.py`, `ui/views/advisor.py`, and `ui/views/workflow_monitor.py`; tests and documentation were added/updated as noted above.
- The test suite includes tools, agent integration/schema, memory, RAG, workflow, UI services, Streamlit pages, and multi-agent coordination.
- `.env` contents were not read or copied into documentation. Credential status was checked without displaying a value.
- No commit, push, merge, or public deployment was performed.

### Baseline before Stage 5

The application baseline supplied for Stage 5 was **87 passed, 1 skipped**. The final Stage 5 suite and live acceptance results are recorded in the implementation update at the top of this plan and in [multi-agent implementation notes](multi_agent_implementation.md).

The skipped pytest case remains a manual live-agent placeholder. Separate authorized Gemini, MCP, RAG citation, and Streamlit health checks were run using temporary local profiles/databases.

## Current implementation audit

### Application behavior

- `main.py` retains the terminal interface and original single-agent path. Streamlit model-backed chat uses the new Supervisor team; deterministic saved-progress routing remains local and model-free.
- `agent.py` retains the original advisor builder and now also creates the Gemini Supervisor, Skill Analyst, Learning Planner, and Knowledge Advisor with strict SDK tools and typed shared context.
- `ui/services.py` validates the active profile, prepares a short history/context, executes coordinated chat under `WorkflowService`, and commits only completed visible assistant text.
- `workflow.py` stores bounded Supervisor/specialist/tool/retry/status events using the existing v2 SQLite checkpoint and transition APIs. `memory_store.py` adds a profile-scoped pending-message lookup used for safe resume; no schema migration was needed.
- Streamlit retains its eight pages. AI Career Advisor and Workflow Monitor display persisted execution evidence without exposing model reasoning.
- `agent.py` configures Gemini through the OpenAI-compatible endpoint, disables SDK tracing, and starts Filesystem MCP using `npx` in a Windows `cmd /c` wrapper.
- MCP is scoped to the absolute `data/` directory, starts `--read-only`, and statically permits `read_text_file`. Tool list caching is enabled.
- `tools.py` implements alias-aware comparison, a curated-list coverage percentage, prerequisite-aware roadmap ordering, and local resource lookup. These are deterministic and mostly independently testable.
- `config.py` loads JSON and `.env`, resolves paths relative to the source file, and exposes a non-secret key status.
- Career and resource data are small JSON catalogs. Career requirements are explicitly described in the docs as educational starter examples, not live labor-market research.

### Remaining limitations

- The active profile selector is local profile selection, not authentication. Public/shared deployment needs identity, authorization, and explicit profile ownership.
- Career and resource catalogs are curated educational starter data and are not live labor-market research. RAG can return relevant source snippets but cannot guarantee source freshness or complete coverage.
- The v2 workflow schema uses the existing `agent_explanation` workflow type for multi-agent chat and distinguishes it with `workflow_purpose="multi_agent_chat"`; this avoids a risky database rebuild but is a naming compromise.
- Strict SDK turn limits can stop a task if a model repeats tool calls. The error is recorded and transient network/provider failures use one bounded workflow retry; authentication and maximum-turn failures are not retried.
- The Filesystem MCP launcher is Windows-specific. Linux deployment needs a platform-aware Node/npx command and a pinned/preinstalled MCP server.
- No public deployment target was selected or tested. Durable SQLite/Chroma volumes, secret injection, target-host MCP compatibility, and Chroma security review remain deployment work.

## Rubric compliance matrix

| Rubric criterion | Current evidence | Status | Work to earn full marks |
|---|---|---|---|
| Presentation â€” problem and solution (3) | README, demo scenarios, and end-to-end learner journey for three career paths | Implemented; course presentation remains student-led | Demonstrate profile → analysis → ordered roadmap → saved progress → grounded chat and explain catalog limits. |
| Agent framework, custom tools and MCPs (5) | OpenAI Agents SDK Supervisor and three specialists, four deterministic tools, RAG tool, read-only MCP | Implemented; live specialist/tool calls verified | Explain supervisor delegation boundary, tool assignments, MCP/RAG differences, and bounded execution. |
| Persona, reasoning and knowledge (RAG / Memory) (4) | Specialist responsibilities, source-attributed Chroma RAG, profile-scoped SQLite history/roadmap/progress | Implemented locally; live citation and offline memory checks passed | Demonstrate current sources, restart/profile isolation, and distinction between current skills and completed roadmap steps. |
| Working system and live demo (4) | Eight-page Streamlit app, terminal path, workflow trace/recovery, Gemini acceptance and offline routes | Local system verified; deployment pending | Rehearse one combined-agent request, one RAG citation, one offline question, and a controlled recovery path. |
| Individual Q&A and technical understanding (3) | Architecture diagrams, workflow trace, testable delegation limits, implementation notes | Prepared; final result depends on student explanation | Explain typed context, one-layer delegation, local tools vs. model calls, safe retries, and storage boundaries. |
| Code quality and documentation (1) | Modular services, typed context/workflow records, automated tests, README and stage docs | Implemented and verified | Keep local secrets/data untracked; deployment docs must be updated when a host is chosen. |

The matrix is a planning assessment, not an instructor score guarantee.

## Implemented architecture

```mermaid
flowchart LR
  U[Student] --> UI[Streamlit pages]
  UI --> S[Application services]
  S --> LOCAL[Deterministic memory route]
  LOCAL --> DB[(SQLite profiles, chat, roadmaps, progress, events)]
  S --> W[Validated chat workflow]
  W --> SUP[Gemini Supervisor]
  SUP --> SA[Skill Analyst]
  SUP --> LP[Learning Planner]
  SUP --> KA[Knowledge Advisor]
  SA --> D[Deterministic career tools]
  LP --> D
  SA --> MCP[Filesystem MCP, read only]
  MCP --> CAREER[data/careers.json]
  KA --> R[RAG retrieval service]
  R --> C[(ChromaDB / MiniLM)]
  C --> K[Curated career documents]
  W --> DB
  W --> FINAL[Final completed response]
  FINAL --> DB
```

The Streamlit service owns orchestration, while business rules remain in deterministic tools, SQLite, and RAG modules. SQLite is the canonical record for user data and coordination event metadata; ChromaDB is a derived index rebuilt from curated source documents. The existing terminal one-agent path is preserved.

For an individual/single-user course demo, default to a local anonymous profile ID and a local persistent data directory. If multi-user deployment is required, authentication and user isolation become prerequisites; do not infer security from a session ID.

## Implemented file structure

```text
Pathfinders_AI/
  app.py                         # Streamlit entry point and eight-page router
  main.py                        # Preserved terminal flow and SDK debug hooks
  agent.py                       # Legacy single agent plus typed Gemini agent team
  tools.py                       # Four deterministic career tools
  memory_store.py                # Versioned profile/chat/roadmap/workflow SQLite store
  workflow.py                    # Persistent transitions, retries, and coordination events
  ui/
    services.py                  # Profile-scoped service and agent orchestration
    session.py                   # Browser session and profile switching
    views/                        # Dashboard, advisor, roadmap, progress, and other pages
  rag_config.py                  # RAG paths and retrieval settings
  rag_documents.py               # Curated Markdown loading and chunking
  rag_store.py                   # Persistent Chroma collection
  rag_retrieval.py               # Career-filtered semantic retrieval
  rag_tools.py                   # Agents SDK RAG tool
  index_knowledge.py             # Knowledge index command
  data/
    careers.json
    resources.json
    knowledge/*.md               # Curated source-attributed learning guides
  tests/
    test_tools.py
    test_agent.py
    test_memory_store.py
    test_workflow.py
    test_multi_agent.py
    test_rag.py
    test_ui_services.py
    test_streamlit_app.py
  docs/
    architecture.md
    final_implementation_plan.md
    multi_agent_implementation.md
    state_management.md
    memory_implementation.md
    rag_implementation.md
    streamlit_implementation.md
  requirements.txt
  .env.example
```

This deliberately keeps the existing root modules and shared service boundary so a student can trace a request without navigating a large framework scaffold.

## RAG design and maintenance

1. Maintain the existing small, curated career guide set using stable sources. Keep source title, publisher, canonical URL, review date, career tags, and source ID in metadata. Do not treat current JSON lists as externally verified facts.
2. Keep `careers.json` and `resources.json` as structured deterministic data. Use RAG for explanatory knowledge and learning guidance, not skill coverage calculations or resource URL generation.
3. Ingest text/Markdown into stable chunks with deterministic IDs derived from source ID, version, and chunk index. Add metadata filters for career and document type. Keep chunking settings and embedding model/version explicit.
4. Store ChromaDB locally under a configured data directory. Build an index command that can safely recreate it from source documents; never make SQLite depend on Chroma availability.
5. Retrieval service returns top-k chunks with source metadata and a relevance threshold. If no chunks pass the threshold or the index/embedding provider is unavailable, state that sourced knowledge is unavailable and fall back only to the deterministic JSON catalog where appropriate. Do not fabricate citations.
6. Include source labels/links adjacent to factual claims in the assistant response and in the Resources page. Preserve citations in saved roadmap/chat records.
7. Evaluate with a small query set per career: relevant source recall, citation correctness, unsupported-answer checks, and empty/out-of-scope queries. Keep source attribution in the test assertions.

RAG should offer evidence snippets and attribution, not guarantee that a source is current or universally applicable. Record review dates, show them in the UI, and provide a clear â€œno source foundâ€ state. Avoid scraping arbitrary live websites during a user request.

## SQLite memory and workflow implementation

Use a schema version and short transactions. Enable foreign keys; consider WAL for local concurrent reads. Configure a single absolute database path from environment, create parent directories, and never store secrets or raw API credentials.

Implemented schema: `user_profiles`, `conversations`, `messages`, `roadmaps`, `roadmap_steps`, and `skill_progress`. `memory_store.py` applies constraints, foreign keys, indexes, versioning, parameterized SQL, and transaction boundaries. See [memory implementation notes](memory_implementation.md) for column-level behavior and safe history reconstruction. The profile selector is not authentication; records are anonymous and isolated by generated profile ID.

## Explicit state management implementation

The implemented `WorkflowState` validates transitions for deterministic analysis and optional agent runs. Coordinated chat reuses the existing profile-validation, memory-load, and agent-execution states and stores its purpose plus bounded execution events in a checkpoint. Recoverable provider/MCP/RAG failures use a single chat retry and a resumable `RETRY_PENDING` state; invalid results, missing credentials, and maximum-turn failures produce safe failure status. Workflow details are profile-scoped and do not include prompts, tool payloads, or reasoning. Tests cover stale profile data, transition rules, restart recovery, retries, retry exhaustion, cancellation, and coordinated chat event persistence.

## Multi-agent coordination implementation

The implementation uses a Gemini Supervisor with three task specialists: Skill Analyst, Learning Planner, and Knowledge Advisor. The Supervisor gets only strict delegate function tools and calls each specialist through the installed Agents SDK `Runner.run`. A typed profile context is shared; specialist agents have no delegate tools. A lock-protected request context allows at most two distinct specialists and prevents duplicate specialist execution. Maximum turns and a one-retry workflow bound model use. Deterministic progress answers bypass the model. Specialist/tool assignments, actual event recording, retry policy, and live evidence are documented in [multi_agent_implementation.md](multi_agent_implementation.md).

## Streamlit interface (implemented in Stage 4)

`app.py` renders onboarding and eight navigable pages: Dashboard, Skill Analysis, My Roadmap, Learning Resources, AI Career Advisor, My Progress, Workflow Monitor, and Profile Settings. `ui/services.py` delegates to the existing deterministic tools, SQLite store, workflow state machine, Gemini agent, MCP, and RAG. Session state holds transient navigation/profile references only; profile data remains SQLite-backed and no private data is globally cached.

The UI is local-only, binds to `127.0.0.1`, and retains the terminal entry point. Detailed implementation and manual browser acceptance are documented in `docs/streamlit_implementation.md`.

## Implementation stages

1. **RAG Stage 1 (implemented and verified)**: curated career files, source metadata, stable chunking, persistent Chroma indexing, fixed agent tool, MiniLM integration tests, and live Gemini citation checks are complete. Re-run after knowledge/dependency changes.
2. **SQLite memory (implemented and tested)**: stdlib versioned schema, profile-scoped storage, completed visible chat history, structured deterministic roadmaps, progress status, explicit acquired-skill confirmation, restart tests, and confirmed profile deletion are complete. Streamlit profile-switch reset and UI session handling were added in Stage 4.
3. **Workflow state (implemented and tested)**: transitions, validation, checkpoints, safe error classes, bounded retry/resume, cancellation, profile freshness checks, idempotent saves, and terminal controls are complete.
4. **Streamlit UI (implemented and tested)**: eight local pages reuse existing services, preserve the CLI, and have AppTest/service coverage.
5. **Bounded agent coordination (implemented and tested)**: Supervisor with three non-recursive specialists, at-most-two distinct delegation, typed context, workflow event tracing, chat persistence, automated tests, and live Gemini acceptance.
6. **Hardening and documentation (implemented for local use)**: updated README/architecture/final plan, multi-agent design, safe errors, full offline suite, live acceptance, dependency check, compilation, and local Streamlit health check.
7. **Deployment preparation (not implemented)**: select a target host, resolve MCP command portability, recheck Chroma advisories, configure durable SQLite/Chroma storage and secrets, then validate the packaged service and restart recovery.

Each stage should leave the terminal path functional and produce a reviewable result before the next stage.

## Bonus feature strategy

| Bonus | Recommendation | Reason / guardrail |
|---|---|---|
| State management | Implement explicitly | Strong fit; enables validation, resume, recoverable errors and reliable demo behavior. |
| Multi-agent coordination | Implemented narrowly and optionally | One Supervisor calls at most two relevant specialists; deterministic answers avoid model calls and the terminal single-agent path remains. |
| System deployment | Deferred for a separate stage | No target host was selected; validate MCP portability, Chroma security, durable storage, and secret injection before publishing. |

Prioritize state management and deployment as reliable bonus evidence. Multi-agent coordination is conditional: include it only if the chosen Agents SDK/Gemini combination can be exercised repeatedly with deterministic offline tests and a successful live demo. Avoid using agent count as a proxy for quality.

## Testing strategy

### Offline automated tests

- Preserve and extend deterministic tests for all three careers, empty/full/partial profiles, aliases, extra skills, malformed input, empty resource matches, and roadmap prerequisites/cycles.
- JSON/schema tests for career/resource/document metadata, source URL presence, stable IDs, and data validation.
- Workflow tests for every allowed transition, blocked invalid transition, interrupted state, recovery, idempotent retry, and invalid/corrupt persisted state.
- SQLite tests for migrations from empty and prior schema, CRUD, constraints, isolation by profile, message ordering, transaction rollback, deletion/reset, and temporary-database operation.
- RAG tests for deterministic ingestion IDs, filtering, source metadata/citations, threshold/no-result behavior, index rebuild, missing/corrupt index, and no network requirement when using a deterministic test embedding fixture.
- Service tests using fake model/retriever/repository adapters for success, timeouts, 429/rate limits, unavailable MCP, provider errors, and graceful degraded responses. Verify no API key or private payload appears in logs/errors.
- Agent tests for tool schemas, fixed MCP allowlist/read-only args, call/turn limits, optional delegation policy, and no specialist calls for simple tasks.
- Streamlit smoke tests for page rendering, invalid forms, navigation, loading/errors, reset, and persisted progress. Keep business logic out of UI tests.
- Dependency/security checks should verify pinned versions and that `.env`, local SQLite files, and Chroma indexes are ignored and absent from image/build context.

### Live acceptance tests (manual, credentialed, documented)

1. Fresh install/container start with secrets supplied out-of-band; no key printed to logs or rendered UI.
2. Generate a roadmap for each supported career and confirm deterministic match percentage, ordered steps, resource links, and source citations.
3. Empty and full skill profile; invalid career/level correction without losing valid form data.
4. Ask a source-based question and verify each factual source label/link matches a retrieved chunk; ask an unsupported question and verify the no-source response.
5. Save roadmap, restart app, reload profile and chat, and confirm roadmap/progress/history recover from the mounted database.
6. Mark a step in progress/completed, revisit dashboard/progress, and verify consistent persisted state.
7. Simulate missing MCP, missing Chroma index, Gemini 429, timeout, and invalid credential; confirm safe messages, retry/resume behavior, and deterministic fallback boundaries.
8. Reset/delete a profile and confirm personal records are removed as documented.
9. Demonstrate optional specialist coordination once, then demonstrate that a routine deterministic request does not call it.
10. Run from the target deployment platform and validate health check, persistence across restart, resource bounds, and actual Streamlit port binding.

Record date, commit hash, model/dependency versions, test result, and any known failure. Avoid putting tokens or sensitive transcripts in demo evidence.

## Deployment strategy

### Recommended deployment shape

Use a single Docker image for Streamlit and Python services, plus a mounted persistent data volume for SQLite and (if local Chroma is retained) its index. Keep source knowledge and ingest tooling in the image; rebuild the Chroma collection at image build or an explicit initialization step. Back up SQLite separately. Provide a health check and graceful startup when an index must be rebuilt. For a course demo, a single persistent VM/container host or managed app platform with a persistent volume is the simplest initial target.

### Compatibility findings and actions

- **Filesystem MCP / Node.js**: current documented setup needs Node.js and `npx`; current Windows launcher is not portable. Pin/verify a Node LTS version and MCP package version. On Linux, use direct executable invocation and pass only the data directory in read-only mode. Prefer packaging the MCP server in the same image or a pinned local package to avoid runtime `npx` downloads. Verify tool names against the installed server. If MCP is unavailable, expose a degraded knowledge state; do not claim an MCP retrieval occurred.
- **Gemini / Agents SDK**: model and SDK endpoint behavior can change. Pin a tested SDK and model configuration, set timeouts/turn limits, handle 429/5xx/auth errors, and perform a target-platform smoke run. Keep the existing endpoint adapter isolated.
- **ChromaDB**: local persistent mode is suitable for a single app instance when index and package versions are compatible. Keep the index rebuildable and avoid sharing one local index among scaled ephemeral replicas. If platform storage is ephemeral or multi-replica scaling is needed, use a separately hosted vector service or accept rebuild-on-start; confirm external-service choice before implementation.
- **ChromaDB security status**: the selected 1.5.9 release is currently listed in high/critical reviewed advisories, with no patched version indicated in the advisory checked. The implementation uses only the embedded persistent client and no exposed Chroma API server, remote model repository, `trust_remote_code`, or multi-tenant auth. Treat this as a constrained local demo dependency, not approved for untrusted public/multi-tenant deployment; recheck advisories before deployment. See [RAG implementation security note](rag_implementation.md#security-note-for-chromadb-159).
- **SQLite**: reliable for a single instance or modest write concurrency with a persistent local volume. Do not put the database on an ephemeral filesystem or assume network filesystems provide safe SQLite locking. For multiple replicas/high concurrent writes, move to a managed relational database; this is outside the simple student baseline.
- **Streamlit**: bind to the platform-provided port/interface and configure headless mode. Session state is transient and must not be treated as persisted memory. Verify secrets, health checks, idle behavior, and volume mounts on the selected host.
- **Dependencies/build**: pin Python dependencies and choose a Python version supported by all selected packages. Add Docker build checks for Python, Node, npm, and package install; use a non-root runtime where practical. Keep `.env`, local databases, vector indexes, caches, and credentials out of the image.

No target host has been selected or tested yet, so deployment compatibility remains a plan pending a concrete platform and smoke test.

## Security and credential management

- Keep `.env` local and ignored; commit only `.env.example` with variable names and harmless placeholders.
- For local use, validate required variables at startup and display only missing/configured status, never the value.
- For deployment, configure `GEMINI_API_KEY` through the host's secret manager/environment-secret facility. Never bake secrets into Docker layers, build args, source control, logs, prompts, or screenshots.
- Restrict MCP root to curated knowledge files and read-only operations; do not mount the SQLite database or application secrets into its accessible root.
- Use parameterized SQL, server-side validation, output escaping/default Streamlit escaping, bounded inputs, safe exception mapping, and request/turn limits.
- Avoid unnecessary personal data. Define profile reset/export/retention behavior before enabling deployment to other users. Use authentication and per-user authorization before exposing persistent profiles on a public/shared deployment.
- Add `.dockerignore` and verify ignored local secret/database/index files are excluded from Git status and container build context.

## Acceptance criteria

The final implementation is ready for course demo when:

- Existing terminal behavior and all four existing tool functions remain available and their current tests continue passing.
- All eight Streamlit pages render against profile-scoped persisted records; deterministic career workflows persist across app and process restarts.
- Every roadmap percentage is computed by deterministic code, labeled as curated-list coverage, and never presented as employability.
- RAG-backed claims carry correct source attribution; missing retrieval is stated plainly with no fabricated source.
- SQLite profile, conversation, roadmap, and progress writes satisfy schema constraints and reset behavior.
- Workflow input validation, transition guards, checkpoint/resume, and recoverable failures are covered by automated tests.
- Missing MCP/RAG services and Gemini rate-limit/timeout/auth failures produce safe actionable UI states without losing committed work or exposing credentials.
- Specialist delegation is bounded, optional, tested, and skipped for simple tasks; if live reliability is not achieved, the baseline single-agent system still demos fully.
- Offline suite passes; live acceptance cases are passed and recorded or explicitly listed as a known limitation.
- Container starts on the selected host, secrets are injected out-of-band, and SQLite data survives an app restart.
- Documentation explains setup, architecture, data boundaries, citations, memory/retention, failure recovery, deployment, limitations, and demo/Q&A talking points.

## Risks and limitations

| Risk | Impact | Mitigation |
|---|---|---|
| Gemini API quotas, outages, or model behavior changes | Chat/delegation unavailable or inconsistent | Bound calls, retry only safe cases, preserve deterministic functions and saved state, rehearse offline/degraded demo. |
| MCP package/Node/runtime incompatibility | Career knowledge read fails | Pin packages/runtime, preinstall in image, test actual MCP startup on target OS; show safe degraded state. |
| RAG retrieval or source staleness | Misleading career guidance | Curate/review sources, show review dates, evaluate citations, threshold retrieval, say when evidence is missing. |
| SQLite or Chroma storage is ephemeral | Lost memory/index after restart | Persistent mounted volume, startup checks, backups, rebuildable vector index, restart acceptance test. |
| Scope grows beyond student explanation | Harder Q&A and more integration defects | Preserve deterministic core, implement stages, cap specialist agents, remove features that do not add demonstrable value. |
| Multi-agent adds latency/cost and Gemini SDK complexity | Worse reliability with little benefit | Delegate only when useful; cap distinct specialists and SDK turns; preserve deterministic and terminal single-agent paths. |
| Public deployment stores learner records | Privacy/security concern | Anonymous minimal profile, reset/retention controls, authentication and isolation before multi-user access. |
| Dependencies drift or conflict | Installation and deployment failures | Pin tested versions, document Python/Node versions, perform clean build and target smoke tests. |
| Curated catalogs are incomplete | Coverage may be misunderstood | Label educational starter data and coverage measure clearly; avoid hiring/job-readiness claims. |

## Approval checkpoint

This document records implementation status and the remaining scope. RAG, persistent memory/progress, workflow state/recovery, local Streamlit UI, and bounded multi-agent coordination are implemented. Public deployment remains unimplemented and requires a target-host compatibility check, durable storage, secret injection, and the Chroma security review recorded in `docs/rag_implementation.md`.


## Stage 7 status update (2026-12-17)

Stage 7 polish and deployment preparation are implemented locally. The React frontend has system-aware persistent light/dark mode using the final Emerald & Forest palette; Streamlit styles/charts now use the same light palette. Hook warnings were resolved, frontend route/API integration and public-mode session/profile isolation are covered by tests, and the Docker/Render deployment files and `docs/deployment.md` are prepared. Responsive screenshots cover landing and dashboard at 1440, 1280, and 390 px in both themes.

The prepared deployment has not been built or deployed: Docker Desktop's Linux engine was unavailable, and `pip-audit` reports unresolved advisories in ChromaDB 1.5.9 and orjson 3.13.0. Frontend `npm audit --omit=dev` reports zero vulnerabilities. Do not deploy publicly until the Python dependency findings are fixed or an independent review documents an acceptable mitigation, a Docker build/runtime smoke test passes, and HTTPS acceptance checks complete. Full details and exact deployment steps are in [docs/deployment.md](deployment.md) and [Stage 7 test/security notes](stage7_final_polish_and_deployment.md).
