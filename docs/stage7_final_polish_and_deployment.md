# Final release and deployment review

Verification date: 2026-12-18. No public deployment, tunnel, account, or paid service was created. `PATHFINDERS_DEPLOYMENT_SECURITY_APPROVED=0` remains in place.

## Docker update ? 2026-12-18

The Linux engine is now available. Cross-platform npm dependencies and Docker runtime cache permissions were fixed. The Docker build completed; Linux npm ci and production build passed. An isolated container passed account/profile ownership, session/restart persistence, RAG indexing/retrieval, Gemini, MCP, and original custom-tool acceptance. See the deployment guide. The prior statement that the Docker engine was unavailable is historical. The public security gate remains closed, and no public URL has been created.

## Final release changes

The active RAG index now uses a local SQLite exact-cosine vector store and real `all-MiniLM-L6-v2` ONNX embeddings. It retains Markdown chunking, 384-dimensional normalized vectors, career filtering, distance thresholding, source metadata, and the `search_career_knowledge` Agents SDK tool. The production manifest removes ChromaDB and the orjson dependency path. The old local Chroma database and model cache were not deleted. See [rag_implementation.md](rag_implementation.md).

Explicit requests for citations, source URLs, or curated-knowledge claims route directly through the Knowledge Advisor; the specialist requires its retrieval tool. The ordinary supervisor still delegates within its two-specialist limit. Source links are cleaned against current-turn retrieved metadata, and API citation cards are emitted only when the saved execution trace records the actual RAG tool. Separate live Gemini checks covered AI Engineer, Data Scientist, Data Analyst, and unrelated questions. Supported answers cited returned URLs; the unrelated query generated no citation. A post-fix live citation-card check passed.

A previously failed persisted workflow was inspected without modifying its history: the `agent_explanation` run failed with `InternalServerError` from the provider after Learning Planner delegated and returned an internal server error; the stored user-facing error was sanitized. In a new isolated repeat, Gemini and MCP executed `read_text_file` and all four custom tools, then Gemini returned `InternalServerError` before final output. Workflow state remained retryable and deterministic saved roadmaps were intact. Provider response detail is not persisted, so the exact upstream cause cannot be inferred. One earlier full skill workflow had completed in seven turns.

## Routing and browser verification

Local browser checks used a temporary SQLite database and synthetic test accounts. Existing local profile databases were not read or changed.

Development mode:

```powershell
# Terminal 1, project root
$env:CAREERPILOT_DB_PATH = "$env:TEMP\pathfinders-demo.sqlite3"
$env:PATHFINDERS_PUBLIC_MODE = '0'
$env:PATHFINDERS_ACCOUNT_AUTH = '1'
$env:PATHFINDERS_SESSION_COOKIE_SECURE = '0'
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000

# Terminal 2, frontend directory
npm run dev -- --host 127.0.0.1
```

Open `http://127.0.0.1:5173`. Vite proxies `/api` to `127.0.0.1:8000`.

Production-build mode:

```powershell
# Build once
cd frontend
npm ci
npm run build
cd ..

# Serve SPA and API from FastAPI
$env:CAREERPILOT_DB_PATH = "$env:TEMP\pathfinders-demo.sqlite3"
$env:PATHFINDERS_PUBLIC_MODE = '0'
$env:PATHFINDERS_ACCOUNT_AUTH = '1'
$env:PATHFINDERS_SESSION_COOKIE_SECURE = '0'
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`. Browser checks confirmed root and `/workspace/roadmap` return the React app, `/api/health` returns HTTP 200, and no API route is confused with the SPA fallback. Signup, onboarding, deterministic roadmap generation, dashboard, all workspace pages, Settings, logout, login restoration, and server-side session invalidation passed in both dev and production-build modes. Light/dark theme toggles passed. Landing and signup rendered without horizontal overflow at 1440, 768, and 390 CSS pixels. Workspace page navigation was checked at desktop width; mobile workspace interaction was not separately automated.

## Security review

A fresh production requirements audit returned `No known vulnerabilities found`:

```powershell
$env:TEMP\pathfinders-release-tools\Scripts\pip-audit.exe -r requirements-prod.txt --progress-spinner off
```

The previous nine audit records (one duplicate among the Chroma advisories) were removed from the production dependency graph by removing ChromaDB and its transitive orjson path. The current app does not import ChromaDB. No advisories were suppressed, no package source was edited, and no vulnerable dependency was downgraded. `tokenizers==0.23.3` is outside the CVE-2026-85670 affected range through 0.23.2. The prior local `.venv` may still have unused ChromaDB/orjson packages from the historical environment; Docker installs only `requirements-prod.txt`.

Argon2id hashes, opaque HttpOnly cookies, server-side expiration/invalidation, account ownership checks, same-origin validation, rate limiting, payload limits, security headers, sanitized errors, and read-only MCP restrictions are covered by code review and regression tests. The per-process limiter requires one worker. Email recovery and verification are not implemented. This is not an independent penetration test.

## Free hosting decision

**Decision C: Local production demonstration.** No checked $0 host provides the verified combination of Docker compute, compatible MCP/ONNX runtime, account authentication, and durable local SQLite/vector storage. Hugging Face Spaces documents 2 vCPU/16 GB CPU Basic hardware, but Docker compute Spaces require a PRO/Team/Enterprise subscription and the default disk is not persistent. Render Free supports Python/Docker but loses local files on restart, idle spin-down, and redeploy; its free Postgres expires after 30 days, and persistent disks require paid compute. [Hugging Face Spaces](https://huggingface.co/docs/hub/spaces-overview), [Render Free](https://render.com/docs/free), [Render disks](https://render.com/docs/disks).

No public URL is available. Keep the gate disabled; do not use an ephemeral free filesystem for learner accounts or claim durable persistence there.

## Docker and verification status

The Docker CLI is installed (`29.10.1`), but `docker version` cannot connect to `npipe:////./pipe/dockerDesktopLinuxEngine`. Therefore image build, Linux container startup, healthcheck, and Linux MCP/ONNX behavior were not verified. To unblock local Docker checks: launch Docker Desktop, select or enable the Linux engine/WSL 2 backend, wait until Docker Desktop reports Engine running, then run `docker info` and `docker version` until both client and server sections appear. Then build and run the image with a temporary named volume and local-only auth settings. Do not enable public mode or set the deployment gate for this test.

Final checks:

- Python: **118 passed, 1 skipped** (opt-in live-agent placeholder); `pip check` passed; 45 Python files compiled; `git diff --check` passed.
- Production audit: no known vulnerabilities in `requirements-prod.txt`.
- Frontend: **4 tests passed**, lint, TypeScript typecheck, production build, and `npm audit --omit=dev` (zero vulnerabilities) passed.
- Real RAG: production index contains 3 documents / 34 chunks; finite normalized 384D vectors; repeated index stable; restart persistence, semantic retrieval for 3 careers, filtering, sources, and unrelated rejection passed.
- Browser: dev and production SPA authentication/navigation paths passed; theme and responsive landing/signup checks passed.
- Live Gemini: supported career citation queries called RAG and matched source URLs to retrieved tool metadata; unrelated citations were absent. The final skill-analysis regression executed MCP and all four tools but provider `InternalServerError` prevented final explanation output; the deterministic roadmap was preserved.
- Docker at the earlier review: not run because the Linux engine was then unavailable. The engine is now available and the Docker build/acceptance results above supersede that snapshot.

The opt-in pytest skip is intentional; live Gemini was exercised separately. No credentials were printed or included in these materials.
