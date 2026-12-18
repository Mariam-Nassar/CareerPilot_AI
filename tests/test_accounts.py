"""Account authentication integration tests against isolated SQLite databases."""

from datetime import datetime, timedelta, timezone
import sqlite3

from fastapi.testclient import TestClient

from api.main import app, get_store
from api.security import SessionStore, WindowRateLimiter
from memory_store import MemoryStore


PASSWORD = "A-long-and-unique-passphrase-927!"


def _account_clients(path, monkeypatch):
    import api.main as api_module
    store = MemoryStore(path)
    app.dependency_overrides[get_store] = lambda: store
    monkeypatch.setattr(api_module, "limiter", WindowRateLimiter())
    monkeypatch.setenv("PATHFINDERS_ACCOUNT_AUTH", "1")
    monkeypatch.setenv("PATHFINDERS_PUBLIC_MODE", "0")
    monkeypatch.setenv("PATHFINDERS_SESSION_COOKIE_SECURE", "0")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    return TestClient(app), store


def _register(client, email="learner@example.org", password=PASSWORD):
    return client.post("/api/auth/register", json={"full_name": "Alex Learner", "email": email,
                                                     "password": password})


def test_registration_duplicate_email_hashing_and_validation(tmp_path, monkeypatch):
    client, store = _account_clients(tmp_path / "accounts.sqlite3", monkeypatch)
    assert client.get("/api/profiles").status_code == 401
    response = _register(client, email=" Learner@Example.org ")
    assert response.status_code == 201
    assert response.json()["account"]["email"] == "learner@example.org"
    assert response.json()["next"] == "onboarding"
    assert client.get("/api/auth/status").json()["authenticated"] is True
    assert SessionStore(store.db_path).resolve_account(client.cookies.get("pathfinders_session"))[1]["email"] == "learner@example.org"
    assert client.patch("/api/auth/account", json={"full_name": "Alex Updated"}).json()["full_name"] == "Alex Updated"
    duplicate = _register(client, email="LEARNER@example.org")
    assert duplicate.status_code == 409
    with sqlite3.connect(store.db_path) as db:
        row = db.execute("SELECT password_hash FROM accounts").fetchone()
    assert row[0].startswith("$argon2id$")
    assert row[0] != PASSWORD
    assert client.post("/api/auth/register", json={"full_name": "No", "email": "bad-email",
        "password": "short"}).status_code == 422
    app.dependency_overrides.clear()


def test_login_session_restore_logout_and_invalidation(tmp_path, monkeypatch):
    first, store = _account_clients(tmp_path / "sessions.sqlite3", monkeypatch)
    assert _register(first).status_code == 201
    assert first.get("/api/auth/account").status_code == 200
    assert first.post("/api/auth/login", json={"email": "learner@example.org", "password": "wrong-password"}).status_code == 401
    second = TestClient(app)
    login = second.post("/api/auth/login", json={"email": "LEARNER@example.org", "password": PASSWORD})
    assert login.status_code == 200 and login.json()["next"] == "onboarding"
    assert second.get("/api/auth/status").json()["authenticated"] is True
    with sqlite3.connect(store.db_path) as db:
        session = db.execute("SELECT session_id FROM account_sessions ORDER BY created_at DESC LIMIT 1").fetchone()[0]
        db.execute("UPDATE account_sessions SET expires_at=? WHERE session_id=?",
                   ((datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat(), session))
    assert second.get("/api/auth/status").json()["authenticated"] is False
    assert second.get("/api/profiles").status_code == 401
    assert first.post("/api/auth/logout").status_code == 204
    assert first.get("/api/auth/account").status_code == 401
    app.dependency_overrides.clear()


def test_returning_account_resumes_its_saved_dashboard(tmp_path, monkeypatch):
    first, _ = _account_clients(tmp_path / "resume.sqlite3", monkeypatch)
    assert _register(first).status_code == 201
    profile = first.post("/api/profiles", json={"target_career": "Data Scientist", "current_skills": ["Python"],
                          "experience_level": "beginner"}).json()
    assert first.post("/api/auth/logout").status_code == 204
    returning = TestClient(app)
    login = returning.post("/api/auth/login", json={"email": "learner@example.org", "password": PASSWORD})
    assert login.status_code == 200 and login.json()["next"] == "dashboard"
    assert returning.get("/api/profiles").json()[0]["profile_id"] == profile["profile_id"]
    assert returning.get(f"/api/profiles/{profile['profile_id']}/dashboard").status_code == 200
    app.dependency_overrides.clear()


def test_profiles_and_all_scoped_data_are_isolated_by_account(tmp_path, monkeypatch):
    first, store = _account_clients(tmp_path / "isolation.sqlite3", monkeypatch)
    legacy_profile = store.create_profile("Data Scientist", ["Python"], "beginner")
    assert _register(first, email="one@example.org").status_code == 201
    assert first.get("/api/profiles").json() == []  # Migration never claims old local profiles.
    profile = first.post("/api/profiles", json={"target_career": "AI Engineer", "current_skills": ["Python"],
                          "experience_level": "beginner"}).json()
    first_profile_id = profile["profile_id"]
    first_id = first.get("/api/auth/account").json()["account_id"]
    second = TestClient(app)
    assert _register(second, email="two@example.org").status_code == 201
    second_profile = second.post("/api/profiles", json={"target_career": "Data Analyst", "current_skills": [],
                                 "experience_level": "beginner"}).json()
    assert second.get("/api/profiles").json()[0]["profile_id"] == second_profile["profile_id"]
    assert second.get(f"/api/profiles/{first_profile_id}").status_code == 404
    assert second.get(f"/api/profiles/{first_profile_id}/chat/history").status_code == 404
    assert second.get(f"/api/profiles/{first_profile_id}/roadmap").status_code == 404
    assert second.get(f"/api/profiles/{first_profile_id}/workflows").status_code == 404
    assert first.get("/api/profiles").json()[0]["profile_id"] == first_profile_id
    assert not store._connect().execute("SELECT 1 FROM account_profiles WHERE profile_id=? AND account_id=?",
                                        (legacy_profile["profile_id"], first_id)).fetchone()
    app.dependency_overrides.clear()


def test_password_change_rotates_sessions_and_profile_data_migration_is_additive(tmp_path, monkeypatch):
    client, store = _account_clients(tmp_path / "migration.sqlite3", monkeypatch)
    old_profile = store.create_profile("Data Analyst", ["Excel"], "beginner")
    old_schema_version = store._connect().execute("PRAGMA user_version").fetchone()[0]
    assert _register(client).status_code == 201
    other_session = TestClient(app)
    assert other_session.post("/api/auth/login", json={"email": "learner@example.org", "password": PASSWORD}).status_code == 200
    changed = client.post("/api/auth/password", json={"current_password": PASSWORD,
        "new_password": "Another-long-passphrase-581!"})
    assert changed.status_code == 204
    assert client.get("/api/auth/status").json()["authenticated"] is True
    assert other_session.get("/api/auth/status").json()["authenticated"] is False
    assert other_session.post("/api/auth/login", json={"email": "learner@example.org", "password": PASSWORD}).status_code == 401
    assert other_session.post("/api/auth/login", json={"email": "learner@example.org",
        "password": "Another-long-passphrase-581!"}).status_code == 200
    assert client.post("/api/auth/password", json={"current_password": "wrong",
        "new_password": "Third-long-passphrase-481!"}).status_code == 400
    with sqlite3.connect(store.db_path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == old_schema_version
        assert db.execute("SELECT schema_version FROM pathfinders_auth_meta WHERE id=1").fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM user_profiles WHERE profile_id=?",
                          (old_profile["profile_id"],)).fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM account_profiles WHERE profile_id=?",
                          (old_profile["profile_id"],)).fetchone()[0] == 0
    app.dependency_overrides.clear()


def test_auth_rate_limits_registration(tmp_path, monkeypatch):
    import api.main as api_module
    client, _ = _account_clients(tmp_path / "ratelimit.sqlite3", monkeypatch)
    monkeypatch.setattr(api_module.limiter, "allow", lambda _key, **_kwargs: False)
    assert _register(client).status_code == 429
    app.dependency_overrides.clear()
