"""Streamlit AppTest smoke checks run on temporary profile databases."""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from memory_store import MemoryStore
from workflow import WorkflowService
from ui.views.workflow_monitor import _group_timeline_events


APP = Path(__file__).resolve().parents[1] / "app.py"
PAGES = ["Dashboard", "Skill Analysis", "My Roadmap", "Learning Resources",
         "AI Career Advisor", "My Progress", "Workflow Monitor", "Profile Settings"]


def test_workflow_timeline_groups_adjacent_tool_events():
    events = [
        {"event": "specialist_started", "created_at": "t1", "details": {"specialist": "knowledge_advisor"}},
        {"event": "tool_started", "created_at": "t2", "details": {"agent_name": "Knowledge Advisor", "tool_name": "search_career_knowledge"}},
        {"event": "tool_completed", "created_at": "t3", "details": {"agent_name": "Knowledge Advisor", "tool_name": "search_career_knowledge"}},
        {"event": "specialist_completed", "created_at": "t4", "details": {"specialist": "knowledge_advisor"}},
    ]
    result = _group_timeline_events(events)
    assert [item["kind"] for item in result] == ["event", "tools", "event"]
    assert result[1]["tools"] == ["search_career_knowledge"]


def select_page(app, page):
    app.radio(key="selected_page").set_value(page)
    app.run()


@pytest.mark.parametrize("page", PAGES)
def test_each_page_loads_without_profile_data_leak_or_exception(tmp_path, monkeypatch, page):
    path = tmp_path / f"{page.replace(' ', '_')}.sqlite3"
    profile = MemoryStore(path).create_profile("AI Engineer", ["Python", "SQL"], "Intermediate")
    monkeypatch.setenv("CAREERPILOT_DB_PATH", str(path))
    app = AppTest.from_file(str(APP), default_timeout=15)
    app.session_state["active_profile_id"] = profile["profile_id"]
    app.run()
    assert not app.exception
    select_page(app, page)
    assert not app.exception
    assert app.session_state["selected_page"] == page


def test_onboarding_empty_state_renders_without_api_credentials(tmp_path, monkeypatch):
    monkeypatch.setenv("CAREERPILOT_DB_PATH", str(tmp_path / "empty.sqlite3"))
    app = AppTest.from_file(str(APP), default_timeout=15).run()
    assert not app.exception
    assert any(element.value == "Pathfinders" for element in app.title)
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
    select_page(app, "My Roadmap")
    assert not app.exception
    assert any("Docker" in element.value for element in app.subheader)
    select_page(app, "Workflow Monitor")
    assert not app.exception
    assert any("Actual recorded state sequence" in element.value for element in app.markdown)


def test_zero_progress_roadmap_has_visible_progress_bar(tmp_path, monkeypatch):
    path = tmp_path / "zero_progress.sqlite3"
    store = MemoryStore(path)
    profile = store.create_profile("AI Engineer", ["Python"], "Beginner")
    WorkflowService(store, backoff_seconds=0).start_analysis(profile["profile_id"])
    monkeypatch.setenv("CAREERPILOT_DB_PATH", str(path))
    app = AppTest.from_file(str(APP), default_timeout=15)
    app.session_state["active_profile_id"] = profile["profile_id"]
    app.run()
    select_page(app, "My Progress")
    assert not app.exception
    assert len(app.get("progress")) == 1
    assert app.get("progress")[0].value == 0.0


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
    select_page(app, "Workflow Monitor")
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
    select_page(app, "My Roadmap")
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
    select_page(app, "Skill Analysis")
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
