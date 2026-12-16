# CareerPilot AI Architecture

## System architecture

```mermaid
flowchart TD
  TerminalUser[User in terminal] --> Main[main.py terminal interface]
  BrowserUser[User in local browser] --> UI[app.py Streamlit pages]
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
  Main --> Agent[Existing single-agent CareerPilot path]
  SkillAgent --> MCP[Filesystem MCP stdio server]
  MCP --> CareerJSON[(data/careers.json read-only)]
  SkillAgent --> Compare[analyze_skills Python tool]
  SkillAgent --> Match[calculate_match Python tool]
  Planner --> Roadmap[generate_roadmap Python tool]
  Planner --> Resources[recommend_resources Python tool]
  Advisor --> RAG[search_career_knowledge tool]
  RAG --> Chroma[(Persistent ChromaDB)]
  Chroma --> Guides[data/knowledge Markdown]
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

The Filesystem MCP server is a distinct external stdio process. It is passed only the project `data/` directory, starts in `--read-only` mode, and the SDK filter exposes only `read_text_file`. Career knowledge questions can use the fixed `search_career_knowledge` custom tool. It searches a persistent ChromaDB collection with the selected career as metadata filter and returns excerpts plus document/source metadata. MCP reads the structured career catalog; Chroma retrieves semantically relevant chunks from curated Markdown guides. Neither source replaces deterministic skill calculations.

## Data flow

Career definitions include descriptions, required skills, categories, priority, prerequisites, and learning order. The validated active career context is profile-scoped; the read-only Filesystem MCP remains available to Skill Analyst for catalog details. Python tools read the resource catalog locally. The API receives the prompt and necessary profile context; local SQLite stores profile data, completed visible chat turns, and allow-listed coordination metadata. It excludes specialist answers, tool arguments/results, credentials, and hidden reasoning. `.env` provides API configuration and is excluded from Git. The default SQLite file under `data/` and ChromaDB's derived index under `data/chroma/` are ignored by Git. Chroma can be rebuilt from `data/knowledge/`.

## RAG ingestion and source behavior

`index_knowledge.py` loads Markdown documents with required front matter, cleans the text, splits by headings and bounded overlapping character chunks, assigns stable content-derived IDs, and upserts them into the persistent collection. Re-indexing upserts changed chunks and removes stale IDs. Chroma's default embedding function uses local ONNX MiniLM; initial use may require downloading model artifacts. Search validates career/top-k, applies an exact career metadata filter, and returns title, topic, excerpt, source name, URL, experience-level tag, and distance. See [rag_implementation.md](rag_implementation.md).

## Persistent memory

`memory_store.py` owns the versioned SQLite schema and profile-scoped CRUD operations. V2 adds `workflow_runs`, `workflow_checkpoints`, and `workflow_transitions`, plus nullable `roadmaps.workflow_id` with a unique per-profile index. Migration from v1 is additive and transactional. Foreign keys cascade on profile deletion; writes use parameterized statements and explicit transactions. Restored chat contains only completed user/assistant display text, never incomplete SDK tool sequences. Roadmaps are serialized from deterministic Python results, not parsed from model prose. Progress percentage is the completed-step count over active roadmap steps and is distinct from curated-skill coverage. See [memory_implementation.md](memory_implementation.md) and [state_management.md](state_management.md).

## Future extension points

Career and resource rules remain in deterministic tools, SQLite, and the workflow service. Both terminal and Streamlit interfaces call those shared boundaries. Streamlit transient state is per browser session, profile data stays in SQLite, and no private profile data is globally cached. Multi-agent coordination is optional for each request; public deployment remains a future step. See [multi_agent_implementation.md](multi_agent_implementation.md) and [streamlit_implementation.md](streamlit_implementation.md).
