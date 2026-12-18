# Streamlit Web Application

## Scope and startup

Stage 4 adds a local Streamlit interface while preserving `main.py` as the terminal application. The entry point is `app.py`. Run it from the project root with:

```powershell
python -m pip install -r requirements.txt
streamlit run app.py
```

The interface uses Streamlit `1.68.0` and Plotly `7.2.0`. The PyPI distributions identify Python 3.13 support; the local implementation was checked on Windows with Python 3.13.13. See the [Streamlit release](https://pypi.org/project/streamlit/1.68.0/) and [Plotly release](https://pypi.org/project/plotly/7.2.0/). `.streamlit/config.toml` binds to `127.0.0.1`, enables XSRF protection, and disables usage statistics. Do not expose this app publicly: the local profile selector is not authentication.

## UI structure

```text
app.py
ui/
  components.py       shared headings, metrics, and charts
  services.py         UI-facing service boundary over existing backend
  session.py          per-browser-session state and profile-switch reset
  styles.py           lightweight theme additions
  views/
    onboarding.py
    dashboard.py
    skill_analysis.py
    roadmap.py
    resources.py
    advisor.py
    progress.py
    workflow_monitor.py
    settings.py
.streamlit/config.toml
```

`app.py` resolves a local profile, renders the sidebar, and dispatches to one of eight page renderers. Views do not implement career calculations or SQL. They call the existing `tools.py`, `MemoryStore`, `WorkflowService`, and Agents SDK setup through `ui/services.py`. Plotly charts are generated from the current profile and persisted roadmap. No profile data is stored in a global cache.

## Pages

- **Dashboard:** live deterministic skill coverage, matched/missing counts, active roadmap completion, next saved step, and latest persisted workflow. It warns when profile changes make the saved roadmap stale.
- **Skill Analysis:** current/matched/missing/additional skills from shared Python tools; a button starts the persisted deterministic workflow and streams actual state updates. Gemini explanation is a separate explicit action and runs only after a saved analysis exists.
- **My Roadmap:** ordered structured saved steps, objectives, activities, catalog resources, status forms, and prerequisite labels based on current profile skills or completed/planned roadmap steps.
- **Learning Resources:** resource catalog entries only, filterable by skill, active roadmap status, and catalog type. No ratings, duration, prices, or provider details are invented.
- **AI Career Advisor:** restores complete profile-scoped conversation turns; local progress and next-step questions use existing deterministic routing without Gemini. Other prompts use the existing Gemini agent, read-only Filesystem MCP, four custom tools, and source-attributed RAG. Failed turns remain incomplete in SQLite.
- **My Progress:** active roadmap counts, current profile skills, learner-reported completed/in-progress/remaining steps, current deterministic skill coverage, and explicitly confirmed acquired-skill records.
- **Workflow Monitor:** actual profile-scoped run rows, timestamps, current state/status, retry/error summaries, recorded transitions, structured results, and valid resume/cancel actions. Cancellation is only at safe boundaries; it cannot stop an in-flight provider request immediately.
- **Profile Settings:** update profile, switch profiles, and delete only after typing `DELETE`. The user is warned that local selection does not authenticate identity.

The onboarding view supports selecting an existing local profile or creating one with target career, comma/semicolon/newline-separated skills, and experience level. `MemoryStore` validates the career and level and normalizes duplicate skills.

## Session and profile isolation

Streamlit's session state stores the active profile ID, selected page, transient conversation ID, current workflow reference, and a chat replay guard. Persistent memory stays in SQLite. When the profile changes, a deferred reset clears old conversation/workflow references and widget state before the next render; this avoids both cross-profile display and modifying Streamlit widget state after creation. Each store read is scoped by profile ID, and no profile-specific `st.cache_data`/`st.cache_resource` is used. Separate browser sessions have separate session state.

The chat UI uses `st.chat_input` once per submitted event. A session fingerprint suppresses a replayed identical event during rerun; it is cleared after the widget returns to empty so the learner may intentionally ask the same question again. Model and MCP clients are created for the one request and closed with the MCP context manager; no event loop or async client is reused across Streamlit reruns. Opening other pages makes no Gemini call and does not index RAG documents.

## Backend, chat, RAG, and progress behavior

Career analysis runs through `WorkflowService.start_analysis`; the UI does not reproduce coverage or roadmap logic. The workflow callback displays each actual persisted state. Gemini explanations are explicit and separate, preserving the deterministic saved roadmap if the model/MCP/RAG service fails. Conversational chat delegates to the existing `_chat_turn` persistence behavior, which commits only successful visible answers. Local deterministic chat routing remains available without credentials.

RAG retains the MiniLM model, `search_career_knowledge` tool, career filter, distance cutoff, and source metadata using the SQLite vector index. Chroma is not in the production runtime. The app does not weaken source attribution or fabricate links. `INSTRUCTIONS` now tells the model that a future roadmap prerequisite is planned, not already learned; it must distinguish profile skills, confirmed skills, and completed/planned roadmap steps.

Progress updates use `MemoryStore.update_progress`. Selecting `completed` records a learning-step status. A separate unchecked-by-default confirmation is required before the step is added to current profile skills. Confirmed acquired skills are read from the pre-existing `skill_progress.confirmed_acquired` records, so a skill such as Git can remain visible after it is no longer a missing step in the active roadmap. No historical timestamp series or missing historical completions are fabricated.

Resources are loaded from `data/resources.json`, joined with the selected profile's active roadmap status, and filtered in memory. Skills outside that roadmap are labeled as not in the active roadmap. Source fields are displayed only when the catalog contains them.

## Errors and security

Missing Gemini configuration disables model-only actions but leaves deterministic analysis, progress, and saved records usable. Rate limits, timeouts, SQLite/storage errors, and generic service failures receive safe actionable UI copy; raw provider messages, authorization headers, credentials, and tracebacks are not displayed. The existing database's additive v1-to-v2 workflow migration is unchanged. `.env`, SQLite DBs, backup files, legacy vector indexes, and virtual environments remain Git-ignored.

This is a local single-user course demo, not a production public web application. Future deployment requires authentication and authorization, per-user database isolation, managed secret injection, persistent storage and backups, TLS/host configuration, operational monitoring, request limits, and a managed execution queue for long operations. Do not bind to `0.0.0.0` or publish the current app as a multi-user service.

## Automated verification

`tests/test_ui_services.py` verifies all three career metrics, profile input normalization, profile-isolated dashboard data, completed-skill preservation through roadmap regeneration, catalog resource source values, offline deterministic chat persistence, missing-key behavior, stale-roadmap detection, safe errors, profile-switch resets, and chat replay guarding.

`tests/test_streamlit_app.py` uses Streamlit AppTest and temporary SQLite DBs to render all eight pages, cover the empty onboarding view, render saved workflow/roadmap records, trigger and verify an actual deterministic analysis workflow, and check that independent browser sessions and profile switching do not carry profile data across.

**Verification results:** full `.venv\Scripts\python.exe -m pytest -v`: **87 passed, 1 skipped, 0 failed** in 27.15 seconds. The skipped test is the existing opt-in live-agent placeholder. `pip check` found no broken requirements, targeted `compileall` passed, and `git diff --check` passed. A local server launched with a temporary SQLite path returned HTTP 200 from `/_stcore/health` and the app root.

**Live UI-service chat:** with authorized local Gemini configuration and temporary SQLite storage, the Data Scientist statistics prompt invoked `search_career_knowledge`, returned four retrieved chunks, emitted citations matching the retrieved metadata, and restored the completed two-message turn through a new `MemoryStore` instance. No answer text or credential was printed in the verification summary.

AppTest verifies Streamlit's rendered widget tree; it is not a visual browser/layout test. No interactive browser session was used, so desktop/narrow-screen layout, browser refresh behavior, and full manual acceptance remain unverified until the checklist below is completed.

## Manual browser acceptance checklist

Run `streamlit run app.py`, then use a local desktop browser and a narrow/mobile viewport:

1. Create/select each of AI Engineer, Data Scientist, and Data Analyst profiles and verify expected data: AI Engineer with Python/SQL, Intermediate = 12.5% and 7 steps; Data Scientist with Python/Pandas/SQL, Beginner = 42.9% and 4 steps; Data Analyst with Excel/SQL/Power BI, Advanced = 42.9% and 4 steps.
2. Visit all eight pages; reload the browser and verify profile, saved roadmap, completed progress, chat turns, and workflow records restore from SQLite.
3. Confirm a roadmap learning step as completed without checking skill acquisition; verify only active roadmap progress changes. Repeat with explicit skill-acquisition confirmation; verify it enters profile skills and remains visible as confirmed history after refreshing the roadmap.
4. Verify prerequisite labels distinguish current, completed roadmap, planned later, and missing/not-recorded prerequisites. Confirm future steps are not claimed as acquired in the Gemini explanation.
5. Filter resources by skill, roadmap status, and type. Confirm each visible resource title/provider/link matches `data/resources.json`.
6. In AI chat, test deterministic progress and next-skill prompts with Gemini unavailable; then test Gemini, MCP, RAG citations, and restored conversation history with authorized API access.
7. Inspect workflow history, states, timestamps, event sequence, resume, and cancellation controls. Verify terminal records cannot be resumed/cancelled.
8. Switch between two local profiles and verify their chats, roadmap, progress, skills, and workflows remain isolated. Test confirmed deletion using `DELETE` only on a disposable test profile.
9. Inspect layout at desktop and narrow widths and use browser refresh. Verify empty roadmaps, empty profiles, missing API key, and local storage error copy.

Live browser verification must be reported separately from AppTest and server startup. At this implementation stage, the local server health check is automated; no interactive visual browser session was available.
