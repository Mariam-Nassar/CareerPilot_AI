"""Local profile editing, switching, and explicitly confirmed deletion."""

from __future__ import annotations

import streamlit as st

from config import SUPPORTED_EXPERIENCE_LEVELS
from memory_store import MemoryStore
from ui.components import page_heading
from ui.session import switch_profile
from ui.services import safe_error


def render(store: MemoryStore, profile: dict) -> None:
    page_heading("Profile settings", "Manage this local learning profile and its saved data.")
    st.info("Local profile selection is not authentication. Profiles are stored in the local SQLite database on this machine.")
    with st.form("edit_profile"):
        career = st.selectbox("Target career", ["AI Engineer", "Data Scientist", "Data Analyst"],
                              index=["AI Engineer", "Data Scientist", "Data Analyst"].index(profile["target_career"]))
        skills = st.text_area("Current skills", value=", ".join(profile["current_skills"]),
                              help="Separate skill labels with commas, semicolons, or new lines.")
        level = st.selectbox("Experience level", [value.title() for value in SUPPORTED_EXPERIENCE_LEVELS],
                             index=[value.title() for value in SUPPORTED_EXPERIENCE_LEVELS].index(profile["experience_level"].title()))
        submitted = st.form_submit_button("Save profile changes", type="primary")
    if submitted:
        try:
            # The store owns canonical validation and duplicate normalization.
            parsed = [part.strip() for part in skills.replace(";", ",").replace("\n", ",").split(",") if part.strip()]
            updated = store.update_profile(profile["profile_id"], career=career, skills=parsed, experience=level)
            st.success("Profile updated. Existing workflows with an old fingerprint will be rejected if resumed.")
            st.session_state["active_profile_id"] = updated["profile_id"]
            st.rerun()
        except Exception as exc:
            message, help_text = safe_error(exc)
            st.error(message)
            if help_text:
                st.caption(help_text)
    st.subheader("Switch profile")
    profiles = store.list_profiles()
    alternatives = [item for item in profiles if item["profile_id"] != profile["profile_id"]]
    if alternatives:
        selected = st.selectbox("Other local profiles", alternatives, format_func=lambda item: f"{item['target_career']} · {item['experience_level'].title()} · {item['profile_id'][:8]}")
        if st.button("Switch to selected profile"):
            switch_profile(selected["profile_id"])
            st.rerun()
    else:
        st.caption("This is the only local profile.")
    st.divider()
    st.subheader("Delete this profile")
    st.warning("Deleting a profile permanently removes its conversations, roadmaps, progress, and workflow records from this local database.")
    confirmation = st.text_input('Type DELETE to confirm', key="delete_profile_confirmation")
    if st.button("Delete profile permanently", type="secondary", disabled=confirmation != "DELETE"):
        try:
            store.delete_profile(profile["profile_id"])
            switch_profile(None)
            st.rerun()
        except Exception as exc:
            message, help_text = safe_error(exc)
            st.error(message)
            if help_text:
                st.caption(help_text)
