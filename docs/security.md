# Security and privacy

## Controls verified in the current application

- Account passwords are stored as Argon2id hashes using `argon2-cffi`; plaintext passwords are not persisted. Email addresses are normalized and unique.
- Session cookies are opaque, HttpOnly, SameSite=Strict, and Secure in public mode. SQLite stores only SHA-256 token digests. Sessions expire after seven days; server-side logout revokes them. Password changes revoke previous sessions.
- Account ownership is explicit. Authenticated APIs check profile ownership before returning chats, roadmaps, progress, or workflows. Legacy local profiles are not automatically assigned to new accounts.
- Registration, login, password changes, and model calls use per-process rate limits. Public writes require same-origin HTTPS. CORS is disabled in public mode; request bodies have a 1 MiB limit.
- CSP and other browser security headers are set, API docs are disabled, and API errors are sanitized.
- Filesystem MCP is read-only, limited to the project's `data/` directory, and exposes only the allow-listed file-reading tool.
- `.env`, SQLite files, vector indexes, model caches, virtual environments, and `node_modules` are excluded from Git and Docker contexts. No existing local database was used in browser acceptance; it used a temporary database.

## Python advisory review and current production manifest

The previous production dependency scan found nine records: four distinct ChromaDB advisories (one record duplicated) and four orjson advisories. The current production manifest no longer installs ChromaDB, Streamlit, or Plotly. ChromaDB's active RAG code was replaced with a small SQLite vector store using real MiniLM ONNX embeddings. Removing ChromaDB also removes its orjson dependency from the production dependency graph. The local Chroma installation and old index artifacts were left untouched.

A fresh `pip-audit -r requirements-prod.txt --progress-spinner off` completed with **no known vulnerabilities found**. `pip check` reported no broken requirements. Production pins include `tokenizers==0.23.3`, `onnxruntime==1.32.0`, and `numpy==2.5.5`. The CVE-2026-85670 OSV record lists tokenizers through 0.23.2 as affected; 0.23.3 is outside that range. See [OSV CVE-2026-85670](https://osv.dev/vulnerability/CVE-2026-85670) and the [PyPI 0.23.3 release](https://pypi.org/project/tokenizers/0.23.3/).

The removed advisory findings remain documented for traceability:

| Package finding | Prior advisory IDs | Current applicability |
|---|---|---|
| ChromaDB pre-auth collection API code injection (Critical) | PYSEC-2026-311 / CVE-2026-45829 (duplicated once by scan) | Chroma is not in the production dependency graph or runtime; the production vector index is SQLite. |
| ChromaDB tenant isolation / cross-tenant access (High) | PYSEC-2026-3813 / CVE-2026-45830 | Same removal; no Chroma server or collection API is shipped. |
| ChromaDB collection-update code injection (Critical) | PYSEC-2026-3814 / CVE-2026-45833 | Same removal; no third-party patch or source modification was used. |
| ChromaDB SimpleRBAC scope issue (High) | PYSEC-2026-3815 / CVE-2026-45831 | Same removal. |
| orjson object-key collision | PYSEC-2026-4403 / CVE-2026-111182 | orjson is absent from the fresh production requirements resolution. |
| orjson native list/tuple serialization overflow | PYSEC-2026-4404 / CVE-2026-111186 | Same removal. |
| orjson released-memoryview use-after-free | PYSEC-2026-4405 / CVE-2026-111189 | Same removal. |
| orjson nested-array serialization overflow (Critical) | PYSEC-2026-4406 / CVE-2026-120506 | Same removal. |

Advisory records: [Chroma CVE-2026-45829](https://osv.dev/vulnerability/PYSEC-2026-311), [CVE-2026-45830](https://osv.dev/vulnerability/PYSEC-2026-3813), [CVE-2026-45833](https://osv.dev/vulnerability/PYSEC-2026-3814), [CVE-2026-45831](https://osv.dev/vulnerability/PYSEC-2026-3815), [orjson CVE-2026-111182](https://osv.dev/vulnerability/PYSEC-2026-4403), [CVE-2026-111186](https://osv.dev/vulnerability/PYSEC-2026-4404), [CVE-2026-111189](https://osv.dev/vulnerability/PYSEC-2026-4405), and [CVE-2026-120506](https://osv.dev/vulnerability/PYSEC-2026-4406).

The developer `requirements.txt` intentionally retains Streamlit and Plotly for the existing local interface. Production deploys must install only `requirements-prod.txt`; do not use the full development environment as the deploy image. The existing `.venv` may still contain packages from earlier versions until the developer refreshes that environment; this does not alter the lock-free production manifest audit above.

## Deployment decision and remaining limits

The production dependency audit is clear, but public deployment is still not approved. The Docker Linux engine was unavailable, so the image and Linux MCP/ONNX runtime were not verified. The checked free providers do not offer the needed complete combination of a free Docker compute Space and durable storage: Render Free loses local files and its free Postgres expires after 30 days; Hugging Face Docker compute Spaces require a paid plan. The budget-safe release choice is a local production demonstration with the gate left disabled. See [deployment.md](deployment.md).

Rate limiting is in-memory and per process; remain at one application worker unless it is moved to a shared store. Email verification and password recovery are absent because the course app has no mail service. No independent penetration test has been performed. Browser and automated checks are not a security certification. Do not share local databases, test databases, session cookies, or Gemini credentials.

## Local verification evidence

The browser verification used a fresh temporary SQLite database and synthetic accounts. It covered signup, login, session persistence, logout invalidation, onboarding, saved dashboard, all workspace pages, settings, and responsive/theme behavior. Automated account/API regressions cover duplicate registration, wrong passwords, session expiry, password changes, cross-account isolation, protected routes, migrations, and rate limiting. See `tests/test_accounts.py` and `tests/test_api.py`.
