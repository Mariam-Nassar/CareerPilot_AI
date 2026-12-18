
"""Terminal entry point for Pathfinders with local persistent memory."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import sys
import traceback
from typing import Any

from agent import build_agent, create_filesystem_server
from config import (CAREERPILOT_DB_PATH, CAREERPILOT_HISTORY_LIMIT, GEMINI_MODEL,
                    SUPPORTED_EXPERIENCE_LEVELS, api_key_status, get_career)
from memory_store import MemoryStore, RecordNotFound, StorageUnavailable
from tools import analyze_skills, calculate_match, generate_roadmap, normalize_skill
from workflow import WorkflowContext, WorkflowService, WorkflowState, WorkflowError

logger = logging.getLogger("careerpilot")


def _ask(prompt: str) -> str:
    return input(prompt).strip()


def _sanitize_error_text(value: str) -> str:
    secret = os.getenv("GEMINI_API_KEY", "").strip()
    if secret:
        value = value.replace(secret, "[REDACTED]")
    value = re.sub(r"(?i)(authorization\s*[:=]\s*bearer\s+)\S+", r"\1[REDACTED]", value)
    value = re.sub(r"(?i)(api[_-]?key\s*[:=]\s*)\S+", r"\1[REDACTED]", value)
    return re.sub(r"AIza[0-9A-Za-z_-]{20,}", "[REDACTED]", value)


def _choose_profile(store: MemoryStore) -> dict[str, Any] | None:
    profiles = store.list_profiles()
    print("\nPathfinders profiles (local selector only; this is not account authentication):")
    for index, profile in enumerate(profiles, 1):
        print(f"  {index}. {profile['target_career']} | {profile['experience_level'].title()} | {len(profile['current_skills'])} skills | {profile['profile_id'][:8]}")
    print("  N. Create a new profile")
    choice = _ask("Choose a profile or N: ")
    if choice.casefold() == "n":
        return _create_profile(store)
    if choice.isdigit() and 1 <= int(choice) <= len(profiles):
        return profiles[int(choice) - 1]
    print("No profile selected.")
    return None


def _create_profile(store: MemoryStore) -> dict[str, Any] | None:
    career = _ask("Target career (AI Engineer, Data Scientist, Data Analyst): ")
    skills_text = _ask("Current skills, comma-separated (or Enter for none): ")
    experience = _ask("Experience level (Beginner, Intermediate, Advanced): ")
    try:
        return store.create_profile(career, [x.strip() for x in skills_text.split(",") if x.strip()], experience)
    except ValueError as exc:
        print(f"Profile not created: {exc}")
        return None


def _deterministic_roadmap(profile: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    career = get_career(profile["target_career"])
    assert career is not None
    analysis = analyze_skills(profile["current_skills"], career["required_skills"])
    coverage = calculate_match(analysis["matched_skills"], analysis["total_required_skills"])
    roadmap = generate_roadmap(analysis["missing_skills"], profile["experience_level"],
                               career["skill_priorities"], career["skill_prerequisites"])
    return analysis, coverage, roadmap


def _print_roadmap(roadmap: dict[str, Any] | None) -> None:
    if not roadmap:
        print("No saved roadmap yet. Generate one from the menu first.")
        return
    print(f"\nSaved roadmap: {roadmap['target_career']} | {roadmap['coverage_percent']:.1f}% curated skill coverage")
    print(f"Matched: {', '.join(roadmap['matched_skills']) or 'None'}")
    print(f"Missing: {', '.join(roadmap['missing_skills']) or 'None'}")
    if not roadmap["steps"]:
        print("All curated starter skills are currently matched; no learning steps are pending.")
    for step in roadmap["steps"]:
        prereqs = ", ".join(step["prerequisites"]) or "None listed"
        print(f"{step['step_number']}. {step['skill']} [{step['priority']}; {step['status']}] — prerequisites: {prereqs}")
        print(f"   Objective: {step['objective']}\n   Activity: {step['practice_activity']}")
        for resource in step["resources"]:
            if isinstance(resource, dict) and resource.get("url"):
                print(f"   Resource: {resource.get('title', resource['url'])} — {resource['url']}")


def _render_menu(profile: dict[str, Any]) -> None:
    print(f"\nActive profile: {profile['target_career']} | {profile['experience_level'].title()} | {profile['profile_id'][:8]}")
    print("1. Generate or refresh career analysis and saved roadmap")
    print("2. View saved roadmap")
    print("3. Update learning progress")
    print("4. AI chat (restores saved conversation after restart)")
    print("5. Update profile")
    print("6. Switch profile")
    print("7. Delete profile (confirmation required)")
    print("8. Workflow status, resume, or cancel")
    print("9. Exit")


def _update_progress(store: MemoryStore, profile: dict[str, Any]) -> dict[str, Any]:
    profile_id = profile["profile_id"]
    roadmap = store.get_roadmap(profile_id)
    if not roadmap or not roadmap["steps"]:
        print("There is no active roadmap step to update.")
        return profile
    for step in roadmap["steps"]:
        print(f"{step['step_number']}. {step['skill']} [{step['status']}]")
    selection = _ask("Enter a step number: ")
    if not selection.isdigit() or not 1 <= int(selection) <= len(roadmap["steps"]):
        print("Choose a listed step number.")
        return profile
    step = roadmap["steps"][int(selection) - 1]
    status = _ask("Status (not_started, in_progress, completed): ").casefold()
    confirm = False
    if status == "completed":
        confirm = _ask(f"Have you independently acquired {step['skill']} and want it added to your current skills? (y/N): ").casefold() == "y"
    try:
        store.update_progress(profile_id, step["skill"], status, confirm_acquired=confirm)
        if confirm:
            profile = store.get_profile(profile_id)
            analysis, coverage, _ = _deterministic_roadmap(profile)
            print(f"Confirmed skill added. Curated-list coverage recalculated: {coverage['match_percentage']:.1f}% ({len(analysis['matched_skills'])}/{analysis['total_required_skills']}).")
        else:
            print("Progress saved. Resource completion alone does not establish skill competence.")
    except (ValueError, RecordNotFound, StorageUnavailable) as exc:
        print(f"Progress was not updated: {exc}")
        return profile
    return store.get_profile(profile_id)


def _update_profile(store: MemoryStore, profile: dict[str, Any]) -> dict[str, Any]:
    career = _ask(f"Target career [{profile['target_career']}]: ") or None
    skills_text = _ask(f"Current skills, comma-separated [{', '.join(profile['current_skills'])}]: ")
    experience = _ask(f"Experience level [{profile['experience_level'].title()}]: ") or None
    skills = [x.strip() for x in skills_text.split(",") if x.strip()] if skills_text else None
    try:
        updated = store.update_profile(profile["profile_id"], career=career, skills=skills, experience=experience)
        print("Profile updated. Generate a new roadmap to reflect changed goals or skills; existing roadmaps remain saved.")
        return updated
    except (ValueError, RecordNotFound, StorageUnavailable) as exc:
        print(f"Profile was not updated: {exc}")
        return profile


def _safe_result_summary(tool_name: str, result: object) -> str:
    import json
    if isinstance(result, str):
        try:
            value = json.loads(result)
        except json.JSONDecodeError:
            return "text result"
    elif isinstance(result, dict):
        value = result
    else:
        return type(result).__name__
    if tool_name == "analyze_skills_tool":
        return f"matched={len(value.get('matched_skills', []))}, missing={len(value.get('missing_skills', []))}"
    if tool_name == "calculate_match_tool":
        return f"percentage={value.get('match_percentage', 'unknown')}"
    if tool_name == "generate_roadmap_tool":
        return f"roadmap_steps={len(value.get('steps', []))}"
    if tool_name == "recommend_resources_tool":
        return f"resource_groups={len(value.get('resources_by_skill', []))}"
    return "result received"


def _debug_hooks(on_tool_execution: Any = None) -> Any:
    from agents import RunHooks

    def record(context: Any, event: str, **details: Any) -> None:
        value = getattr(context, "context", None)
        callback = getattr(value, "record", None)
        if callable(callback):
            callback(event, **details)

    class CareerPilotDebugHooks(RunHooks):
        async def on_agent_start(self, context, agent) -> None:
            logger.info("Agent run started: %s", agent.name)
            if agent.name in {"CareerPilot Supervisor", "Pathfinders Advisor"}:
                record(context, "supervisor_started", agent_name=agent.name)

        async def on_llm_start(self, context, agent, system_prompt, input_items) -> None:
            value = context.context
            if isinstance(value, dict):
                value["careerpilot_turn"] = value.get("careerpilot_turn", 0) + 1
                turn = value["careerpilot_turn"]
            else:
                turn = getattr(value, "model_turn_count", 0) + 1
                setattr(value, "model_turn_count", turn)
            logger.info("Agent execution turn %s: requesting model response", turn)

        async def on_llm_end(self, context, agent, response) -> None:
            for item in getattr(response, "output", []):
                item_type = getattr(item, "type", None)
                if item_type in {"function_call", "mcp_call"}:
                    name = getattr(item, "name", None) or getattr(item, "tool_name", "unknown")
                    logger.info("Gemini returned tool call %s", name)

        async def on_tool_start(self, context, agent, tool) -> None:
            name = getattr(tool, "name", type(tool).__name__)
            logger.info("Agent %s tool call: %s", agent.name, name)
            record(context, "tool_started", agent_name=agent.name, tool_name=name)

        async def on_tool_end(self, context, agent, tool, result) -> None:
            name = getattr(tool, "name", type(tool).__name__)
            logger.info("Tool result received: %s (%s)", name, _safe_result_summary(name, result))
            record(context, "tool_completed", agent_name=agent.name, tool_name=name)
            value = getattr(context, "context", None)
            if name == "search_career_knowledge" and value is not None:
                try:
                    payload = json.loads(result) if isinstance(result, str) else result
                    for item in payload.get("results", []):
                        metadata = item.get("metadata", item)
                        url = metadata.get("source_url", "")
                        title = metadata.get("title", "")
                        source_name = metadata.get("source_name", "")
                        if (isinstance(url, str) and url.startswith("https://") and
                                isinstance(title, str) and title.strip() and
                                isinstance(source_name, str) and source_name.strip()):
                            source = {"title": title.strip(), "source_name": source_name.strip(), "source_url": url}
                            sources = getattr(value, "retrieved_sources", None)
                            if isinstance(sources, list) and source not in sources:
                                sources.append(source)
                    if hasattr(value, "knowledge_advisor_used"):
                        value.knowledge_advisor_used = True
                except (TypeError, ValueError, AttributeError):
                    logger.warning("RAG source metadata could not be parsed for citation preservation")
            if on_tool_execution:
                on_tool_execution(name)

        async def on_agent_end(self, context, agent, output) -> None:
            logger.info("Final response generated by %s", agent.name)
            if agent.name in {"CareerPilot Supervisor", "Pathfinders Advisor"}:
                record(context, "supervisor_completed", agent_name=agent.name)

    return CareerPilotDebugHooks()


def _workflow_progress(context: WorkflowContext) -> None:
    label = context.state.value.replace("_", " ").title()
    print(f"  Workflow {context.workflow_id[:8]}: {label}")


async def _execute_agent_explanation(store: MemoryStore, context: WorkflowContext,
                                     on_tool_execution: Any) -> str:
    from agents import Runner

    parent = store.get_workflow(context.profile_id, context.parent_workflow_id or "")
    parent_context = parent["context"]
    profile = store.get_profile(context.profile_id)
    prompt = (f"Target career: {profile['target_career']}\nCurrent skills: {profile['current_skills']}\n"
              f"Experience level: {profile['experience_level'].title()}\n"
              f"Validated local coverage: {parent_context.get('skill_coverage', {}).get('match_percentage', 'unknown')}%.\n"
              "Read the career catalog with the read-only Filesystem MCP and use the existing Python tools to explain "
              "the validated results. Do not change or regenerate the saved roadmap; it is already stored locally.")
    server = create_filesystem_server()
    async with server:
        # The workflow layer owns the single bounded retry policy for this call.
        agent = build_agent(server, max_retries=0)
        result = await Runner.run(agent, prompt, context={}, max_turns=12,
                                  hooks=_debug_hooks(on_tool_execution))
        return str(result.final_output)


async def _workflow_menu(store: MemoryStore, profile: dict[str, Any]) -> None:
    service = WorkflowService(store, progress_callback=_workflow_progress)
    rows = store.list_workflows(profile["profile_id"])
    if not rows:
        print("No workflow runs are saved for this profile.")
        return
    print("\nRecent workflows:")
    for row in rows[:10]:
        print(f"  {row['workflow_id'][:8]} | {row['workflow_type']} | {row['current_state']} | {row['run_status']} | retries {row['retry_count']}")
    selection = _ask("Enter a workflow ID prefix to inspect/resume/cancel (or Enter to return): ")
    if not selection:
        return
    selected = next((row for row in rows if row["workflow_id"].startswith(selection)), None)
    if selected is None:
        print("No workflow matches that ID.")
        return
    status = service.status(profile["profile_id"], selected["workflow_id"])
    print(f"\nWorkflow status: {status['state']} / {status['status']}")
    print("Completed stages: " + (", ".join(status["completed_stages"]) or "none"))
    if status["error_message"]:
        print("Last issue: " + status["error_message"])
    if status["status"] not in {"running", "retry_pending"}:
        return
    action = _ask("Choose R to resume, C to cancel, or Enter to return: ").casefold()
    try:
        if action == "c":
            result = service.cancel(profile["profile_id"], selected["workflow_id"])
            print(f"Workflow cancelled at {result.context.state.value}.")
        elif action == "r":
            if selected["workflow_type"] == "agent_explanation":
                if api_key_status() != "configured":
                    print("Gemini is not configured; the explanation can be resumed when API access is available.")
                    return
                result = await service.resume_agent_explanation(
                    profile["profile_id"], selected["workflow_id"],
                    lambda context, callback: _execute_agent_explanation(store, context, callback),
                )
                if result.agent_output:
                    print("\n" + result.agent_output)
            else:
                result = service.resume(profile["profile_id"], selected["workflow_id"])
            print(f"Workflow status: {result.context.state.value} / {result.run_status}")
            if result.context.roadmap_id:
                print(f"Saved roadmap: {result.context.roadmap_id[:8]}")
    except (WorkflowError, StorageUnavailable, RecordNotFound, ValueError) as exc:
        print(f"Workflow action could not complete: {exc}")


async def _chat_turn(store: MemoryStore, profile: dict[str, Any], conversation_id: str,
                     agent: Any, runner: Any, hooks: Any, prompt: str) -> str:
    user_message_id = store.add_user_message(profile["profile_id"], conversation_id, prompt)
    history = store.get_history(profile["profile_id"], conversation_id, CAREERPILOT_HISTORY_LIMIT)
    progress = store.progress_summary(profile["profile_id"])
    # Saved history contains only complete user/assistant text messages, never SDK tool items.
    context_text = ("Stored profile (memory): " + repr({"career": profile["target_career"], "skills": profile["current_skills"],
                   "experience": profile["experience_level"]}) + "\n" +
                    "Recent completed conversation (stored memory):\n" +
                    "\n".join(f"{item['role']}: {item['content']}" for item in history) + "\n" +
                    f"Stored roadmap progress (memory): {progress['completed']} of {progress['total']} steps completed; "
                    f"{progress['percent']:.1f}% of the saved roadmap. This is learner-reported progress, not proof of competence.\n" +
                    "Current user message: " + prompt)
    try:
        result = await runner.run(agent, context_text, context={}, max_turns=12, hooks=hooks)
        output = str(result.final_output)
        store.complete_turn(profile["profile_id"], conversation_id, user_message_id, output)
        return output
    except Exception:
        store.fail_turn(profile["profile_id"], conversation_id, user_message_id)
        raise


def _next_roadmap_recommendation(store: MemoryStore, profile: dict[str, Any]) -> str:
    """Choose the first incomplete roadmap step whose prerequisites are satisfied."""
    profile_id = profile["profile_id"]
    roadmap = store.get_roadmap(profile_id)
    current_skills = profile["current_skills"]
    if roadmap is None:
        return "There is no saved roadmap for this profile yet. Generate a career analysis to create one."

    steps = roadmap["steps"]
    completed = {normalize_skill(step["skill"]) for step in steps if step["status"] == "completed"}
    if not steps:
        return ("The saved roadmap has no incomplete learning steps. Its recorded curated-skill coverage is "
                f"{roadmap['coverage_percent']:.1f}%. Current profile skills: "
                f"{', '.join(current_skills) if current_skills else 'none recorded'}.")
    if steps and all(step["status"] == "completed" for step in steps):
        return (f"You have completed all {len(steps)} steps in the saved roadmap. Your current skills are "
                f"{', '.join(current_skills) if current_skills else 'none recorded'}; completed roadmap steps are "
                "tracked separately and do not automatically establish skill competence.")

    current = {normalize_skill(skill) for skill in current_skills}
    for step in steps:  # roadmap order is the deterministic tie-breaker
        if step["status"] == "completed":
            continue
        prerequisites = step["prerequisites"]
        unmet = [name for name in prerequisites
                 if normalize_skill(name) not in current and normalize_skill(name) not in completed]
        if unmet:
            continue
        satisfied_by_current = [name for name in prerequisites if normalize_skill(name) in current]
        satisfied_by_progress = [name for name in prerequisites if normalize_skill(name) in completed]
        reasons = []
        if satisfied_by_current:
            reasons.append("prerequisite skills recorded in your current profile: " + ", ".join(satisfied_by_current))
        if satisfied_by_progress:
            reasons.append("prerequisites completed as roadmap steps: " + ", ".join(satisfied_by_progress))
        reason = "; ".join(reasons) if reasons else "it is the first eligible incomplete step in your saved roadmap order"
        answer = [f"Recommended next skill: {step['skill']}.", f"Why: {reason}.",
                  f"Learning objective: {step['objective']}"]
        resources = step["resources"]
        if resources:
            resource = resources[0]
            if isinstance(resource, dict) and resource.get("url"):
                answer.append(f"Saved resource: {resource.get('title', 'Resource')} — {resource['url']}")
            else:
                answer.append("No source link is saved for this step.")
        else:
            answer.append("No resource is saved for this step.")
        answer.append(f"Current skills on your profile: {', '.join(current_skills) if current_skills else 'none recorded'}.")
        done_names = [step["skill"] for step in steps if step["status"] == "completed"]
        answer.append(f"Completed roadmap steps: {', '.join(done_names) if done_names else 'none'}.")
        answer.append("These are separate records; completing a roadmap step does not automatically add it to current skills.")
        return "\n".join(answer)

    blocked = [step for step in steps if step["status"] != "completed"]
    unmet = ([name for name in blocked[0].get("prerequisites", [])
              if normalize_skill(name) not in current and normalize_skill(name) not in completed]
             if blocked else [])
    return ("The saved roadmap has incomplete steps, but none is currently eligible because prerequisite skills "
            f"are not recorded as current skills or completed roadmap steps. First listed prerequisite(s): {', '.join(unmet) or 'not available'}. "
            "Update prerequisite progress or profile skills, then ask again.")


def _memory_chat_answer(store: MemoryStore, profile: dict[str, Any], prompt: str) -> str | None:
    """Handle narrow questions answerable from local memory without a model call."""
    text = prompt.casefold()
    next_question = (
        "next" in text and any(term in text for term in ("learn", "study", "skill", "step", "focus", "work on"))
    ) or bool(re.search(r"\bwhat should i learn\b", text) and "progress" in text)
    needs_knowledge = bool(re.search(
        r"\b(explain|examples?|in practice|real[- ]world|industry|teach me|what is|how does|how can)\b", text
    ))
    if next_question and not needs_knowledge:
        return _next_roadmap_recommendation(store, profile)

    numeric_progress = bool(re.search(
        r"\b(how many .*?(?:step|skill).*?(?:complete|finish)|(?:progress|roadmap)\s+(?:percentage|percent|summary)|"
        r"show (?:me )?(?:my )?progress|how far along|what is my progress|what's my progress|"
        r"(?:completed|finished) steps?\s*\??)\b", text
    ))
    if numeric_progress:
        summary = store.progress_summary(profile["profile_id"])
        return (f"Saved progress: {summary['completed']} of {summary['total']} roadmap steps completed "
                f"({summary['percent']:.1f}%). This is learner-reported learning progress, not a measure of competence.")
    return None


def _save_local_chat_answer(store: MemoryStore, profile: dict[str, Any], conversation_id: str,
                            prompt: str, answer: str) -> None:
    user_message_id = store.add_user_message(profile["profile_id"], conversation_id, prompt)
    store.complete_turn(profile["profile_id"], conversation_id, user_message_id, answer)


async def run() -> int:
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    print("Welcome to Pathfinders — Find your path. Build your future.\n")
    try:
        store = MemoryStore(CAREERPILOT_DB_PATH)
    except StorageUnavailable as exc:
        print(f"Memory database error: {exc}", file=sys.stderr)
        return 2
    profile = _choose_profile(store)
    if profile is None:
        print("No active profile. Goodbye.")
        return 0
    conversation_id = store.latest_conversation(profile["profile_id"])
    while True:
        _render_menu(profile)
        choice = _ask("Select 1–9: ")
        if choice == "1":
            try:
                service = WorkflowService(store, progress_callback=_workflow_progress)
                outcome = service.start_analysis(profile["profile_id"])
                if outcome.run_status == "completed":
                    coverage = outcome.context.skill_coverage["match_percentage"]
                    print(f"Analysis completed. Curated-list coverage: {coverage:.1f}% (not a measure of ability).")
                    print(f"Saved roadmap: {outcome.context.roadmap_id[:8]}")
                    _print_roadmap(store.get_roadmap(profile["profile_id"]))
                elif outcome.run_status == "retry_pending":
                    print(f"A temporary issue paused this run. Resume it from Workflow status (ID {outcome.context.workflow_id[:8]}).")
                elif outcome.run_status == "cancelled":
                    print("Analysis cancelled at a safe workflow boundary.")
                else:
                    print(f"Analysis failed safely: {outcome.context.error_message}")
                if api_key_status() == "configured":
                    run_ai = (outcome.run_status == "completed" and
                              _ask("Ask Gemini to explain the saved analysis? (y/N): ").casefold() == "y")
                    if run_ai:
                        try:
                            explanation = await service.run_agent_explanation(
                                profile["profile_id"], outcome.context.workflow_id,
                                lambda context, callback: _execute_agent_explanation(store, context, callback),
                            )
                            if explanation.agent_output:
                                print("\n" + explanation.agent_output)
                            if explanation.run_status != "completed":
                                print(f"Explanation status: {explanation.run_status} (workflow {explanation.context.workflow_id[:8]}). "
                                      "The saved roadmap remains available; inspect or resume it from Workflow status.")
                        except Exception as exc:
                            print(f"AI explanation unavailable; deterministic results are saved. ({type(exc).__name__}: {_sanitize_error_text(str(exc))})")
                else:
                    print("Gemini is not configured; deterministic analysis and roadmap are still available.")
            except (WorkflowError, ValueError, StorageUnavailable, RecordNotFound) as exc:
                print(f"Could not complete analysis: {exc}")
        elif choice == "2":
            _print_roadmap(store.get_roadmap(profile["profile_id"]))
        elif choice == "3":
            profile = _update_progress(store, profile)
        elif choice == "4":
            prompt = _ask("You: ")
            if not prompt:
                continue
            try:
                answer = _memory_chat_answer(store, profile, prompt)
                if answer is not None:
                    _save_local_chat_answer(store, profile, conversation_id, prompt, answer)
                    print(f"\nPathfinders: {answer}")
                    continue
            except (RecordNotFound, StorageUnavailable, ValueError) as exc:
                print(f"Could not load saved memory: {exc}")
                continue
            if api_key_status() != "configured":
                print("Gemini is not configured. Set GEMINI_API_KEY in the ignored local .env file to use AI chat.")
                continue
            try:
                from agents import Runner
                server = create_filesystem_server()
                async with server:
                    agent = build_agent(server)
                    answer = await _chat_turn(store, profile, conversation_id, agent, Runner, _debug_hooks(), prompt)
                    print(f"\nPathfinders: {answer}")
            except Exception as exc:
                print(f"Chat turn failed; it was marked incomplete and can be retried. ({type(exc).__name__}: {_sanitize_error_text(str(exc))})")
        elif choice == "5":
            profile = _update_profile(store, profile)
        elif choice == "6":
            profile = _choose_profile(store)
            if profile is None:
                print("Keeping the current profile.")
            else:
                conversation_id = store.latest_conversation(profile["profile_id"])
        elif choice == "7":
            if _ask(f"Delete profile {profile['profile_id'][:8]} and its saved data permanently? Type DELETE to confirm: ") == "DELETE":
                try:
                    store.delete_profile(profile["profile_id"])
                    print("Profile and its saved data deleted.")
                    profile = _choose_profile(store)
                    if profile is None:
                        return 0
                    conversation_id = store.latest_conversation(profile["profile_id"])
                except (RecordNotFound, StorageUnavailable) as exc:
                    print(f"Profile was not deleted: {exc}")
            else:
                print("Deletion cancelled.")
        elif choice == "8":
            await _workflow_menu(store, profile)
        elif choice == "9":
            print("Goodbye.")
            return 0
        else:
            print("Choose a menu item from 1 to 9.")


if __name__ == "__main__":
    try:
        raise SystemExit(asyncio.run(run()))
    except (KeyboardInterrupt, EOFError):
        print("\nGoodbye!")
