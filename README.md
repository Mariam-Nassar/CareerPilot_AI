# CareerPilot AI — Phase 2

CareerPilot is a terminal-based career advisory demo for students and recent graduates. It compares a user's skills with a small curated starter list for AI Engineer, Data Scientist, or Data Analyst, calculates coverage, and suggests an ordered learning plan.

## Problem and intended users

It can be hard to turn a career goal into concrete next steps. CareerPilot provides a simple, explainable starting point for learners exploring one of three technology careers. Its skill percentage describes coverage of this project's curated list only; it does not estimate employability or professional competence. The lists are educational starters, not universal or live job-market research.

## Features

- Three supported career paths and three experience levels.
- Alias-aware skill comparison, percentage calculation, prerequisite-aware roadmap, and resource lookup through Python tools.
- One OpenAI Agents SDK career-advisor agent with function tools.
- Filesystem MCP retrieval from a server restricted to `data/`, launched read-only.
- Persistent ChromaDB RAG over curated career guides, using local ONNX MiniLM embeddings and source-attributed results.
- SQLite-backed anonymous profiles, chat history, structured saved roadmaps, and self-reported learning progress.
- Interactive terminal menu for profile selection, analysis, saved roadmap review, progress, AI chat, and profile management.
- Offline unit tests that do not need API credentials; the live Gemini check is skipped unless a key is configured.

## Technology

Python 3.10+, OpenAI Agents SDK, Gemini API through Google's OpenAI-compatible endpoint, custom Python function tools, Filesystem MCP server, ChromaDB 1.5.9, tokenizers 0.23.3, ONNX Runtime 1.32.0, local MiniLM embeddings, JSON, python-dotenv, pytest, Git.

## Architecture and workflow

```mermaid
flowchart LR
  U[Terminal user] --> UI[Terminal menu]
  UI --> DB[(SQLite profiles, chats, roadmaps, progress)]
  UI --> A[CareerPilot agent]
  A --> M[Filesystem MCP read-only data access]
  M --> C[(careers.json)]
  A --> T[Python function tools]
  T --> R[(resources.json)]
  T --> O[Skill comparison, coverage, roadmap]
  A --> Q[search_career_knowledge]
  Q --> V[(Persistent ChromaDB)]
  V --> K[data/knowledge career guides]
  O --> A --> UI --> U
```

The app retrieves structured career requirements over MCP, calls deterministic Python tools for comparisons and recommendations, and searches ChromaDB for knowledge questions. SQLite stores local profiles, completed visible chat turns, and structured roadmaps/progress. See [docs/architecture.md](docs/architecture.md), [docs/rag_implementation.md](docs/rag_implementation.md), and [docs/memory_implementation.md](docs/memory_implementation.md).

## Project layout

```text
main.py, agent.py, tools.py, mcp_config.py, config.py, memory_store.py
rag_config.py, rag_documents.py, rag_store.py, rag_retrieval.py, rag_tools.py, index_knowledge.py
data/careers.json, data/resources.json, data/knowledge/*.md
tests/test_tools.py, tests/test_agent.py
docs/architecture.md, docs/memory_implementation.md, docs/phase2_report.md, docs/demo_scenarios.md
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

The model name requested for this project, `gemini-3.5-flash`, is not listed in Google's current model catalog. CareerPilot therefore defaults to the documented stable `gemini-3.5-flash-lite`; override it with another supported model if needed. The agent uses `AsyncOpenAI` and `OpenAIChatCompletionsModel` with `https://generativelanguage.googleapis.com/v1beta/openai/`. SDK tracing is disabled to avoid sending telemetry to OpenAI or needing a separate OpenAI key. On Windows, `agent.py` starts the filesystem server through `cmd /c npx` and grants it only the absolute `data/` path. Server `--read-only` mode removes write tools, and the SDK filter exposes only file/directory reading tools.

The `tokenizers==0.23.3` pin is required because ChromaDB 1.5.9 uses the Tokenizers v0 `enable_truncation` and `enable_padding` methods, which are removed in Tokenizers 1.0. Details and security caveats are documented in [docs/rag_implementation.md](docs/rag_implementation.md).

## Run

```powershell
python main.py
```

Create or select an anonymous local profile, then use the menu to generate a deterministic analysis, view the saved roadmap, update progress, or chat with Gemini. Set `CAREERPILOT_DB_PATH` to change the local SQLite file and `CAREERPILOT_HISTORY_LIMIT` to change the number of completed turns restored for chat (default 8). The profile selector is not authentication; do not enter personal identifiers. The default database path is `data/careerpilot_memory.sqlite3` and is ignored by Git.

## Tests

```powershell
python -m pytest
```

Offline custom-tool tests need no API key. The live agent test is deliberately skipped by pytest because it uses API quota. End-to-end Gemini and MCP scenarios have been run manually; see the Phase 2 report.

RAG tests include offline document/chunk/source checks, a Chroma vector-store fixture test, and a real MiniLM integration test. The latter creates a temporary persistent index with the downloaded ONNX model, tests natural-language retrieval for all three careers and an unrelated query, checks 384-dimensional finite vectors, verifies re-indexing and process-restart persistence, and does not modify the ignored production index.

## Current status and limitations

- Implemented: JSON knowledge base, curated Markdown career guides, deterministic Python tools, persistent ChromaDB retrieval, SQLite profile/chat/roadmap/progress memory, terminal menu, SDK agent and MCP configuration, docs, offline tests.
- Verified locally: Python 3.13.13 / Windows x64 with ChromaDB 1.5.9, ONNX Runtime 1.32.0 and tokenizers 0.23.3. The production index contains 3 documents and 34 chunks, with 384 dimensional finite MiniLM vectors. Repeated indexing kept the count at 34; fresh-process retrieval and citation checks passed.
- Verified live: Gemini invoked `search_career_knowledge` for three supported career questions and one unrelated question. All supported answers cited URLs returned by the current retrieval; the unrelated query returned no chunks and the response included no citations. The original skill workflow also completed in 7 model turns using MCP and all four original custom tools.
- Verified locally: tool schemas construct with Agents SDK 0.26.2; all four custom tools were invoked; Filesystem MCP read-only access and career retrieval worked (see phase 2 report).
- Verified live: all three requested career scenarios completed twice, each in 7 model turns, with MCP and all four custom tools. Each final response passed checks for analysis, percentage, roadmap, and resources. Gemini requested the career file twice per run; both reads were executed and their tool call IDs matched the corresponding responses. See the Phase 2 report for details.
- Planned, not implemented: Streamlit UI, explicit workflow-state engine, multi-agent coordination, public deployment, broader resource retrieval and expanded evaluation.
- Skill catalogs and resource selections are small educational examples and may not reflect every employer's needs.

## Future development

Streamlit, explicit workflow state, multi-agent coordination, deployment, resource updates, and broader evaluation remain future work. SQLite behavior and limitations are documented in [docs/memory_implementation.md](docs/memory_implementation.md); RAG setup is in [docs/rag_implementation.md](docs/rag_implementation.md).
