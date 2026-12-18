"""Account sessions and bounded request-rate controls."""

from __future__ import annotations

import hashlib
import os
import secrets
import sqlite3
import threading
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError


SESSION_COOKIE = "pathfinders_session"
SESSION_SECONDS = 7 * 24 * 60 * 60
_password_hasher = PasswordHasher()
_DUMMY_PASSWORD_HASH = _password_hasher.hash(secrets.token_urlsafe(32))


def public_mode() -> bool:
    return os.getenv("PATHFINDERS_PUBLIC_MODE", "").strip().casefold() in {"1", "true", "yes"}


def account_auth_enabled() -> bool:
    """Require real accounts by default; allow explicit local legacy mode for migration."""
    value = os.getenv("PATHFINDERS_ACCOUNT_AUTH")
    return True if value is None else value.strip().casefold() in {"1", "true", "yes"}


def validate_public_configuration() -> None:
    if not public_mode():
        return
    if os.getenv("PATHFINDERS_DEPLOYMENT_SECURITY_APPROVED", "").strip().casefold() not in {"1", "true", "yes"}:
        raise RuntimeError("Public deployment is disabled until the dependency security gate is approved.")
    if not account_auth_enabled():
        raise RuntimeError("Public mode requires account authentication to be enabled.")
    if os.getenv("PATHFINDERS_SESSION_COOKIE_SECURE", "").casefold() not in {"1", "true", "yes"}:
        raise RuntimeError("Public account mode requires secure HTTPS session cookies.")
    from config import CAREERPILOT_DB_PATH
    if CAREERPILOT_DB_PATH == "data/careerpilot_memory.sqlite3":
        raise RuntimeError("Public demo mode requires a separate deployment database path.")


class SessionStore:
    def __init__(self, db_path: str | Path):
        self.db_path = str(db_path)
        with sqlite3.connect(self.db_path, timeout=5) as db:
            db.execute("PRAGMA foreign_keys=ON")
            # Additive migration: existing profiles remain unassigned. Account ownership is
            # recorded only for profiles created after a user explicitly signs in.
            db.execute("""CREATE TABLE IF NOT EXISTS accounts (
                account_id TEXT PRIMARY KEY,
                full_name TEXT NOT NULL CHECK(length(full_name) BETWEEN 1 AND 100),
                email TEXT NOT NULL COLLATE NOCASE UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS account_sessions (
                session_id TEXT PRIMARY KEY,
                account_id TEXT NOT NULL REFERENCES accounts(account_id) ON DELETE CASCADE,
                token_hash TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL
            )""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_account_sessions_account ON account_sessions(account_id)")
            db.execute("""CREATE TABLE IF NOT EXISTS account_profiles (
                profile_id TEXT PRIMARY KEY REFERENCES user_profiles(profile_id) ON DELETE CASCADE,
                account_id TEXT NOT NULL REFERENCES accounts(account_id) ON DELETE CASCADE,
                created_at TEXT NOT NULL
            )""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_account_profiles_owner ON account_profiles(account_id)")
            db.execute("CREATE TABLE IF NOT EXISTS pathfinders_auth_meta (id INTEGER PRIMARY KEY CHECK(id=1), schema_version INTEGER NOT NULL)")
            db.execute("INSERT OR IGNORE INTO pathfinders_auth_meta(id, schema_version) VALUES(1,1)")

    @staticmethod
    def token_digest(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    @staticmethod
    def _account(row: sqlite3.Row | tuple | None) -> dict | None:
        if row is None:
            return None
        return {"account_id": row[0], "full_name": row[1], "email": row[2]}

    def register(self, full_name: str, email: str, password: str) -> dict:
        from datetime import datetime, timezone
        account_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        hashed = _password_hasher.hash(password)
        try:
            with sqlite3.connect(self.db_path, timeout=5) as db:
                db.execute("INSERT INTO accounts VALUES(?,?,?,?,?,?)", (
                    account_id, full_name.strip(), email.strip().casefold(), hashed, now, now))
        except sqlite3.IntegrityError as exc:
            if "email" in str(exc).casefold() or "unique" in str(exc).casefold():
                raise ValueError("An account with this email already exists.") from exc
            raise
        return {"account_id": account_id, "full_name": full_name.strip(), "email": email.strip().casefold()}

    def authenticate(self, email: str, password: str) -> dict | None:
        with sqlite3.connect(self.db_path, timeout=5) as db:
            row = db.execute("SELECT account_id, full_name, email, password_hash FROM accounts WHERE email=? COLLATE NOCASE",
                             (email.strip().casefold(),)).fetchone()
        if not row:
            try:
                _password_hasher.verify(_DUMMY_PASSWORD_HASH, password)
            except (VerifyMismatchError, VerificationError, InvalidHashError):
                pass
            return None
        try:
            valid = _password_hasher.verify(row[3], password)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return None
        if not valid:
            return None
        if _password_hasher.check_needs_rehash(row[3]):
            with sqlite3.connect(self.db_path, timeout=5) as db:
                db.execute("UPDATE accounts SET password_hash=?, updated_at=? WHERE account_id=?",
                           (_password_hasher.hash(password), datetime.now(timezone.utc).isoformat(), row[0]))
        return self._account(row[:3])

    def create_account_session(self, account_id: str) -> tuple[str, str]:
        session_id, token = str(uuid.uuid4()), secrets.token_urlsafe(32)
        now = datetime.now(timezone.utc)
        with sqlite3.connect(self.db_path, timeout=5) as db:
            db.execute("INSERT INTO account_sessions VALUES(?,?,?,?,?)", (
                session_id, account_id, self.token_digest(token), now.isoformat(),
                (now + timedelta(seconds=SESSION_SECONDS)).isoformat()))
        return session_id, token

    def resolve_account(self, token: str | None) -> tuple[str, dict] | None:
        if not token or len(token) > 128:
            return None
        with sqlite3.connect(self.db_path, timeout=5) as db:
            row = db.execute("""SELECT s.session_id, s.expires_at, a.account_id, a.full_name, a.email
                FROM account_sessions s JOIN accounts a ON a.account_id=s.account_id WHERE s.token_hash=?""",
                              (self.token_digest(token),)).fetchone()
            if not row:
                return None
            try:
                if datetime.fromisoformat(row[1]) <= datetime.now(timezone.utc):
                    db.execute("DELETE FROM account_sessions WHERE session_id=?", (row[0],))
                    return None
            except ValueError:
                db.execute("DELETE FROM account_sessions WHERE session_id=?", (row[0],))
                return None
        return row[2], {"account_id": row[2], "full_name": row[3], "email": row[4]}

    def update_account(self, account_id: str, *, full_name: str | None = None,
                       current_password: str | None = None, new_password: str | None = None) -> dict:
        with sqlite3.connect(self.db_path, timeout=5) as db:
            row = db.execute("SELECT full_name, email, password_hash FROM accounts WHERE account_id=?",
                             (account_id,)).fetchone()
            if not row:
                raise ValueError("The account is no longer available.")
            if new_password is not None:
                try:
                    valid = _password_hasher.verify(row[2], current_password or "")
                except (VerifyMismatchError, VerificationError, InvalidHashError):
                    valid = False
                if not valid:
                    raise PermissionError("The current password is incorrect.")
                db.execute("UPDATE accounts SET password_hash=?, updated_at=? WHERE account_id=?",
                           (_password_hasher.hash(new_password), datetime.now(timezone.utc).isoformat(), account_id))
            if full_name is not None:
                db.execute("UPDATE accounts SET full_name=?, updated_at=? WHERE account_id=?",
                           (full_name.strip(), datetime.now(timezone.utc).isoformat(), account_id))
            result = db.execute("SELECT account_id, full_name, email FROM accounts WHERE account_id=?",
                                (account_id,)).fetchone()
        return self._account(result)

    def attach_account_profile(self, profile_id: str, account_id: str) -> None:
        with sqlite3.connect(self.db_path, timeout=5) as db:
            db.execute("INSERT INTO account_profiles VALUES(?,?,?)", (
                profile_id, account_id, datetime.now(timezone.utc).isoformat()))

    def account_owns(self, profile_id: str, account_id: str | None) -> bool:
        if not account_id:
            return False
        with sqlite3.connect(self.db_path, timeout=5) as db:
            return db.execute("SELECT 1 FROM account_profiles WHERE profile_id=? AND account_id=?",
                              (profile_id, account_id)).fetchone() is not None

    def list_account_profiles(self, account_id: str) -> set[str]:
        with sqlite3.connect(self.db_path, timeout=5) as db:
            return {row[0] for row in db.execute(
                "SELECT profile_id FROM account_profiles WHERE account_id=?", (account_id,)).fetchall()}

    def revoke_account_session(self, session_id: str) -> None:
        with sqlite3.connect(self.db_path, timeout=5) as db:
            db.execute("DELETE FROM account_sessions WHERE session_id=?", (session_id,))

    def revoke_all_account_sessions(self, account_id: str) -> None:
        with sqlite3.connect(self.db_path, timeout=5) as db:
            db.execute("DELETE FROM account_sessions WHERE account_id=?", (account_id,))


class WindowRateLimiter:
    """Small single-process sliding-window limiter; use one API worker with SQLite disk storage."""

    def __init__(self):
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, *, limit: int, window_seconds: int, now: float) -> bool:
        with self._lock:
            events = self._events[key]
            while events and events[0] <= now - window_seconds:
                events.popleft()
            if len(events) >= limit:
                return False
            events.append(now)
            return True


