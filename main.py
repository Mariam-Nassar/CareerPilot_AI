"""Terminal entry point for CareerPilot AI."""

from __future__ import annotations

import asyncio
import logging
import re
import sys
import traceback

from config import GEMINI_MODEL, SUPPORTED_EXPERIENCE_LEVELS, api_key_status, get_career
from agent import build_agent, create_filesystem_server

logger = logging.getLogger("careerpilot")


def _ask(prompt: str) -> str:
    return input(prompt).strip()


def _safe_result_summary(tool_name: str, result: object) -> str:
    """Summarize a tool result without logging full contents or request data."""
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
    if tool_name in {"read_text_file", "read_file"}:
        return "career file contents received"
    return f"keys={','.join(sorted(str(key) for key in value.keys())[:8])}"


def _sanitize_error_text(value: str) -> str:
    """Remove credentials and authorization values from diagnostics."""
    import os

    secret = os.getenv("GEMINI_API_KEY", "").strip()
    if secret:
        value = value.replace(secret, "[REDACTED]")
    value = re.sub(r"(?i)(authorization\s*[:=]\s*bearer\s+)\S+", r"\1[REDACTED]", value)
    value = re.sub(r"(?i)(api[_-]?key\s*[:=]\s*)\S+", r"\1[REDACTED]", value)
    value = re.sub(r"AIza[0-9A-Za-z_-]{20,}", "[REDACTED]", value)
    return value


def _tool_call_ids(items: object, *, outputs: bool) -> set[str]:
    """Extract internal tool IDs from SDK input/output items for matching checks."""
    found: set[str] = set()
    for item in items if isinstance(items, (list, tuple)) else []:
        if isinstance(item, dict):
            kind = item.get("type")
            call_id = item.get("call_id") if outputs or kind in {"function_call_output", "mcp_call_output"} else None
        else:
            kind = getattr(item, "type", None)
            call_id = getattr(item, "call_id", None) if outputs or kind in {"function_call_output", "mcp_call_output"} else None
        if call_id:
            found.add(str(call_id))
    return found


async def run() -> int:
    """Collect a profile and run a conversational agent session."""
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    print("Welcome to CareerPilot AI\n")
    careers = ["AI Engineer", "Data Scientist", "Data Analyst"]
    print("Supported careers: " + ", ".join(careers))
    career_title = _ask("Enter your target career: ")
    career = get_career(career_title)
    if career is None:
        print("Please choose one of: " + ", ".join(careers))
        return 2
    skills = _ask("Enter your current skills (comma-separated; press Enter for none): ")
    experience = _ask("Enter your experience level (Beginner, Intermediate, Advanced): ")
    if experience.casefold() not in SUPPORTED_EXPERIENCE_LEVELS:
        print("Please choose Beginner, Intermediate, or Advanced.")
        return 2
    key_status = api_key_status()
    if key_status == "missing":
        print("GEMINI_API_KEY is missing. Add it to a local .env file before starting an AI session.")
        return 2
    if key_status == "placeholder":
        print("GEMINI_API_KEY still contains the example placeholder. Replace it with a valid key in .env.")
        return 2
    try:
        from agents import Runner
    except ImportError:
        print("Required Gemini/Agents SDK packages are missing. Install dependencies with: python -m pip install -r requirements.txt")
        return 2
    user_skills = [skill.strip() for skill in skills.split(",") if skill.strip()]
    server = create_filesystem_server()
    try:
        from agents import RunHooks, Runner

        class CareerPilotDebugHooks(RunHooks):
            """Log safe turn and tool metadata without inputs or credentials."""

            async def on_agent_start(self, context, agent) -> None:
                logger.info("Agent run started: %s", agent.name)

            async def on_llm_start(self, context, agent, system_prompt, input_items) -> None:
                context.context.setdefault("careerpilot_turn", 0)
                context.context["careerpilot_turn"] += 1
                logger.info("Agent execution turn %s: requesting model response", context.context["careerpilot_turn"])
                result_ids = _tool_call_ids(input_items, outputs=False)
                expected_ids = context.context.pop("careerpilot_pending_tool_ids", set())
                if result_ids or expected_ids:
                    logger.info("Preceding Gemini tool call IDs are present in history: %s",
                                bool(result_ids) and expected_ids.issubset(result_ids))

            async def on_llm_end(self, context, agent, response) -> None:
                pending = set()
                for item in getattr(response, "output", []):
                    item_type = getattr(item, "type", None)
                    if item_type in {"function_call", "mcp_call"}:
                        call_id = getattr(item, "call_id", None)
                        if call_id:
                            pending.add(str(call_id))
                        name = getattr(item, "name", None) or getattr(item, "tool_name", "unknown")
                        raw_arguments = getattr(item, "arguments", None)
                        try:
                            argument_keys = sorted(__import__("json").loads(raw_arguments).keys()) if raw_arguments else []
                        except (ValueError, TypeError, AttributeError):
                            argument_keys = []
                        logger.info("Gemini returned tool call %s; call_id=%s; argument keys=%s",
                                    name, call_id or "<missing>", argument_keys)
                context.context["careerpilot_pending_tool_ids"] = pending

            async def on_tool_start(self, context, agent, tool) -> None:
                turn = getattr(context, "turn_number", "unknown")
                tool_name = getattr(tool, "name", type(tool).__name__)
                seen = context.context.setdefault("careerpilot_tool_calls", {})
                seen[tool_name] = seen.get(tool_name, 0) + 1
                repeat = " (repeat call)" if seen[tool_name] > 1 else ""
                turn = context.context.get("careerpilot_turn", "unknown")
                logger.info("Turn %s tool call: %s%s", turn, tool_name, repeat)
                if seen[tool_name] == 2:
                    logger.warning("Tool %s has been called more than once in this run", tool_name)

            async def on_tool_end(self, context, agent, tool, result) -> None:
                tool_name = getattr(tool, "name", type(tool).__name__)
                logger.info("Tool result received: %s (%s)", tool_name, _safe_result_summary(tool_name, result))

            async def on_agent_end(self, context, agent, output) -> None:
                seen = context.context.get("careerpilot_tool_calls", {})
                logger.info("Tool call summary: %s", seen)
                logger.info("Final response generated by %s", agent.name)

        hooks = CareerPilotDebugHooks()
        async with server:
            agent = build_agent(server)
            print(f"Using Gemini model: {GEMINI_MODEL}")
            prompt = (f"Target career: {career['title']}\nCurrent skills: {user_skills}\n"
                      f"Experience level: {experience.title()}\n"
                      "Retrieve the career entry from data/careers.json with MCP, then use all appropriate Python tools. "
                      "Present the results with the requested profile summary and roadmap.")
            result = await Runner.run(agent, prompt, context={}, max_turns=12, hooks=hooks)
            print("\n" + result.final_output)
            print("\nAsk a follow-up question, or type 'exit' to quit.")
            while True:
                message = _ask("\nYou: ")
                if message.casefold() in {"exit", "quit"}:
                    break
                if not message:
                    continue
                follow_up_input = result.to_input_list() + [{"role": "user", "content": message}]
                result = await Runner.run(agent, follow_up_input, context={}, max_turns=12, hooks=hooks)
                print(f"\nCareerPilot: {result.final_output}")
    except Exception as exc:  # Surface the original diagnostic, redacting only credential material.
        try:
            from agents import MaxTurnsExceeded
            if isinstance(exc, MaxTurnsExceeded):
                logger.error("Agent run reached the configured 12-turn limit")
        except ImportError:
            pass
        safe_message = _sanitize_error_text(str(exc))
        safe_traceback = _sanitize_error_text("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
        logger.error("Unhandled %s: %s", type(exc).__name__, safe_message)
        logger.error("Sanitized traceback:\n%s", safe_traceback)
        print(f"CareerPilot error ({type(exc).__name__}): {safe_message}", file=sys.stderr)
        print("Check internet access, Node.js/npm, the package command, GEMINI_MODEL, and your Gemini API key, then retry.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(asyncio.run(run()))
    except (KeyboardInterrupt, EOFError):
        print("\nGoodbye!")
