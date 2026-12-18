"""Small SQLite store for anonymous profiles, chats, roadmaps, and progress."""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from config import BASE_DIR, SUPPORTED_EXPERIENCE_LEVELS, get_career
from tools import normalize_skill

CAREERS = ("AI Engineer", "Data Scientist", "Data Analyst")
PROGRESS_STATUSES = ("not_started", "in_progress", "completed")


class MemoryErrorBase(Exception):
    """Base class for safe, user-facing memory errors."""


class RecordNotFound(MemoryErrorBase):
    pass


class StorageUnavailable(MemoryErrorBase):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _safe_text(value: str) -> str:
    """Remove common credential forms before visible chat text reaches SQLite."""
    import re
    value = re.sub(r"(?i)(authorization\s*[:=]\s*bearer\s+)\S+", r"\1[REDACTED]", value)
    value = re.sub(r"(?i)((?:api[_-]?key|token|secret)\s*[:=]\s*)\S+", r"\1[REDACTED]", value)
    value = re.sub(r"AIza[0-9A-Za-z_-]{20,}", "[REDACTED]", value)
    return value


class MemoryStore:
    """Persistence boundary. All reads are scoped to the selected profile."""

    SCHEMA_VERSION = 2

    def __init__(self, db_path: str | Path, *, timeout: float = 5.0):
        path = Path(db_path).expanduser()
        self.db_path = path if path.is_absolute() else BASE_DIR / path
        self.timeout = timeout
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @staticmethod
    def _close(db: sqlite3.Connection) -> None:
        """Close a connection explicitly (sqlite's context manager only commits)."""
        db.close()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.db_path, timeout=self.timeout)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.execute(f"PRAGMA busy_timeout = {max(0, int(self.timeout * 1000))}")
        return db

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except sqlite3.Error as exc:
            db.rollback()
            raise StorageUnavailable("Local memory is temporarily unavailable. Close other database users and retry.") from exc
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def initialize(self) -> None:
        """Create/version the schema idempotently; reject databases from the future."""
        db = self._connect()
        try:
            try:
                version = db.execute("PRAGMA user_version").fetchone()[0]
            except sqlite3.Error as exc:
                raise StorageUnavailable("Local memory is temporarily unavailable. Close other database users and retry.") from exc
            if version > self.SCHEMA_VERSION:
                raise StorageUnavailable("This memory database was created by a newer Pathfinders version.")
            if version == self.SCHEMA_VERSION:
                return
            db.execute("BEGIN IMMEDIATE")
            schema = """
                CREATE TABLE IF NOT EXISTS user_profiles (
                    profile_id TEXT PRIMARY KEY,
                    target_career TEXT NOT NULL CHECK(target_career IN ('AI Engineer','Data Scientist','Data Analyst')),
                    current_skills_json TEXT NOT NULL,
                    experience_level TEXT NOT NULL CHECK(experience_level IN ('beginner','intermediate','advanced')),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS conversations (
                    conversation_id TEXT PRIMARY KEY,
                    profile_id TEXT NOT NULL REFERENCES user_profiles(profile_id) ON DELETE CASCADE,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_conversations_profile ON conversations(profile_id, updated_at);
                CREATE TABLE IF NOT EXISTS messages (
                    message_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    conversation_id TEXT NOT NULL REFERENCES conversations(conversation_id) ON DELETE CASCADE,
                    sequence INTEGER NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('user','assistant')),
                    content TEXT NOT NULL CHECK(length(content) > 0),
                    turn_status TEXT NOT NULL CHECK(turn_status IN ('pending','complete','failed')),
                    created_at TEXT NOT NULL,
                    UNIQUE(conversation_id, sequence)
                );
                CREATE INDEX IF NOT EXISTS idx_messages_conversation ON messages(conversation_id, sequence);
                CREATE TABLE IF NOT EXISTS roadmaps (
                    roadmap_id TEXT PRIMARY KEY,
                    profile_id TEXT NOT NULL REFERENCES user_profiles(profile_id) ON DELETE CASCADE,
                    target_career TEXT NOT NULL CHECK(target_career IN ('AI Engineer','Data Scientist','Data Analyst')),
                    experience_level TEXT NOT NULL CHECK(experience_level IN ('beginner','intermediate','advanced')),
                    coverage_percent REAL NOT NULL CHECK(coverage_percent >= 0 AND coverage_percent <= 100),
                    matched_skills_json TEXT NOT NULL,
                    missing_skills_json TEXT NOT NULL,
                    is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_roadmaps_profile ON roadmaps(profile_id, is_active, created_at);
                CREATE TABLE IF NOT EXISTS roadmap_steps (
                    step_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    roadmap_id TEXT NOT NULL REFERENCES roadmaps(roadmap_id) ON DELETE CASCADE,
                    step_number INTEGER NOT NULL CHECK(step_number > 0),
                    skill TEXT NOT NULL,
                    priority TEXT NOT NULL,
                    prerequisites_json TEXT NOT NULL,
                    objective TEXT NOT NULL,
                    practice_activity TEXT NOT NULL,
                    resources_json TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('not_started','in_progress','completed')),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(roadmap_id, step_number), UNIQUE(roadmap_id, skill)
                );
                CREATE TABLE IF NOT EXISTS skill_progress (
                    progress_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    profile_id TEXT NOT NULL REFERENCES user_profiles(profile_id) ON DELETE CASCADE,
                    skill TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('not_started','in_progress','completed')),
                    confirmed_acquired INTEGER NOT NULL DEFAULT 0 CHECK(confirmed_acquired IN (0,1)),
                    updated_at TEXT NOT NULL,
                    UNIQUE(profile_id, skill)
                );
            """
            # executescript implicitly commits any active transaction; execute each DDL
            # statement individually so schema versioning remains atomic.
            for statement in schema.split(";"):
                if statement.strip():
                    db.execute(statement)
            db.execute("""
                CREATE TABLE IF NOT EXISTS workflow_runs (
                    workflow_id TEXT PRIMARY KEY,
                    profile_id TEXT NOT NULL REFERENCES user_profiles(profile_id) ON DELETE CASCADE,
                    workflow_type TEXT NOT NULL CHECK(workflow_type IN ('career_analysis','agent_explanation')),
                    target_career TEXT NOT NULL CHECK(target_career IN ('AI Engineer','Data Scientist','Data Analyst')),
                    profile_fingerprint TEXT NOT NULL,
                    current_state TEXT NOT NULL CHECK(current_state IN (
                        'INITIALIZED','VALIDATING_PROFILE','LOADING_MEMORY','LOADING_CAREER_DATA',
                        'ANALYZING_SKILLS','CALCULATING_COVERAGE','GENERATING_ROADMAP',
                        'RECOMMENDING_RESOURCES','VALIDATING_RESULTS','SAVING_RESULTS',
                        'GENERATING_AGENT_EXPLANATION','RETRY_PENDING','COMPLETED','FAILED','CANCELLED')),
                    run_status TEXT NOT NULL CHECK(run_status IN ('running','retry_pending','failed','completed','cancelled')),
                    context_json TEXT NOT NULL,
                    retry_count INTEGER NOT NULL DEFAULT 0 CHECK(retry_count >= 0),
                    error_type TEXT,
                    error_message TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    completed_at TEXT
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS idx_workflow_runs_profile ON workflow_runs(profile_id, created_at DESC)")
            db.execute("""
                CREATE TABLE IF NOT EXISTS workflow_checkpoints (
                    checkpoint_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workflow_id TEXT NOT NULL REFERENCES workflow_runs(workflow_id) ON DELETE CASCADE,
                    state TEXT NOT NULL CHECK(state IN (
                        'INITIALIZED','VALIDATING_PROFILE','LOADING_MEMORY','LOADING_CAREER_DATA',
                        'ANALYZING_SKILLS','CALCULATING_COVERAGE','GENERATING_ROADMAP',
                        'RECOMMENDING_RESOURCES','VALIDATING_RESULTS','SAVING_RESULTS',
                        'GENERATING_AGENT_EXPLANATION','RETRY_PENDING','COMPLETED','FAILED','CANCELLED')),
                    context_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS idx_workflow_checkpoints_run ON workflow_checkpoints(workflow_id, checkpoint_id)")
            db.execute("""
                CREATE TABLE IF NOT EXISTS workflow_transitions (
                    transition_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workflow_id TEXT NOT NULL REFERENCES workflow_runs(workflow_id) ON DELETE CASCADE,
                    from_state TEXT CHECK(from_state IS NULL OR from_state IN (
                        'INITIALIZED','VALIDATING_PROFILE','LOADING_MEMORY','LOADING_CAREER_DATA',
                        'ANALYZING_SKILLS','CALCULATING_COVERAGE','GENERATING_ROADMAP',
                        'RECOMMENDING_RESOURCES','VALIDATING_RESULTS','SAVING_RESULTS',
                        'GENERATING_AGENT_EXPLANATION','RETRY_PENDING','COMPLETED','FAILED','CANCELLED')),
                    to_state TEXT NOT NULL CHECK(to_state IN (
                        'INITIALIZED','VALIDATING_PROFILE','LOADING_MEMORY','LOADING_CAREER_DATA',
                        'ANALYZING_SKILLS','CALCULATING_COVERAGE','GENERATING_ROADMAP',
                        'RECOMMENDING_RESOURCES','VALIDATING_RESULTS','SAVING_RESULTS',
                        'GENERATING_AGENT_EXPLANATION','RETRY_PENDING','COMPLETED','FAILED','CANCELLED')),
                    event TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS idx_workflow_transitions_run ON workflow_transitions(workflow_id, transition_id)")
            columns = {row["name"] for row in db.execute("PRAGMA table_info(roadmaps)").fetchall()}
            if "workflow_id" not in columns:
                db.execute("ALTER TABLE roadmaps ADD COLUMN workflow_id TEXT REFERENCES workflow_runs(workflow_id) ON DELETE SET NULL")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_roadmaps_workflow ON roadmaps(profile_id, workflow_id) WHERE workflow_id IS NOT NULL")
            db.execute("PRAGMA user_version = 2")
            db.commit()
        except StorageUnavailable as exc:
            db.rollback()
            if isinstance(exc.__cause__, sqlite3.Error):
                raise StorageUnavailable("Local memory is temporarily unavailable. Close other database users and retry.") from exc
            raise
        except sqlite3.Error as exc:
            db.rollback()
            raise StorageUnavailable("Could not initialize the local memory database.") from exc
        finally:
            db.close()

    @staticmethod
    def _profile_row(row: sqlite3.Row) -> dict[str, Any]:
        value = dict(row)
        value["current_skills"] = json.loads(value.pop("current_skills_json"))
        return value

    def create_profile(self, career: str, skills: list[str], experience: str) -> dict[str, Any]:
        career_record = get_career(career) if isinstance(career, str) else None
        level = experience.casefold() if isinstance(experience, str) else ""
        clean_skills = self._clean_skills(skills)
        if career_record is None or career_record["title"] not in CAREERS:
            raise ValueError("Choose AI Engineer, Data Scientist, or Data Analyst.")
        if level not in SUPPORTED_EXPERIENCE_LEVELS:
            raise ValueError("Choose Beginner, Intermediate, or Advanced.")
        profile_id, now = str(uuid.uuid4()), _now()
        with self._transaction() as db:
            db.execute("INSERT INTO user_profiles VALUES(?,?,?,?,?,?)",
                       (profile_id, career_record["title"], _json(clean_skills), level, now, now))
        return self.get_profile(profile_id)

    @staticmethod
    def _clean_skills(skills: list[str]) -> list[str]:
        if not isinstance(skills, list) or not all(isinstance(skill, str) for skill in skills):
            raise ValueError("Skills must be a list of text values.")
        result, seen = [], set()
        for skill in skills:
            normalized = " ".join(_safe_text(skill.strip()).split())
            key = normalize_skill(normalized)
            if normalized and key not in seen:
                result.append(normalized)
                seen.add(key)
        return result

    def get_profile(self, profile_id: str) -> dict[str, Any]:
        db = self._connect()
        try:
            row = db.execute("SELECT * FROM user_profiles WHERE profile_id=?", (profile_id,)).fetchone()
        finally:
            db.close()
        if row is None:
            raise RecordNotFound("That profile was not found.")
        return self._profile_row(row)

    def list_profiles(self) -> list[dict[str, Any]]:
        db = self._connect()
        try:
            rows = db.execute("SELECT * FROM user_profiles ORDER BY created_at, profile_id").fetchall()
        finally:
            db.close()
        return [self._profile_row(row) for row in rows]

    def update_profile(self, profile_id: str, *, career: str | None = None,
                       skills: list[str] | None = None, experience: str | None = None) -> dict[str, Any]:
        profile = self.get_profile(profile_id)
        career_title = profile["target_career"]
        if career is not None:
            found = get_career(career)
            if not found:
                raise ValueError("Choose AI Engineer, Data Scientist, or Data Analyst.")
            career_title = found["title"]
        level = experience.casefold() if experience else profile["experience_level"]
        if level not in SUPPORTED_EXPERIENCE_LEVELS:
            raise ValueError("Choose Beginner, Intermediate, or Advanced.")
        clean_skills = self._clean_skills(skills) if skills is not None else profile["current_skills"]
        with self._transaction() as db:
            cursor = db.execute("UPDATE user_profiles SET target_career=?,current_skills_json=?,experience_level=?,updated_at=? WHERE profile_id=?",
                                (career_title, _json(clean_skills), level, _now(), profile_id))
            if cursor.rowcount != 1:
                raise RecordNotFound("That profile was not found.")
        return self.get_profile(profile_id)

    def delete_profile(self, profile_id: str) -> None:
        with self._transaction() as db:
            cursor = db.execute("DELETE FROM user_profiles WHERE profile_id=?", (profile_id,))
            if cursor.rowcount != 1:
                raise RecordNotFound("That profile was not found.")

    def create_conversation(self, profile_id: str, title: str = "Career chat") -> str:
        conversation_id, now = str(uuid.uuid4()), _now()
        with self._transaction() as db:
            if not db.execute("SELECT 1 FROM user_profiles WHERE profile_id=?", (profile_id,)).fetchone():
                raise RecordNotFound("That profile was not found.")
            db.execute("INSERT INTO conversations VALUES(?,?,?,?,?)", (conversation_id, profile_id, title[:120], now, now))
        return conversation_id

    def latest_conversation(self, profile_id: str) -> str:
        db = self._connect()
        try:
            row = db.execute("SELECT conversation_id FROM conversations WHERE profile_id=? ORDER BY updated_at DESC LIMIT 1", (profile_id,)).fetchone()
        finally:
            db.close()
        return row[0] if row else self.create_conversation(profile_id)

    def add_user_message(self, profile_id: str, conversation_id: str, content: str) -> int:
        if not isinstance(content, str) or not content.strip():
            raise ValueError("Message cannot be empty.")
        content = _safe_text(content.strip())
        with self._transaction() as db:
            if not db.execute("SELECT 1 FROM conversations WHERE conversation_id=? AND profile_id=?",
                              (conversation_id, profile_id)).fetchone():
                raise RecordNotFound("That conversation does not belong to the selected profile.")
            seq = db.execute("SELECT COALESCE(MAX(sequence),0)+1 FROM messages WHERE conversation_id=?", (conversation_id,)).fetchone()[0]
            cur = db.execute("INSERT INTO messages(conversation_id,sequence,role,content,turn_status,created_at) VALUES(?,?, 'user',?,'pending',?)",
                             (conversation_id, seq, content.strip(), _now()))
            db.execute("UPDATE conversations SET updated_at=? WHERE conversation_id=?", (_now(), conversation_id))
            return int(cur.lastrowid)

    def complete_turn(self, profile_id: str, conversation_id: str, user_message_id: int, assistant_text: str) -> None:
        if not isinstance(assistant_text, str) or not assistant_text.strip():
            raise ValueError("Assistant response cannot be empty.")
        assistant_text = _safe_text(assistant_text.strip())
        with self._transaction() as db:
            user = db.execute("SELECT m.sequence FROM messages m JOIN conversations c USING(conversation_id) WHERE m.message_id=? AND c.conversation_id=? AND c.profile_id=? AND m.role='user' AND m.turn_status='pending'",
                              (user_message_id, conversation_id, profile_id)).fetchone()
            if not user:
                raise RecordNotFound("The pending chat turn was not found for this profile.")
            db.execute("UPDATE messages SET turn_status='complete' WHERE message_id=?", (user_message_id,))
            db.execute("INSERT INTO messages(conversation_id,sequence,role,content,turn_status,created_at) VALUES(?,?,'assistant',?,'complete',?)",
                       (conversation_id, user[0] + 1, assistant_text.strip(), _now()))
            db.execute("UPDATE conversations SET updated_at=? WHERE conversation_id=?", (_now(), conversation_id))

    def fail_turn(self, profile_id: str, conversation_id: str, user_message_id: int) -> None:
        with self._transaction() as db:
            db.execute("UPDATE messages SET turn_status='failed' WHERE message_id=? AND role='user' AND turn_status='pending' AND conversation_id IN (SELECT conversation_id FROM conversations WHERE conversation_id=? AND profile_id=?)",
                       (user_message_id, conversation_id, profile_id))

    def get_pending_user_message(self, profile_id: str, conversation_id: str,
                                 user_message_id: int) -> str:
        """Return one profile-scoped pending user message for safe workflow resume."""
        db = self._connect()
        try:
            row = db.execute("""SELECT m.content FROM messages m
                JOIN conversations c USING(conversation_id)
                WHERE m.message_id=? AND m.conversation_id=? AND c.profile_id=?
                  AND m.role='user' AND m.turn_status='pending'""",
                             (user_message_id, conversation_id, profile_id)).fetchone()
        finally:
            db.close()
        if row is None:
            raise RecordNotFound("The pending chat turn was not found for this profile.")
        return str(row["content"])

    def get_history(self, profile_id: str, conversation_id: str, limit: int = 12) -> list[dict[str, str]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
            raise ValueError("History limit must be a non-negative integer.")
        db = self._connect()
        try:
            belongs = db.execute("SELECT 1 FROM conversations WHERE conversation_id=? AND profile_id=?", (conversation_id, profile_id)).fetchone()
            if not belongs:
                raise RecordNotFound("That conversation does not belong to the selected profile.")
            rows = db.execute("SELECT m.role,m.content FROM messages m JOIN conversations c USING(conversation_id) WHERE c.profile_id=? AND c.conversation_id=? AND m.turn_status='complete' ORDER BY m.sequence DESC LIMIT ?",
                              (profile_id, conversation_id, limit * 2)).fetchall()
        finally:
            db.close()
        return [{"role": row["role"], "content": row["content"]} for row in reversed(rows)]

    def save_roadmap(self, profile_id: str, career: str, experience: str, coverage: float,
                     matched: list[str], missing: list[str], roadmap: dict[str, Any], *,
                     workflow_id: str | None = None,
                     expected_profile: dict[str, Any] | None = None) -> str:
        profile = self.get_profile(profile_id)
        if career != profile["target_career"]:
            raise ValueError("Roadmap career must match the selected profile.")
        career_data = get_career(career)
        steps = roadmap.get("steps") if isinstance(roadmap, dict) else None
        if not isinstance(steps, list):
            raise ValueError("Roadmap steps must be a list.")
        roadmap_id, now = str(uuid.uuid4()), _now()
        with self._transaction() as db:
            current_profile = db.execute("SELECT target_career,current_skills_json,experience_level FROM user_profiles WHERE profile_id=?",
                                         (profile_id,)).fetchone()
            if current_profile is None:
                raise RecordNotFound("That profile was not found.")
            if expected_profile is not None and (
                current_profile["target_career"] != expected_profile["target_career"]
                or [normalize_skill(skill) for skill in json.loads(current_profile["current_skills_json"])]
                != [normalize_skill(skill) for skill in expected_profile["current_skills"]]
                or current_profile["experience_level"] != expected_profile["experience_level"]
            ):
                raise ValueError("The profile changed during this workflow. Start a new analysis to use its latest values.")
            if workflow_id:
                existing = db.execute("SELECT roadmap_id FROM roadmaps WHERE profile_id=? AND workflow_id=?",
                                      (profile_id, workflow_id)).fetchone()
                if existing:
                    return str(existing["roadmap_id"])
            progress_by_skill = {row["skill"]: row["status"] for row in db.execute(
                "SELECT skill,status FROM skill_progress WHERE profile_id=?", (profile_id,)).fetchall()}
            progress_by_skill = {skill: status for skill, status in progress_by_skill.items()
                                 if skill in set(missing)}
            progress_by_skill.update({row["skill"]: row["status"] for row in db.execute(
                "SELECT s.skill,s.status FROM roadmap_steps s JOIN roadmaps r USING(roadmap_id) "
                "WHERE r.profile_id=? AND s.status='completed'", (profile_id,)).fetchall()})
            progress_by_skill.update({row["skill"]: row["status"] for row in db.execute(
                "SELECT s.skill,s.status FROM roadmap_steps s JOIN roadmaps r USING(roadmap_id) "
                "WHERE r.profile_id=? AND s.status='in_progress' AND s.skill NOT IN "
                "(SELECT skill FROM roadmap_steps s2 JOIN roadmaps r2 USING(roadmap_id) WHERE r2.profile_id=? AND s2.status='completed')",
                (profile_id, profile_id)).fetchall()})
            progress_by_skill = {skill: status for skill, status in progress_by_skill.items()
                                 if skill in set(missing) or status == "completed"}
            db.execute("UPDATE roadmaps SET is_active=0,updated_at=? WHERE profile_id=? AND is_active=1", (now, profile_id))
            db.execute("""INSERT INTO roadmaps(
                roadmap_id,profile_id,target_career,experience_level,coverage_percent,
                matched_skills_json,missing_skills_json,is_active,created_at,updated_at,workflow_id
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                       (roadmap_id, profile_id, career, experience.casefold(), float(coverage),
                        _json(matched), _json(missing), 1, now, now, workflow_id))
            for index, step in enumerate(steps, 1):
                if not isinstance(step, dict) or not isinstance(step.get("skill"), str):
                    raise ValueError("Every roadmap step needs a skill name.")
                skill = step["skill"]
                status = progress_by_skill.get(skill, "not_started")
                prerequisites = career_data.get("skill_prerequisites", {}).get(skill, [])
                db.execute("INSERT INTO roadmap_steps(roadmap_id,step_number,skill,priority,prerequisites_json,objective,practice_activity,resources_json,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                           (roadmap_id, index, skill, str(step.get("priority", "medium")), _json(prerequisites),
                            str(step.get("objective", "")), str(step.get("practice_activity", "")), _json(step.get("resources", [])), status, now, now))
        return roadmap_id

    def get_roadmap(self, profile_id: str, roadmap_id: str | None = None) -> dict[str, Any] | None:
        db = self._connect()
        try:
            if roadmap_id is None:
                row = db.execute("SELECT * FROM roadmaps WHERE profile_id=? AND is_active=1 ORDER BY created_at DESC LIMIT 1", (profile_id,)).fetchone()
            else:
                row = db.execute("SELECT * FROM roadmaps WHERE profile_id=? AND roadmap_id=?", (profile_id, roadmap_id)).fetchone()
            if row is None:
                return None
            result = dict(row)
            result["matched_skills"] = json.loads(result.pop("matched_skills_json"))
            result["missing_skills"] = json.loads(result.pop("missing_skills_json"))
            steps = db.execute("SELECT * FROM roadmap_steps WHERE roadmap_id=? ORDER BY step_number", (row["roadmap_id"],)).fetchall()
        finally:
            db.close()
        result["steps"] = []
        for step in steps:
            item = dict(step)
            for column, key in (("prerequisites_json", "prerequisites"), ("resources_json", "resources")):
                item[key] = json.loads(item.pop(column))
            result["steps"].append(item)
        return result

    def update_progress(self, profile_id: str, skill: str, status: str, *, confirm_acquired: bool = False) -> None:
        if not isinstance(skill, str) or not skill.strip():
            raise ValueError("Choose a skill from the saved roadmap.")
        if status not in PROGRESS_STATUSES:
            raise ValueError("Choose not_started, in_progress, or completed.")
        if confirm_acquired and status != "completed":
            raise ValueError("A skill can only be confirmed after marking its roadmap step completed.")
        if not isinstance(confirm_acquired, bool):
            raise ValueError("Skill confirmation must be yes or no.")
        skill = skill.strip()
        now = _now()
        with self._transaction() as db:
            row = db.execute("SELECT s.step_id FROM roadmap_steps s JOIN roadmaps r USING(roadmap_id) WHERE r.profile_id=? AND r.is_active=1 AND s.skill=?",
                             (profile_id, skill)).fetchone()
            if not row:
                raise RecordNotFound("That skill is not in the selected profile's active roadmap.")
            db.execute("UPDATE roadmap_steps SET status=?,updated_at=? WHERE step_id=?", (status, now, row[0]))
            db.execute("INSERT INTO skill_progress(profile_id,skill,status,confirmed_acquired,updated_at) VALUES(?,?,?,?,?) ON CONFLICT(profile_id,skill) DO UPDATE SET status=excluded.status,confirmed_acquired=MAX(skill_progress.confirmed_acquired,excluded.confirmed_acquired),updated_at=excluded.updated_at",
                       (profile_id, skill, status, int(confirm_acquired), now))
            if confirm_acquired:
                prof = db.execute("SELECT current_skills_json FROM user_profiles WHERE profile_id=?", (profile_id,)).fetchone()
                if not prof:
                    raise RecordNotFound("That profile was not found.")
                skills = json.loads(prof[0])
                if normalize_skill(skill) not in {normalize_skill(s) for s in skills}:
                    skills.append(skill)
                    db.execute("UPDATE user_profiles SET current_skills_json=?,updated_at=? WHERE profile_id=?", (_json(skills), now, profile_id))

    def progress_summary(self, profile_id: str) -> dict[str, Any]:
        roadmap = self.get_roadmap(profile_id)
        steps = roadmap["steps"] if roadmap else []
        total = len(steps)
        completed = sum(step["status"] == "completed" for step in steps)
        return {"completed": completed, "total": total,
                "percent": round(100 * completed / total, 1) if total else 0.0,
                "steps": steps}

    def list_skill_progress(self, profile_id: str) -> list[dict[str, Any]]:
        """List explicitly recorded learner progress for this profile only."""
        db = self._connect()
        try:
            if not db.execute("SELECT 1 FROM user_profiles WHERE profile_id=?", (profile_id,)).fetchone():
                raise RecordNotFound("That profile was not found.")
            rows = db.execute(
                "SELECT skill,status,confirmed_acquired,updated_at FROM skill_progress "
                "WHERE profile_id=? ORDER BY updated_at DESC, skill COLLATE NOCASE",
                (profile_id,),
            ).fetchall()
        finally:
            db.close()
        return [{**dict(row), "confirmed_acquired": bool(row["confirmed_acquired"])} for row in rows]

    def create_workflow(self, profile_id: str, workflow_id: str, workflow_type: str,
                        target_career: str, profile_fingerprint: str, context: dict[str, Any]) -> None:
        """Atomically create a run, its initial checkpoint, and initial event."""
        now = _now()
        with self._transaction() as db:
            profile = db.execute("SELECT target_career FROM user_profiles WHERE profile_id=?", (profile_id,)).fetchone()
            if not profile:
                raise RecordNotFound("That profile was not found.")
            if profile["target_career"] != target_career:
                raise ValueError("Workflow career must match the selected profile.")
            initial_state = str(context.get("state", ""))
            db.execute("""INSERT INTO workflow_runs(
                workflow_id,profile_id,workflow_type,target_career,profile_fingerprint,
                current_state,run_status,context_json,retry_count,created_at,updated_at
            ) VALUES(?,?,?,?,?,?,'running',?,0,?,?)""",
                       (workflow_id, profile_id, workflow_type, target_career, profile_fingerprint,
                        initial_state, _json(context), now, now))
            db.execute("INSERT INTO workflow_checkpoints(workflow_id,state,context_json,created_at) VALUES(?,?,?,?)",
                       (workflow_id, initial_state, _json(context), now))
            db.execute("INSERT INTO workflow_transitions(workflow_id,from_state,to_state,event,details_json,created_at) VALUES(?,NULL,?,'workflow_created','{}',?)",
                       (workflow_id, initial_state, now))

    def transition_workflow(self, profile_id: str, workflow_id: str, expected_state: str,
                            context: dict[str, Any], *, run_status: str = "running",
                            event: str = "state_transition", details: dict[str, Any] | None = None,
                            retry_count: int | None = None, error_type: str | None = None,
                            error_message: str | None = None) -> None:
        """Compare-and-set a profile-scoped workflow state with a durable checkpoint."""
        new_state = str(context.get("state", ""))
        now = _now()
        terminal_time = now if run_status == "completed" else None
        with self._transaction() as db:
            current = db.execute("SELECT current_state,run_status FROM workflow_runs WHERE profile_id=? AND workflow_id=?",
                                 (profile_id, workflow_id)).fetchone()
            if not current:
                raise RecordNotFound("That workflow was not found for this profile.")
            if current["current_state"] != expected_state:
                raise ValueError("Workflow state changed. Reload its latest checkpoint before continuing.")
            if current["run_status"] in {"completed", "failed", "cancelled"}:
                raise ValueError("A terminal workflow cannot transition to another state.")
            db.execute("""UPDATE workflow_runs SET current_state=?,run_status=?,context_json=?,
                retry_count=COALESCE(?,retry_count),error_type=?,error_message=?,updated_at=?,
                completed_at=COALESCE(?,completed_at) WHERE workflow_id=? AND profile_id=?""",
                       (new_state, run_status, _json(context), retry_count, error_type,
                        error_message, now, terminal_time, workflow_id, profile_id))
            db.execute("INSERT INTO workflow_checkpoints(workflow_id,state,context_json,created_at) VALUES(?,?,?,?)",
                       (workflow_id, new_state, _json(context), now))
            db.execute("INSERT INTO workflow_transitions(workflow_id,from_state,to_state,event,details_json,created_at) VALUES(?,?,?,?,?,?)",
                       (workflow_id, expected_state, new_state, event, _json(details or {}), now))

    def record_workflow_event(self, profile_id: str, workflow_id: str, expected_state: str,
                              context: dict[str, Any], event: str,
                              details: dict[str, Any] | None = None) -> None:
        """Persist an execution event without pretending the state changed."""
        now = _now()
        with self._transaction() as db:
            current = db.execute("SELECT current_state,run_status FROM workflow_runs WHERE profile_id=? AND workflow_id=?",
                                 (profile_id, workflow_id)).fetchone()
            if not current:
                raise RecordNotFound("That workflow was not found for this profile.")
            if current["current_state"] != expected_state or current["run_status"] != "running":
                raise ValueError("Workflow event does not match its current active state.")
            db.execute("UPDATE workflow_runs SET context_json=?,updated_at=? WHERE workflow_id=? AND profile_id=?",
                       (_json(context), now, workflow_id, profile_id))
            db.execute("INSERT INTO workflow_checkpoints(workflow_id,state,context_json,created_at) VALUES(?,?,?,?)",
                       (workflow_id, expected_state, _json(context), now))
            db.execute("INSERT INTO workflow_transitions(workflow_id,from_state,to_state,event,details_json,created_at) VALUES(?,?,?,?,?,?)",
                       (workflow_id, expected_state, expected_state, event, _json(details or {}), now))

    def get_workflow(self, profile_id: str, workflow_id: str) -> dict[str, Any]:
        db = self._connect()
        try:
            row = db.execute("SELECT * FROM workflow_runs WHERE profile_id=? AND workflow_id=?",
                             (profile_id, workflow_id)).fetchone()
        finally:
            db.close()
        if not row:
            raise RecordNotFound("That workflow was not found for this profile.")
        result = dict(row)
        result["context"] = json.loads(result.pop("context_json"))
        return result

    def list_workflows(self, profile_id: str, *, interrupted_only: bool = False) -> list[dict[str, Any]]:
        db = self._connect()
        try:
            query = "SELECT workflow_id,workflow_type,target_career,current_state,run_status,retry_count,error_type,error_message,created_at,updated_at,completed_at FROM workflow_runs WHERE profile_id=?"
            args: tuple[Any, ...] = (profile_id,)
            if interrupted_only:
                query += " AND run_status IN ('running','retry_pending')"
            query += " ORDER BY created_at DESC"
            rows = db.execute(query, args).fetchall()
        finally:
            db.close()
        return [dict(row) for row in rows]

    def list_workflow_transitions(self, profile_id: str, workflow_id: str) -> list[dict[str, Any]]:
        db = self._connect()
        try:
            exists = db.execute("SELECT 1 FROM workflow_runs WHERE profile_id=? AND workflow_id=?",
                                (profile_id, workflow_id)).fetchone()
            if not exists:
                raise RecordNotFound("That workflow was not found for this profile.")
            rows = db.execute("""SELECT t.* FROM workflow_transitions t
                JOIN workflow_runs w USING(workflow_id)
                WHERE w.profile_id=? AND t.workflow_id=? ORDER BY t.transition_id""",
                               (profile_id, workflow_id)).fetchall()
        finally:
            db.close()
        result = []
        for row in rows:
            value = dict(row)
            value["details"] = json.loads(value.pop("details_json"))
            result.append(value)
        return result
