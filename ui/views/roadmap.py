"""Compact saved roadmap timeline and learner-confirmed progress controls."""

from __future__ import annotations

import streamlit as st

from memory_store import MemoryStore
from tools import normalize_skill
from ui.components import page_heading
from ui.services import safe_error, update_step_progress


def _prerequisite_status(prerequisite: str, profile: dict, roadmap: dict) -> str:
    key = normalize_skill(prerequisite)
    current = {normalize_skill(skill) for skill in profile["current_skills"]}
    if key in current:
        return "Acquired in current profile"
    for step in roadmap["steps"]:
        if normalize_skill(step["skill"]) == key:
            if step["status"] == "completed":
                return "Completed roadmap step (not added to current skills)"
            return f"Planned in roadmap step {step['step_number']}"
    return "Not recorded as acquired or planned"


def render(store: MemoryStore, profile: dict) -> None:
    page_heading("My roadmap", "A practical sequence built from your saved career analysis.")
    roadmap = store.get_roadmap(profile["profile_id"])
    if not roadmap:
        st.info("No roadmap is saved yet. Open Skill Analysis to generate your first learning plan.")
        return
    steps = roadmap["steps"]
    st.write(f"**{roadmap['target_career']}** · {roadmap['coverage_percent']:.1f}% curated skill coverage")
    st.caption("A completed learning step records progress. Adding a skill to your current profile requires a separate confirmation.")
    if not steps:
        st.success("No missing skills remain in this curated starter list.")
    else:
        completed = sum(step["status"] == "completed" for step in steps)
        st.progress(completed / len(steps), text=f"{completed} of {len(steps)} learning steps completed")

    current = {normalize_skill(skill) for skill in profile["current_skills"]}
    completed_keys = {normalize_skill(step["skill"]) for step in steps if step["status"] == "completed"}
    incomplete = [step for step in steps if step["status"] != "completed"]
    next_step = next((step for step in incomplete if all(
        normalize_skill(prereq) in current | completed_keys for prereq in step["prerequisites"])),
        incomplete[0] if incomplete else None)
    if next_step:
        st.success(f"Next eligible step · {next_step['skill']}")

    for step in steps:
        with st.container(border=True):
            st.subheader(f"{step['step_number']}. {step['skill']}")
            st.caption(f"{step['priority'].title()} priority · {step['status'].replace('_', ' ').title()}" +
                       (" · Recommended next step" if step is next_step else ""))
            with st.expander("Learning details and progress", expanded=step is next_step):
                st.markdown(f"**Learning objective:** {step['objective']}")
                st.markdown(f"**Practice activity:** {step['practice_activity']}")
                if step["prerequisites"]:
                    st.markdown("**Prerequisites**")
                    for prerequisite in step["prerequisites"]:
                        st.write(f"- {prerequisite}: {_prerequisite_status(prerequisite, profile, roadmap)}")
                else:
                    st.caption("No prerequisites listed in the career catalog.")
                resources = [item for item in step["resources"] if isinstance(item, dict) and item.get("url")]
                if resources:
                    for resource in resources:
                        st.link_button(resource.get("title", "Open learning resource"), resource["url"])
                else:
                    st.caption("No catalog resource is saved for this step.")
                with st.form(f"progress_{roadmap['roadmap_id']}_{step['step_number']}"):
                    status = st.selectbox("Learning progress", ["not_started", "in_progress", "completed"],
                                          index=["not_started", "in_progress", "completed"].index(step["status"]),
                                          format_func=lambda item: item.replace("_", " ").title(),
                                          key=f"step_status_{roadmap['roadmap_id']}_{step['step_number']}")
                    acquired = False
                    if status == "completed":
                        acquired = st.checkbox(
                            f"I independently acquired {step['skill']} and want it added to my current skills.",
                            key=f"skill_confirmation_{roadmap['roadmap_id']}_{step['step_number']}")
                    submitted = st.form_submit_button("Save progress")
                if submitted:
                    try:
                        update_step_progress(store, profile["profile_id"], step["skill"], status, acquired)
                        st.success("Progress saved." if not acquired else f"{step['skill']} confirmed and added to your current profile skills.")
                        st.rerun()
                    except Exception as exc:
                        message, help_text = safe_error(exc)
                        st.error(message)
                        if help_text:
                            st.caption(help_text)
    active_skills = {normalize_skill(step["skill"]) for step in steps}
    historical = [item["skill"] for item in store.list_skill_progress(profile["profile_id"])
                  if item["confirmed_acquired"] and normalize_skill(item["skill"]) not in active_skills]
    if historical:
        st.subheader("Confirmed acquired skills outside the active roadmap")
        st.write(", ".join(historical))
        st.caption("These are existing learner-confirmed records, shown separately because they are not missing steps in this roadmap.")
