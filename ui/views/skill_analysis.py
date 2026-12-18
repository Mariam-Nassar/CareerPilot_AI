"""Deterministic skill analysis and separately requested Gemini explanation."""

from __future__ import annotations

import streamlit as st

from config import api_key_status
from memory_store import MemoryStore
from ui.components import metric_row, page_heading, skill_chips
from ui.services import explain_workflow, profile_analysis, roadmap_matches_profile, safe_error
from workflow import WorkflowService


def render(store: MemoryStore, profile: dict) -> None:
    page_heading("Skill analysis", "Compare your current profile with the selected career's curated starter skills.")
    values = profile_analysis(profile)
    analysis = values["analysis"]
    coverage = values["coverage"]
    metric_row([("Coverage", f"{coverage['match_percentage']:.1f}%", coverage["interpretation"]),
                ("Matched", len(analysis["matched_skills"]), None),
                ("Missing", len(analysis["missing_skills"]), None)])
    st.caption(f"**Current profile skills:** {', '.join(profile['current_skills']) or 'None recorded'}")
    st.caption(f"**Additional skills:** {', '.join(analysis['additional_skills']) or 'None outside the curated list'}")
    st.info(values["career"]["description"])
    left, right = st.columns(2)
    with left, st.container(border=True):
        st.markdown("**Matched skills**")
        skill_chips(analysis["matched_skills"], kind="matched")
    with right, st.container(border=True):
        st.markdown("**Skills to learn**")
        skill_chips(analysis["missing_skills"], kind="missing")
    with st.expander("Additional skills and curated requirements"):
        st.markdown("**Additional skills in your profile**")
        skill_chips(analysis["additional_skills"], kind="additional")
        st.markdown("**Required skills in this starter list**")
        st.write(", ".join(values["career"]["required_skills"]))
    st.caption("This coverage compares your skills with a small curated list. It does not estimate competence or employability.")

    latest = st.session_state.get("latest_workflow_id")
    if st.button("Generate or refresh my roadmap", type="primary", key="start_analysis"):
        try:
            unfinished = next((row for row in store.list_workflows(
                profile["profile_id"], interrupted_only=True
            ) if row["workflow_type"] == "career_analysis"), None)
            if unfinished:
                latest = unfinished["workflow_id"]
                st.session_state["latest_workflow_id"] = latest
                st.info(f"An unfinished analysis already exists ({latest[:8]}). Resume or cancel it in Workflow Monitor to avoid creating a duplicate.")
            else:
                with st.status("Running the deterministic career workflow...", expanded=True) as status_box:
                    service = WorkflowService(
                        store,
                        progress_callback=lambda context: status_box.write(
                            context.state.value.replace("_", " ").title()
                        ),
                    )
                    outcome = service.start_analysis(profile["profile_id"])
                    st.session_state["latest_workflow_id"] = outcome.context.workflow_id
                    latest = outcome.context.workflow_id
                    state = "complete" if outcome.run_status == "completed" else "error"
                    status_box.update(label=f"Workflow {outcome.context.state.value}", state=state)
                if outcome.run_status == "completed":
                    st.success(f"Roadmap saved with {len(outcome.context.roadmap['steps'])} steps.")
                    st.rerun()
                elif outcome.run_status == "retry_pending":
                    st.warning(f"A temporary issue paused this run. Resume it from Workflow Monitor (ID {outcome.context.workflow_id[:8]}).")
                else:
                    st.error(outcome.context.error_message or f"Workflow ended as {outcome.run_status}.")
        except Exception as exc:
            message, help_text = safe_error(exc)
            st.error(message)
            if help_text:
                st.caption(help_text)

    roadmap = store.get_roadmap(profile["profile_id"])
    if roadmap:
        latest = latest or roadmap.get("workflow_id")
        saved_matches_profile = roadmap_matches_profile(profile, roadmap, analysis)
        st.subheader("Saved analysis")
        st.write(f"{roadmap['target_career']} | {roadmap['coverage_percent']:.1f}% | {len(roadmap['steps'])} active steps")
        if not saved_matches_profile:
            st.warning("This saved roadmap reflects an earlier profile. Refresh the analysis before requesting a Gemini explanation.")
        if api_key_status() != "configured":
            st.caption("Add a Gemini key to .env to request an optional explanation. Your deterministic roadmap is available offline.")
        if latest and saved_matches_profile:
            if st.button("Ask Gemini to explain this saved analysis", disabled=api_key_status() != "configured", key="explain_saved_analysis"):
                try:
                    with st.spinner("Asking Gemini to explain your saved analysis..."):
                        explanation = explain_workflow(store, profile["profile_id"], latest)
                    st.markdown(explanation)
                except Exception as exc:
                    message, help_text = safe_error(exc)
                    st.error("The explanation could not be completed. Your saved roadmap remains available.")
                    if help_text:
                        st.caption(help_text)

        with st.expander("Career requirements"):
            st.write(", ".join(values["career"]["required_skills"]))
