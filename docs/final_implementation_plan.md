# CareerPilot AI Final Implementation Plan

**Status:** RAG Stage 1, SQLite memory/progress Stage 2, workflow state/recovery Stage 3, and local Streamlit UI Stage 4 implemented. Multi-agent coordination and deployment remain planned.
**Audit date:** 2026-12-16  
**Branch:** `feature/final-implementation`  
**Working tree before this document:** clean.

### Stage 4 implementation update (2026-12-16)

Added a modular eight-page Streamlit interface over the existing career tools, memory, workflows, Gemini chat, MCP, and RAG. Profile-bound session state resets on profile switch; no private profile data is globally cached. Confirmed acquired skills remain visible after leaving the active roadmap through existing `skill_progress` records. Gemini instructions now distinguish current skills, completed steps, and future prerequisites. Added Streamlit AppTest and UI service tests. The full suite reports **87 passed, 1 skipped**; dependency check and targeted compilation pass. The local server health and app shell returned HTTP 200, and a live UI-service Gemini/RAG chat returned four chunks with matching citations and restored conversation history. No visual browser session was available; desktop/mobile layout remains on the documented manual checklist. See [streamlit_implementation.md](streamlit_implementation.md).

### Stage 3 implementation update (2026-12-16)

Added a typed state machine and service for deterministic analysis, a separate optional Gemini explanation workflow, transactional SQLite v1-to-v2 migration, checkpoints/transition history, retry/resume/cancel handling, stale-profile rejection, and workflow-linked idempotent roadmap saves. Added terminal status/resume/cancel controls and `docs/state_management.md`. A temporary backup of the pre-existing local v1 database migrated with all row counts preserved (3 profiles, 3 conversations, 6 messages, 2 roadmaps, 14 roadmap steps, 1 progress record); the real database was not changed. Baseline before Stage 3: **36 passed, 1 skipped**. Final suite: **61 passed, 1 skipped**. Live deterministic workflows, Gemini explanation/MCP/custom tools, and career RAG source attribution passed; one initial no-retry Gemini request returned 5xx, followed by a successful retry-enabled run. Details are in `state_management.md`.

### Stage 2 implementation update (2026-12-16)

Added an anonymous profile selector, versioned stdlib SQLite storage for profiles/conversations/messages/roadmaps/roadmap steps/skill progress, a menu-based terminal flow, structured deterministic roadmap persistence, confirmed skill acquisition, and bounded chat restoration using completed visible user/assistant messages. Roadmap display and progress updates are deterministic and model-free. Thirteen temporary-database tests cover schema constraints, profile isolation, cascade deletion, restart/history limits, interrupted turns, roadmap/progress behavior, rollback, invalid states, locking, credential redaction, recommendation routing, and chat integration. Details: [memory implementation notes](memory_implementation.md). The full suite result is 36 passed, 1 skipped.

### Stage 1 implementation update (2026-12-16)

Added curated Markdown guides, a configurable document loader/chunker, persistent Chroma integration, the fixed `search_career_knowledge` tool, Gemini agent instructions, and real MiniLM integration tests. The tokenizer compatibility issue was fixed by pinning tokenizers 0.23.3. Production indexing created 3 documents and 34 chunks; embedding dimensions, process-restart persistence, idempotency, career filtering, and live Gemini citations passed. See [RAG implementation notes](rag_implementation.md). Current suite result: **23 passed, 1 skipped** (existing live-agent pytest placeholder).

## Executive summary

CareerPilot provides a terminal prototype with three curated career paths, four deterministic Python tools, one OpenAI Agents SDK agent configured for Gemini, read-only Filesystem MCP, semantic RAG, SQLite memory/progress, and a typed persistent workflow state machine. Deterministic analysis can run offline; the optional model explanation is a separately checkpointed flow. Multi-agent coordination and deployment remain future stages.

Recommended final scope is a small modular Streamlit application with a deterministic application workflow, SQLite as the source of truth for profile/history/roadmaps/progress, and ChromaDB as a rebuildable retrieval index over curated documents. Keep the current single advisor agent as the default. Add specialist agents only for a user-visible, multi-step task where delegation saves work or produces a distinct review; do not invoke multiple agents for routine deterministic roadmap generation. Deploy as a single-container app on a persistent volume, with credentials injected through deployment secrets. Retain the existing terminal path until the web path has passed acceptance checks.

## Repository and Git audit

- Branch: `feature/final-implementation`.
- Initial `git status --short --branch`: branch only, no modified or untracked files. This document is the requested intentional addition.
- Python application files: `main.py`, `agent.py`, `config.py`, `tools.py`, `mcp_config.py`.
- Knowledge files: `data/careers.json`, `data/resources.json`.
- Tests: `tests/test_tools.py`, `tests/test_agent.py`.
- Documentation: `README.md`, `docs/architecture.md`, `docs/phase2_report.md`, `docs/demo_scenarios.md`.
- Config/dependencies: `requirements.txt`, `pytest.ini`, `.gitignore`, `.env.example`.
- `.github/` has no `workflows` directory. `.env` exists locally and is ignored; its contents were not read or copied into this plan.

### Existing test run

Command: `.venv\Scripts\python.exe -m pytest`  
Result: **13 passed, 1 skipped**, exit code 0, Python 3.13.13 / pytest 9.2.0. The skipped test is deliberately a live integration placeholder requiring explicit manual API/MCP use. No network-backed tests or live credential checks were run.

Existing tests cover skill aliases and comparison, coverage edge cases, roadmap generation, resource misses and validation, agent/tool schema construction, safe API-key status, and credential redaction. They do not exercise a live Gemini request or MCP server in pytest.

## Current implementation audit

### Application behavior

- `main.py` now presents a profile selection and menu. It stores deterministic analyses, structured roadmaps, completed chat turns, and learner-reported progress in SQLite. Chat restores bounded completed visible text; SDK tool-call history is not persisted. Gemini and MCP remain available for explanations and knowledge questions.
- `agent.py` defines one persona-driven advisor and four Agents SDK function tools. It configures Gemini through the OpenAI-compatible endpoint, disables SDK tracing, and starts Filesystem MCP using `npx` in a Windows `cmd /c` wrapper.
- MCP is scoped to the absolute `data/` directory, starts `--read-only`, and statically permits `read_text_file`. Tool list caching is enabled.
- `tools.py` implements alias-aware comparison, a curated-list coverage percentage, prerequisite-aware roadmap ordering, and local resource lookup. These are deterministic and mostly independently testable.
- `config.py` loads JSON and `.env`, resolves paths relative to the source file, and exposes a non-secret key status.
- Career and resource data are small JSON catalogs. Career requirements are explicitly described in the docs as educational starter examples, not live labor-market research.

### Limitations and correctness concerns to address

- Input validation is mostly one-shot: invalid career or experience exits instead of offering a correction loop. Skill input has no size or count limits.
- Profiles, saved roadmaps, progress records, and completed conversation history are persisted locally in SQLite. The profile selector is not authentication and is appropriate only for a local single-user demo.
- Knowledge retrieval is a direct MCP file read rather than semantic RAG. Resources are looked up by exact normalized skill from JSON; there are no retrieved chunks, citations, or source metadata in generated answers.
- Roadmap prerequisite ordering depends on whether prerequisite skills are in the missing set; current skills are not passed into `generate_roadmap`, so already-satisfied prerequisites are not explicit in the roadmap input. Prerequisite/catalog validation and cycles are not surfaced to users.
- `analyze_skills` validates the outer lists but normalization failures on member types can surface as exceptions; error messages should become consistent at the UI/service boundary.
- The deterministic analysis is now governed by explicit typed workflow states and checkpoints. Chat remains a direct agent request; multi-turn agent calls are not modeled as durable workflow stages, and incomplete SDK tool sequences are not resumed.
- Exception reporting is sanitized and useful for the terminal prototype, but no UI-safe error mapping, retry policy, request timeout policy, or rate-limit/backoff behavior is implemented.
- `requirements.txt` does not pin versions and does not include Streamlit, ChromaDB, or a SQLite migration utility. Runtime compatibility must be proven against selected pinned versions.
- MCP's `cmd /c npx` launch is Windows-specific. A Linux deployment needs a direct `npx` command or a Node-based sidecar/container arrangement, plus a compatible Node version and package retrieval strategy.
- Existing tests validate schemas and deterministic logic but do not cover persistence, retrieval quality/citations, state recovery, Streamlit navigation, rate limits, or deployment startup.
- No deployment manifests, container files, CI workflows, or health checks are present.

## Rubric compliance matrix

| Rubric criterion | Current evidence | Status | Work to earn full marks |
|---|---|---|---|
| Presentation â€” problem and solution (3) | README and Phase 2 report state the student career-planning problem, intended user, outputs, and limits | Strong baseline; final demo flow needed | Refresh presentation/docs around one clear problem, measurable user journey, examples, and explicit limits. Show one end-to-end learner outcome. |
| Agent framework, custom tools and MCPs (5) | OpenAI Agents SDK agent, four custom function tools, read-only Filesystem MCP | Implemented baseline | Preserve and demo each tool and MCP call. Add stable error handling and explain the boundary: deterministic analysis vs. model language vs. MCP/retrieval. Do not add agents/tools without a demonstrable use. |
| Persona, reasoning and knowledge (RAG / Memory) (4) | Advisor persona, curated-document RAG and source attribution, SQLite profiles/history/roadmaps/progress | Implemented locally; see live verification notes | Demonstrate retrieved-source citation, restart restoration, profile isolation, saved roadmap, and explicit difference between progress and skill coverage. |
| Working system and live demo (4) | Terminal workflow with state checkpoints, memory, RAG, and deterministic offline path | Strong local evidence; deployment pending | Demonstrate one successful workflow, status/resume after interruption, an optional explanation failure, and profile-scoped saved progress. |
| Individual Q&A and technical understanding (3) | Existing architecture/demo docs and deterministic calculations support explanation | Depends on student demonstration | Provide concise architecture/data-flow explanation, failure/recovery demonstration, and prepared answers on RAG, memory, MCP, agent decisions, privacy, and limits. Keep implementation understandable. |
| Code quality and documentation (1) | Separate modules, docstrings, tests, README and phase docs | Good baseline | Maintain small modules, typed boundaries, config validation, tests, updated setup/deploy docs, and no committed credentials or generated local DB/index. |

The matrix is a planning assessment, not an instructor score guarantee.

## Proposed architecture

```mermaid
flowchart LR
  U[Student] --> UI[Streamlit pages]
  UI --> S[Application services]
  S --> W[Validated workflow state machine]
  W --> D[Deterministic career tools]
  W --> R[RAG retrieval service]
  R --> C[(ChromaDB index)]
  C --> K[Curated career documents]
  S --> DB[(SQLite profile, messages, roadmaps, progress)]
  W --> A[Career advisor agent: Gemini via Agents SDK]
  A --> MCP[Filesystem MCP, read only]
  MCP --> K
  A --> S
```

Keep service interfaces independent of Streamlit. Use SQLite as the canonical record for user data; treat ChromaDB as a derived index that can be rebuilt from versioned source documents. Keep calculations, input validation, state transitions, and persistence deterministic. Invoke Gemini for conversational explanation, clarification, and bounded synthesis. MCP remains read-only and only exposes explicitly selected knowledge files or directories.

For an individual/single-user course demo, default to a local anonymous profile ID and a local persistent data directory. If multi-user deployment is required, authentication and user isolation become prerequisites; do not infer security from a session ID.

## Proposed file structure

```text
CareerPilot_AI/
  app.py                         # Streamlit entry point and page router
  main.py                        # Retained terminal entry point during migration
  agent.py                       # Existing Gemini/Agents SDK adapter and persona
  config.py                      # Validated environment and path configuration
  mcp_config.py                  # Platform-aware restricted MCP launch settings
  tools.py                       # Existing deterministic tool functions
  rag_config.py                  # RAG path, chunking, and retrieval settings
  rag_documents.py               # Markdown loading, cleaning, chunking, stable IDs
  rag_store.py                   # Persistent Chroma collection and idempotent indexing
  rag_retrieval.py               # Validated career-filtered semantic search
  rag_tools.py                   # Agents SDK tool adapter
  index_knowledge.py             # Manual index build/update command
  careerpilot/
    models.py                    # Typed profile, workflow, retrieval, and result models
    services/
      career_service.py          # Career lookup and input validation
      roadmap_service.py         # Workflow orchestration using existing tools
      retrieval_service.py       # Chroma querying, metadata filtering, citations
      memory_service.py          # SQLite repositories and transactions
      progress_service.py        # Learning status and completion tracking
      agent_service.py           # Bounded model calls, timeout/retry/error mapping
    state/
      workflow.py                # State enum, transitions, invariants, recovery
      session.py                 # Streamlit session-to-persisted-profile adapter
    persistence/
      db.py                      # SQLite connection, WAL/foreign keys, schema version
      migrations/                # Small ordered SQL migrations
      repositories.py            # Profile/history/roadmap/progress CRUD
    rag/
      ingest.py                  # Deterministic document loading/chunking/index build
      schemas.py                 # Source/chunk metadata definitions
  data/
    careers.json                 # Existing curated career definitions
    resources.json               # Existing resource catalog
    knowledge/                   # Curated, reviewed, versioned career guides
      README.md                  # Editorial policy, sources, review dates
      ...
  tests/
    test_tools.py                # Existing deterministic tests
    test_agent.py                # Existing SDK schema checks
    test_workflow.py             # Transition and recovery tests
    test_memory.py               # SQLite repository and migration tests
    test_rag.py                  # Ingestion, retrieval, citation, empty-index tests
    test_services.py             # Orchestration, rate-limit, timeout/error mapping
    test_ui_smoke.py             # Minimal Streamlit page/session smoke checks
    fixtures/                    # Small synthetic documents and temporary databases
  docs/
    architecture.md
    final_implementation_plan.md
    phase2_report.md
    demo_scenarios.md
    deployment.md
    privacy_and_data.md
  Dockerfile
  .dockerignore
  .streamlit/config.toml
  requirements.txt               # Pin and document compatible dependency versions
  requirements-dev.txt           # Optional test/dev-only packages
  .env.example                   # Names/placeholders only
```

Avoid adding all modules if the implementation does not need them: the minimum useful split is models, workflow, memory repository, retrieval service, and Streamlit entry point. Keep existing root files compatible until the new flow is accepted.

## RAG plan

1. Write a small, reviewed set of career guides based on authoritative, stable sources. Store source title, publisher, canonical URL, publication/review date, career tags, and source ID in metadata. Do not treat the current JSON lists as externally verified facts.
2. Keep `careers.json` and `resources.json` as structured deterministic data. Use RAG for explanatory knowledge and learning guidance, not skill coverage calculations or resource URL generation.
3. Ingest text/Markdown into stable chunks with deterministic IDs derived from source ID, version, and chunk index. Add metadata filters for career and document type. Keep chunking settings and embedding model/version explicit.
4. Store ChromaDB locally under a configured data directory. Build an index command that can safely recreate it from source documents; never make SQLite depend on Chroma availability.
5. Retrieval service returns top-k chunks with source metadata and a relevance threshold. If no chunks pass the threshold or the index/embedding provider is unavailable, state that sourced knowledge is unavailable and fall back only to the deterministic JSON catalog where appropriate. Do not fabricate citations.
6. Include source labels/links adjacent to factual claims in the assistant response and in the Resources page. Preserve citations in saved roadmap/chat records.
7. Evaluate with a small query set per career: relevant source recall, citation correctness, unsupported-answer checks, and empty/out-of-scope queries. Keep source attribution in the test assertions.

RAG should offer evidence snippets and attribution, not guarantee that a source is current or universally applicable. Record review dates, show them in the UI, and provide a clear â€œno source foundâ€ state. Avoid scraping arbitrary live websites during a user request.

## SQLite memory plan

Use a schema version and short transactions. Enable foreign keys; consider WAL for local concurrent reads. Configure a single absolute database path from environment, create parent directories, and never store secrets or raw API credentials.

Implemented schema: `user_profiles`, `conversations`, `messages`, `roadmaps`, `roadmap_steps`, and `skill_progress`. `memory_store.py` applies constraints, foreign keys, indexes, versioning, parameterized SQL, and transaction boundaries. See [memory implementation notes](memory_implementation.md) for column-level behavior and safe history reconstruction. The profile selector is not authentication; records are anonymous and isolated by generated profile ID.

## Explicit state management plan

Represent workflow as a typed state with `session_id`, selected career/profile, validated inputs, current step, generated analysis/roadmap, retrieved sources, timestamps, retryable error category, and schema version. Suggested states:

`NEW -> PROFILE_READY -> KNOWLEDGE_READY -> ANALYSIS_READY -> ROADMAP_READY -> SAVED -> ACTIVE_CHAT`

Recoverable branches: `WAITING_FOR_INPUT`, `RETRYABLE_ERROR`, `DEGRADED_NO_KNOWLEDGE`, `CANCELLED`. Terminal/repair branches: `INVALID_STATE`, `FAILED`.

- Define allowed transitions centrally; reject transitions that skip required validation or mismatch the selected career.
- Validate state invariants on load and before each transition; persist a checkpoint after meaningful completed steps.
- Make transition handlers idempotent using a workflow/run ID, so a retry does not duplicate history, roadmap, or progress records.
- Store error category, safe user message, retryability, and step to resume. Never store secrets or provider payloads with credentials.
- Route rate limits/timeouts to bounded retry with exponential backoff and jitter where safe; retain a retry button and the last committed state. Do not automatically repeat non-idempotent actions.
- Invalid user input returns to `WAITING_FOR_INPUT` with field-specific explanation. Missing RAG results enter a usable degraded path with source limitations made visible.
- Test legal/illegal transitions, corrupted/stale state, process restart, and duplicate retry behavior.

## Multi-agent coordination strategy

Keep one advisor agent as the routine default. The four deterministic tools plus RAG and state machine already provide a strong agentic workflow and easier explanation. Introduce at most two specialist agents behind explicit tasks:

- **Career Researcher**: only when the user asks for a sourced comparison or deeper career exploration; receives retrieved, attributed excerpts and returns structured claims with source IDs. No independent filesystem/network access.
- **Roadmap Reviewer**: optional final quality check for complex roadmaps; checks prerequisite order, learner level, and citation coverage, returning a short structured list of issues. Deterministic checks remain authoritative.

Use SDK handoff/agent-as-tool only after the existing SDK version and Gemini-compatible execution path are proven. A coordinator decides whether the request warrants delegation; common profile analysis, saved roadmap display, progress updates, and simple follow-ups should not trigger specialist calls. Limit delegation to one optional specialist call per user request, reuse the existing retrieval result, set turn/time budgets, and provide a deterministic fallback. Log agent names, task category, duration, and result status, not private reasoning. Add tests asserting that simple requests invoke no specialists and complex requests invoke only the intended bounded specialist.

## Streamlit interface (implemented in Stage 4)

`app.py` renders onboarding and eight navigable pages: Dashboard, Skill Analysis, My Roadmap, Learning Resources, AI Career Advisor, My Progress, Workflow Monitor, and Profile Settings. `ui/services.py` delegates to the existing deterministic tools, SQLite store, workflow state machine, Gemini agent, MCP, and RAG. Session state holds transient navigation/profile references only; profile data remains SQLite-backed and no private data is globally cached.

The UI is local-only, binds to `127.0.0.1`, and retains the terminal entry point. Detailed implementation and manual browser acceptance are documented in `docs/streamlit_implementation.md`.

## Implementation stages

1. **RAG Stage 1 (implemented and verified)**: curated career files, source metadata, stable chunking, persistent Chroma indexing, fixed agent tool, MiniLM integration tests, and live Gemini citation checks are complete. Re-run after knowledge/dependency changes.
2. **SQLite memory (implemented and tested)**: stdlib versioned schema, profile-scoped storage, completed visible chat history, structured deterministic roadmaps, progress status, explicit acquired-skill confirmation, restart tests, and confirmed profile deletion are complete. Streamlit profile-switch reset and UI session handling were added in Stage 4.
3. **Workflow state (implemented and tested)**: transitions, validation, checkpoints, safe error classes, bounded retry/resume, cancellation, profile freshness checks, idempotent saves, and terminal controls are complete.
4. **Streamlit UI (implemented and tested)**: eight local pages reuse existing services, preserve the CLI, and have AppTest/service coverage.
5. **Bounded agent coordination**: only after the baseline Gemini flow works with new state/RAG; prototype one optional specialist path and evaluate its added value and call cost. Drop it if SDK/Gemini behavior is unreliable or not demonstrably useful.
6. **Hardening and documentation**: pin compatible versions; document setup, data/privacy, architecture, recovery, demo, and limitations; run offline and live acceptance tests.
7. **Deployment validation**: containerize, mount persistent storage, inject secrets, run health/smoke checks, and rehearse restart recovery before presenting.

Each stage should leave the terminal path functional and produce a reviewable result before the next stage.

## Bonus feature strategy

| Bonus | Recommendation | Reason / guardrail |
|---|---|---|
| State management | Implement explicitly | Strong fit; enables validation, resume, recoverable errors and reliable demo behavior. |
| Multi-agent coordination | Implement narrowly and optionally | Use one specialist only for a meaningful sourced research/review request; default single-agent flow preserves cost and reliability. |
| System deployment | Implement a small container deployment | Adds reproducibility and demo portability; use persistent storage and an explicit secrets mechanism. |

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
| Multi-agent adds latency/cost and Gemini SDK complexity | Worse reliability with little benefit | Optional specialist call only on selected task; reuse retrieval; strict call budget; keep single-agent default. |
| Public deployment stores learner records | Privacy/security concern | Anonymous minimal profile, reset/retention controls, authentication and isolation before multi-user access. |
| Dependencies drift or conflict | Installation and deployment failures | Pin tested versions, document Python/Node versions, perform clean build and target smoke tests. |
| Curated catalogs are incomplete | Coverage may be misunderstood | Label educational starter data and coverage measure clearly; avoid hiring/job-readiness claims. |

## Approval checkpoint

This document records implementation status and the remaining scope. RAG, persistent memory/progress, workflow state/recovery, and the local Streamlit UI are implemented. Multi-agent coordination and deployment remain unimplemented. The selected Chroma/tokenizers security advisory caveats are recorded in `docs/rag_implementation.md` and must be rechecked before public deployment.
