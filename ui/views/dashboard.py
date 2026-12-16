"""Personalized overview built from the selected profile's saved data."""

from __future__ import annotations

import streamlit as st

from memory_store import MemoryStore
from ui.components import coverage_chart, metric_row, page_heading, roadmap_chart
from ui.services import dashboard_data


def render(store: MemoryStore, profile: dict) -> None:
    data = dashboard_data(store, profile)
    page_heading("Your learning dashboard", f"A focused view of your {profile['target_career']} learning plan.")
    progress = data["progress"]
    coverage = data["coverage"]
    metric_row([
        ("Curated skill coverage", f"{coverage['match_percentage']:.1f}%", "Coverage of this project's curated starter list; not a measure of ability."),
        ("Matched skills", len(data["analysis"]["matched_skills"]), None),
        ("Skills to explore", len(data["analysis"]["missing_skills"]), None),
        ("Roadmap completed", f"{progress['percent']:.1f}%", "Learner-reported progress on the active saved roadmap."),
    ])
    st.caption(f"{profile['target_career']} · {profile['experience_level'].title()} · Current profile skills: {', '.join(profile['current_skills']) or 'None recorded'}")
    if data["roadmap"] and not data["roadmap_current"]:
        st.warning("Your profile has changed since this roadmap was saved. Its progress remains available; refresh the analysis to align a new roadmap with your current profile.")
    left, right = st.columns(2)
    with left, st.container(border=True):
        st.subheader("Skill coverage")
        st.plotly_chart(coverage_chart(len(data["analysis"]["matched_skills"]), len(data["analysis"]["missing_skills"])), width="stretch", config={"displayModeBar": False})
        st.caption("Matched skills are compared against a small curated list, not job-market requirements.")
    with right, st.container(border=True):
        st.subheader("Active roadmap progress")
        counts = data["step_counts"]
        if data["roadmap"] and data["roadmap"]["steps"]:
            st.plotly_chart(roadmap_chart(counts["completed"], counts["in_progress"], counts["not_started"]), width="stretch", config={"displayModeBar": False})
            st.caption(f"{counts['completed']} completed · {counts['in_progress']} in progress · {counts['not_started']} not started")
        else:
            st.info("No learning steps are saved yet. Run a skill analysis to build a roadmap.")
    left, right = st.columns([1.25, 1])
    with left, st.container(border=True):
        st.subheader("Recommended next step")
        if data["roadmap_current"]:
            st.markdown(data["recommendation"])
        elif data["roadmap"]:
            st.write("Refresh your skill analysis to get a next-step suggestion for the current profile.")
        else:
            st.write(data["recommendation"])
    with right, st.container(border=True):
        st.subheader("Latest workflow")
        workflow = data["latest_workflow"]
        if workflow:
            st.write(f"**{workflow['workflow_type'].replace('_', ' ').title()}**")
            st.write(f"{workflow['current_state']} · {workflow['run_status']}")
            st.caption(f"Updated {workflow['updated_at']}")
        else:
            st.caption("Your workflow activity will appear here.")
