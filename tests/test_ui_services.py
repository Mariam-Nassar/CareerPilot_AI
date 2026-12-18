"""UI-facing integration services use isolated SQLite databases."""

from __future__ import annotations

import pytest

from memory_store import MemoryStore, RecordNotFound
from ui.services import (all_resources, create_profile, dashboard_data,
                         profile_analysis, roadmap_matches_profile, safe_error,
                         send_chat_message)
from ui.session import initialize_session, switch_profile
from ui.session import accept_chat_submission, clear_chat_submission
from workflow import WorkflowService


@pytest.fixture
def store(tmp_path):
    return MemoryStore(tmp_path / "ui.sqlite3")


def make_profile(store, career="AI Engineer", skills=None, level="Intermediate"):
    return store.create_profile(career, skills or [], level)


@pytest.mark.parametrize(
    "career,skills,level,coverage,missing",
    [
        ("AI Engineer", ["Python", "SQL"], "Intermediate", 12.5, 7),
        ("Data Scientist", ["Python", "Pandas", "SQL"], "Beginner", 42.9, 4),
        ("Data Analyst", ["Excel", "SQL", "Power BI"], "Advanced", 42.9, 4),
    ],
)
def test_profile_analysis_uses_shared_deterministic_tools(store, career, skills, level, coverage, missing):
    profile = make_profile(store, career, skills, level)
    result = profile_analysis(profile)
    assert result["coverage"]["match_percentage"] == coverage
    assert len(result["analysis"]["missing_skills"]) == missing


def test_profile_creation_normalizes_whitespace_and_duplicates(store):
    profile = create_profile(store, "AI Engineer", "Python, python; SQL\n SQL ", "Beginner")
    assert profile["current_skills"] == ["Python", "SQL"]


def test_dashboard_data_is_profile_scoped_and_uses_saved_roadmap_metrics(store):
    first = make_profile(store, skills=["Python"])
    second = make_profile(store, "Data Analyst", ["Excel"])
    result = WorkflowService(store, backoff_seconds=0).start_analysis(first["profile_id"])
    first_data = dashboard_data(store, first)
    second_data = dashboard_data(store, second)
    assert first_data["latest_workflow"]["workflow_id"] == result.context.workflow_id
    assert first_data["roadmap_current"] is True
    assert first_data["progress"]["total"] == len(result.context.roadmap["steps"])
    assert second_data["roadmap"] is None
    assert second_data["latest_workflow"] is None
    with pytest.raises(RecordNotFound):
        store.get_workflow(second["profile_id"], result.context.workflow_id)


def test_confirmed_skill_survives_active_roadmap_refresh_as_history(store):
    profile = make_profile(store, skills=["Python"])
    service = WorkflowService(store, backoff_seconds=0)
    first = service.start_analysis(profile["profile_id"])
    store.update_progress(profile["profile_id"], "Git", "completed", confirm_acquired=True)
    updated_profile = store.get_profile(profile["profile_id"])
    assert "Git" in updated_profile["current_skills"]
    second = service.start_analysis(profile["profile_id"])
    active = store.get_roadmap(profile["profile_id"])
    assert first.context.roadmap_id != second.context.roadmap_id
    assert "Git" not in active["missing_skills"]
    assert "Git" not in {step["skill"] for step in active["steps"]}
    progress = store.list_skill_progress(profile["profile_id"])
    git = next(item for item in progress if item["skill"] == "Git")
    assert git["confirmed_acquired"] is True
    assert git["status"] == "completed"


def test_resources_are_catalog_only_and_roadmap_filter_data_is_real(store):
    profile = make_profile(store, "Data Analyst", ["Excel"])
    WorkflowService(store, backoff_seconds=0).start_analysis(profile["profile_id"])
    resources = all_resources(store, profile["profile_id"], profile["target_career"])
    assert resources
    cleaning = next(item for item in resources if item["skill"] == "Data Cleaning")
    assert cleaning["roadmap_status"] == "not_started"
    assert cleaning["provider"] == "Kaggle Learn"
    assert cleaning["url"] == "https://www.kaggle.com/learn/data-cleaning"
    assert all("rating" not in item and "price" not in item for item in resources)


def test_offline_progress_chat_persists_without_calling_gemini(store, monkeypatch):
    import ui.services as services

    profile = make_profile(store)
    monkeypatch.setattr(services, "api_key_status", lambda: "missing")
    answer, used_model = send_chat_message(store, profile, "Show my progress")
    assert "Saved progress" in answer
    assert used_model is False
    conversation_id, history = services.chat_history(store, profile["profile_id"])
    assert conversation_id
    assert history == [{"role": "user", "content": "Show my progress"},
                       {"role": "assistant", "content": answer}]


def test_missing_api_key_blocks_only_model_chat(store, monkeypatch):
    import ui.services as services

    profile = make_profile(store)
    monkeypatch.setattr(services, "api_key_status", lambda: "missing")
    with pytest.raises(RuntimeError, match="not configured"):
        send_chat_message(store, profile, "Explain how Machine Learning works")


def test_explicit_single_agent_fallback_persists_completed_chat(store, monkeypatch):
    import ui.services as services

    profile = make_profile(store)
    monkeypatch.setattr(services, "api_key_status", lambda: "configured")
    monkeypatch.setenv("CAREERPILOT_AGENT_MODE", "single_agent")

    async def single_agent(store_arg, profile_arg, conversation_id, prompt):
        from main import _chat_turn

        class FakeRunner:
            @staticmethod
            async def run(*_args, **_kwargs):
                return type("Result", (), {"final_output": "Fallback response."})()

        return await _chat_turn(store_arg, profile_arg, conversation_id, object(),
                                FakeRunner, None, prompt)

    monkeypatch.setattr(services, "_single_agent_chat_turn", single_agent)
    answer, used_model = services.send_chat_message(store, profile, "Explain how Docker helps deployment")
    assert answer == "Fallback response."
    assert used_model is True
    assert services.chat_history(store, profile["profile_id"])[1][-1] == {
        "role": "assistant", "content": "Fallback response."}
    assert store.list_workflows(profile["profile_id"]) == []


def test_roadmap_freshness_uses_current_profile_not_cached_session_values(store):
    profile = make_profile(store, skills=["Python"])
    service = WorkflowService(store, backoff_seconds=0)
    service.start_analysis(profile["profile_id"])
    current = store.get_roadmap(profile["profile_id"])
    updated = store.update_profile(profile["profile_id"], skills=["Python", "Git"])
    old_analysis = profile_analysis(profile)["analysis"]
    new_analysis = profile_analysis(updated)["analysis"]
    assert roadmap_matches_profile(profile, current, old_analysis) is True
    assert roadmap_matches_profile(updated, current, new_analysis) is False


def test_profile_switch_clears_profile_scoped_session_state():
    state = {"active_profile_id": "profile-a", "conversation_id": "conversation-a",
             "latest_workflow_id": "workflow-a", "selected_page": "AI Career Advisor",
             "profile_switch_selector": "profile-a", "chat_busy": False}
    switch_profile("profile-b", state)
    assert state["active_profile_id"] == "profile-b"
    assert state["_profile_reset_pending"] is True
    initialize_session(state)
    assert state["conversation_id"] is None
    assert state["latest_workflow_id"] is None
    assert state["selected_page"] == "Dashboard"
    assert "profile_switch_selector" not in state


def test_chat_submission_guard_suppresses_replayed_event_but_allows_later_repeat():
    state = {}
    assert accept_chat_submission("What should I learn next?", state)
    assert not accept_chat_submission("What should I learn next?", state)
    clear_chat_submission(state)
    assert accept_chat_submission("What should I learn next?", state)


def test_safe_error_never_returns_raw_provider_details():
    message, help_text = safe_error(RuntimeError("Authorization: Bearer hidden-token"))
    assert "hidden-token" not in message
    assert help_text
