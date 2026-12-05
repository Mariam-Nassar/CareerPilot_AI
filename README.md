# CareerPilot AI — Phase 2

CareerPilot is a terminal-based career advisory demo for students and recent graduates. It compares a user's skills with a small curated starter list for AI Engineer, Data Scientist, or Data Analyst, calculates coverage, and suggests an ordered learning plan.

## Problem and intended users

It can be hard to turn a career goal into concrete next steps. CareerPilot provides a simple, explainable starting point for learners exploring one of three technology careers. Its skill percentage describes coverage of this project's curated list only; it does not estimate employability or professional competence. The lists are educational starters, not universal or live job-market research.

## Features

- Three supported career paths and three experience levels.
- Alias-aware skill comparison, percentage calculation, prerequisite-aware roadmap, and resource lookup through Python tools.
- One OpenAI Agents SDK career-advisor agent with function tools.
- Filesystem MCP retrieval from a server restricted to `data/`, launched read-only.
- Interactive terminal session with follow-up questions and `exit`/`quit` commands.
- Offline unit tests that do not need API credentials; the live Gemini check is skipped unless a key is configured.

## Technology

Python 3.10+, OpenAI Agents SDK, Gemini API through Google's OpenAI-compatible endpoint, custom Python function tools, Filesystem MCP server, JSON, python-dotenv, pytest, Git.

## Architecture and workflow

```mermaid
flowchart LR
  U[Terminal user] --> A[CareerPilot agent]
  A --> M[Filesystem MCP read-only data access]
  M --> C[(careers.json)]
  A --> T[Python function tools]
  T --> R[(resources.json)]
  T --> O[Skill comparison, coverage, roadmap]
  O --> A --> U
```

The agent retrieves career requirements over MCP, then calls deterministic Python tools for comparisons and recommendations. See [docs/architecture.md](docs/architecture.md).

## Project layout

```text
main.py, agent.py, tools.py, mcp_config.py, config.py
data/careers.json, data/resources.json
tests/test_tools.py, tests/test_agent.py
docs/architecture.md, docs/phase2_report.md, docs/demo_scenarios.md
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
4. The first MCP startup uses `npx -y @modelcontextprotocol/server-filesystem`; internet access is needed to obtain the package if it is not cached.

The model name requested for this project, `gemini-3.5-flash`, is not listed in Google's current model catalog. CareerPilot therefore defaults to the documented stable `gemini-3.5-flash-lite`; override it with another supported model if needed. The agent uses `AsyncOpenAI` and `OpenAIChatCompletionsModel` with `https://generativelanguage.googleapis.com/v1beta/openai/`. SDK tracing is disabled to avoid sending telemetry to OpenAI or needing a separate OpenAI key. On Windows, `agent.py` starts the filesystem server through `cmd /c npx` and grants it only the absolute `data/` path. Server `--read-only` mode removes write tools, and the SDK filter exposes only file/directory reading tools.

## Run

```powershell
python main.py
```

Choose a career, enter comma-separated skills (or press Enter for none), and select Beginner, Intermediate, or Advanced. Type `exit` to end the follow-up chat.

## Tests

```powershell
python -m pytest
```

Offline custom-tool tests need no API key. The live agent test is deliberately skipped by pytest because it uses API quota. End-to-end Gemini and MCP scenarios have been run manually; see the Phase 2 report.

## Current status and limitations

- Implemented: JSON knowledge base, deterministic Python tools, terminal flow, SDK agent and MCP configuration, docs, offline tests.
- Verified locally: tool schemas construct with Agents SDK 0.26.2; all four custom tools were invoked; Filesystem MCP read-only access and career retrieval worked (see phase 2 report).
- Verified live: all three requested career scenarios completed twice, each in 7 model turns, with MCP and all four custom tools. Each final response passed checks for analysis, percentage, roadmap, and resources. Gemini requested the career file twice per run; both reads were executed and their tool call IDs matched the corresponding responses. See the Phase 2 report for details.
- Planned, not implemented: ChromaDB RAG, SQLite memory, Streamlit UI, broader resource retrieval and evaluation.
- Skill catalogs and resource selections are small educational examples and may not reflect every employer's needs.

## Future development

The current JSON loading and tool boundaries provide places to add ChromaDB retrieval, SQLite conversation storage, Streamlit, resource updates, and additional evaluation in the final phase without changing the single-agent Phase 2 design.
