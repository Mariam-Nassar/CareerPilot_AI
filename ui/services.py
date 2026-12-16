"""UI-facing application services; business rules stay in the existing backend."""

from __future__ import annotations

import asyncio
import os
import re
from typing import Any

from agent import build_agent, create_filesystem_server
from config import (CAREERPILOT_DB_PATH, CAREERPILOT_HISTORY_LIMIT, RESOURCES_PATH,
                    api_key_status, get_career, load_json)
from memory_store import MemoryStore, RecordNotFound, StorageUnavailable
from tools import analyze_skills, calculate_match, normalize_skill
from workflow import WorkflowService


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


async def _agent_chat_turn(store: MemoryStore, profile: dict[str, Any], conversation_id: str, prompt: str) -> str:
    from agents import Runner
    from main import _chat_turn, _debug_hooks

    server = create_filesystem_server()
    async with server:
        agent = build_agent(server)
        return await _chat_turn(store, profile, conversation_id, agent, Runner, _debug_hooks(), prompt)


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
    answer = asyncio.run(_agent_chat_turn(store, profile, conversation_id, prompt))
    return answer, True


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
        return "CareerPilot could not read or write its local database.", "Close other processes using this database and check that its folder is writable."
    if "ratelimit" in name or getattr(exc, "status_code", None) == 429:
        return "Gemini is temporarily rate limited.", "Wait briefly and try again; saved roadmaps and progress remain available."
    if "timeout" in name or isinstance(exc, TimeoutError):
        return "The request timed out.", "Check your connection and retry. Incomplete chat turns are not restored as completed conversations."
    if isinstance(exc, ValueError):
        return str(exc), None
    if "gemini_api_key" in str(exc).casefold() or api_key_status() != "configured":
        return "Gemini AI is not configured.", "Set GEMINI_API_KEY in the ignored local .env file. Deterministic analysis remains available."
    return "This action could not be completed.", "Your previously saved profile, roadmap, and progress are still available. Please retry later."
