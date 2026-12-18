# Pathfinders Architecture

## System architecture

```mermaid
flowchart TD
  TerminalUser[User in terminal] --> Main[main.py terminal interface]
  BrowserUser[User in local browser] --> UI[app.py Streamlit pages]
  BrowserUser --> SPA[React single-page application]
  SPA --> Auth[FastAPI account authentication]
  Auth --> AuthDB[(Argon2id accounts and hashed sessions)]
  Auth --> AccountProfiles[(Explicit account to profile ownership)]
  SPA --> API[FastAPI profile API]
  API --> Auth
  API --> MemoryAPI
  UI --> UIServices[ui/services.py]
  UIServices --> Workflow[workflow.py WorkflowService]
  UIServices --> MemoryAPI[memory_store.py]
  MemoryAPI --> DB[(SQLite v2 memory and workflow store)]
  UIServices --> Chat[Profile-scoped chat service]
  Chat --> Supervisor[Gemini Supervisor]
  Supervisor --> SkillAgent[Skill Analyst]
  Supervisor --> Planner[Learning Planner]
  Supervisor --> Advisor[Knowledge Advisor]
  Main --> Workflow
  Main --> MemoryAPI
  Workflow --> Tools[Deterministic career tools]
  Workflow --> DB[(SQLite v2 memory and workflow store)]
  DB --> Profile[Profiles, chat, roadmaps, progress, checkpoints]
  Main --> Agent[Existing single-agent Pathfinders path]
  SkillAgent --> MCP[Filesystem MCP stdio server]
  MCP --> CareerJSON[(data/careers.json read-only)]
  SkillAgent --> Compare[analyze_skills Python tool]
  SkillAgent --> Match[calculate_match Python tool]
  Planner --> Roadmap[generate_roadmap Python tool]
  Planner --> Resources[recommend_resources Python tool]
  Advisor --> RAG[search_career_knowledge tool]
  RAG --> VectorDB[(SQLite MiniLM vector index)]
  VectorDB --> Guides[data/knowledge Markdown]
  Roadmap --> ResourcesJSON[(data/resources.json)]
  Resources --> ResourcesJSON
  Supervisor --> Workflow[Persistent coordination events]
  Workflow --> DB
  Agent --> Main --> TerminalUser
  Supervisor --> UI
```

## Agent workflow

1. The terminal creates or selects a local anonymous profile containing a supported career, current skills, and experience level.
2. `WorkflowService` persists `INITIALIZED`, then validates the profile, loads memory/catalog data, and advances only through allowed states.
3. It calls the existing deterministic tools in distinct analysis, coverage, roadmap, and resource stages, validates the structured outputs, then atomically saves a workflow-linked roadmap and `COMPLETED` checkpoint.
4. A retry or restart resumes the saved state. Profile fingerprints reject stale runs; workflow-linked roadmap uniqueness makes the save idempotent after a crash.
5. An optional Gemini explanation is recorded in a separate workflow. The existing read-only MCP and agent tools are observed through SDK hooks. Its failure does not alter the saved deterministic roadmap.
6. The Streamlit chat service leaves simple saved-progress answers on the deterministic offline route. Other questions run through a Gemini Supervisor that can delegate to at most two distinct specialists using typed Agents SDK function tools and nested `Runner.run` calls. Specialists have no delegation tools, so the graph cannot recurse.
7. Supervisor, specialist, tool, retry, and response-status events are written to the profile-scoped workflow trace. Completed conversations contain only user and final assistant text; internal specialist output is excluded.
8. The terminal retains the existing single-agent chat and optional explanation path. It can display saved roadmaps and update progress without an API call. Acquired skills affect curated coverage only after explicit learner confirmation.

## Tools and boundaries

The four custom Python tools are local deterministic functions exposed with the Agents SDK `function_tool` decorator. In coordinated chat, Skill Analyst receives `analyze_skills_tool` and `calculate_match_tool`; Learning Planner receives `generate_roadmap_tool` and `recommend_resources_tool`; Knowledge Advisor receives `search_career_knowledge`. The Supervisor receives only three delegate tools. Each delegate enforces a maximum of two distinct specialists per request and runs that agent through `Runner.run`; specialists have no delegation tools. The Agents SDK turn limits and disabled HTTP retries keep calls bounded. The percentage is coverage of a curated list, not a hiring or ability score. `recommend_resources` only returns entries present in `resources.json`.

The Filesystem MCP server is a distinct external stdio process. It is passed only the project `data/` directory, starts in `--read-only` mode, and the SDK filter exposes only `read_text_file`. Career knowledge questions can use the fixed `search_career_knowledge` custom tool. It searches the persistent SQLite vector index with the selected career as metadata filter and returns excerpts plus document/source metadata. Local ONNX MiniLM embeddings are ranked by exact cosine distance. MCP reads the structured career catalog; SQLite retrieval searches curated Markdown guide chunks. Neither source replaces deterministic skill calculations.

## Data flow

Career definitions include descriptions, required skills, categories, priority, prerequisites, and learning order. The validated active career context is profile-scoped; the read-only Filesystem MCP remains available to Skill Analyst for catalog details. Python tools read the resource catalog locally. The API receives the prompt and necessary profile context; local SQLite stores profile data, completed visible chat turns, and allow-listed coordination metadata. It excludes specialist answers, tool arguments/results, credentials, and hidden reasoning. `.env` provides API configuration and is excluded from Git. The default SQLite memory and vector files under `data/` are ignored by Git. The MiniLM vector index can be rebuilt from `data/knowledge/`. Previous Chroma files are retained as legacy local artifacts and are not opened by the current runtime.

## RAG ingestion and source behavior

`index_knowledge.py` loads Markdown documents with required front matter, cleans the text, splits by headings and bounded overlapping character chunks, assigns stable content-derived IDs, computes local ONNX MiniLM vectors, and upserts them into SQLite. Re-indexing upserts changed chunks and removes stale IDs. Initial use may download model artifacts. Search validates career/top-k, applies an exact career filter before cosine ranking, and returns title, topic, excerpt, source name, URL, experience-level tag, and distance. See [rag_implementation.md](rag_implementation.md).

## Persistent memory

`memory_store.py` owns the versioned SQLite schema and profile-scoped CRUD operations. V2 adds `workflow_runs`, `workflow_checkpoints`, and `workflow_transitions`, plus nullable `roadmaps.workflow_id` with a unique per-profile index. Migration from v1 is additive and transactional. FastAPI's `SessionStore` adds `accounts`, `account_sessions`, `account_profiles`, and the `pathfinders_auth_meta` marker idempotently without changing the memory schema version. Passwords use Argon2id hashes; only SHA-256 digests of high-entropy random session tokens are stored. Account ownership is explicit: legacy profiles are never assigned during migration, and every profile-scoped endpoint checks that mapping. Foreign keys cascade on profile deletion; writes use parameterized statements and explicit transactions. Restored chat contains only completed user/assistant display text, never incomplete SDK tool sequences. Roadmaps are serialized from deterministic Python results, not parsed from model prose. Progress percentage is the completed-step count over active roadmap steps and is distinct from curated-skill coverage. See [memory_implementation.md](memory_implementation.md) and [state_management.md](state_management.md).

The browser account flow provides sign up, login, account name editing, password changes, and server-side logout invalidation. Account sessions expire after seven days and use HttpOnly, SameSite=Strict cookies; production configuration requires Secure cookies. Login, registration, password changes, and model calls have rate limits. Password changes revoke all active sessions and issue a new session to the current browser. Email verification and recovery are not included because the project has no mail infrastructure. Public deployment remains blocked because Docker Linux verification and suitable $0 durable hosting are unavailable.

## Future extension points

Career and resource rules remain in deterministic tools, SQLite, and the workflow service. Both terminal and Streamlit interfaces call those shared boundaries. Streamlit transient state is per browser session, profile data stays in SQLite, and no private profile data is globally cached. Multi-agent coordination is optional for each request; public deployment remains a future step. See [multi_agent_implementation.md](multi_agent_implementation.md) and [streamlit_implementation.md](streamlit_implementation.md).

## Authentication and ownership

```mermaid
sequenceDiagram
  participant B as React browser
  participant API as FastAPI
  participant S as SessionStore
  participant DB as SQLite
  B->>API: Register or login
  API->>S: Validate credentials / create Argon2id hash
  S->>DB: Store account and SHA-256 session-token digest
  API-->>B: HttpOnly SameSite cookie
  B->>API: Profile request + cookie
  API->>S: Resolve session and account owner
  S->>DB: Check explicit account_profiles mapping
  API-->>B: Return only owned profile data
  B->>API: Logout
  API->>S: Revoke server-side session
  S->>DB: Mark session invalid
```

## Workflow state transitions

```mermaid
stateDiagram-v2
  [*] --> INITIALIZED
  INITIALIZED --> VALIDATING
  VALIDATING --> ANALYZING
  VALIDATING --> FAILED
  ANALYZING --> PLANNING
  ANALYZING --> FAILED
  PLANNING --> PERSISTING
  PLANNING --> FAILED
  PERSISTING --> COMPLETED
  PERSISTING --> FAILED
  FAILED --> VALIDATING: retry/resume when recoverable
  INITIALIZED --> CANCELLED
  VALIDATING --> CANCELLED
  ANALYZING --> CANCELLED
  PLANNING --> CANCELLED
  COMPLETED --> [*]
  CANCELLED --> [*]
```

## Retrieval-augmented generation

```mermaid
flowchart LR
  MD[Curated career Markdown] --> ING[Chunk, tag career, stable IDs]
  ING --> EMB[ONNX MiniLM 384-dimensional embeddings]
  EMB --> CH[(SQLite vector index)]
  Q[Career-scoped question] --> RET[Semantic top-k query + career filter]
  CH --> RET
  RET --> SRC[Excerpt and source metadata]
  SRC --> TOOL[search_career_knowledge]
  TOOL --> AG[Knowledge Advisor / Gemini]
  AG --> ANS[Answer with retrieved citations]
```

## SQLite relationships

```mermaid
erDiagram
  ACCOUNTS ||--o{ ACCOUNT_SESSIONS : has
  ACCOUNTS ||--o{ ACCOUNT_PROFILES : owns
  PROFILES ||--o{ ACCOUNT_PROFILES : linked_by
  PROFILES ||--o{ ROADMAPS : has
  PROFILES ||--o{ CONVERSATIONS : has
  CONVERSATIONS ||--o{ MESSAGES : contains
  PROFILES ||--o{ WORKFLOW_RUNS : executes
  WORKFLOW_RUNS ||--o{ WORKFLOW_CHECKPOINTS : checkpoints
  WORKFLOW_RUNS ||--o{ WORKFLOW_TRANSITIONS : records
```

Private submission and discussion preparation are stored outside this repository. Deployment status and security limits are in [deployment.md](deployment.md) and [security.md](security.md); route details are in [api.md](api.md).
