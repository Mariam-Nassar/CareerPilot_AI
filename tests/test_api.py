"""API integration checks use temporary SQLite files and the existing services."""

from fastapi.testclient import TestClient
import pytest

from api.main import app, get_store, verified_source_cards
from memory_store import MemoryStore
from workflow import WorkflowService
from api.security import WindowRateLimiter


def _client(path, monkeypatch):
    store = MemoryStore(path)
    app.dependency_overrides[get_store] = lambda: store
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("PATHFINDERS_ACCOUNT_AUTH", "0")
    return TestClient(app), store


def test_health_profile_creation_listing_and_uuid_validation(tmp_path, monkeypatch):
    client, _ = _client(tmp_path / "api.sqlite3", monkeypatch)
    assert client.get("/api/health").json()["product"] == "Pathfinders"
    created = client.post("/api/profiles", json={"target_career": "AI Engineer",
        "current_skills": ["Python", "Git"], "experience_level": "beginner"})
    assert created.status_code == 201
    profile = created.json()
    assert profile["current_skills"] == ["Python", "Git"]
    assert client.get("/api/profiles").json()[0]["profile_id"] == profile["profile_id"]
    assert client.get("/api/profiles/not-a-uuid").status_code == 422
    app.dependency_overrides.clear()


def test_profile_scoped_analysis_roadmap_progress_and_cross_profile_rejection(tmp_path, monkeypatch):
    client, store = _client(tmp_path / "scope.sqlite3", monkeypatch)
    first = store.create_profile("AI Engineer", ["Python"], "Beginner")
    second = store.create_profile("Data Analyst", ["Excel"], "Intermediate")
    first_id, second_id = first["profile_id"], second["profile_id"]
    analysis = client.get(f"/api/profiles/{first_id}/analysis")
    assert analysis.status_code == 200 and analysis.json()["analysis"]["missing_skills"]
    roadmap = client.post(f"/api/profiles/{first_id}/roadmap")
    assert roadmap.status_code == 200
    skill = roadmap.json()["steps"][0]["skill"]
    assert client.patch(f"/api/profiles/{first_id}/progress", json={"skill": skill,
        "status": "in_progress", "confirm_acquired": False}).status_code == 200
    assert client.patch(f"/api/profiles/{second_id}/progress", json={"skill": skill,
        "status": "completed", "confirm_acquired": False}).status_code == 404
    assert client.get(f"/api/profiles/{first_id}/dashboard").json()["progress"]["total"] > 0
    app.dependency_overrides.clear()


def test_workflow_history_and_profile_scoped_details(tmp_path, monkeypatch):
    client, store = _client(tmp_path / "workflow.sqlite3", monkeypatch)
    profile = store.create_profile("Data Scientist", ["Python"], "Beginner")
    result = WorkflowService(store, backoff_seconds=0).start_analysis(profile["profile_id"])
    path = f"/api/profiles/{profile['profile_id']}/workflows/{result.context.workflow_id}"
    assert client.get(f"/api/profiles/{profile['profile_id']}/workflows").status_code == 200
    detail = client.get(path)
    assert detail.status_code == 200
    assert detail.json()["transitions"]
    other = store.create_profile("Data Analyst", [], "Beginner")
    assert client.get(f"/api/profiles/{other['profile_id']}/workflows/{result.context.workflow_id}").status_code == 404
    app.dependency_overrides.clear()


def test_citation_cards_require_current_rag_execution_and_verified_source_block():
    answer = "**Retrieved sources**\n- [Foundations](https://example.org/foundations) — Curated Guide"
    execution = {"events": [{"event": "tool_completed", "tool_name": "search_career_knowledge"}]}
    assert verified_source_cards(answer, execution, True) == [{
        "title": "Foundations", "source_name": "Curated Guide", "url": "https://example.org/foundations"}]
    assert verified_source_cards(answer, execution, False) == []
    assert verified_source_cards(answer, {"events": []}, True) == []
    assert verified_source_cards("[fake](https://fake.invalid)", execution, True) == []
    app.dependency_overrides.clear()


def test_chat_api_returns_only_sources_from_current_model_execution(tmp_path, monkeypatch):
    import api.main as api_module

    client, store = _client(tmp_path / "chat.sqlite3", monkeypatch)
    profile = store.create_profile("AI Engineer", ["Python"], "Beginner")
    answer = "**Retrieved sources**\n- [Foundations](https://example.org/foundations) — Curated Guide"
    monkeypatch.setattr(api_module, "send_chat_message", lambda *_: (answer, True))
    monkeypatch.setattr(api_module, "latest_agent_chat_execution", lambda *_: {
        "status": "completed", "retry_count": 0,
        "events": [{"event": "tool_completed", "tool_name": "search_career_knowledge"}],
    })

    response = client.post(f"/api/profiles/{profile['profile_id']}/chat", json={"message": "Explain foundations."})
    assert response.status_code == 200
    assert response.json()["citations"] == [{
        "title": "Foundations", "source_name": "Curated Guide", "url": "https://example.org/foundations"}]
    assert response.json()["execution"]["status"] == "completed"
    app.dependency_overrides.clear()


def test_public_account_sessions_isolate_profiles_and_require_same_origin(tmp_path, monkeypatch):
    import api.main as api_module
    path = tmp_path / "public.sqlite3"
    store = MemoryStore(path)
    app.dependency_overrides[get_store] = lambda: store
    monkeypatch.setenv("PATHFINDERS_PUBLIC_MODE", "1")
    monkeypatch.setenv("PATHFINDERS_ACCOUNT_AUTH", "1")
    monkeypatch.setenv("PATHFINDERS_SESSION_COOKIE_SECURE", "1")
    monkeypatch.setattr(api_module, "limiter", WindowRateLimiter())
    origin = {"Origin": "https://testserver"}
    first = TestClient(app, base_url="https://testserver")
    second = TestClient(app, base_url="https://testserver")

    assert first.get("/api/profiles").status_code == 401
    assert first.post("/api/auth/register", json={"full_name": "First Learner", "email": "first@example.org",
        "password": "A-strong-password-345"}, headers={"Origin": "https://attacker.example"}).status_code == 403
    signed_in = first.post("/api/auth/register", json={"full_name": "First Learner", "email": "first@example.org",
        "password": "A-strong-password-345"}, headers=origin)
    assert signed_in.status_code == 201
    cookie_header = signed_in.headers["set-cookie"].casefold()
    assert "httponly" in cookie_header and "secure" in cookie_header and "samesite=strict" in cookie_header
    created = first.post("/api/profiles", json={"target_career": "AI Engineer", "current_skills": [],
                           "experience_level": "beginner"}, headers=origin)
    assert created.status_code == 201
    profile_id = created.json()["profile_id"]
    assert first.get("/api/profiles").json()[0]["profile_id"] == profile_id

    assert second.post("/api/auth/register", json={"full_name": "Second Learner", "email": "second@example.org",
        "password": "A-strong-password-345"}, headers=origin).status_code == 201
    assert second.get("/api/profiles").json() == []
    assert second.get(f"/api/profiles/{profile_id}").status_code == 404
    assert first.post("/api/auth/logout", headers=origin).status_code == 204
    assert first.get(f"/api/profiles/{profile_id}").status_code == 401
    app.dependency_overrides.clear()
    monkeypatch.delenv("PATHFINDERS_PUBLIC_MODE")


def test_public_mode_rejects_large_requests_and_hides_api_docs(tmp_path, monkeypatch):
    client, _ = _client(tmp_path / "limits.sqlite3", monkeypatch)
    monkeypatch.setenv("PATHFINDERS_PUBLIC_MODE", "1")
    assert client.post("/api/profiles", content="{}", headers={"Content-Length": "1048577",
                                                                  "Origin": "https://testserver"}).status_code == 413
    assert client.get("/openapi.json").status_code == 404
    monkeypatch.delenv("PATHFINDERS_PUBLIC_MODE")
    app.dependency_overrides.clear()


def test_window_rate_limiter_allows_limit_then_expires_events():
    limiter = WindowRateLimiter()
    assert limiter.allow("session", limit=2, window_seconds=60, now=0)
    assert limiter.allow("session", limit=2, window_seconds=60, now=1)
    assert not limiter.allow("session", limit=2, window_seconds=60, now=2)
    assert limiter.allow("session", limit=2, window_seconds=60, now=61)


def test_public_model_requests_return_429_and_retry_after(tmp_path, monkeypatch):
    import api.main as api_module

    client, _ = _client(tmp_path / "rate-limit.sqlite3", monkeypatch)
    monkeypatch.setenv("PATHFINDERS_PUBLIC_MODE", "1")
    monkeypatch.setenv("PATHFINDERS_ACCOUNT_AUTH", "1")
    monkeypatch.setenv("PATHFINDERS_SESSION_COOKIE_SECURE", "0")
    monkeypatch.setattr(api_module.limiter, "allow", lambda key, **_kwargs: not key.startswith("model:"))
    headers = {"Origin": "https://testserver"}
    assert client.post("/api/auth/register", json={"full_name": "Rate Learner", "email": "rate@example.org",
        "password": "A-strong-password-345"}, headers=headers).status_code == 201
    profile = client.post("/api/profiles", json={"target_career": "AI Engineer", "current_skills": [],
                         "experience_level": "beginner"}, headers=headers).json()
    response = client.post(f"/api/profiles/{profile['profile_id']}/chat", json={"message": "Explain Docker."},
                           headers=headers)
    assert response.status_code == 429
    assert response.headers["retry-after"] == "60"
    app.dependency_overrides.clear()


def test_production_spa_routing_serves_assets_and_keeps_api_docs_separate(tmp_path, monkeypatch):
    import api.main as api_module

    client, _ = _client(tmp_path / "spa.sqlite3", monkeypatch)
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<main>Pathfinders</main>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("window.ready=true", encoding="utf-8")
    monkeypatch.setattr(api_module, "FRONTEND_DIST", dist)
    assert client.get("/roadmap").text == "<main>Pathfinders</main>"
    assert client.get("/assets/app.js").text == "window.ready=true"
    assert client.get("/api/does-not-exist").status_code == 404
    assert client.get("/openapi.json").status_code == 404
    app.dependency_overrides.clear()


def test_public_startup_initializes_database_session_tables_and_empty_rag(tmp_path, monkeypatch):
    import api.main as api_module
    import config
    import rag_config

    data_root = tmp_path / "persistent"
    data_root.mkdir()
    database = data_root / "pathfinders.sqlite3"
    monkeypatch.setenv("PATHFINDERS_PUBLIC_MODE", "1")
    monkeypatch.setenv("PATHFINDERS_ACCOUNT_AUTH", "1")
    monkeypatch.delenv("PATHFINDERS_DEPLOYMENT_SECURITY_APPROVED", raising=False)
    with pytest.raises(RuntimeError, match="dependency security gate"):
        api_module.validate_startup_configuration()
    monkeypatch.setenv("PATHFINDERS_DEPLOYMENT_SECURITY_APPROVED", "1")
    monkeypatch.setenv("PATHFINDERS_SESSION_COOKIE_SECURE", "1")
    monkeypatch.setenv("PATHFINDERS_PERSISTENT_DATA_ROOT", str(data_root))
    monkeypatch.setenv("CAREERPILOT_DB_PATH", str(database))
    monkeypatch.setenv("GEMINI_API_KEY", "test-only-placeholder-key")
    monkeypatch.setattr(config, "CAREERPILOT_DB_PATH", str(database))
    monkeypatch.setattr(rag_config, "VECTOR_DB_PATH", data_root / "vectors.sqlite3")
    store = MemoryStore(database)
    monkeypatch.setattr(api_module, "create_store", lambda: store)

    class EmptyCollection:
        def count(self):
            return 0

    monkeypatch.setattr("rag_store.open_vector_store", lambda: EmptyCollection())
    calls = []
    monkeypatch.setattr("rag_store.index_knowledge", lambda: calls.append("indexed"))
    api_module.validate_startup_configuration()
    assert calls == ["indexed"]
    with pytest.raises(RuntimeError, match="configured Gemini API key"):
        monkeypatch.delenv("GEMINI_API_KEY")
        api_module.validate_startup_configuration()
