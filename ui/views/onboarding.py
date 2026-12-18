"""Local profile selection and first-run setup."""

from __future__ import annotations

import streamlit as st

from config import SUPPORTED_EXPERIENCE_LEVELS
from memory_store import MemoryStore
from ui.services import create_profile, safe_error
from ui.session import switch_profile


def render(store: MemoryStore, *, show_profile_selection: bool = True) -> None:
    st.markdown('<div class="brand-kicker">AI-Powered Career Development Platform</div>', unsafe_allow_html=True)
    st.title("Pathfinders")
    st.subheader("Find your path. Build your future.")
    st.write("Pathfinders turns a career goal into a clear, achievable learning roadmap. Your profiles and progress stay in the local SQLite database on this machine.")
    st.info("Profile selection is local convenience only; it is not account authentication. Avoid entering personal identifiers.")
    career_columns = st.columns(3)
    for column, title, description in zip(career_columns,
            ["AI Engineer", "Data Scientist", "Data Analyst"],
            ["Build intelligent applications and machine learning systems.",
             "Explore data, statistics, and predictive modeling.",
             "Turn business data into clear, useful insights."]):
        with column, st.container(border=True):
            st.markdown(f"### {title}")
            st.caption(description)
    st.caption("Start with a skill comparison, build a prerequisite-aware roadmap, get AI guidance, and track learning progress.")
    profiles = store.list_profiles()
    left, right = st.columns([1, 1])
    with left, st.container(border=True):
        st.subheader("Continue with a profile")
        if not show_profile_selection or not profiles:
            st.caption("No local profiles yet. Create one to get started.")
        else:
            by_id = {profile["profile_id"]: profile for profile in profiles}
            selected = st.selectbox(
                "Choose a local profile", list(by_id),
                format_func=lambda pid: f"{by_id[pid]['target_career']} · {by_id[pid]['experience_level'].title()} · {len(by_id[pid]['current_skills'])} skills",
                key="onboarding_profile_choice",
            )
            if st.button("Open profile", type="primary", width="stretch"):
                switch_profile(selected)
                st.rerun()
    with right, st.container(border=True):
        st.subheader("Build your learning plan")
        st.progress(0.33, text="Step 1 of 3 · Choose a path and share your starting point")
        with st.form("new_profile_form", clear_on_submit=True):
            career = st.selectbox("Target career", ["AI Engineer", "Data Scientist", "Data Analyst"])
            skills = st.text_area("Current skills", placeholder="Python, SQL, Git", help="Separate skills with commas, semicolons, or new lines. Duplicate labels are removed.")
            experience = st.selectbox("Experience level", [value.title() for value in SUPPORTED_EXPERIENCE_LEVELS])
            submitted = st.form_submit_button("Create profile", type="primary", width="stretch")
        if submitted:
            try:
                profile = create_profile(store, career, skills, experience)
                switch_profile(profile["profile_id"])
                st.success("Your local profile is ready.")
                st.rerun()
            except Exception as exc:
                message, help_text = safe_error(exc)
                st.error(message)
                if help_text:
                    st.caption(help_text)
