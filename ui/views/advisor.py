"""Persistent chat UI backed by existing memory routing and the Gemini agent."""

from __future__ import annotations

import streamlit as st

from memory_store import MemoryStore
from ui.components import page_heading
from ui.services import chat_history, safe_error as service_error, send_chat_message
from ui.session import accept_chat_submission, clear_chat_submission


EXAMPLES = [
    "What should I learn next?",
    "Explain my skill gaps.",
    "Why should I learn Machine Learning before Deep Learning?",
    "Recommend resources based on my roadmap.",
    "What have I completed so far?",
]


def render(store: MemoryStore, profile: dict) -> None:
    page_heading("AI Career Advisor", "Ask about your career path, saved plan, or learning questions.")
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
    with st.expander("Try an example prompt"):
        for prompt in EXAMPLES:
            st.write(f"• {prompt}")
    prompt = st.chat_input("Ask CareerPilot about your next step…", disabled=st.session_state.get("chat_busy", False))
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
            with st.spinner("CareerPilot is working…"):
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
