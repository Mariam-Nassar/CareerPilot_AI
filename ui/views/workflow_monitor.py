"""Inspection and control of real persisted workflow runs."""

from __future__ import annotations

import asyncio

import streamlit as st

from config import api_key_status
from memory_store import MemoryStore
from ui.components import page_heading, transition_chart
from ui.services import resume_agent_chat, safe_error
from workflow import WorkflowService


def render(store: MemoryStore, profile: dict) -> None:
    page_heading("Workflow monitor", "Inspect checkpointed analysis, explanations, and coordinated chat runs.")
    rows = store.list_workflows(profile["profile_id"])
    if not rows:
        st.info("No workflow runs are saved for this profile. Generate a roadmap from Skill Analysis to create one.")
        return
    labels = {}
    summary = []
    for row in rows:
        detail = store.get_workflow(profile["profile_id"], row["workflow_id"])
        label = ("Multi-Agent Chat" if detail["context"].get("workflow_purpose") == "multi_agent_chat"
                 else row["workflow_type"].replace("_", " ").title())
        labels[row["workflow_id"]] = label
        summary.append({"Workflow": row["workflow_id"][:8], "Type": label,
                        "State": row["current_state"], "Status": row["run_status"], "Retries": row["retry_count"],
                        "Created": row["created_at"], "Updated": row["updated_at"],
                        "Completed": row["completed_at"] or "—"})
    st.dataframe(summary, width="stretch", hide_index=True)
    by_id = {row["workflow_id"]: row for row in rows}
    selected_id = st.selectbox("Inspect workflow", list(by_id),
                               format_func=lambda value: f"{value[:8]} · {labels[value]} · {by_id[value]['current_state']}")
    service = WorkflowService(store)
    try:
        details = store.get_workflow(profile["profile_id"], selected_id)
        status = service.status(profile["profile_id"], selected_id)
        context = details["context"]
        purpose = context.get("workflow_purpose")
        title = "Multi-Agent Chat" if purpose == "multi_agent_chat" else details["workflow_type"].replace("_", " ").title()
        st.subheader(f"{title} · {status['state']}")
        st.caption(f"ID {selected_id} · Created {status['created_at']} · Updated {status['updated_at']} · Completed {status['completed_at'] or 'not completed'}")
        st.write("**Completed stages:** " + (", ".join(status["completed_stages"]) or "None"))
        st.write(f"**Retry count:** {status['retry_count']}")
        if status["error_message"]:
            st.warning(status["error_message"])
        transitions = store.list_workflow_transitions(profile["profile_id"], selected_id)
        if transitions:
            st.markdown("**Actual recorded state sequence**")
            st.plotly_chart(transition_chart(transitions), width="stretch", config={"displayModeBar": False})
            st.markdown("**Transition event details**")
            for transition in transitions:
                state = transition.get("to_state") or transition.get("from_state") or "event"
                st.write(f"{transition['created_at']} · {transition['event']} · {state}")
            coordination = [item for item in transitions if item["event"] in {
                "supervisor_started", "supervisor_completed", "specialist_selected", "specialist_started",
                "specialist_completed", "delegation_rejected", "tool_started", "tool_completed",
                "recoverable_failure", "bounded_retry_started", "retry_started", "retry_exhausted",
                "final_response_status",
            }]
            if coordination:
                st.markdown("**Agent execution trace**")
                st.dataframe([{
                    "Time": item["created_at"], "Event": item["event"],
                    "Agent / specialist": item.get("details", {}).get("agent_name", item.get("details", {}).get("specialist", "")),
                    "Tool": item.get("details", {}).get("tool_name", ""),
                    "Status": item.get("details", {}).get("status", item.get("details", {}).get("reason", "")),
                } for item in coordination], width="stretch", hide_index=True)
        if context.get("results_validated") and context.get("roadmap_id"):
            with st.expander("View saved structured results"):
                st.json({"roadmap_id": context["roadmap_id"], "matched_skills": context.get("matched_skills", []),
                         "missing_skills": context.get("missing_skills", []),
                         "coverage": context.get("skill_coverage"), "roadmap": context.get("roadmap")})
        eligible = status["status"] in {"running", "retry_pending"}
        left, right = st.columns(2)
        with left:
            if st.button("Resume workflow", disabled=not eligible or
                         (details["workflow_type"] == "agent_explanation" and api_key_status() != "configured"),
                         key=f"resume_{selected_id}"):
                try:
                    with st.spinner("Resuming from the saved workflow checkpoint…"):
                        if details["workflow_type"] == "agent_explanation" and purpose == "multi_agent_chat":
                            answer = resume_agent_chat(store, profile["profile_id"], selected_id)
                            if answer:
                                st.markdown(answer)
                                st.success("Multi-agent chat workflow completed.")
                                st.rerun()
                            else:
                                st.warning("The chat response is still unavailable. Its pending turn remains resumable from this workflow.")
                        elif details["workflow_type"] == "agent_explanation":
                            from main import _execute_agent_explanation
                            result = asyncio.run(service.resume_agent_explanation(
                                profile["profile_id"], selected_id,
                                lambda context_value, callback: _execute_agent_explanation(store, context_value, callback)))
                            if result.agent_output:
                                st.markdown(result.agent_output)
                        else:
                            result = service.resume(profile["profile_id"], selected_id)
                    st.success(f"Workflow ended in {result.context.state.value} / {result.run_status}.")
                    st.rerun()
                except Exception as exc:
                    message, help_text = safe_error(exc)
                    st.error(message)
                    if help_text:
                        st.caption(help_text)
        with right:
            if st.button("Cancel workflow", disabled=not eligible, key=f"cancel_{selected_id}"):
                try:
                    result = service.cancel(profile["profile_id"], selected_id)
                    if purpose == "multi_agent_chat" and context.get("conversation_id") and context.get("user_message_id"):
                        store.fail_turn(profile["profile_id"], context["conversation_id"],
                                        int(context["user_message_id"]))
                    st.success(f"Cancellation recorded at the safe workflow boundary: {result.context.state.value}.")
                    st.rerun()
                except Exception as exc:
                    message, help_text = safe_error(exc)
                    st.error(message)
                    if help_text:
                        st.caption(help_text)
        st.caption("Cancellation is recorded at a workflow boundary. It cannot interrupt an in-flight external Gemini request immediately.")
    except Exception as exc:
        message, help_text = safe_error(exc)
        st.error(message)
        if help_text:
            st.caption(help_text)
