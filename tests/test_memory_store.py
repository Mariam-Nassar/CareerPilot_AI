"""SQLite persistence tests use isolated temporary databases."""

import sqlite3
import subprocess
import sys
import asyncio
from types import SimpleNamespace

import pytest

from memory_store import MemoryStore, RecordNotFound, StorageUnavailable
from tools import analyze_skills, calculate_match, generate_roadmap
from config import get_career


@pytest.fixture
def store(tmp_path):
    return MemoryStore(tmp_path / "memory.sqlite3")


def _profile(store, career="AI Engineer", skills=None):
    return store.create_profile(career, skills or [], "Beginner")


def _save_ai_roadmap(store, profile):
    career = get_career(profile["target_career"])
    result = analyze_skills(profile["current_skills"], career["required_skills"])
    coverage = calculate_match(result["matched_skills"], result["total_required_skills"])
    roadmap = generate_roadmap(result["missing_skills"], profile["experience_level"],
                               career["skill_priorities"], career["skill_prerequisites"])
    return store.save_roadmap(profile["profile_id"], career["title"], profile["experience_level"],
                              coverage["match_percentage"], result["matched_skills"],
                              result["missing_skills"], roadmap)


def test_schema_version_constraints_and_idempotent_initialization(tmp_path):
    path = tmp_path / "schema.sqlite3"
    store = MemoryStore(path)
    store.initialize()
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 1
        assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 0  # per-connection setting
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("INSERT INTO user_profiles VALUES('x','Unknown','[]','beginner','a','a')")


def test_profile_validation_isolation_update_and_cascade_delete(store):
    first = _profile(store, skills=[" Python ", "python", "Git"])
    second = _profile(store, "Data Analyst", ["Excel"])
    assert first["current_skills"] == ["Python", "Git"]
    conversation = store.create_conversation(first["profile_id"])
    store.add_user_message(first["profile_id"], conversation, "hello")
    assert store.get_history(first["profile_id"], conversation) == []
    with pytest.raises(RecordNotFound):
        store.get_history(second["profile_id"], conversation)
    updated = store.update_profile(first["profile_id"], skills=["SQL"], experience="Intermediate")
    assert updated["current_skills"] == ["SQL"]
    store.delete_profile(first["profile_id"])
    assert len(store.list_profiles()) == 1
    with sqlite3.connect(store.db_path) as db:
        assert db.execute("SELECT COUNT(*) FROM conversations").fetchone()[0] == 0


def test_complete_chat_turn_restart_and_history_limit(store, tmp_path):
    profile = _profile(store)
    conversation = store.create_conversation(profile["profile_id"])
    for index in range(3):
        message_id = store.add_user_message(profile["profile_id"], conversation, f"question {index}")
        store.complete_turn(profile["profile_id"], conversation, message_id, f"answer {index}")
    assert store.get_history(profile["profile_id"], conversation, limit=2) == [
        {"role": "user", "content": "question 1"}, {"role": "assistant", "content": "answer 1"},
        {"role": "user", "content": "question 2"}, {"role": "assistant", "content": "answer 2"},
    ]
    script = ("from memory_store import MemoryStore; import sys; "
              "s=MemoryStore(sys.argv[1]); print(s.get_history(sys.argv[2],sys.argv[3],2))")
    result = subprocess.run([sys.executable, "-c", script, str(store.db_path), profile["profile_id"], conversation],
                            check=True, capture_output=True, text=True)
    assert "answer 2" in result.stdout
    assert "function_call" not in result.stdout


def test_failed_turn_not_restored_and_invalid_history_limit(store):
    profile = _profile(store)
    conversation = store.create_conversation(profile["profile_id"])
    pending = store.add_user_message(profile["profile_id"], conversation, "interrupted")
    store.fail_turn(profile["profile_id"], conversation, pending)
    assert store.get_history(profile["profile_id"], conversation) == []
    with pytest.raises(ValueError):
        store.get_history(profile["profile_id"], conversation, -1)


def test_chat_storage_redacts_common_credentials(store):
    profile = _profile(store)
    conversation = store.create_conversation(profile["profile_id"])
    message_id = store.add_user_message(profile["profile_id"], conversation,
                                        "Authorization: Bearer abc-secret api_key=hidden")
    store.complete_turn(profile["profile_id"], conversation, message_id, "AIza0123456789012345678901234567890")
    transcript = store.get_history(profile["profile_id"], conversation)
    assert "abc-secret" not in str(transcript)
    assert "hidden" not in str(transcript)
    assert "AIza" not in str(transcript)


def test_chat_integration_restores_text_memory_without_sdk_tool_items(store, monkeypatch):
    import main
    profile = _profile(store, skills=["Python"])
    conversation = store.create_conversation(profile["profile_id"])
    prior = store.add_user_message(profile["profile_id"], conversation, "How is Git used?")
    store.complete_turn(profile["profile_id"], conversation, prior,
                        "The saved answer mentions version control.")
    observed = {}

    class FakeRunner:
        @staticmethod
        async def run(agent, prompt, **kwargs):
            observed["prompt"] = prompt
            observed["kwargs"] = kwargs
            return SimpleNamespace(final_output="Git records code changes.")

    monkeypatch.setattr(main, "CAREERPILOT_HISTORY_LIMIT", 4)
    answer = asyncio.run(main._chat_turn(store, profile, conversation, object(), FakeRunner, None,
                                        "How do I start with Git?"))
    assert answer == "Git records code changes."
    assert "The saved answer mentions version control." in observed["prompt"]
    assert "Stored profile (memory)" in observed["prompt"]
    assert "Stored roadmap progress (memory)" in observed["prompt"]
    assert not isinstance(observed["prompt"], list)
    history = store.get_history(profile["profile_id"], conversation)
    assert history[-1] == {"role": "assistant", "content": answer}
    assert "function_call" not in str(history)


def test_next_skill_routing_answers_from_saved_roadmap_and_progress(store):
    import main

    profile = _profile(store, skills=["Python"])
    roadmap = {"steps": [
        {"step": 1, "skill": "Git", "priority": "medium", "objective": "Track changes safely.",
         "practice_activity": "Commit a small project.", "resources": []},
        {"step": 2, "skill": "Docker", "priority": "medium", "objective": "Package an application.",
         "practice_activity": "Containerize a small app.", "resources": [
             {"title": "Docker Get Started", "url": "https://docs.docker.com/get-started/"}]},
    ]}
    store.save_roadmap(profile["profile_id"], "AI Engineer", "beginner", 12.5,
                       ["Python"], ["Git", "Docker"], roadmap)
    store.update_progress(profile["profile_id"], "Git", "completed")

    prompt = "What should I learn next based on my current progress?"
    answer = main._memory_chat_answer(store, profile, prompt)
    assert answer is not None
    assert "Recommended next skill: Docker" in answer
    assert "roadmap steps: Git" in answer
    assert "Current skills on your profile: Python" in answer
    assert "Completed roadmap steps: Git" in answer
    assert "Docker Get Started — https://docs.docker.com/get-started/" in answer
    assert main._memory_chat_answer(store, profile, "What is my progress percentage?").startswith("Saved progress:")
    assert main._memory_chat_answer(store, profile, "Can you explain the best way to learn Docker?") is None
    assert main._memory_chat_answer(
        store, profile, "What should I learn next, and explain how Git helps real-world collaboration?"
    ) is None  # broader knowledge questions stay with the Gemini/RAG agent


def test_next_skill_route_handles_absent_and_fully_completed_roadmaps(store):
    import main

    profile = _profile(store)
    assert "no saved roadmap" in main._memory_chat_answer(store, profile, "What skill should I learn next?").lower()
    empty = {"steps": []}
    store.save_roadmap(profile["profile_id"], "AI Engineer", "beginner", 100.0,
                       ["Python", "Git"], [], empty)
    assert "no incomplete learning steps" in main._memory_chat_answer(store, profile, "What skill should I learn next?").lower()
    _save_ai_roadmap(store, profile)
    roadmap = store.get_roadmap(profile["profile_id"])
    for step in roadmap["steps"]:
        store.update_progress(profile["profile_id"], step["skill"], "completed")
    answer = main._memory_chat_answer(store, profile, "What should I study next?")
    assert "completed all 8 steps" in answer
    assert "current skills are none recorded" in answer


def test_chat_history_restart_and_profile_isolation(store, tmp_path):
    first = _profile(store, skills=["Python"])
    second = _profile(store, "Data Scientist", ["SQL"])
    conversation = store.create_conversation(first["profile_id"])
    user_id = store.add_user_message(first["profile_id"], conversation, "My private learning note")
    store.complete_turn(first["profile_id"], conversation, user_id, "Saved response")
    script = ("from memory_store import MemoryStore; import sys; s=MemoryStore(sys.argv[1]); "
              "print(s.get_history(sys.argv[2],sys.argv[3]))")
    restarted = subprocess.run([sys.executable, "-c", script, str(store.db_path), first["profile_id"], conversation],
                               check=True, capture_output=True, text=True)
    assert "My private learning note" in restarted.stdout
    assert "Saved response" in restarted.stdout
    with pytest.raises(RecordNotFound):
        store.get_history(second["profile_id"], conversation)


def test_saved_roadmap_and_completed_progress_survive_process_restart(store):
    import json

    profile = _profile(store, skills=["Python"])
    roadmap = {"steps": [
        {"step": 1, "skill": "Git", "priority": "medium", "objective": "Track changes.",
         "practice_activity": "Commit a project.", "resources": []},
        {"step": 2, "skill": "Docker", "priority": "medium", "objective": "Package software.",
         "practice_activity": "Build an image.", "resources": []},
    ]}
    store.save_roadmap(profile["profile_id"], "AI Engineer", "beginner", 12.5,
                       ["Python"], ["Git", "Docker"], roadmap)
    store.update_progress(profile["profile_id"], "Git", "completed")

    script = (
        "import json,sys; from memory_store import MemoryStore; "
        "s=MemoryStore(sys.argv[1]); p=s.get_profile(sys.argv[2]); r=s.get_roadmap(sys.argv[2]); "
        "print(json.dumps({'career':p['target_career'],'skills':p['current_skills'],"
        "'steps':[(x['skill'],x['status']) for x in r['steps']],"
        "'progress':s.progress_summary(sys.argv[2])['percent']}))"
    )
    restarted = subprocess.run([sys.executable, "-c", script, str(store.db_path), profile["profile_id"]],
                               check=True, capture_output=True, text=True)
    state = json.loads(restarted.stdout.strip().splitlines()[-1])
    assert state["career"] == "AI Engineer"
    assert state["skills"] == ["Python"]
    assert state["steps"] == [["Git", "completed"], ["Docker", "not_started"]]
    assert state["progress"] == 50.0


def test_structured_roadmap_progress_skill_confirmation_and_refresh(store):
    profile = _profile(store)
    _save_ai_roadmap(store, profile)
    roadmap = store.get_roadmap(profile["profile_id"])
    assert roadmap and len(roadmap["steps"]) == 8
    first = roadmap["steps"][0]
    store.update_progress(profile["profile_id"], first["skill"], "in_progress")
    assert store.progress_summary(profile["profile_id"])["percent"] == 0
    store.update_progress(profile["profile_id"], first["skill"], "completed")
    assert store.progress_summary(profile["profile_id"])["percent"] == 12.5
    assert store.get_profile(profile["profile_id"])["current_skills"] == []
    store.update_progress(profile["profile_id"], first["skill"], "completed", confirm_acquired=True)
    assert first["skill"] in store.get_profile(profile["profile_id"])["current_skills"]
    remaining_skill = roadmap["steps"][1]["skill"]
    store.update_progress(profile["profile_id"], remaining_skill, "in_progress")
    _save_ai_roadmap(store, store.get_profile(profile["profile_id"]))
    refreshed = store.get_roadmap(profile["profile_id"])
    assert any(step["skill"] == remaining_skill and step["status"] == "in_progress" for step in refreshed["steps"])
    assert refreshed["coverage_percent"] == 12.5


def test_invalid_progress_missing_roadmap_and_locked_database(tmp_path, store):
    profile = _profile(store)
    with pytest.raises(RecordNotFound):
        store.update_progress(profile["profile_id"], "Python", "completed")
    with pytest.raises(ValueError):
        store.update_progress(profile["profile_id"], "Python", "done")
    store.timeout = 0.01
    lock = sqlite3.connect(store.db_path, timeout=0.01)
    lock.execute("BEGIN EXCLUSIVE")
    with pytest.raises(StorageUnavailable):
        store.create_conversation(profile["profile_id"])
    lock.rollback()
    lock.close()


def test_transaction_rollback_does_not_save_partial_roadmap(store, monkeypatch):
    profile = _profile(store)
    roadmap_id = _save_ai_roadmap(store, profile)
    before = store.get_roadmap(profile["profile_id"])
    bad = {"steps": [{"skill": "Python"}, {"invalid": True}]}
    with pytest.raises(ValueError):
        store.save_roadmap(profile["profile_id"], "AI Engineer", "beginner", 0, [], [], bad)
    after = store.get_roadmap(profile["profile_id"])
    assert after["roadmap_id"] == roadmap_id == before["roadmap_id"]

