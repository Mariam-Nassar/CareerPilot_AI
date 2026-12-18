# Pathfinders API

FastAPI serves both the same-origin React production bundle and `/api/*`. Interactive OpenAPI documentation is disabled. Request and response models are in `api/schemas.py`; route implementation is in `api/main.py`.

## Authentication

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Liveness and database check |
| GET | `/api/auth/status` | Current browser authentication state |
| POST | `/api/auth/register` | Create account and onboarding session |
| POST | `/api/auth/login` | Authenticate and choose dashboard/onboarding destination |
| GET | `/api/auth/account` | Read current account |
| PATCH | `/api/auth/account` | Update account name |
| POST | `/api/auth/password` | Change password; revoke other sessions and rotate this one |
| POST | `/api/auth/logout` | Revoke server-side session and expire cookie |

Mutating browser requests use the same-origin session cookie. The cookie is HttpOnly, SameSite=Strict and Secure in production. Public mode checks the HTTPS Origin against the request host. Local Vite development proxies requests to FastAPI without credentialed cross-origin cookies.

## Profile routes

Authenticated `/api/profiles` routes create/list profiles. `/api/profiles/{profile_id}` and its `dashboard`, `analysis`, `roadmap`, `progress`, `resources`, `skill-progress`, `chat/history`, `chat`, and `workflows` children are account-scoped. Workflow resume/cancel routes also verify ownership through the parent profile. Unknown or foreign profile identifiers return 404.

All writes use Pydantic schemas with bounded field sizes and enumerated career/status values. Registration and login have per-IP rate limits; model calls are limited per account. Public deployment uses one worker because those limits are process-local.

## Error behavior

Validation failures return 422; authentication failures return 401; unknown or foreign profile records return 404; rate limits return 429 with `Retry-After`; temporary model or database failures return sanitized 429/503 responses. Sensitive exception details are not returned to clients.
