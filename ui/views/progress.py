"""Current roadmap progress and user-confirmed acquired skills."""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from memory_store import MemoryStore
from ui.components import metric_row, page_heading
from ui.services import profile_analysis


def render(store: MemoryStore, profile: dict) -> None:
    page_heading("My progress", "Track learning steps separately from skills you have confirmed acquiring.")
    roadmap = store.get_roadmap(profile["profile_id"])
    progress = store.progress_summary(profile["profile_id"])
    history = store.list_skill_progress(profile["profile_id"])
    current = profile["current_skills"]
    steps = (roadmap or {}).get("steps", [])
    completed = [step["skill"] for step in steps if step["status"] == "completed"]
    underway = [step["skill"] for step in steps if step["status"] == "in_progress"]
    remaining = [step["skill"] for step in steps if step["status"] == "not_started"]
    metric_row([("Active roadmap", f"{progress['percent']:.1f}%", "Share of active roadmap steps marked completed."),
                ("Completed steps", len(completed), None), ("In progress", len(underway), None),
                ("Still to start", len(remaining), None)])
    if roadmap and steps:
        figure = go.Figure(go.Bar(
            x=[len(completed), len(underway), len(remaining)], y=["Steps"], orientation="h",
            marker={"color": ["#16A34A", "#4F46E5", "#CBD5E1"]},
            text=[len(completed), len(underway), len(remaining)], textposition="inside",
            hovertemplate="%{x} steps<extra></extra>"))
        figure.update_layout(barmode="stack", showlegend=False, xaxis={"visible": False}, yaxis={"visible": False},
                             height=120, margin={"l": 8, "r": 8, "t": 12, "b": 12})
        st.plotly_chart(figure, width="stretch", config={"displayModeBar": False})
    elif not roadmap:
        st.info("Generate a roadmap to begin tracking active learning steps.")
    st.subheader("Current profile skills")
    st.write(", ".join(current) if current else "No skills recorded yet.")
    st.subheader("Completed learning steps")
    st.write(", ".join(completed) if completed else "No active roadmap steps are marked completed.")
    st.subheader("In progress")
    st.write(", ".join(underway) if underway else "No active steps are in progress.")
    st.subheader("Remaining steps")
    st.write(", ".join(remaining) if remaining else "No steps remain to start.")
    confirmed = [row["skill"] for row in history if row["confirmed_acquired"]]
    st.subheader("Confirmed acquired skills")
    if confirmed:
        st.write(", ".join(confirmed))
        st.caption("These are skills explicitly confirmed by the learner. They may already appear in current profile skills and are kept separately from the active roadmap.")
    else:
        st.caption("No acquired-skill confirmations are recorded yet.")
    coverage = profile_analysis(profile)["coverage"]["match_percentage"]
    st.metric("Current profile's curated-list coverage", f"{coverage:.1f}%")
    st.caption("Marking a learning activity complete updates roadmap progress. Confirming independent skill acquisition is a separate choice that adds the skill to your profile and recalculates coverage in the next analysis.")
