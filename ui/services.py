"""UI-facing application services; business rules stay in the existing backend."""

from __future__ import annotations

import asyncio
import json
import os
import re
from datetime import datetime
from typing import Any

from agent import CareerPilotAgentContext, build_agent, build_agent_team, create_filesystem_server
from config import (CAREERPILOT_DB_PATH, CAREERPILOT_HISTORY_LIMIT, RESOURCES_PATH,
                    api_key_status, get_career, load_json)
from memory_store import MemoryStore, RecordNotFound, StorageUnavailable
from tools import analyze_skills, calculate_match, normalize_skill
from workflow import WorkflowService


def preserve_verified_citations(answer: str, context: CareerPilotAgentContext) -> str:
    """Keep citations tied to retrieved metadata, appending sources if the model omitted them."""
    if not isinstance(answer, str) or not context.knowledge_advisor_used:
        return answer
    sources = [source for source in context.retrieved_sources
               if source.get("source_url", "").startswith("https://") and
               source.get("title") and source.get("source_name")]
    verified_urls = {item["source_url"] for item in sources}

    def clean_link(match: re.Match[str]) -> str:
        label, url = match.group(1), match.group(2).rstrip(".,;")
        return match.group(0) if url in verified_urls else label

    answer = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", clean_link, answer)
    answer = re.sub(r"(?<!\()https?://[^\s)\]>]+", lambda match: match.group(0)
                    if match.group(0).rstrip(".,;") in verified_urls else "", answer)
    existing = set(re.findall(
        r"(?m)^\s*-\s*\[([^\]]+)\]\((https://[^)\s]+)\)\s*[\u2014\u2013-]\s*([^\r\n]+)$", answer))
    missing = [item for item in sources if (item["title"], item["source_url"], item["source_name"]) not in existing]
    if missing:
        answer = answer.rstrip() + "\n\n**Retrieved sources**\n" + "\n".join(
            f"- [{item['title']}]({item['source_url']}) {chr(0x2014)} {item['source_name']}" for item in missing)
    return answer.strip()


def _requires_cited_knowledge(prompt: str) -> bool:
    """Route explicit knowledge-base/citation requests through the retrieval specialist."""
    normalized = re.sub(r"\s+", " ", prompt.casefold())
    return any(term in normalized for term in (
        "knowledge base", "cite your sources", "cite sources", "citation", "citations",
        "source url", "source urls", "source link", "source links", "with sources",
    ))


def create_store(path: str | None = None) -> MemoryStore:
    return MemoryStore(path or os.getenv("CAREERPILOT_DB_PATH", CAREERPILOT_DB_PATH))


def profile_analysis(profile: dict[str, Any]) -> dict[str, Any]:
    career = get_career(profile["target_career"])
    if career is None:
        raise ValueError("The selected career is no longer in the supported career catalog.")
    analysis = analyze_skills(profile["current_skills"], career["required_skills"])
    coverage = calculate_match(analysis["matched_skills"], analysis["total_required_skills"])
    return {"career": career, "analysis": analysis, "coverage": coverage}


def roadmap_matches_profile(profile: dict[str, Any], roadmap: dict[str, Any] | None,
                            analysis: dict[str, Any]) -> bool:
    if not roadmap:
        return False
    return (
        roadmap["target_career"] == profile["target_career"]
        and roadmap["experience_level"] == profile["experience_level"]
        and {normalize_skill(item) for item in roadmap["missing_skills"]}
        == {normalize_skill(item) for item in analysis["missing_skills"]}
    )


def dashboard_data(store: MemoryStore, profile: dict[str, Any]) -> dict[str, Any]:
    values = profile_analysis(profile)
    roadmap = store.get_roadmap(profile["profile_id"])
    progress = store.progress_summary(profile["profile_id"])
    workflows = store.list_workflows(profile["profile_id"])
    from main import _next_roadmap_recommendation
    recommendation = _next_roadmap_recommendation(store, profile)
    statuses = [step["status"] for step in (roadmap or {}).get("steps", [])]
    return {
        **values, "roadmap": roadmap, "progress": progress,
        "roadmap_current": roadmap_matches_profile(profile, roadmap, values["analysis"]),
        "recommendation": recommendation,
        "step_counts": {status: statuses.count(status) for status in ("completed", "in_progress", "not_started")},
        "latest_workflow": workflows[0] if workflows else None,
    }


def create_profile(store: MemoryStore, career: str, skills_text: str, experience: str) -> dict[str, Any]:
    skills = [part.strip() for part in re.split(r"[,;\n]", skills_text) if part.strip()]
    return store.create_profile(career, skills, experience)


def all_resources(store: MemoryStore, profile_id: str, career: str | None = None) -> list[dict[str, Any]]:
    resources = load_json(RESOURCES_PATH).get("resources", [])
    roadmap = store.get_roadmap(profile_id)
    progress = {step["skill"]: step["status"] for step in (roadmap or {}).get("steps", [])}
    career_data = get_career(career) if career else None
    career_skills = ({normalize_skill(skill) for skill in career_data["required_skills"]}
                     if career_data else None)
    enriched = []
    seen: set[tuple[str, str]] = set()
    for item in resources:
        if career_skills is not None and normalize_skill(item.get("skill", "")) not in career_skills:
            continue
        key = (normalize_skill(item.get("skill", "")), item.get("url", ""))
        if key in seen:
            continue
        seen.add(key)
        enriched.append({**item, "roadmap_status": progress.get(item.get("skill"), "not_in_roadmap")})
    return enriched


def update_step_progress(store: MemoryStore, profile_id: str, skill: str, status: str,
                         confirm_acquired: bool) -> dict[str, Any]:
    store.update_progress(profile_id, skill, status, confirm_acquired=confirm_acquired)
    return store.get_profile(profile_id)


def chat_history(store: MemoryStore, profile_id: str) -> tuple[str, list[dict[str, str]]]:
    conversation_id = store.latest_conversation(profile_id)
    return conversation_id, store.get_history(profile_id, conversation_id, CAREERPILOT_HISTORY_LIMIT)


async def _coordinated_agent_chat(store: MemoryStore, profile: dict[str, Any], conversation_id: str,
                                 user_message_id: int, *, resume_workflow_id: str | None = None):
    from agents import Runner
    from main import _debug_hooks

    prompt = store.get_pending_user_message(profile["profile_id"], conversation_id, user_message_id)
    history = store.get_history(profile["profile_id"], conversation_id, CAREERPILOT_HISTORY_LIMIT)
    recent_history = [{"role": item["role"], "content": item["content"][-600:]}
                      for item in history[-8:]]
    progress = store.progress_summary(profile["profile_id"])
    workflow_service = WorkflowService(store, max_retries=1)
    server = create_filesystem_server()
    async with server:
        team = build_agent_team(server, max_retries=0)
        try:
            career_data = get_career(profile["target_career"]) or {}
            agent_context = CareerPilotAgentContext(
                profile_id=profile["profile_id"], target_career=profile["target_career"],
                current_skills=list(profile["current_skills"]), experience_level=profile["experience_level"],
                saved_roadmap=store.get_roadmap(profile["profile_id"]), learning_progress=progress,
                recent_history=recent_history, workflow_context={"summary": {}},
                career_requirements=list(career_data.get("required_skills", [])),
                career_priorities=dict(career_data.get("skill_priorities", {})),
                career_prerequisites=dict(career_data.get("skill_prerequisites", {})),
                confirmed_acquired_skills=[
                    item["skill"] for item in store.list_skill_progress(profile["profile_id"])
                    if item.get("confirmed_acquired") is True
                ],
            )
            hooks = _debug_hooks()
            agent_context.workflow_context["hooks"] = hooks
            prompt_text = (
                "Recent completed conversation (profile-scoped memory):\n" +
                "\n".join(f"{item['role']}: {item['content']}" for item in recent_history) +
                "\n\nCurrent user message:\n" + prompt
            )

            async def executor(workflow_context, record_event):
                # Each bounded workflow retry is a fresh agent run with a fresh delegation budget.
                agent_context.selected_specialists.clear()
                agent_context.used_tools.clear()
                agent_context.retrieved_sources.clear()
                agent_context.knowledge_advisor_used = False
                workflow_summary = {
                    "workflow_type": workflow_context.workflow_type,
                    "workflow_purpose": workflow_context.workflow_purpose,
                    "target_career": workflow_context.target_career,
                    "retry_count": workflow_context.retry_count,
                }
                agent_context.workflow_context["summary"] = workflow_summary
                agent_context.event_callback = lambda event, details: record_event(event, **details)
                if _requires_cited_knowledge(prompt):
                    # Explicit citations are a retrieval requirement; skip the supervisor's discretionary
                    # delegation choice while still using the same bounded specialist and tool hooks.
                    agent_context.selected_specialists.append("knowledge_advisor")
                    agent_context.record("specialist_selected", specialist="knowledge_advisor")
                    agent_context.record("specialist_started", specialist="knowledge_advisor")
                    try:
                        result = await Runner.run(
                            team.specialists["knowledge_advisor"], prompt_text, context=agent_context,
                            max_turns=3, hooks=hooks)
                        agent_context.record("specialist_completed", specialist="knowledge_advisor", status="completed")
                    except Exception as exc:
                        agent_context.record("specialist_completed", specialist="knowledge_advisor",
                                             status="failed", error_type=type(exc).__name__)
                        raise
                else:
                    result = await Runner.run(team.supervisor, prompt_text, context=agent_context,
                                              max_turns=4, hooks=hooks)
                answer = preserve_verified_citations(result.final_output, agent_context)
                if not isinstance(answer, str) or not answer.strip() or len(answer) > 16000:
                    raise ValueError("Supervisor returned an empty or invalid response.")
                return answer.strip()

            if resume_workflow_id:
                return await workflow_service.resume_agent_chat(
                    profile["profile_id"], resume_workflow_id, executor)
            return await workflow_service.run_agent_chat(
                profile["profile_id"], conversation_id, user_message_id, executor)
        finally:
            await team.aclose()


async def _single_agent_chat_turn(store: MemoryStore, profile: dict[str, Any], conversation_id: str,
                                  prompt: str) -> str:
    """Use the retained one-agent chat path when explicitly selected for fallback."""
    from agents import Runner
    from main import _chat_turn, _debug_hooks

    server = create_filesystem_server()
    async with server:
        agent = build_agent(server, max_retries=0)
        return await _chat_turn(store, profile, conversation_id, agent, Runner,
                                _debug_hooks(), prompt)


def send_chat_message(store: MemoryStore, profile: dict[str, Any], prompt: str) -> tuple[str, bool]:
    """Return (answer, used_model); local memory answers do not call Gemini."""
    from main import _memory_chat_answer, _save_local_chat_answer

    conversation_id = store.latest_conversation(profile["profile_id"])
    local_answer = _memory_chat_answer(store, profile, prompt)
    if local_answer is not None:
        _save_local_chat_answer(store, profile, conversation_id, prompt, local_answer)
        return local_answer, False
    if api_key_status() != "configured":
        raise RuntimeError("Gemini is not configured. Set GEMINI_API_KEY in your private .env file for AI chat.")
    if os.getenv("CAREERPILOT_AGENT_MODE", "multi_agent").strip().casefold() == "single_agent":
        return asyncio.run(_single_agent_chat_turn(store, profile, conversation_id, prompt)), True
    user_message_id = store.add_user_message(profile["profile_id"], conversation_id, prompt)
    try:
        result = asyncio.run(_coordinated_agent_chat(store, profile, conversation_id, user_message_id))
    except Exception:
        store.fail_turn(profile["profile_id"], conversation_id, user_message_id)
        raise
    if result.run_status == "completed" and result.agent_output:
        store.complete_turn(profile["profile_id"], conversation_id, user_message_id, result.agent_output)
        return result.agent_output, True
    if result.run_status in {"failed", "cancelled"}:
        store.fail_turn(profile["profile_id"], conversation_id, user_message_id)
    raise RuntimeError("Gemini could not complete this turn. The active workflow can be inspected or resumed from Workflow Monitor.")


def resume_agent_chat(store: MemoryStore, profile_id: str, workflow_id: str) -> str | None:
    """Resume one saved coordinated chat turn and persist only its final answer."""
    details = store.get_workflow(profile_id, workflow_id)
    context = details["context"]
    conversation_id = context.get("conversation_id")
    user_message_id = context.get("user_message_id")
    if not conversation_id or not user_message_id:
        raise ValueError("The saved chat checkpoint is missing its pending turn reference.")
    profile = store.get_profile(profile_id)
    result = asyncio.run(_coordinated_agent_chat(
        store, profile, conversation_id, int(user_message_id), resume_workflow_id=workflow_id))
    if result.run_status == "completed" and result.agent_output:
        store.complete_turn(profile_id, conversation_id, int(user_message_id), result.agent_output)
        return result.agent_output
    if result.run_status in {"failed", "cancelled"}:
        store.fail_turn(profile_id, conversation_id, int(user_message_id))
    return None


def latest_agent_chat_execution(store: MemoryStore, profile_id: str) -> dict[str, Any] | None:
    """Return a compact execution summary derived from actual persisted events."""
    for row in store.list_workflows(profile_id):
        if row["workflow_type"] != "agent_explanation":
            continue
        details = store.get_workflow(profile_id, row["workflow_id"])
        if details["context"].get("workflow_purpose") == "multi_agent_chat":
            transitions = store.list_workflow_transitions(profile_id, row["workflow_id"])
            events = [{"event": item["event"], **item.get("details", {})} for item in transitions
                      if item["event"] in {"supervisor_started", "specialist_selected", "specialist_started",
                                           "specialist_completed", "tool_completed", "recoverable_failure",
                                           "bounded_retry_started", "retry_started", "final_response_status"}]
            try:
                started = datetime.fromisoformat(row["created_at"])
                finished = datetime.fromisoformat(row["updated_at"])
                duration_seconds = max(0.0, (finished - started).total_seconds())
            except (TypeError, ValueError):
                duration_seconds = None
            return {"workflow_id": row["workflow_id"], "status": row["run_status"],
                    "retry_count": row["retry_count"], "duration_seconds": duration_seconds,
                    "events": events}
    return None


def explain_workflow(store: MemoryStore, profile_id: str, workflow_id: str) -> str:
    from main import _execute_agent_explanation

    service = WorkflowService(store)
    result = asyncio.run(service.run_agent_explanation(
        profile_id, workflow_id,
        lambda context, callback: _execute_agent_explanation(store, context, callback),
    ))
    if result.run_status != "completed" or not result.agent_output:
        raise RuntimeError(result.context.error_message or "Gemini could not complete the explanation.")
    return result.agent_output


def safe_error(exc: BaseException) -> tuple[str, str | None]:
    """Translate backend errors to actionable UI copy without raw provider text."""
    name = type(exc).__name__.casefold()
    if isinstance(exc, RecordNotFound):
        return "That saved record is unavailable for this profile.", "Refresh the page or select the correct local profile."
    if isinstance(exc, StorageUnavailable):
        return "Pathfinders could not read or write its local database.", "Close other processes using this database and check that its folder is writable."
    if "ratelimit" in name or getattr(exc, "status_code", None) == 429:
        return "Gemini is temporarily rate limited.", "Wait briefly and try again; saved roadmaps and progress remain available."
    if "timeout" in name or isinstance(exc, TimeoutError):
        return "The request timed out.", "Check your connection and retry. Incomplete chat turns are not restored as completed conversations."
    if isinstance(exc, ValueError):
        return str(exc), None
    if "gemini_api_key" in str(exc).casefold() or api_key_status() != "configured":
        return "Gemini AI is not configured.", "Set GEMINI_API_KEY in the ignored local .env file. Deterministic analysis remains available."
    return "This action could not be completed.", "Your previously saved profile, roadmap, and progress are still available. Please retry later."
