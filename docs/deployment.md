# Deployment guide

This guide describes the verified local Docker image and remaining public-release options. The production dependency audit is clean, but PATHFINDERS_DEPLOYMENT_SECURITY_APPROVED=0 remains enforced because no external HTTPS deployment has been configured or acceptance-tested. No public URL or cloud service was created.


## Docker cross-platform verification (2026-12-18)

The Linux build failure was caused by explicit Windows-only dev dependencies @oxlint/binding-win32-x64-msvc and lightningcss-win32-x64-msvc in frontend/package.json. Removed those direct platform packages while retaining Oxlint; its platform bindings remain optional dependencies. Regenerated package-lock.json. Clean npm ci, Oxlint, Vitest (4 tests), TypeScript, and Vite production build pass on Windows. The Linux Docker build also completed npm ci and npm run build.

The first isolated container run exposed root-owned /var/data/home and Hugging Face cache directories. The Dockerfile now assigns /var/data recursively to the non-root runtime user. The rebuilt image successfully indexed 3 curated documents into 34 real MiniLM chunks. Every vector was finite, normalized, and 384D; career-filtered semantic searches returned sourced results for all three paths and no results for an unrelated question.

Container acceptance used only the named synthetic volume pathfinders-final-acceptance-data, not the local profile database. Registration, login after restart, profile persistence, session persistence, logout invalidation, and cross-account profile denial passed. Gemini completed a citation-backed AI Engineer RAG response and a skill-analysis run; Filesystem MCP started read-only, and the run called the four original custom tools. The vector database survived container restart. Observed memory was 84 MiB idle and 241 MiB after model/agent activity; image size was 810,575,415 bytes (about 773 MiB).

Docker's SecretsUsedInArgOrEnv warning for PATHFINDERS_ACCOUNT_AUTH=1 is a heuristic false positive: this is a Boolean feature flag, not credential material. The Gemini key was supplied at container runtime from the ignored local env file; it is not in the image environment, image filesystem, or build context. The image remains configured to refuse public startup while PATHFINDERS_DEPLOYMENT_SECURITY_APPROVED=0; that gate has not been changed.

## Zero-budget hosting decision (checked December 18, 2026)

Hugging Face Spaces Docker compute requires a paid plan; its default disk is not persistent. Render Free supports Docker, FastAPI, environment secrets, and managed TLS, but its local filesystem is ephemeral, it spins down after 15 idle minutes, and Free Postgres expires after 30 days. [Hugging Face Spaces](https://huggingface.co/docs/hub/spaces-overview), [Render free limits](https://render.com/docs/free), [Render disks](https://render.com/docs/disks).

Oracle Always Free is a possible VM route with up to 2 OCPUs/12 GB RAM and 200 GB total block-volume storage, but it requires payment-method verification, capacity may be unavailable, and very idle instances can be reclaimed. Its account and availability are not verified here. [Oracle Always Free resources](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm), [signup requirements](https://docs.oracle.com/en-us/iaas/Content/GSG/Tasks/signingup_topic-Sign_Up_for_Free_Oracle_Cloud_Promotion.htm).

For a short instructor demo, Tailscale Funnel is a potential  HTTPS sharing path from the local Docker host; the instructor does not need Tailscale, but the host and Funnel must stay online. Funnel is intended for temporary sharing and anyone with its URL can reach the app, so application account authentication remains required. Cloudflare Quick Tunnels also provide temporary HTTPS URLs, but their hostnames change and Cloudflare documents them for testing/development. [Tailscale Funnel](https://tailscale.com/docs/features/tailscale-funnel), [Tailscale plans](https://tailscale.com/pricing), [Cloudflare Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/). Neither tunnel has been activated.

No public URL exists yet. Do not set the security approval flag or start a public tunnel until the instructor-demo data policy, secure-cookie/HTTPS origin behavior, and the intended hosting path are approved and verified.

## Architecture and provider

The Docker image builds the React application with Node.js 24, installs Python 3.13 runtime packages, includes the pinned Filesystem MCP server, and runs FastAPI as a single Uvicorn worker. FastAPI serves the frontend at `/` and browser routes; API requests remain under `/api`. Existing CLI and Streamlit entry points remain in the image/source checkout. The application requires outbound HTTPS for Gemini and the first MiniLM model download.

Render is the prepared target because it supports Docker web services and persistent disks. The blueprint `render.yaml` selects one Standard service, one 1 GB disk mounted at `/var/data`, and `/api/health` as the health check. Render free web services have ephemeral filesystems and spin down; do not use one for the SQLite data. As checked 2026-12-17, the `1c-2g` plan (legacy Standard) is US$25/month for 1 CPU/2 GB RAM; a 1 GB SSD disk adds US$0.25/month. Budget about US$25.25/month before bandwidth/build charges, Gemini usage, taxes, or a paid workspace plan. Check current prices before provisioning. References: [pricing](https://render.com/pricing), [Docker services](https://render.com/docs/docker), [disks](https://render.com/docs/disks), [free limits](https://render.com/docs/free), [health checks](https://render.com/docs/health-checks), and [environment secrets](https://render.com/docs/configure-environment-variables).

## Persistence and initialization

Set `CAREERPILOT_DB_PATH=/var/data/pathfinders.sqlite3`, `CAREERPILOT_VECTOR_DB_PATH=/var/data/pathfinders-vectors.sqlite3`, and `PATHFINDERS_PERSISTENT_DATA_ROOT=/var/data`. Existing schema migrations are applied by `MemoryStore`. Account, account-session, explicit profile-ownership tables, and an authentication schema marker are created idempotently in the same new deployment database. Existing local profiles are left unassigned. The existing local profile database, legacy Chroma artifacts, and MiniLM cache are excluded from the Docker build context; knowledge Markdown and career/resource JSON files are copied into the image.

At startup in public mode, Pathfinders checks account authentication, the Gemini key, non-default database location, persistent paths, and Secure cookie flag. It opens the SQLite vector index and indexes the bundled knowledge files with MiniLM if the index is empty. The model cache is placed below the persistent home path to avoid unnecessary redownloads. First startup can take several minutes. The health route is `/api/health`.

Render disks are attached to one service instance, prevent scaling that service to multiple instances, and prevent zero-downtime deploys. SQLite memory and its vector index are configured for one application instance/worker. Render permits long HTTP responses (up to 100 minutes), but a restart terminates active requests; the Gemini SDK and frontend client also have their own timeouts. Take regular backups of `/var/data`; The MiniLM vector index can be rebuilt from curated documents; SQLite memory also contains learner profiles and history. No automated managed backup has been configured. Before real users, document data retention and deletion policy. Session expiry does not delete profile data; a lost browser cookie makes that profile inaccessible to another session.

## Environment variables

Required for the prepared account-based public application:

| Variable | Required value or purpose |
|---|---|
| `GEMINI_API_KEY` | Secret from the deployment platform; never put it in the image or frontend variables. |
| `PATHFINDERS_ACCOUNT_AUTH` | `1`; individual account authentication is mandatory in public mode. |
| `PATHFINDERS_PUBLIC_MODE` | `1`; the container sets this and fails closed if required security settings are absent. |
| `PATHFINDERS_DEPLOYMENT_SECURITY_APPROVED` | Must remain `0` until dependency remediation and final deployment review are complete. Startup rejects public mode while it is `0`. |
| `PATHFINDERS_SESSION_COOKIE_SECURE` | `1`; only use behind HTTPS. |
| `PATHFINDERS_PERSISTENT_DATA_ROOT` | `/var/data`, the mounted persistent disk. |
| `CAREERPILOT_DB_PATH` | `/var/data/pathfinders.sqlite3`. |
| `CAREERPILOT_VECTOR_DB_PATH` | `/var/data/pathfinders-vectors.sqlite3`. |
| `PATHFINDERS_CORS_ORIGINS` | Empty in same-origin production mode. |

Existing retrieval/history settings such as `CAREERPILOT_RAG_TOP_K` and `CAREERPILOT_HISTORY_LIMIT` remain optional. `CAREERPILOT_*` compatibility names and local paths are preserved. Local development continues to use `.env`; never commit `.env` or put a secret in a Vite `VITE_*` variable.

## Security model and limitations

Accounts use Argon2id password hashes; email addresses are normalized and unique. Random session cookie values are opaque and only their SHA-256 digest is stored. Sessions expire after seven days; cookies are HttpOnly, Secure, SameSite=Strict. The backend binds every profile, chat/history, roadmap, progress, and workflow request to the current account owner. Existing profiles remain unassigned. Unknown and cross-account profile IDs return the same not-found response. Cross-origin writes are rejected, CORS is disabled in public mode, request payloads are bounded, registration/login/password/model requests are rate-limited, API schema/docs routes are disabled, and generic service errors do not expose stack traces. The session limiter is per-process and resets on restart; remain at one worker/instance.

Email verification and password recovery are not implemented because there is no email service. A lost/expired cookie cannot recover an account session; the learner can log in again with their password. `PATHFINDERS_DEPLOYMENT_SECURITY_APPROVED` defaults to `0`; startup refuses public mode while this gate is closed. Do not set it to `1` until the production dependency audit, Docker acceptance checks, and deployment review pass. ChromaDB and the orjson dependency path were removed from the production manifest; the fresh production audit is clean. Docker Linux-engine verification and a secure $0 hosting solution remain outstanding.

## Build and run locally

Install Docker Desktop with its Linux engine enabled. The Docker CLI is installed, but Docker Desktop's Linux engine pipe was unavailable during final verification. The image has not been built or runtime-tested. Start Docker Desktop, switch to Linux containers, and wait for `docker info` to report a Linux server before retrying.

```powershell
docker build -t pathfinders:stage7 .
```

Create secrets in the operating-system environment or a secret manager. Do not paste literal keys into shell history:

```powershell
docker run --rm -p 8000:8000 `
  -e PATHFINDERS_PUBLIC_MODE=0 `
  -e PATHFINDERS_ACCOUNT_AUTH=1 `
  -e PATHFINDERS_SESSION_COOKIE_SECURE=0 `
  -v pathfinders-data:/var/data `
  pathfinders:stage7
```

Then open `http://localhost:8000` and create a temporary account. This local-only command disables the production HTTPS/origin gate while keeping account authentication enabled. Never use these overrides on an internet-facing service.

### Local routing troubleshooting

The Vite development server proxies `/api` to `http://127.0.0.1:8000`; run both processes from this repository checkout. Development URL: `http://127.0.0.1:5173`. Production URL: `http://127.0.0.1:8000` after `frontend/dist` has been built. In production, `/` and client-side routes are served by the FastAPI SPA fallback; `/api/*` remains API-only.

If `/api/health` works but `/` returns JSON 404, check that the listener on port 8000 is the current checkout's `uvicorn api.main:app`, rather than an older process that was started before the SPA fallback was loaded. Check `Get-NetTCPConnection -State Listen -LocalPort 8000,5173` and inspect the owning process command line. Stop only the confirmed stale Pathfinders process, then restart from the repository root. If Vite displays an API connection error, ensure the port 8000 backend is running and restart Vite after configuration changes. Do not point Vite at an unrelated service or database.

## Render setup (after the security gate clears)

1. Push the reviewed branch to the chosen Git remote only after the project owner authorizes that step; deployment has not been pushed or triggered by this task.
2. In Render, create a Blueprint from the repository and review `render.yaml`. The plan expects a Standard web service and a 1 GB disk.
3. Add `GEMINI_API_KEY` as a dashboard secret. Accounts are created through the app and are stored only in the mounted disk database.
4. Confirm the Render TLS endpoint, mount at `/var/data`, paths, and `PATHFINDERS_SESSION_COOKIE_SECURE=1`. Never enable CORS origins for arbitrary domains.
5. Build from Docker and wait for first-start MiniLM download/RAG indexing. Confirm `/api/health` returns `{"status":"ok","product":"Pathfinders"}` and logs do not include secret values.
6. Complete all HTTPS, ownership, origin, rate-limit, persistence, RAG citation, Gemini, MCP, and four-tool acceptance tests in the Stage 7 checklist before sharing the URL.
7. Back up the disk before upgrades and verify restore into an isolated service. Record deletion/retention behavior for demo profiles.

Do not create or publicly expose the Render service until the audit gate and Docker smoke tests pass. The free service plan is unsuitable because it cannot provide this durable data volume. Current decision: keep the $0 project as a local production demonstration; no public service or URL exists.

## Troubleshooting

- **Startup rejects configuration:** check each required secret and persistent path. Never remove the checks to make deployment start.
- **Health check fails on first boot:** the initial ONNX MiniLM download/index may take several minutes; inspect logs for network errors and allow the configured health start period.
- **Permission denied on `/var/data`:** verify the provider mounts the disk writable by the non-root `pathfinders` UID. Do not fix this by switching to a world-writable path; adjust the disk owner/mount configuration.
- **Profile is missing after sign-in:** verify the account email and that the profile was created after signing into that account. Existing local profiles are deliberately not assigned to new accounts.
- **Gemini rate limit or timeout:** confirm the secret is configured in the platform UI and check account quotas; wait and retry. Previously committed SQLite state remains persisted.
- **RAG collection empty:** inspect startup logs and network access to the model host; verify the disk has free space. Run the same real-MiniLM test suite after any dependency update.
- **MCP fails:** verify Node 24 and the baked `@modelcontextprotocol/server-filesystem` package, JS path, read-only root, and allowlisted `read_text_file` capability.
- **Container starts but routes 404:** confirm the image build ran `npm run build` and copied `frontend/dist`; refresh nested SPA paths and verify `/api/health` independently.
