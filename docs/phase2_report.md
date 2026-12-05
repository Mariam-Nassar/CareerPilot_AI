# CareerPilot AI — Phase 2 Report

## Executive summary

CareerPilot is a single-agent terminal prototype that helps learners compare their skills with three curated technology career profiles. Its deterministic Python tools perform skill normalization, coverage calculation, prerequisite-aware roadmap generation, and resource lookup. Filesystem MCP is configured to retrieve career data from a read-only, data-only directory.

## Problem statement and solution

Students may need help translating a career interest into learnable skills and practical next actions. CareerPilot provides a transparent starter comparison and roadmap. The starter lists are educational examples, not universal or verified current hiring requirements.

## Phase 2 objectives and implemented features

- Implemented: supported career and experience validation; JSON career/resource data; four custom Python tools; one Agents SDK agent; read-only Filesystem MCP launch configuration; terminal session; offline tests and documentation.
- Planned for final phase: ChromaDB RAG, SQLite memory, Streamlit, richer resource retrieval, and expanded evaluation.
- Verified end to end with the configured Gemini key: model-initiated Filesystem MCP and Python function calls, plus a complete final response. Offline tests remain separate from this live check.

## Agentic AI concepts

The system uses a single persona-driven agent, tool selection through function calling, an external MCP service for filesystem retrieval, and deterministic tools for calculations. The agent uses the OpenAI Agents SDK with Gemini through Google's OpenAI-compatible Chat Completions endpoint. The model is instructed to ask for missing information and not invent percentages or resource links. SDK tracing is disabled so a separate OpenAI key is not required.

## Architecture and implementation

See [architecture.md](architecture.md). `main.py` collects inputs and manages the conversation. `agent.py` defines persona, function tools, and MCP server settings. `tools.py` contains offline logic. `config.py` loads local JSON and environment settings. The MCP server receives only the absolute `data/` directory and `--read-only`.

## Testing methodology and actual results

Offline tests cover partial and complete matches, no skills, normalization and aliases, invalid values, missing resource results, Gemini agent setup, and hiding already-completed Python tools. The live integration test remains a manual run because it uses API quota.

**Verification run (2026-12-04):** Project venv has Python 3.13.13 and OpenAI Agents SDK 0.26.2. Prior to Gemini migration, the SDK imports, agent construction, four tool schemas, read-only MCP listing/retrieval, and direct callback execution all succeeded. MCP read the AI Engineer career entry; comparison returned 2 matches and 6 gaps; calculation returned 25.0%; roadmap returned 6 steps; resource lookup returned the catalog's Python tutorial URL.

**ModelBehaviorError diagnosis and fix:** The prior version hid tools dynamically after a successful call: the run context marked a function as completed and the MCP tool filter also depended on that changing state. It additionally overrode the MCP server to cache tool results. Those mechanisms made the available tool set and tool execution behavior depend on the current turn, which is an unsafe fit for a multi-turn Gemini Chat Completions exchange. They were removed. Python tools remain registered for the whole run; the MCP allowlist is now a fixed `read_text_file` filter, and its static tool list is cached. The custom MCP result cache is gone. Runner turns are bounded at 12.

The user-provided earlier failure only named `ModelBehaviorError`; the old exception handler did not print its message or traceback, so its exact original message cannot be recovered. After the fix, no `ModelBehaviorError` occurred in six controlled live runs. SDK source confirms it raises this error for invalid function arguments, reused call IDs, and empty/truncated completions. The new handler prints the original error type, message, and traceback after redacting credential strings. Live logs showed unique call IDs for every Gemini tool call and `function_call_output` IDs matching those call IDs on the next turn. Argument key sets matched all tool schemas. MCP results were passed back to Gemini and processed.

**Controlled live tests:** Each exact scenario was run twice, sequentially, using Gemini 3.5 Flash-Lite and MCP:

| Career/profile | Deterministic matches | Missing skills | Coverage | Runs | Result |
|---|---|---|---:|---:|---|
| AI Engineer — Python, SQL — Intermediate | Python | 7 | 12.5% | 2 | Both complete; 7 turns each |
| Data Scientist — Python, Pandas, SQL — Beginner | Python, Pandas, SQL | 4 | 42.9% | 2 | Both complete; 7 turns each |
| Data Analyst — Excel, SQL, Power BI — Advanced | Excel, SQL, Power BI | 4 | 42.9% | 2 | Both complete; 7 turns each |

Every run requested the career file twice, then called `analyze_skills_tool`, `calculate_match_tool`, `generate_roadmap_tool`, and `recommend_resources_tool` once each. Both MCP reads succeeded. All six final responses passed checks for matched skills, missing skills, expected percentage, roadmap, and resource links. No offline calculation was substituted for a live response. An additional continuation test completed a two-message SDK follow-up exchange after a brief HTTP 429 delay. One immediate follow-up attempt directly after the six-run batch did receive HTTP 429; after the cooldown, the continuation check succeeded.

**Final offline checks:** `python -m pytest` — 13 passed, 1 skipped. The skipped test is a manual live-run placeholder so pytest does not spend API quota. `python -m py_compile main.py agent.py config.py tools.py mcp_config.py` completed successfully. All four tool schemas were verified as strict JSON objects with required fields and no additional properties.

## Challenges and limitations

- The live API call depends on a user-provided key and network access.
- MCP package installation at first launch depends on npm/network access.
- Resource and career catalogs are small curated examples.
- Terminal validation rejects invalid choices instead of looping to reprompt.
- Live service behavior must be confirmed in the target environment.

## Final phase plan

Evaluate ChromaDB for resource/career retrieval, add SQLite conversation memory with clear retention behavior, build a Streamlit interface, broaden and review the resource catalog, and add integration/evaluation coverage.
