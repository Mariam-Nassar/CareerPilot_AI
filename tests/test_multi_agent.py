"""Bounded delegation and durable multi-agent chat workflow tests."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import patch

from agents import Runner
from agents.tool_context import ToolContext

from agent import CareerPilotAgentContext, build_agent_team
from memory_store import MemoryStore
from workflow import WorkflowService


def _team(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-only-key")
    return build_agent_team(object(), max_retries=0)


def test_specialist_tool_assignment_and_non_recursive_supervisor(monkeypatch):
    team = _team(monkeypatch)
    try:
        assert {tool.name for tool in team.supervisor.tools} == {
            "delegate_skill_analyst", "delegate_learning_planner", "delegate_knowledge_advisor",
        }
        assert {tool.name for tool in team.specialists["skill_analyst"].tools} == {
            "analyze_skills_tool", "calculate_match_tool",
        }
        assert {tool.name for tool in team.specialists["learning_planner"].tools} == {
            "generate_roadmap_tool", "recommend_resources_tool",
        }
        assert {tool.name for tool in team.specialists["knowledge_advisor"].tools} == {
            "search_career_knowledge",
        }
        assert len(team.specialists["skill_analyst"].mcp_servers) == 1
        assert all(not specialist.handoffs for specialist in team.specialists.values())
        assert all(not specialist.mcp_servers for role, specialist in team.specialists.items()
                   if role != "skill_analyst")
    finally:
        asyncio.run(team.aclose())


def test_delegation_is_profile_scoped_distinct_and_limited_to_two(monkeypatch):
    team = _team(monkeypatch)
    context = CareerPilotAgentContext(
        profile_id="profile-a", target_career="AI Engineer", current_skills=["Python"],
        experience_level="beginner", saved_roadmap={"roadmap_id": "roadmap-a"},
        learning_progress={"completed": 1}, recent_history=[], workflow_context={},
    )
    calls = []

    async def fake_run(agent, task, **kwargs):
        calls.append((agent.name, kwargs["context"], task))
        return SimpleNamespace(final_output=f"Findings from {agent.name}")

    async def invoke(tool, name):
        tool_context = ToolContext(context=context, tool_name=tool.name, tool_call_id=name,
                                   tool_arguments=json.dumps({"task": f"Task for {name}"}))
        return await tool.on_invoke_tool(tool_context, json.dumps({"task": f"Task for {name}"}))

    async def scenario():
        try:
            with patch.object(Runner, "run", fake_run):
                skill = await invoke(team.supervisor.tools[0], "first")
                duplicate = await invoke(team.supervisor.tools[0], "duplicate")
                planner = await invoke(team.supervisor.tools[1], "second")
                third = await invoke(team.supervisor.tools[2], "third")
            assert "Skill Analyst" in skill
            assert "already handled" in duplicate
            assert "Learning Planner" in planner
            assert "limit" in third
            assert len(calls) == 2
            assert [call[0] for call in calls] == ["Skill Analyst", "Learning Planner"]
            assert all(call[1] is context for call in calls)
            assert context.profile_id == "profile-a"
            assert context.selected_specialists == ["skill_analyst", "learning_planner"]
        finally:
            await team.aclose()

    asyncio.run(scenario())


def test_multi_agent_workflow_records_events_and_persists_only_final_chat(tmp_path):
    store = MemoryStore(tmp_path / "coordination.sqlite3")
    profile = store.create_profile("Data Analyst", ["Excel"], "Beginner")
    conversation = store.latest_conversation(profile["profile_id"])
    pending = store.add_user_message(profile["profile_id"], conversation, "Explain my gaps and next steps")
    service = WorkflowService(store, max_retries=1, backoff_seconds=0)
    attempts = 0

    async def executor(context, record):
        nonlocal attempts
        attempts += 1
        record("supervisor_started", agent_name="CareerPilot Supervisor")
        record("specialist_selected", specialist="skill_analyst")
        record("specialist_started", specialist="skill_analyst")
        record("tool_completed", agent_name="Skill Analyst", tool_name="analyze_skills_tool")
        if attempts == 1:
            raise TimeoutError("provider detail must not be stored")
        record("specialist_completed", specialist="skill_analyst", status="completed")
        return "Final response with validated findings."

    result = asyncio.run(service.run_agent_chat(profile["profile_id"], conversation, pending, executor))
    assert result.run_status == "completed"
    assert result.context.retry_count == 1
    assert store.get_history(profile["profile_id"], conversation) == []
    store.complete_turn(profile["profile_id"], conversation, pending, result.agent_output)
    assert store.get_history(profile["profile_id"], conversation) == [
        {"role": "user", "content": "Explain my gaps and next steps"},
        {"role": "assistant", "content": "Final response with validated findings."},
    ]
    events = store.list_workflow_transitions(profile["profile_id"], result.context.workflow_id)
    names = [item["event"] for item in events]
    assert "supervisor_started" in names
    assert "specialist_selected" in names
    assert "tool_completed" in names
    assert "recoverable_failure" in names
    assert "bounded_retry_started" in names
    assert "retry_started" in names
    assert "final_response_status" in names
    assert store.get_workflow(profile["profile_id"], result.context.workflow_id)["run_status"] == "completed"


def test_exhausted_chat_workflow_keeps_pending_turn_available_for_resume(tmp_path):
    store = MemoryStore(tmp_path / "pending.sqlite3")
    profile = store.create_profile("AI Engineer", [], "Beginner")
    conversation = store.latest_conversation(profile["profile_id"])
    pending = store.add_user_message(profile["profile_id"], conversation, "Explain containers")
    service = WorkflowService(store, max_retries=0, backoff_seconds=0)

    async def fail(context, record):
        record("supervisor_started", agent_name="CareerPilot Supervisor")
        raise TimeoutError("temporary provider failure")

    result = asyncio.run(service.run_agent_chat(profile["profile_id"], conversation, pending, fail))
    assert result.run_status == "retry_pending"
    assert store.get_pending_user_message(profile["profile_id"], conversation, pending) == "Explain containers"
    assert store.get_history(profile["profile_id"], conversation) == []
    assert any(item["event"] == "final_response_status"
               for item in store.list_workflow_transitions(profile["profile_id"], result.context.workflow_id))

    async def succeed(context, record):
        record("supervisor_started", agent_name="CareerPilot Supervisor")
        record("specialist_selected", specialist="knowledge_advisor")
        record("specialist_completed", specialist="knowledge_advisor", status="completed")
        return "The resumed final response."

    resumed = asyncio.run(service.resume_agent_chat(profile["profile_id"], result.context.workflow_id, succeed))
    assert resumed.run_status == "completed"
    store.complete_turn(profile["profile_id"], conversation, pending, resumed.agent_output)
    assert store.get_history(profile["profile_id"], conversation)[-1] == {
        "role": "assistant", "content": "The resumed final response."}


def test_chat_service_persists_only_completed_reply_and_scopes_trace(tmp_path, monkeypatch):
    import ui.services as services

    store = MemoryStore(tmp_path / "service.sqlite3")
    first = store.create_profile("Data Scientist", ["Python"], "Intermediate")
    other = store.create_profile("Data Analyst", ["Excel"], "Beginner")
    monkeypatch.setattr(services, "api_key_status", lambda: "configured")

    async def coordinated(store_arg, profile, conversation, user_message_id, *, resume_workflow_id=None):
        service = WorkflowService(store_arg, max_retries=0, backoff_seconds=0)

        async def executor(context, record):
            record("supervisor_started", agent_name="CareerPilot Supervisor")
            record("specialist_selected", specialist="knowledge_advisor")
            record("specialist_started", specialist="knowledge_advisor")
            record("tool_completed", agent_name="Knowledge Advisor", tool_name="search_career_knowledge")
            record("specialist_completed", specialist="knowledge_advisor", status="completed")
            return "Grounded response with retrieved source."

        return await service.run_agent_chat(profile["profile_id"], conversation, user_message_id, executor)

    monkeypatch.setattr(services, "_coordinated_agent_chat", coordinated)
    answer, used_model = services.send_chat_message(store, first, "Explain supervised learning")
    assert answer == "Grounded response with retrieved source."
    assert used_model is True
    conversation, history = services.chat_history(store, first["profile_id"])
    assert [item["role"] for item in history] == ["user", "assistant"]
    assert history[-1]["content"] == answer
    assert services.latest_agent_chat_execution(store, first["profile_id"])["status"] == "completed"
    assert services.latest_agent_chat_execution(store, other["profile_id"]) is None
