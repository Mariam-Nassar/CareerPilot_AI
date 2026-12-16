"""CareerPilot AI Streamlit entry point. Run with `streamlit run app.py`."""

from __future__ import annotations

import streamlit as st

from memory_store import RecordNotFound, StorageUnavailable
from ui.session import active_profile_id, initialize_session, switch_profile
from ui.styles import apply_styles
from ui.services import create_store, safe_error
from ui.views import advisor, dashboard, onboarding, progress, resources, roadmap, settings, skill_analysis, workflow_monitor


PAGES = {
    "Dashboard": dashboard.render,
    "Skill Analysis": skill_analysis.render,
    "My Roadmap": roadmap.render,
    "Learning Resources": resources.render,
    "AI Career Advisor": advisor.render,
    "My Progress": progress.render,
    "Workflow Monitor": workflow_monitor.render,
    "Profile Settings": settings.render,
}


def run() -> None:
    st.set_page_config(page_title="CareerPilot AI", page_icon="🧭", layout="wide")
    initialize_session()
    apply_styles()
    try:
        store = create_store()
        profiles = store.list_profiles()
    except (StorageUnavailable, OSError) as exc:
        message, help_text = safe_error(exc)
        st.title("CareerPilot AI")
        st.error(message)
        if help_text:
            st.caption(help_text)
        return

    profile_id = active_profile_id()
    profile = next((item for item in profiles if item["profile_id"] == profile_id), None)
    if profile_id and profile is None:
        switch_profile(None)
        profile_id = None
    if not profile_id:
        onboarding.render(store)
        return

    with st.sidebar:
        st.title("CareerPilot AI")
        st.caption("A practical career learning workspace")
        profile_labels = {item["profile_id"]: f"{item['target_career']} | {item['experience_level'].title()} | {item['profile_id'][:8]}" for item in profiles}
        selected_profile = st.selectbox(
            "Active local profile", list(profile_labels),
            index=list(profile_labels).index(profile_id),
            format_func=lambda value: profile_labels[value], key="profile_switch_selector",
        )
        if selected_profile != profile_id:
            switch_profile(selected_profile)
            st.rerun()
        st.caption(f"Current goal: {profile['target_career']}")
        st.caption("Local profile selector only; not account authentication.")
        page = st.radio("Navigate", list(PAGES), key="selected_page", label_visibility="collapsed")
        st.divider()
        st.caption("Offline skill analysis and saved progress remain available without Gemini.")

    try:
        PAGES[page](store, profile)
    except (RecordNotFound, StorageUnavailable) as exc:
        message, help_text = safe_error(exc)
        st.error(message)
        if help_text:
            st.caption(help_text)
    except Exception:
        # Keep raw tracebacks, prompts, and provider responses out of the interface.
        st.error("This page could not load its saved data. Your existing records have not been intentionally changed.")
        st.caption("Try refreshing the page. If the issue continues, check the local database and application logs.")


if __name__ == "__main__":
    run()
