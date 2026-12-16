# CareerPilot AI — Phase 2

CareerPilot is a career advisory demo for students and recent graduates. It compares a user's skills with a small curated starter list for AI Engineer, Data Scientist, or Data Analyst, calculates coverage, and suggests an ordered learning plan. Stage 4 adds a local Streamlit interface while preserving the terminal app. See [docs/streamlit_implementation.md](docs/streamlit_implementation.md).

## Problem and intended users

It can be hard to turn a career goal into concrete next steps. CareerPilot provides a simple, explainable starting point for learners exploring one of three technology careers. Its skill percentage describes coverage of this project's curated list only; it does not estimate employability or professional competence. The lists are educational starters, not universal or live job-market research.

## Features

- Three supported career paths and three experience levels.
- Alias-aware skill comparison, percentage calculation, prerequisite-aware roadmap, and resource lookup through Python tools.
- OpenAI Agents SDK Supervisor with bounded Skill Analyst, Learning Planner, and Knowledge Advisor specialists using Gemini.
- Filesystem MCP retrieval from a server restricted to `data/`, launched read-only.
- Persistent ChromaDB RAG over curated career guides, using local ONNX MiniLM embeddings and source-attributed results.
- SQLite-backed anonymous profiles, chat history, structured saved roadmaps, and self-reported learning progress.
- Versioned SQLite workflow runs, validated state transitions, durable checkpoints, resume/cancel controls, and idempotent roadmap saves.
- Profile-scoped multi-agent execution traces; only final completed responses appear in conversation history.
- Interactive terminal menu for profile selection, analysis, saved roadmap review, progress, AI chat, and profile management.
- Streamlit workspace with Dashboard, Skill Analysis, My Roadmap, Learning Resources, AI Career Advisor, My Progress, Workflow Monitor, and Profile Settings.
- Offline unit tests that do not need API credentials; the live Gemini check is skipped unless a key is configured.

## Technology

Python 3.10+, OpenAI Agents SDK, Gemini API through Google's OpenAI-compatible endpoint, custom Python function tools, Filesystem MCP server, ChromaDB 1.5.9, tokenizers 0.23.3, ONNX Runtime 1.32.0, local MiniLM embeddings, Streamlit 1.68.0, Plotly 7.2.0, JSON, python-dotenv, pytest, Git.

## Architecture and workflow

```mermaid
flowchart LR
  U[User] --> UI[Terminal menu]
  U --> WEB[Streamlit app]
  UI --> W[Typed WorkflowService]
  WEB --> SERVICES[Shared UI services]
  SERVICES --> W
  W --> T[Deterministic career tools]
  W --> DB[(SQLite memory and workflow checkpoints)]
  UI --> SUP[Gemini Supervisor]
  SERVICES --> SUP
  SUP -->|bounded function-tool delegation| SA[Skill Analyst]
  SUP -->|bounded function-tool delegation| LP[Learning Planner]
  SUP -->|bounded function-tool delegation| KA[Knowledge Advisor]
  SA --> M[Filesystem MCP read-only data access]
  M --> C[(careers.json)]
  SA --> T[Python function tools]
  LP --> T
  T --> R[(resources.json)]
  T --> O[Skill comparison, coverage, roadmap]
  KA --> Q[search_career_knowledge]
  Q --> V[(Persistent ChromaDB)]
  V --> K[data/knowledge career guides]
  SUP --> W[Chat workflow and execution events]
  W --> DB
  O --> W --> UI --> U
```

The deterministic workflow validates inputs, runs the existing Python tools, validates structured results, and saves a roadmap before reporting completion. SQLite v2 stores workflow state/checkpoints and prevents duplicate roadmap inserts when resuming. Model-backed chat uses one Supervisor and delegates to at most two distinct, non-recursive specialists; deterministic saved-progress answers still bypass Gemini. Actual agent and tool events are saved in the profile-scoped workflow trace, while internal specialist output and incomplete SDK tool sequences are excluded from chat history. See [docs/multi_agent_implementation.md](docs/multi_agent_implementation.md), [docs/architecture.md](docs/architecture.md), [docs/state_management.md](docs/state_management.md), [docs/rag_implementation.md](docs/rag_implementation.md), and [docs/memory_implementation.md](docs/memory_implementation.md).

## Project layout

```text
app.py, main.py, agent.py, tools.py, mcp_config.py, config.py, memory_store.py, workflow.py
ui/session.py, ui/services.py, ui/components.py, ui/styles.py, ui/views/*.py
rag_config.py, rag_documents.py, rag_store.py, rag_retrieval.py, rag_tools.py, index_knowledge.py
data/careers.json, data/resources.json, data/knowledge/*.md
tests/test_tools.py, tests/test_agent.py, tests/test_memory_store.py, tests/test_rag.py, tests/test_workflow.py
tests/test_ui_services.py, tests/test_streamlit_app.py, tests/test_multi_agent.py
docs/architecture.md, docs/multi_agent_implementation.md, docs/state_management.md, docs/streamlit_implementation.md, docs/memory_implementation.md, docs/phase2_report.md, docs/demo_scenarios.md
```

## Install and configure

1. Install Python 3.10 or newer and Node.js 24+ with npm. The filesystem MCP package currently requires Node.js 24 or newer.
2. Create and activate a virtual environment, then install packages:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```

3. Copy `.env.example` to `.env` and set `GEMINI_API_KEY` to a Gemini API key from Google AI Studio. Keep `.env` private. Optionally set `GEMINI_MODEL`; the default is `gemini-3.5-flash-lite`.
4. The default local embedding model may be downloaded by Chroma the first time it is indexed. Build or refresh the local persistent retrieval index with `python index_knowledge.py`.
5. The first MCP startup uses `npx -y @modelcontextprotocol/server-filesystem`; internet access is needed to obtain the package if it is not cached.

The model name requested for this project, `gemini-3.5-flash`, is not listed in Google's current model catalog. CareerPilot therefore defaults to the documented stable `gemini-3.5-flash-lite`; override it with another supported model if needed. The agent uses `AsyncOpenAI` and `OpenAIChatCompletionsModel` with `https://generativelanguage.googleapis.com/v1beta/openai/`. SDK tracing is disabled to avoid sending telemetry to OpenAI or needing a separate OpenAI key. On Windows, `agent.py` starts the filesystem server through `cmd /c npx` and grants it only the absolute `data/` path. Server `--read-only` mode removes write tools, and the SDK filter exposes only file/directory reading tools. Set `CAREERPILOT_AGENT_MODE=single_agent` in `.env` to use the preserved single-agent Streamlit chat fallback; `multi_agent` is the default.

The `tokenizers==0.23.3` pin is required because ChromaDB 1.5.9 uses the Tokenizers v0 `enable_truncation` and `enable_padding` methods, which are removed in Tokenizers 1.0. Details and security caveats are documented in [docs/rag_implementation.md](docs/rag_implementation.md).

## Run

```powershell
python main.py
```

Or start the local web interface:

```powershell
streamlit run app.py
```

The Streamlit configuration binds to `127.0.0.1` by default. Do not expose the app publicly; local profile selection is not authentication.

Create or select an anonymous local profile, then use the menu to run a checkpointed analysis, view the saved roadmap, update progress, chat, or inspect/resume/cancel prior workflows. The deterministic workflow does not require Gemini; an optional Gemini explanation begins only after the roadmap is saved. Set `CAREERPILOT_DB_PATH` to change the local SQLite file, `CAREERPILOT_HISTORY_LIMIT` to change restored completed chat turns (default 8), `CAREERPILOT_WORKFLOW_MAX_RETRIES` to set retries for the existing workflows (default 2), and `CAREERPILOT_WORKFLOW_BACKOFF_SECONDS` for the base retry delay (default 0.2). Coordinated chat uses one bounded workflow retry. The profile selector is not authentication; do not enter personal identifiers. The default database path is `data/careerpilot_memory.sqlite3` and is ignored by Git. Schema v1 databases migrate transactionally to v2 on startup without deleting existing memory.

## Tests

```powershell
python -m pytest
```

The UI uses Streamlit `1.68.0` and Plotly `7.2.0`, compatible with the project Python 3.13 environment. Offline custom-tool tests need no API key. The live agent test is deliberately skipped by pytest because it uses API quota. End-to-end Gemini and MCP scenarios have been run manually; see the Phase 2 report.

RAG tests include offline document/chunk/source checks, a Chroma vector-store fixture test, and a real MiniLM integration test. The latter creates a temporary persistent index with the downloaded ONNX model, tests natural-language retrieval for all three careers and an unrelated query, checks 384-dimensional finite vectors, verifies re-indexing and process-restart persistence, and does not modify the ignored production index.

## Current status and limitations

- Implemented: JSON knowledge base, curated Markdown career guides, deterministic Python tools, persistent ChromaDB retrieval, SQLite profile/chat/roadmap/progress memory, checkpointed workflow state and recovery, terminal menu, local Streamlit interface, Gemini Supervisor and bounded specialist team, SDK/MCP integration, docs, automated tests.
- Verified locally: Python 3.13.13 / Windows x64 with ChromaDB 1.5.9, ONNX Runtime 1.32.0 and tokenizers 0.23.3. The production index contains 3 documents and 34 chunks, with 384 dimensional finite MiniLM vectors. Repeated indexing kept the count at 34; fresh-process retrieval and citation checks passed.
- Verified Stage 3: 61 tests passed and 1 opt-in live-agent test was skipped; dependency and targeted compilation checks passed. A temporary copy of the existing v1 SQLite database migrated to v2 with its profile, conversation, message, roadmap, step, and progress counts preserved. All three deterministic workflows, Gemini explanation with MCP and the four existing tools, and live career RAG citation-to-metadata checks passed. The unrelated question returned no citation. Detailed results are in [docs/state_management.md](docs/state_management.md).
- Verified Stage 4: 87 tests passed and 1 opt-in live-agent test was skipped. All eight Streamlit pages passed AppTest; the local app shell and health endpoint returned HTTP 200. A live UI-service Gemini/RAG chat invoked retrieval, returned four chunks, cited URLs matching retrieved metadata, and restored its completed turn. No visual browser session was used; desktop/mobile layout remains for manual verification. See [docs/streamlit_implementation.md](docs/streamlit_implementation.md).
- Verified Stage 5: 94 tests passed and 1 live-agent placeholder was skipped; `pip check`, targeted compilation, and diff checks passed. Streamlit `/_stcore/health` returned HTTP 200. Temporary-profile Gemini tests exercised Skill Analyst, Learning Planner, Knowledge Advisor/RAG, combined specialist coordination, and the deterministic progress route. Details: [docs/multi_agent_implementation.md](docs/multi_agent_implementation.md).
- Verified live: Gemini invoked `search_career_knowledge` for three supported career questions and one unrelated question. All supported answers cited URLs returned by the current retrieval; the unrelated query returned no chunks and the response included no citations. The original skill workflow also completed in 7 model turns using MCP and all four original custom tools.
- Verified locally: tool schemas construct with Agents SDK 0.26.2; all four custom tools were invoked; Filesystem MCP read-only access and career retrieval worked (see phase 2 report).
- Verified live: all three requested career scenarios completed twice, each in 7 model turns, with MCP and all four custom tools. Each final response passed checks for analysis, percentage, roadmap, and resources. Gemini requested the career file twice per run; both reads were executed and their tool call IDs matched the corresponding responses. See the Phase 2 report for details.
- Planned, not implemented: public deployment, broader resource retrieval, and expanded evaluation. The Streamlit app is local-only and has no public authentication.
- Skill catalogs and resource selections are small educational examples and may not reflect every employer's needs.

## Future development

Deployment, resource updates, and broader evaluation remain future work. Multi-agent coordination is documented in [docs/multi_agent_implementation.md](docs/multi_agent_implementation.md), workflow recovery in [docs/state_management.md](docs/state_management.md), SQLite memory in [docs/memory_implementation.md](docs/memory_implementation.md), retrieval setup in [docs/rag_implementation.md](docs/rag_implementation.md), and the web interface in [docs/streamlit_implementation.md](docs/streamlit_implementation.md).
