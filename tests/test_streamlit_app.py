"""Streamlit AppTest smoke checks run on temporary profile databases."""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from memory_store import MemoryStore
from workflow import WorkflowService


APP = Path(__file__).resolve().parents[1] / "app.py"
PAGES = ["Dashboard", "Skill Analysis", "My Roadmap", "Learning Resources",
         "AI Career Advisor", "My Progress", "Workflow Monitor", "Profile Settings"]


@pytest.mark.parametrize("page", PAGES)
def test_each_page_loads_without_profile_data_leak_or_exception(tmp_path, monkeypatch, page):
    path = tmp_path / f"{page.replace(' ', '_')}.sqlite3"
    profile = MemoryStore(path).create_profile("AI Engineer", ["Python", "SQL"], "Intermediate")
    monkeypatch.setenv("CAREERPILOT_DB_PATH", str(path))
    app = AppTest.from_file(str(APP), default_timeout=15)
    app.session_state["active_profile_id"] = profile["profile_id"]
    app.run()
    assert not app.exception
    app.radio(key="selected_page").set_value(page)
    app.run()
    assert not app.exception
    assert page in app.radio(key="selected_page").options


def test_onboarding_empty_state_renders_without_api_credentials(tmp_path, monkeypatch):
    monkeypatch.setenv("CAREERPILOT_DB_PATH", str(tmp_path / "empty.sqlite3"))
    app = AppTest.from_file(str(APP), default_timeout=15).run()
    assert not app.exception
    assert any(element.value == "CareerPilot AI" for element in app.title)
    assert any("No local profiles yet" in element.value for element in app.caption)


def test_workflow_monitor_and_roadmap_render_saved_records(tmp_path, monkeypatch):
    path = tmp_path / "saved.sqlite3"
    store = MemoryStore(path)
    profile = store.create_profile("AI Engineer", ["Python", "SQL"], "Intermediate")
    WorkflowService(store, backoff_seconds=0).start_analysis(profile["profile_id"])
    monkeypatch.setenv("CAREERPILOT_DB_PATH", str(path))
    app = AppTest.from_file(str(APP), default_timeout=15)
    app.session_state["active_profile_id"] = profile["profile_id"]
    app.run()
    assert not app.exception
    app.radio(key="selected_page").set_value("My Roadmap")
    app.run()
    assert not app.exception
    assert any("Docker" in element.value for element in app.subheader)
    app.radio(key="selected_page").set_value("Workflow Monitor")
    app.run()
    assert not app.exception
    assert any("Actual recorded state sequence" in element.value for element in app.markdown)


def test_workflow_monitor_displays_persisted_multi_agent_trace(tmp_path, monkeypatch):
    path = tmp_path / "multi_agent.sqlite3"
    store = MemoryStore(path)
    profile = store.create_profile("Data Scientist", ["Python"], "Beginner")
    conversation = store.latest_conversation(profile["profile_id"])
    pending_id = store.add_user_message(profile["profile_id"], conversation, "Explain gaps and next steps")
    service = WorkflowService(store, max_retries=0, backoff_seconds=0)

    async def execute(context, record):
        record("supervisor_started", agent_name="CareerPilot Supervisor")
        record("specialist_selected", specialist="learning_planner")
        record("specialist_started", specialist="learning_planner")
        record("tool_completed", agent_name="Learning Planner", tool_name="recommend_resources_tool")
        record("specialist_completed", specialist="learning_planner", status="completed")
        return "A final learning plan."

    import asyncio
    result = asyncio.run(service.run_agent_chat(profile["profile_id"], conversation, pending_id, execute))
    store.complete_turn(profile["profile_id"], conversation, pending_id, result.agent_output)
    monkeypatch.setenv("CAREERPILOT_DB_PATH", str(path))
    app = AppTest.from_file(str(APP), default_timeout=15)
    app.session_state["active_profile_id"] = profile["profile_id"]
    app.run()
    app.radio(key="selected_page").set_value("Workflow Monitor")
    app.run()
    assert not app.exception
    assert any("Multi-Agent Chat" in element.value for element in app.subheader)
    assert any("Agent execution trace" in element.value for element in app.markdown)


def test_roadmap_page_shows_confirmed_historical_skill_separately(tmp_path, monkeypatch):
    path = tmp_path / "history.sqlite3"
    store = MemoryStore(path)
    profile = store.create_profile("AI Engineer", ["Python"], "Intermediate")
    service = WorkflowService(store, backoff_seconds=0)
    service.start_analysis(profile["profile_id"])
    store.update_progress(profile["profile_id"], "Git", "completed", confirm_acquired=True)
    service.start_analysis(profile["profile_id"])
    monkeypatch.setenv("CAREERPILOT_DB_PATH", str(path))
    app = AppTest.from_file(str(APP), default_timeout=15)
    app.session_state["active_profile_id"] = profile["profile_id"]
    app.run()
    app.radio(key="selected_page").set_value("My Roadmap")
    app.run()
    assert not app.exception
    assert any("Confirmed acquired skills outside the active roadmap" in item.value for item in app.subheader)
    assert any("Git" in item.value for item in app.markdown)


def test_skill_analysis_button_runs_real_deterministic_workflow(tmp_path, monkeypatch):
    path = tmp_path / "analysis.sqlite3"
    profile = MemoryStore(path).create_profile("Data Analyst", ["Excel", "SQL", "Power BI"], "Advanced")
    monkeypatch.setenv("CAREERPILOT_DB_PATH", str(path))
    app = AppTest.from_file(str(APP), default_timeout=20)
    app.session_state["active_profile_id"] = profile["profile_id"]
    app.run()
    app.radio(key="selected_page").set_value("Skill Analysis")
    app.run()
    app.button(key="start_analysis").click().run()
    assert not app.exception
    roadmap = MemoryStore(path).get_roadmap(profile["profile_id"])
    assert roadmap is not None
    assert roadmap["coverage_percent"] == 42.9
    assert len(roadmap["steps"]) == 4


def test_two_browser_sessions_and_profile_switch_keep_memory_separate(tmp_path, monkeypatch):
    path = tmp_path / "profiles.sqlite3"
    store = MemoryStore(path)
    first = store.create_profile("AI Engineer", ["Python"], "Beginner")
    second = store.create_profile("Data Analyst", ["Excel"], "Advanced")
    monkeypatch.setenv("CAREERPILOT_DB_PATH", str(path))
    first_app = AppTest.from_file(str(APP), default_timeout=15)
    first_app.session_state["active_profile_id"] = first["profile_id"]
    first_app.run()
    second_app = AppTest.from_file(str(APP), default_timeout=15)
    second_app.session_state["active_profile_id"] = second["profile_id"]
    second_app.run()
    assert not first_app.exception and not second_app.exception
    assert any("Current profile skills: Python" in item.value for item in first_app.caption)
    assert any("Current profile skills: Excel" in item.value for item in second_app.caption)
    assert first_app.session_state["active_profile_id"] != second_app.session_state["active_profile_id"]

    first_app.session_state["conversation_id"] = "profile-a-conversation"
    first_app.session_state["latest_workflow_id"] = "profile-a-workflow"
    first_app.selectbox(key="profile_switch_selector").set_value(second["profile_id"]).run()
    assert not first_app.exception
    assert first_app.session_state["active_profile_id"] == second["profile_id"]
    assert first_app.session_state["conversation_id"] is None
    assert first_app.session_state["latest_workflow_id"] is None
