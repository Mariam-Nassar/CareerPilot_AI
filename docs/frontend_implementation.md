# Pathfinders frontend implementation

## What changed

Pathfinders now has a React 19, TypeScript, Vite, and Tailwind CSS frontend, with Lucide icons and Recharts. The separate landing page introduces the three supported careers, followed by four-step local profile onboarding. A profile opens an eight-page workspace: Overview, Skill Analysis, My Roadmap, Learning Resources, AI Career Advisor, My Progress, Workflow Monitor, and Settings.

The frontend uses `frontend/src/services/api.ts` to call the local FastAPI adapter in `api/`. The adapter delegates to the existing `ui.services`, `MemoryStore`, and `WorkflowService`; it does not implement a second career engine or change database schemas. The React application does not replace the terminal or Streamlit entry points.

The Advisor renders assistant Markdown through `rehype-sanitize`. Links are clickable only when they are HTTPS URLs present in citation cards produced from the current model execution's `search_career_knowledge` tool trace. Historic answers remain readable, but old or unverified links are not promoted to trusted citation cards.

## Local setup

The project uses Python 3.13 and Node.js 24 or later (also required by the Filesystem MCP server). From the project root, install the existing Python dependencies, including the FastAPI adapter:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

In terminal one, start the API:

```powershell
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

In terminal two, install the locked frontend dependencies and start Vite:

```powershell
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

Open the local URL printed by Vite. The dev server proxies `/api` requests to `127.0.0.1:8000`. Keep `GEMINI_API_KEY` in the root `.env`; it is read only by the Python backend and is not exposed as a Vite variable or included in the browser bundle. The API binds to loopback and allows CORS only from the two local Vite origins.

The production bundle can be built and locally previewed with:

```powershell
cd frontend
npm ci
npm run typecheck
npm test
npm run lint
npm run build
npm run preview -- --host 127.0.0.1
```

The existing alternatives remain available from the root: `python main.py` for the terminal menu and `streamlit run app.py` for the Streamlit app.

## API surface

All endpoints are local, profile-scoped API routes under `/api`:

- `GET /health`; profile list/create/read/update/delete.
- Dashboard summary, skill analysis, AI explanation, roadmap, resources, and skill progress.
- Chat history and chat completion, returning the actual agent execution trace and verified current-run citation cards.
- Workflow list/detail, retry/resume, and cancel.

Pydantic request models validate input. Responses use safe HTTP errors for invalid data, missing records, unavailable SQLite, API rate limits, and timeouts. Account authentication is enabled by default in the browser API. Local development should bind to loopback; public mode also requires HTTPS-only cookies, persistent paths, same-origin checks, request limits, safe errors, and disabled API documentation. Public deployment remains blocked by the dependency findings and missing Docker/platform smoke test documented in [Stage 7 deployment notes](stage7_final_polish_and_deployment.md).

## Frontend layout

```text
api/__init__.py, api/main.py, api/schemas.py
frontend/index.html, frontend/vite.config.ts, frontend/vitest.config.ts
frontend/src/App.tsx, frontend/src/main.tsx, frontend/src/index.css
frontend/src/services/api.ts, frontend/src/types.ts
frontend/src/components/ (app shell, shared UI, safe Markdown, tests)
frontend/src/pages/ (landing, onboarding, and eight workspace pages)
frontend/public/ (Pathfinders logo and favicon)
frontend/package.json, frontend/package-lock.json
tests/test_api.py, tests/test_citations.py
```

## Verification completed

- Python regression suite: **112 passed, 1 skipped**. The skipped test is the existing opt-in live-agent test.
- API integration suite: **11 passed** with temporary SQLite databases, including profile ownership/session isolation, secure cookie flags, same-origin enforcement, request limits, rate limiting, deployment startup/RAG initialization, production routing, workflow details, and citation validation.
- Frontend typecheck passed; frontend component tests: **4 passed**; production Vite build passed.
- Oxlint completed with no warnings or errors after async effect cancellation and dependency fixes.
- Stage 6 browser review used local Chrome against Vite preview; Stage 7 captured the built React bundle served by FastAPI with a temporary synthetic AI Engineer profile/database. Landing and workspace were opened at 1440x1000, 1280x850, and 390x844. All seven workspace navigation destinations opened, no horizontal overflow was detected at these widths, and the browser title and landing heading displayed Pathfinders branding. Screenshots: [`docs/screenshots`](screenshots/).
- A fresh Gemini request used the exact question **“Why should I learn Machine Learning before Deep Learning?”** with a temporary profile/database. Gemini was used, the execution trace recorded `search_career_knowledge`, two results were retrieved, two citation cards were returned, and cited URLs were a subset of the retrieved metadata URLs. The temporary chat database was deleted after the request. The model answered through the current agent workflow; this check does not change the existing production profile database.
- `npm audit --omit=dev` reported zero advisories. The production vector stack removed ChromaDB and the transitive orjson path; current production pip-audit is clean. Public deployment remains blocked pending Docker Linux verification and a suitable $0 durable host.

## Limits and follow-up

Active profile selection uses a UUID in browser local storage as a convenience only; all authorization is enforced by FastAPI and SQLite account ownership. Browser testing covers both themes and listed viewports; it is not a full assistive-technology or cross-browser audit. The production chart chunk is roughly 444 KB before gzip. Docker/Render preparation is in `docs/deployment.md`; Docker could not be built because its local engine is unavailable.
# Browser accounts

The React browser app uses the FastAPI account endpoints for registration, login, account settings, password changes, and logout. Account routes use a seven-day HttpOnly/SameSite=Strict cookie and server-side token digest; deployment requires Secure cookies. `argon2-cffi==25.1.0` hashes passwords with Argon2id. Profile ownership is stored in SQLite and checked for every profile-scoped API request. Existing anonymous profiles stay intact and unassigned; set `PATHFINDERS_ACCOUNT_AUTH=false` only for isolated local compatibility access. Password recovery and email verification are not offered because there is no email service. See [architecture.md](architecture.md) and the account test cases.

