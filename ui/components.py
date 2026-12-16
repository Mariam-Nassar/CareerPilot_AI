"""Reusable UI elements and charts built from persisted application values."""

from __future__ import annotations

from typing import Any

import plotly.graph_objects as go
import streamlit as st


def page_heading(title: str, subtitle: str) -> None:
    st.markdown('<div class="careerpilot-kicker">Career development workspace</div>', unsafe_allow_html=True)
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
        marker={"colors": ["#14B8A6", "#CBD5E1"]}, textinfo="label+value",
        hovertemplate="%{label}: %{value}<extra></extra>",
    ))
    figure.update_layout(showlegend=False, margin={"l": 8, "r": 8, "t": 16, "b": 8},
                         height=280, annotations=[{"text": f"{matched + missing}<br>skills", "showarrow": False,
                                                  "font": {"size": 18, "color": "#0F172A"}}])
    return figure


def roadmap_chart(completed: int, in_progress: int, remaining: int) -> go.Figure:
    figure = go.Figure(go.Bar(
        x=[completed, in_progress, remaining], y=["Roadmap steps"], orientation="h",
        marker={"color": ["#16A34A", "#4F46E5", "#CBD5E1"]},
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
        marker={"size": 18, "color": "#4F46E5"}, text=labels, textposition="top center",
        customdata=hover, hovertemplate="%{customdata}<extra></extra>"))
    figure.update_layout(showlegend=False, xaxis={"visible": False}, yaxis={"visible": False},
                         margin={"l": 16, "r": 16, "t": 80, "b": 30}, height=180)
    return figure


def display_safe_error(message: str, *, help_text: str | None = None) -> None:
    st.error(message)
    if help_text:
        st.caption(help_text)
