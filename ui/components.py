"""Reusable UI elements and charts built from persisted application values."""

from __future__ import annotations

from html import escape
from typing import Any

import plotly.graph_objects as go
import streamlit as st


def page_heading(title: str, subtitle: str) -> None:
    st.markdown('<div class="brand-kicker">PATHFINDERS · YOUR LEARNING WORKSPACE</div>', unsafe_allow_html=True)
    st.title(title)
    st.caption(subtitle)


def metric_row(items: list[tuple[str, Any, str | None]]) -> None:
    columns = st.columns(len(items))
    for column, (label, value, help_text) in zip(columns, items):
        with column:
            st.metric(label, value, help=help_text)


def coverage_chart(matched: int, missing: int) -> go.Figure:
    figure = go.Figure(go.Pie(
        labels=["Matched", "Still to learn"], values=[matched, missing], hole=0.66,
        marker={"colors": ["#047857", "#D1E5DB"]}, textinfo="label+value",
        hovertemplate="%{label}: %{value}<extra></extra>",
    ))
    figure.update_layout(showlegend=False, margin={"l": 8, "r": 8, "t": 16, "b": 8},
                         height=280, annotations=[{"text": f"{matched + missing}<br>skills", "showarrow": False,
                                                  "font": {"size": 18, "color": "#142D24"}}])
    return figure


def roadmap_chart(completed: int, in_progress: int, remaining: int) -> go.Figure:
    figure = go.Figure(go.Bar(
        x=[completed, in_progress, remaining], y=["Roadmap steps"], orientation="h",
        marker={"color": ["#047857", "#D97706", "#D1E5DB"]},
        text=[completed, in_progress, remaining], textposition="inside",
        hovertemplate="%{x} steps<extra></extra>",
    ))
    figure.update_layout(barmode="stack", showlegend=False, xaxis={"visible": False},
                         yaxis={"visible": False}, margin={"l": 8, "r": 8, "t": 16, "b": 16}, height=120)
    return figure


def transition_chart(transitions: list[dict[str, Any]]) -> go.Figure:
    labels = []
    hover = []
    for item in transitions:
        origin = item.get("from_state") or "start"
        target = item.get("to_state") or origin
        labels.append(f"{item.get('event', 'event').replace('_', ' ')}<br>{target}")
        hover.append(f"{origin} -> {target}<br>{item.get('created_at', '')}")
    figure = go.Figure(go.Scatter(
        x=list(range(len(transitions))), y=[0] * len(transitions), mode="markers+text",
        marker={"size": 18, "color": "#047857"}, text=labels, textposition="top center",
        customdata=hover, hovertemplate="%{customdata}<extra></extra>"))
    figure.update_layout(showlegend=False, xaxis={"visible": False}, yaxis={"visible": False},
                         margin={"l": 16, "r": 16, "t": 80, "b": 30}, height=180)
    return figure


def display_safe_error(message: str, *, help_text: str | None = None) -> None:
    st.error(message)
    if help_text:
        st.caption(help_text)


def recommendation_card(recommendation: str) -> bool:
    """Render saved recommendation fields separately; return whether it was structured."""
    fields = {}
    labels = {
        "Recommended next skill": "skill", "Why": "reason",
        "Learning objective": "objective", "Saved resource": "resource",
    }
    for line in recommendation.splitlines():
        label, sep, value = line.partition(":")
        if sep and label.strip() in labels and value.strip():
            fields[labels[label.strip()]] = value.strip()
    if not {"skill", "reason", "objective"}.issubset(fields):
        st.write(recommendation)
        return False
    st.markdown(f"### {fields['skill']}")
    st.write(fields["reason"])
    st.markdown("**Learning objective**")
    st.write(fields["objective"])
    resource = fields.get("resource", "")
    if resource.casefold() not in {"none", "not available", ""}:
        st.markdown("**Saved resource**")
        st.write(resource)
    return True


def skill_chips(skills: list[str], *, kind: str) -> None:
    """Render safe, compact labels for acquired, missing, or additional skills."""
    colors = {"matched": ("#ECFDF5", "#166534", "#BBF7D0"),
              "missing": ("#FFF7ED", "#9A3412", "#FED7AA"),
              "additional": ("#F0FDF4", "#047857", "#D1E5DB")}
    background, foreground, border = colors[kind]
    if not skills:
        st.caption("None recorded")
        return
    chips = " ".join(
        f'<span style="display:inline-block;margin:0 .35rem .45rem 0;padding:.32rem .65rem;'
        f'border:1px solid {border};border-radius:999px;background:{background};color:{foreground};'
        f'font-size:.88rem">{escape(skill)}</span>' for skill in skills)
    st.markdown(chips, unsafe_allow_html=True)
