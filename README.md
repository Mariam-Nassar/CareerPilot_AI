# Pathfinders — Career Development Workspace

**Find your path. Build your future.** Pathfinders is an **AI-Powered Career Development Platform** for exploring three technology careers through curated skill analysis, personalized roadmaps, AI guidance, and progress tracking. A compass logo and favicon live in `assets/`.

![Pathfinders logo](assets/pathfinders_logo.svg)

> **Docker release verification (2026-12-18):** Windows and Linux clean frontend installs/builds pass after removing direct Windows-only native bindings. The rebuilt Docker image passed isolated account/session, persistence, MiniLM RAG, Gemini, MCP, and original custom-tool checks. Public exposure remains blocked by the security approval gate; details and measured image/memory are in [deployment guide](docs/deployment.md#docker-cross-platform-verification-2026-12-18).



Pathfinders is a career advisory demo for students and recent graduates. It compares a user's skills with a small curated starter list for AI Engineer, Data Scientist, or Data Analyst, calculates coverage, and suggests an ordered learning plan. Stage 4 adds a local Streamlit interface while preserving the terminal app. See [docs/streamlit_implementation.md](docs/streamlit_implementation.md).

## Problem and intended users

It can be hard to turn a career goal into concrete next steps. Pathfinders provides a simple, explainable starting point for learners exploring one of three technology careers. Its skill percentage describes coverage of this project's curated list only; it does not estimate employability or professional competence. The lists are educational starters, not universal or live job-market research.

## Features

- Three supported career paths and three experience levels.
- Alias-aware skill comparison, percentage calculation, prerequisite-aware roadmap, and resource lookup through Python tools.
- OpenAI Agents SDK Supervisor with bounded Skill Analyst, Learning Planner, and Knowledge Advisor specialists using Gemini.
- Filesystem MCP retrieval from a server restricted to `data/`, launched read-only.
- Persistent SQLite semantic retrieval over curated career guides, using real local ONNX MiniLM embeddings and verified source attribution.
- SQLite-backed anonymous profiles, chat history, structured saved roadmaps, and self-reported learning progress.
- Versioned SQLite workflow runs, validated state transitions, durable checkpoints, resume/cancel controls, and idempotent roadmap saves.
- Profile-scoped multi-agent execution traces; only final completed responses appear in conversation history.
- Interactive terminal menu for profile selection, analysis, saved roadmap review, progress, AI chat, and profile management.
- Streamlit workspace with Dashboard, Skill Analysis, My Roadmap, Learning Resources, AI Career Advisor, My Progress, Workflow Monitor, and Profile Settings.
- Separate React/Vite/Tailwind web frontend with the Emerald & Forest light/dark theme, landing page, four-step onboarding, and the same eight profile-scoped workspace pages, backed by a FastAPI adapter that serves the production SPA.
- Offline unit tests that do not need API credentials; the live Gemini check is skipped unless a key is configured.

## Technology

Python 3.13, OpenAI Agents SDK, Gemini API through Google's OpenAI-compatible endpoint, four custom Python tools, read-only Filesystem MCP, SQLite memory and vector retrieval, tokenizers 0.23.3, ONNX Runtime 1.32.0, NumPy 2.5.5, local MiniLM embeddings, Streamlit 1.68.0, Plotly 7.2.0, JSON, python-dotenv, pytest, Git.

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
  Q --> V[(SQLite MiniLM vector index)]
  V --> K[data/knowledge career guides]
  SUP --> W[Chat workflow and execution events]
  W --> DB
  O --> W --> UI --> U
```

The deterministic workflow validates inputs, runs the existing Python tools, validates structured results, and saves a roadmap before reporting completion. SQLite v2 stores workflow state/checkpoints and prevents duplicate roadmap inserts when resuming. Model-backed chat uses one Supervisor and delegates to at most two distinct, non-recursive specialists; deterministic saved-progress answers still bypass Gemini. Actual agent and tool events are saved in the profile-scoped workflow trace, while internal specialist output and incomplete SDK tool sequences are excluded from chat history. See [docs/multi_agent_implementation.md](docs/multi_agent_implementation.md), [docs/architecture.md](docs/architecture.md), [docs/state_management.md](docs/state_management.md), [docs/rag_implementation.md](docs/rag_implementation.md), and [docs/memory_implementation.md](docs/memory_implementation.md).

## Project layout

```text
app.py, main.py, agent.py, tools.py, mcp_config.py, config.py, memory_store.py, workflow.py
api/main.py, api/schemas.py
frontend/src/App.tsx, frontend/src/services/api.ts, frontend/src/components/*, frontend/src/pages/*
frontend/package.json, frontend/package-lock.json, frontend/vite.config.ts
ui/session.py, ui/services.py, ui/components.py, ui/styles.py, ui/views/*.py
rag_config.py, rag_documents.py, rag_store.py, rag_retrieval.py, rag_tools.py, index_knowledge.py
data/careers.json, data/resources.json, data/knowledge/*.md
tests/test_tools.py, tests/test_agent.py, tests/test_memory_store.py, tests/test_rag.py, tests/test_workflow.py
tests/test_ui_services.py, tests/test_streamlit_app.py, tests/test_multi_agent.py
docs/architecture.md, docs/multi_agent_implementation.md, docs/state_management.md, docs/streamlit_implementation.md, docs/memory_implementation.md, docs/phase2_report.md, docs/demo_scenarios.md
docs/frontend_implementation.md, docs/ui_redesign.md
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
4. The local MiniLM ONNX model may be downloaded on first use if its verified cache is absent. Build or refresh the persistent SQLite vector index with `python index_knowledge.py`.
5. The first MCP startup uses `npx -y @modelcontextprotocol/server-filesystem`; internet access is needed to obtain the package if it is not cached.

The model name requested for this project, `gemini-3.5-flash`, is not listed in Google's current model catalog. Pathfinders therefore defaults to the documented stable `gemini-3.5-flash-lite`; override it with another supported model if needed. The agent uses `AsyncOpenAI` and `OpenAIChatCompletionsModel` with `https://generativelanguage.googleapis.com/v1beta/openai/`. SDK tracing is disabled to avoid sending telemetry to OpenAI or needing a separate OpenAI key. On Windows, `agent.py` starts the filesystem server through `cmd /c npx` and grants it only the absolute `data/` path. Server `--read-only` mode removes write tools, and the SDK filter exposes only file/directory reading tools. Set `CAREERPILOT_AGENT_MODE=single_agent` in `.env` to use the preserved single-agent Streamlit chat fallback; `multi_agent` is the default.

The active RAG embedder calls the verified Tokenizers v0 API directly and uses real ONNX MiniLM embeddings. ChromaDB was removed from production after the dependency advisory review; existing local Chroma files remain untouched. See [docs/rag_implementation.md](docs/rag_implementation.md).

## Run

```powershell
python main.py
```

Or start the local web interface:

```powershell
streamlit run app.py
```

The React development interface uses the same Python services through FastAPI. Browser account authentication is enabled by default; create a demo account with a synthetic email and password. Start these in two terminals from the project root:

```powershell
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

```powershell
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

Open the Vite URL printed in the terminal, select **Sign up**, and create a synthetic demo account. Registration leads to career onboarding; future logins return to that account's saved dashboard. Account credentials are stored in the same SQLite database as a one-way Argon2id password hash, and session tokens are random, HttpOnly cookies stored server-side as SHA-256 digests. Existing profiles are preserved but are not automatically assigned to accounts. `PATHFINDERS_ACCOUNT_AUTH=false` is available only for local compatibility access to old anonymous profiles; do not use it for shared or public access. Frontend setup, API routes, testing, browser review, and known limitations are documented in [docs/frontend_implementation.md](docs/frontend_implementation.md).

The Streamlit configuration binds to `127.0.0.1` by default. It remains a local interface; do not expose it publicly. The React/FastAPI app uses individual accounts. Public mode additionally requires HTTPS cookies, persistent storage, same-origin checks, and the Gemini secret.

After sign-in, create or select a career profile, then use the workspace to run a checkpointed analysis, view the saved roadmap, update progress, chat, or inspect/resume/cancel prior workflows. The deterministic workflow does not require Gemini; an optional Gemini explanation begins only after the roadmap is saved. Set `CAREERPILOT_DB_PATH` to change the local SQLite file, `CAREERPILOT_HISTORY_LIMIT` to change restored completed chat turns (default 8), `CAREERPILOT_WORKFLOW_MAX_RETRIES` to set retries for existing workflows (default 2), and `CAREERPILOT_WORKFLOW_BACKOFF_SECONDS` for the base retry delay (default 0.2). Coordinated chat uses one bounded workflow retry. The default database path is `data/careerpilot_memory.sqlite3` and is ignored by Git. Existing memory migrations remain additive; account tables have a separate idempotent schema marker, and existing profiles are deliberately unassigned.

## Tests

```powershell
python -m pytest
```

The UI uses Streamlit `1.68.0` and Plotly `7.2.0`, compatible with the project Python 3.13 environment. Offline custom-tool tests need no API key. The live agent test is deliberately skipped by pytest because it uses API quota. End-to-end Gemini and MCP scenarios have been run manually; see the Phase 2 report.

RAG tests include offline document/chunk/source checks, a SQLite vector-store fixture test, and a real MiniLM integration test. The latter creates a temporary persistent index with the downloaded ONNX model, tests natural-language retrieval for all three careers and an unrelated query, checks 384-dimensional finite vectors, verifies re-indexing and process-restart persistence, and does not modify the ignored production index.

## Final release verification (December 18, 2026)

- Python: **118 passed, 1 skipped**; the skip is the opt-in live Gemini/Filesystem MCP pytest placeholder. Separate live Gemini tests were run with the configured rotated key.
- Production RAG: **3 curated documents / 34 chunks** indexed with real MiniLM vectors. Re-indexing was idempotent; vectors were finite 384D and persisted across process restart. Semantic retrieval passed for AI Engineer, Data Scientist, and Data Analyst. An unrelated question returned no results/citations.
- Live Gemini: explicit citation prompts called `search_career_knowledge`; supported questions cited URLs in the current retrieved metadata, and unrelated violin guidance had no citations. The verified citation-card extractor returned the matching tool sources.
- Original agent workflow: a live repeat exercised Filesystem MCP and all four custom tools, but Gemini returned `InternalServerError` after those tools; the workflow is retryable and the deterministic roadmap remains saved. An earlier successful 7-turn workflow remains part of the verified project history.
- Browser: development (`http://127.0.0.1:5173`) and production-build (`http://127.0.0.1:8001`) flows passed landing, signup, onboarding, roadmap/dashboard, all workspace pages, settings, logout and login restoration. Light/dark toggle and landing/signup layouts at 1440, 768 and 390 pixels passed.
- Frontend: **4 tests passed**, lint, typecheck, optimized build and `npm audit --omit=dev` passed (zero findings). Python `pip check`, compilation of 45 source files and `git diff --check` passed.
- Security: fresh `pip-audit -r requirements-prod.txt` found no known vulnerabilities. Production requirements omit ChromaDB and orjson; local Chroma files were preserved. Public deployment remains blocked by the explicit security gate; Docker has now passed on the Linux engine. A temporary free HTTPS demo tunnel is a candidate, but has not been enabled or HTTPS-acceptance-tested.

For a production frontend build, from `frontend` run `npm ci; npm run build`; from the project root run `python -m uvicorn api.main:app --host 127.0.0.1 --port 8000`. Open `http://127.0.0.1:8000`. For Vite development, run the backend on port 8000 and `npm run dev -- --host 127.0.0.1` from `frontend`; open `http://127.0.0.1:5173`. Set `CAREERPILOT_DB_PATH` to an external temporary path for synthetic demonstrations. Keep `PATHFINDERS_DEPLOYMENT_SECURITY_APPROVED=0`; do not expose a public tunnel.

This is a course demonstration, not an employment prediction. It has no email verification or password recovery, and rate limits are per process. See [docs/architecture.md](docs/architecture.md), [docs/rag_implementation.md](docs/rag_implementation.md), [docs/security.md](docs/security.md), [docs/deployment.md](docs/deployment.md), and [docs/stage7_final_polish_and_deployment.md](docs/stage7_final_polish_and_deployment.md).
