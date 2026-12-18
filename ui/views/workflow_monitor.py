"""Inspection and control of real persisted workflow runs."""

from __future__ import annotations

import asyncio

import streamlit as st

from config import api_key_status
from memory_store import MemoryStore
from ui.components import page_heading
from ui.services import resume_agent_chat, safe_error
from workflow import WorkflowService


def _group_timeline_events(transitions: list[dict]) -> list[dict]:
    """Group adjacent tool start/completion records under their executing agent."""
    grouped: list[dict] = []
    for transition in transitions:
        event = transition.get("event", "event")
        details = transition.get("details", {})
        if event in {"tool_started", "tool_completed"}:
            agent = details.get("agent_name") or details.get("specialist") or "Agent"
            if grouped and grouped[-1].get("kind") == "tools" and grouped[-1]["agent"] == agent:
                tool = details.get("tool_name")
                if tool and tool not in grouped[-1]["tools"]:
                    grouped[-1]["tools"].append(tool)
                grouped[-1]["created_at"] = transition.get("created_at", grouped[-1]["created_at"])
                continue
            grouped.append({"kind": "tools", "agent": agent,
                            "tools": [details["tool_name"]] if details.get("tool_name") else [],
                            "created_at": transition.get("created_at", ""),
                            "state": transition.get("to_state") or transition.get("from_state") or "event"})
            continue
        grouped.append({"kind": "event", "event": event, "details": details,
                        "created_at": transition.get("created_at", ""),
                        "state": transition.get("to_state") or transition.get("from_state") or "event"})
    return grouped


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
            timeline = _group_timeline_events(transitions)
            visible_transitions = timeline[-12:]
            for index, item in enumerate(visible_transitions):
                state = item["state"]
                if item["kind"] == "tools":
                    label = f"Tool executions · {item['agent']}"
                    detail_text = ", ".join(item["tools"]) or "Tool event recorded"
                else:
                    label = item["event"].replace("_", " ").title()
                    who = item["details"].get("specialist") or item["details"].get("agent_name")
                    detail_text = who or "Workflow event"
                with st.container(border=True):
                    st.markdown(f"**{index + 1}. {label}**")
                    st.caption(f"{detail_text} · {state.replace('_', ' ').title()} · {item['created_at']}")
            if len(transitions) > len(visible_transitions):
                st.caption(f"Showing {len(visible_transitions)} timeline stages from {len(transitions)} recorded events.")
            with st.expander("Full recorded event details"):
                st.dataframe([{"Time": item["created_at"], "Event": item["event"],
                               "State": item.get("to_state") or item.get("from_state") or "event",
                               "Details": str(item.get("details", {}))}
                              for item in transitions], width="stretch", hide_index=True)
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
