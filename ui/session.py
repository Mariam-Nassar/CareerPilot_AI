"""Small helpers for per-browser-session UI state."""

from __future__ import annotations

from collections.abc import MutableMapping
import hashlib

import streamlit as st


PROFILE_KEYS = ("conversation_id", "chat_busy", "latest_workflow_id", "_last_chat_submission")
WIDGET_KEYS = ("selected_page", "profile_switch_selector", "onboarding_profile_choice")


def initialize_session(state: MutableMapping | None = None) -> None:
    session = st.session_state if state is None else state
    if session.pop("_profile_reset_pending", False):
        for key in (*PROFILE_KEYS, *WIDGET_KEYS):
            session.pop(key, None)
    session.setdefault("active_profile_id", None)
    session.setdefault("selected_page", "Dashboard")
    session.setdefault("conversation_id", None)
    session.setdefault("chat_busy", False)
    session.setdefault("latest_workflow_id", None)


def switch_profile(profile_id: str | None, state: MutableMapping | None = None) -> None:
    """Schedule profile-scoped cleanup before the next page/widget render."""
    session = st.session_state if state is None else state
    session["active_profile_id"] = profile_id
    session["_profile_reset_pending"] = True


def navigate_to(page: str) -> None:
    """Set a destination before Streamlit rebuilds the sidebar widgets."""
    st.session_state["selected_page"] = page


def active_profile_id() -> str | None:
    return st.session_state.get("active_profile_id")


def accept_chat_submission(prompt: str, state: MutableMapping | None = None) -> bool:
    """Suppress an identical chat event if Streamlit replays one during rerun."""
    session = st.session_state if state is None else state
    fingerprint = hashlib.sha256(prompt.strip().encode("utf-8")).hexdigest()
    if not prompt.strip() or session.get("_last_chat_submission") == fingerprint:
        return False
    session["_last_chat_submission"] = fingerprint
    return True


def clear_chat_submission(state: MutableMapping | None = None) -> None:
    session = st.session_state if state is None else state
    session.pop("_last_chat_submission", None)
