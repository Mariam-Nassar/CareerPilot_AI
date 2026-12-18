"""FastAPI adapter that delegates business logic to the existing backend."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import os
import time
from typing import Any
import re
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pathlib import Path

from api.schemas import (AccountLogin, AccountRegister, AccountUpdate, PasswordChange, ChatRequest, ChatResponse, ExplanationResponse, ProfileCreate,
                         ProfileUpdate, ProgressUpdate, WorkflowReference)
from api.security import (SESSION_COOKIE, SESSION_SECONDS, SessionStore, WindowRateLimiter,
                          account_auth_enabled, public_mode, validate_public_configuration)
from memory_store import MemoryStore, RecordNotFound, StorageUnavailable
from ui.services import (all_resources, chat_history, create_store, dashboard_data,
                         explain_workflow, latest_agent_chat_execution, profile_analysis,
                         resume_agent_chat, send_chat_message, update_step_progress)
from workflow import WorkflowService


@asynccontextmanager
async def app_lifespan(_app: FastAPI):
    validate_startup_configuration()
    yield


app = FastAPI(title="Pathfinders API", version="1.0.0", docs_url=None, redoc_url=None,
              openapi_url=None, lifespan=app_lifespan)
limiter = WindowRateLimiter()
FRONTEND_DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"
allowed_origins = [item.strip() for item in os.getenv(
    "PATHFINDERS_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if item.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=[] if public_mode() else allowed_origins,
    allow_credentials=False, allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    # Reject oversized payloads before JSON parsing or Pydantic validation.
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > 1_048_576:
                return Response("Request body too large.", status_code=413)
        except ValueError:
            return Response("Invalid content length.", status_code=400)
    if public_mode() and request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        origin = request.headers.get("origin")
        host = request.headers.get("host", "")
        parsed_origin = urlsplit(origin or "")
        if not origin or parsed_origin.scheme != "https" or parsed_origin.netloc.casefold() != host.casefold():
            return Response("Request origin is not allowed.", status_code=403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; font-src 'self' data:; "
        "style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; "
        "connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
    )
    if public_mode():
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


def get_store() -> MemoryStore:
    return create_store()


def get_owner(request: Request, store: MemoryStore = Depends(get_store)) -> str | None:
    if not account_auth_enabled():
        return None
    sessions = SessionStore(store.db_path)
    resolved = sessions.resolve_account(request.cookies.get(SESSION_COOKIE))
    if resolved is None:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    return resolved[0]


def _auth_context(request: Request, store: MemoryStore) -> tuple[str, str, dict] | None:
    token = request.cookies.get(SESSION_COOKIE)
    sessions = SessionStore(store.db_path)
    resolved = sessions.resolve_account(token)
    if resolved is None:
        return None
    # resolve_account returns account ID and public account summary. The session ID is
    # needed only for targeted logout, so resolve it from the hashed cookie token.
    db = store._connect()
    try:
        session = db.execute("SELECT session_id FROM account_sessions WHERE token_hash=?",
                             (SessionStore.token_digest(token or ""),)).fetchone()
    finally:
        db.close()
    if session is None:
        return None
    return resolved[0], session[0], resolved[1]


def _profile(store: MemoryStore, profile_id: UUID, owner: str | None = None) -> dict[str, Any]:
    if account_auth_enabled() and not SessionStore(store.db_path).account_owns(str(profile_id), owner):
        raise HTTPException(status_code=404, detail="That local profile was not found.")
    try:
        return store.get_profile(str(profile_id))
    except RecordNotFound as exc:
        raise HTTPException(status_code=404, detail="That local profile was not found.") from exc
    except StorageUnavailable as exc:
        raise HTTPException(status_code=503, detail="The local profile database is unavailable.") from exc


def _rate_limit(key: str, *, limit: int, window_seconds: int = 60) -> None:
    if not limiter.allow(key, limit=limit, window_seconds=window_seconds, now=time.monotonic()):
        raise HTTPException(status_code=429, detail="Too many requests. Please wait and try again.",
                            headers={"Retry-After": str(window_seconds)})


def validate_startup_configuration() -> None:
    validate_public_configuration()
    if account_auth_enabled():
        SessionStore(create_store().db_path)
    if public_mode():
        from config import api_key_status
        if api_key_status() != "configured":
            raise RuntimeError("Public demo mode requires a configured Gemini API key.")
        from rag_config import VECTOR_DB_PATH
        data_root = Path(os.getenv("PATHFINDERS_PERSISTENT_DATA_ROOT", "/var/data")).resolve()
        database_path = Path(os.getenv("CAREERPILOT_DB_PATH", "data/careerpilot_memory.sqlite3"))
        if not database_path.is_absolute() or not database_path.resolve().is_relative_to(data_root):
            raise RuntimeError("Public demo mode requires CAREERPILOT_DB_PATH on the persistent data volume.")
        if not VECTOR_DB_PATH.resolve().is_relative_to(data_root):
            raise RuntimeError("Public demo mode requires CAREERPILOT_VECTOR_DB_PATH on the persistent data volume.")
        store = create_store()
        SessionStore(store.db_path)
        from rag_store import index_knowledge, open_vector_store
        vector_store = open_vector_store()
        if vector_store.count() == 0:
            index_knowledge()


def _safe_http_error(exc: BaseException) -> HTTPException:
    if isinstance(exc, RecordNotFound):
        return HTTPException(status_code=404, detail="The requested saved record was not found for this profile.")
    if isinstance(exc, StorageUnavailable):
        return HTTPException(status_code=503, detail="The local database is unavailable. Check its folder and retry.")
    if isinstance(exc, ValueError):
        return HTTPException(status_code=422, detail=str(exc))
    name = type(exc).__name__.casefold()
    if "ratelimit" in name or getattr(exc, "status_code", None) == 429:
        return HTTPException(status_code=429, detail="Gemini is temporarily rate limited. Please retry shortly.")
    if "timeout" in name or isinstance(exc, TimeoutError):
        return HTTPException(status_code=504, detail="The request timed out. Previously saved data is unchanged.")
    return HTTPException(status_code=503, detail="The request could not be completed. Previously saved data is unchanged.")


def verified_source_cards(answer: str, execution: dict[str, Any] | None,
                         used_model: bool) -> list[dict[str, str]]:
    """Expose cards only for a model turn whose trace records current RAG execution."""
    if not used_model or not execution or not any(
        event.get("tool_name") == "search_career_knowledge" for event in execution.get("events", [])
    ):
        return []
    matches = re.findall(r"- \[([^\]]+)\]\((https://[^)\s]+)\)\s*(?:\u2014|\u2013|-)\s*([^\r\n]+)", answer)
    unique: dict[str, dict[str, str]] = {}
    for title, url, source_name in matches:
        unique[url] = {"title": title, "source_name": source_name.strip(), "url": url}
    return list(unique.values())


@app.get("/api/health")
def health(store: MemoryStore = Depends(get_store)) -> dict[str, str]:
    store.list_profiles()
    return {"status": "ok", "product": "Pathfinders"}


@app.get("/api/auth/status")
def auth_status(request: Request, store: MemoryStore = Depends(get_store)) -> dict[str, Any]:
    if not account_auth_enabled():
        return {"required": False, "authenticated": True, "account": None}
    context = _auth_context(request, store)
    return {"required": True, "authenticated": context is not None,
            "account": context[2] if context else None}


def _set_session_cookie(response: Response, token: str) -> None:
    secure = os.getenv("PATHFINDERS_SESSION_COOKIE_SECURE", "1" if public_mode() else "0").casefold() in {"1", "true", "yes"}
    response.set_cookie(SESSION_COOKIE, token, max_age=SESSION_SECONDS, httponly=True,
                        secure=secure, samesite="strict", path="/")


@app.post("/api/auth/register", status_code=201)
def register_account(body: AccountRegister, request: Request, response: Response,
                     store: MemoryStore = Depends(get_store)) -> dict[str, Any]:
    if not account_auth_enabled():
        raise HTTPException(status_code=404, detail="Account authentication is not enabled.")
    address = request.client.host if request.client else "unknown"
    _rate_limit(f"auth-register:{address}", limit=5)
    sessions = SessionStore(store.db_path)
    try:
        account = sessions.register(body.full_name, body.email, body.password)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    session_id, token = sessions.create_account_session(account["account_id"])
    _set_session_cookie(response, token)
    return {"account": account, "next": "onboarding"}


@app.post("/api/auth/login")
def login_account(body: AccountLogin, request: Request, response: Response,
                  store: MemoryStore = Depends(get_store)) -> dict[str, Any]:
    if not account_auth_enabled():
        raise HTTPException(status_code=404, detail="Account authentication is not enabled.")
    address = request.client.host if request.client else "unknown"
    _rate_limit(f"auth-login:{address}", limit=8)
    sessions = SessionStore(store.db_path)
    account = sessions.authenticate(body.email, body.password)
    if account is None:
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")
    _, token = sessions.create_account_session(account["account_id"])
    _set_session_cookie(response, token)
    return {"account": account, "next": "dashboard" if sessions.list_account_profiles(account["account_id"]) else "onboarding"}


@app.get("/api/auth/account")
def read_account(request: Request, store: MemoryStore = Depends(get_store)) -> dict[str, Any]:
    context = _auth_context(request, store)
    if context is None:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    return context[2]


@app.patch("/api/auth/account")
def update_account(body: AccountUpdate, request: Request, store: MemoryStore = Depends(get_store)) -> dict[str, Any]:
    context = _auth_context(request, store)
    if context is None:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    return SessionStore(store.db_path).update_account(context[0], full_name=body.full_name)


@app.post("/api/auth/password", status_code=204)
def change_password(body: PasswordChange, request: Request, response: Response,
                    store: MemoryStore = Depends(get_store)) -> Response:
    context = _auth_context(request, store)
    if context is None:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    _rate_limit(f"auth-password:{context[0]}", limit=5)
    sessions = SessionStore(store.db_path)
    try:
        sessions.update_account(context[0], current_password=body.current_password, new_password=body.new_password)
    except PermissionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    sessions.revoke_all_account_sessions(context[0])
    _, token = sessions.create_account_session(context[0])
    _set_session_cookie(response, token)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@app.post("/api/auth/logout", status_code=204)
def logout_account(request: Request, response: Response,
                   store: MemoryStore = Depends(get_store)) -> Response:
    context = _auth_context(request, store)
    if context:
        SessionStore(store.db_path).revoke_account_session(context[1])
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True,
                           secure=os.getenv("PATHFINDERS_SESSION_COOKIE_SECURE", "1" if public_mode() else "0").casefold() in {"1", "true", "yes"},
                           samesite="strict")
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@app.get("/api/profiles")
def list_profiles(store: MemoryStore = Depends(get_store), owner: str | None = Depends(get_owner)) -> list[dict[str, Any]]:
    profiles = store.list_profiles()
    if account_auth_enabled():
        allowed = SessionStore(store.db_path).list_account_profiles(owner or "")
        return [profile for profile in profiles if profile["profile_id"] in allowed]
    return profiles


@app.post("/api/profiles", status_code=status.HTTP_201_CREATED)
def create_profile(body: ProfileCreate, store: MemoryStore = Depends(get_store),
                   owner: str | None = Depends(get_owner)) -> dict[str, Any]:
    try:
        profile = store.create_profile(body.target_career, body.current_skills, body.experience_level)
        if account_auth_enabled() and owner:
            SessionStore(store.db_path).attach_account_profile(profile["profile_id"], owner)
        return profile
    except Exception as exc:
        raise _safe_http_error(exc) from exc


@app.get("/api/profiles/{profile_id}")
def read_profile(profile_id: UUID, store: MemoryStore = Depends(get_store),
                 owner: str | None = Depends(get_owner)) -> dict[str, Any]:
    return _profile(store, profile_id, owner)


@app.patch("/api/profiles/{profile_id}")
def update_profile(profile_id: UUID, body: ProfileUpdate,
                   store: MemoryStore = Depends(get_store), owner: str | None = Depends(get_owner)) -> dict[str, Any]:
    _profile(store, profile_id, owner)
    try:
        return store.update_profile(str(profile_id), career=body.target_career,
                                    skills=body.current_skills, experience=body.experience_level)
    except Exception as exc:
        raise _safe_http_error(exc) from exc


@app.delete("/api/profiles/{profile_id}")
def delete_profile(profile_id: UUID, confirm: str = Query(..., min_length=6, max_length=6),
                   store: MemoryStore = Depends(get_store), owner: str | None = Depends(get_owner)) -> dict[str, str]:
    if confirm != "DELETE":
        raise HTTPException(status_code=422, detail="Type DELETE to confirm profile removal.")
    try:
        _profile(store, profile_id, owner)
        store.delete_profile(str(profile_id))
        return {"status": "deleted"}
    except Exception as exc:
        raise _safe_http_error(exc) from exc


@app.get("/api/profiles/{profile_id}/dashboard")
def get_dashboard(profile_id: UUID, store: MemoryStore = Depends(get_store),
                  owner: str | None = Depends(get_owner)) -> dict[str, Any]:
    profile = _profile(store, profile_id, owner)
    try:
        return dashboard_data(store, profile)
    except Exception as exc:
        raise _safe_http_error(exc) from exc


@app.get("/api/profiles/{profile_id}/analysis")
def get_analysis(profile_id: UUID, store: MemoryStore = Depends(get_store),
                 owner: str | None = Depends(get_owner)) -> dict[str, Any]:
    profile = _profile(store, profile_id, owner)
    try:
        return profile_analysis(profile)
    except Exception as exc:
        raise _safe_http_error(exc) from exc


@app.post("/api/profiles/{profile_id}/roadmap")
def generate_roadmap(profile_id: UUID, store: MemoryStore = Depends(get_store),
                     owner: str | None = Depends(get_owner)) -> dict[str, Any]:
    _profile(store, profile_id, owner)
    try:
        result = WorkflowService(store).start_analysis(str(profile_id))
        if result.run_status != "completed":
            raise HTTPException(status_code=503, detail="Roadmap generation did not complete. Inspect Workflow Monitor to resume it.")
        return store.get_roadmap(str(profile_id)) or {}
    except HTTPException:
        raise
    except Exception as exc:
        raise _safe_http_error(exc) from exc


@app.post("/api/profiles/{profile_id}/analysis/explain", response_model=ExplanationResponse)
def explain_analysis(profile_id: UUID, body: WorkflowReference,
                     store: MemoryStore = Depends(get_store), owner: str | None = Depends(get_owner)) -> ExplanationResponse:
    _profile(store, profile_id, owner)
    if account_auth_enabled() and owner:
        _rate_limit(f"model:{owner}", limit=5)
    try:
        workflow_id = str(UUID(body.workflow_id))
        workflow = store.get_workflow(str(profile_id), workflow_id)
        if workflow["workflow_type"] != "career_analysis":
            raise HTTPException(status_code=422, detail="Select a saved career analysis workflow.")
        return ExplanationResponse(answer=explain_workflow(store, str(profile_id), workflow_id))
    except HTTPException:
        raise
    except Exception as exc:
        raise _safe_http_error(exc) from exc


@app.get("/api/profiles/{profile_id}/roadmap")
def get_roadmap(profile_id: UUID, store: MemoryStore = Depends(get_store),
                owner: str | None = Depends(get_owner)) -> dict[str, Any] | None:
    _profile(store, profile_id, owner)
    return store.get_roadmap(str(profile_id))


@app.patch("/api/profiles/{profile_id}/progress")
def update_progress(profile_id: UUID, body: ProgressUpdate,
                    store: MemoryStore = Depends(get_store), owner: str | None = Depends(get_owner)) -> dict[str, Any]:
    _profile(store, profile_id, owner)
    try:
        update_step_progress(store, str(profile_id), body.skill, body.status, body.confirm_acquired)
        return {"profile": store.get_profile(str(profile_id)),
                "progress": store.progress_summary(str(profile_id)),
                "roadmap": store.get_roadmap(str(profile_id))}
    except Exception as exc:
        raise _safe_http_error(exc) from exc


@app.get("/api/profiles/{profile_id}/resources")
def get_resources(profile_id: UUID, store: MemoryStore = Depends(get_store),
                  owner: str | None = Depends(get_owner)) -> list[dict[str, Any]]:
    profile = _profile(store, profile_id, owner)
    try:
        return all_resources(store, str(profile_id), profile["target_career"])
    except Exception as exc:
        raise _safe_http_error(exc) from exc


@app.get("/api/profiles/{profile_id}/skill-progress")
def get_skill_progress(profile_id: UUID, store: MemoryStore = Depends(get_store),
                       owner: str | None = Depends(get_owner)) -> list[dict[str, Any]]:
    _profile(store, profile_id, owner)
    try:
        return store.list_skill_progress(str(profile_id))
    except Exception as exc:
        raise _safe_http_error(exc) from exc


@app.get("/api/profiles/{profile_id}/chat/history")
def get_chat_history(profile_id: UUID, store: MemoryStore = Depends(get_store),
                     owner: str | None = Depends(get_owner)) -> dict[str, Any]:
    _profile(store, profile_id, owner)
    try:
        conversation_id, history = chat_history(store, str(profile_id))
        return {"conversation_id": conversation_id, "messages": history,
                "execution": latest_agent_chat_execution(store, str(profile_id))}
    except Exception as exc:
        raise _safe_http_error(exc) from exc


@app.post("/api/profiles/{profile_id}/chat", response_model=ChatResponse)
def chat(profile_id: UUID, body: ChatRequest, store: MemoryStore = Depends(get_store),
         owner: str | None = Depends(get_owner)) -> ChatResponse:
    profile = _profile(store, profile_id, owner)
    if account_auth_enabled() and owner:
        _rate_limit(f"model:{owner}", limit=5)
    try:
        answer, used_model = send_chat_message(store, profile, body.message)
        conversation_id, history = chat_history(store, str(profile_id))
        execution = latest_agent_chat_execution(store, str(profile_id))
        citations = verified_source_cards(answer, execution, used_model)
        return ChatResponse(conversation_id=conversation_id, answer=answer, used_model=used_model,
                            history=history, execution=execution, citations=citations)
    except Exception as exc:
        raise _safe_http_error(exc) from exc


@app.get("/api/profiles/{profile_id}/workflows")
def list_workflows(profile_id: UUID, store: MemoryStore = Depends(get_store),
                   owner: str | None = Depends(get_owner)) -> list[dict[str, Any]]:
    _profile(store, profile_id, owner)
    return store.list_workflows(str(profile_id))


@app.get("/api/profiles/{profile_id}/workflows/{workflow_id}")
def get_workflow(profile_id: UUID, workflow_id: UUID,
                 store: MemoryStore = Depends(get_store), owner: str | None = Depends(get_owner)) -> dict[str, Any]:
    _profile(store, profile_id, owner)
    try:
        details = store.get_workflow(str(profile_id), str(workflow_id))
        details["transitions"] = store.list_workflow_transitions(str(profile_id), str(workflow_id))
        details["status"] = WorkflowService(store).status(str(profile_id), str(workflow_id))
        return details
    except Exception as exc:
        raise _safe_http_error(exc) from exc


@app.post("/api/profiles/{profile_id}/workflows/{workflow_id}/resume")
def resume_workflow(profile_id: UUID, workflow_id: UUID,
                    store: MemoryStore = Depends(get_store), owner: str | None = Depends(get_owner)) -> dict[str, Any]:
    _profile(store, profile_id, owner)
    try:
        details = store.get_workflow(str(profile_id), str(workflow_id))
        if details["workflow_type"] == "career_analysis":
            result = WorkflowService(store).resume(str(profile_id), str(workflow_id))
            return {"status": result.run_status, "workflow": result.context.to_dict()}
        purpose = details["context"].get("workflow_purpose")
        if purpose == "multi_agent_chat":
            answer = resume_agent_chat(store, str(profile_id), str(workflow_id))
            return {"status": "completed" if answer else "retry_pending", "answer": answer}
        from main import _execute_agent_explanation
        result = asyncio.run(WorkflowService(store).resume_agent_explanation(
            str(profile_id), str(workflow_id),
            lambda context, callback: _execute_agent_explanation(store, context, callback)))
        return {"status": result.run_status, "output": result.agent_output}
    except Exception as exc:
        raise _safe_http_error(exc) from exc


@app.post("/api/profiles/{profile_id}/workflows/{workflow_id}/cancel")
def cancel_workflow(profile_id: UUID, workflow_id: UUID,
                    store: MemoryStore = Depends(get_store), owner: str | None = Depends(get_owner)) -> dict[str, Any]:
    _profile(store, profile_id, owner)
    try:
        details = store.get_workflow(str(profile_id), str(workflow_id))
        result = WorkflowService(store).cancel(str(profile_id), str(workflow_id))
        context = details["context"]
        if context.get("workflow_purpose") == "multi_agent_chat" and context.get("conversation_id") and context.get("user_message_id"):
            store.fail_turn(str(profile_id), context["conversation_id"], int(context["user_message_id"]))
        return {"status": result.run_status, "workflow": result.context.to_dict()}
    except Exception as exc:
        raise _safe_http_error(exc) from exc


@app.get("/{requested_path:path}", include_in_schema=False)
def serve_frontend(requested_path: str):
    """Serve the SPA for browser routes while keeping unknown API paths JSON 404s."""
    if (requested_path == "api" or requested_path.startswith("api/")
            or requested_path in {"docs", "redoc", "openapi.json"}):
        raise HTTPException(status_code=404, detail="Not found.")
    root = FRONTEND_DIST.resolve()
    candidate = (root / requested_path).resolve()
    if not candidate.is_relative_to(root):
        raise HTTPException(status_code=404, detail="Not found.")
    if candidate.is_file():
        return FileResponse(candidate)
    index = root / "index.html"
    if not index.is_file():
        raise HTTPException(status_code=503, detail="The production frontend has not been built.")
    return FileResponse(index)
