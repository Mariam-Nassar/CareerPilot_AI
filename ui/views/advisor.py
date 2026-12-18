"""Persistent chat UI backed by existing memory routing and the Gemini agent."""

from __future__ import annotations

import os

import streamlit as st

from memory_store import MemoryStore
from ui.components import page_heading
from ui.services import (chat_history, latest_agent_chat_execution,
                         safe_error as service_error, send_chat_message)
from ui.session import accept_chat_submission, clear_chat_submission


EXAMPLES = [
    "What should I learn next?",
    "Explain my skill gaps.",
    "Why should I learn Machine Learning before Deep Learning?",
    "Recommend resources based on my roadmap.",
    "What have I completed so far?",
]


def _set_suggested_prompt(prompt: str) -> None:
    st.session_state["_suggested_prompt"] = prompt


def render(store: MemoryStore, profile: dict) -> None:
    page_heading("AI Career Advisor", "Ask about your career path, saved plan, or learning questions.")
    st.markdown("### Your learning companion")
    st.caption("Your completed chat turns are restored from this profile's local history. Gemini chat requires a configured API key; simple progress and next-step answers work offline.")
    profile_id = profile["profile_id"]
    try:
        conversation_id, history = chat_history(store, profile_id)
        st.session_state["conversation_id"] = conversation_id
    except Exception as exc:
        message, help_text = service_error(exc)
        st.error(message)
        if help_text:
            st.caption(help_text)
        return
    for item in history:
        with st.chat_message(item["role"]):
            st.markdown(item["content"])
    if not history:
        st.info(f"Welcome to Pathfinders. I can help you plan your {profile['target_career']} learning journey, explain your saved roadmap, and answer career learning questions.")
    execution = (None if os.getenv("CAREERPILOT_AGENT_MODE", "multi_agent").strip().casefold() == "single_agent"
                 else latest_agent_chat_execution(store, profile_id))
    if execution:
        with st.expander("Latest agent execution", expanded=False):
            events = execution["events"]
            selected = list(dict.fromkeys(item.get("specialist", "").replace("_", " ").title()
                        for item in events if item["event"] == "specialist_selected"))
            tools = list(dict.fromkeys(item.get("tool_name", "") for item in events
                                       if item["event"] == "tool_completed" and item.get("tool_name")))
            supervisor_ran = any(item["event"] == "supervisor_started" for item in events)
            st.write("**Supervisor:** " + ("Pathfinders Advisor" if supervisor_ran else "Not started"))
            st.write("**Specialists:** " + (", ".join(selected) if selected else "None delegated"))
            st.write("**Tools used:** " + (", ".join(tools) if tools else "None recorded"))
            duration = execution.get("duration_seconds")
            duration_text = f" · **Duration:** {duration:.1f}s" if duration is not None else ""
            st.write(f"**Status:** {execution['status']} · **Retries:** {execution['retry_count']}{duration_text}")
            if events:
                st.caption("Trace is derived from persisted workflow events; internal reasoning is not stored.")
    if not history:
        prompt_columns = st.columns(3)
        for column, example in zip(prompt_columns, EXAMPLES[:3]):
            column.button(example, on_click=_set_suggested_prompt, args=(example,), use_container_width=True)
    with st.expander("More example prompts"):
        for example in EXAMPLES[3:]:
            st.write(f"• {example}")
    prompt = st.session_state.pop("_suggested_prompt", None)
    prompt = prompt or st.chat_input("Ask Pathfinders about your next step…", disabled=st.session_state.get("chat_busy", False))
    if not prompt:
        clear_chat_submission()
        return
    if not accept_chat_submission(prompt):
        st.info("That chat submission was already handled. Enter a new message when you are ready.")
        clear_chat_submission()
        return
    st.session_state["chat_busy"] = True
    succeeded = False
    try:
        with st.chat_message("user"):
            st.markdown(prompt)
        with st.chat_message("assistant"):
            with st.spinner("Pathfinders is preparing your answer…"):
                answer, used_model = send_chat_message(store, profile, prompt)
            st.markdown(answer)
            if not used_model:
                st.caption("Answered from your saved local profile and progress.")
            succeeded = True
    except Exception as exc:
        message, help_text = service_error(exc)
        with st.chat_message("assistant"):
            st.error(message)
            if help_text:
                st.caption(help_text)
        clear_chat_submission()
    finally:
        st.session_state["chat_busy"] = False
    if succeeded:
        st.rerun()
