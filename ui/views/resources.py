"""Filterable catalog resources with provenance from the project JSON catalog."""

from __future__ import annotations

import streamlit as st

from memory_store import MemoryStore
from ui.components import page_heading
from ui.services import all_resources


def render(store: MemoryStore, profile: dict) -> None:
    page_heading("Learning resources", "Curated links matched to your selected career and learning plan.")
    resources = all_resources(store, profile["profile_id"], profile["target_career"])
    if not resources:
        st.info("No resources are currently available in the catalog.")
        return
    skills = sorted({item["skill"] for item in resources}, key=str.casefold)
    types = sorted({item.get("type", "Not specified") for item in resources}, key=str.casefold)
    a, b, c = st.columns(3)
    selected_skill = a.selectbox("Skill", ["All skills", *skills])
    selected_status = b.selectbox("Roadmap status", ["Any status", "not_started", "in_progress", "completed", "not_in_roadmap"],
                                  format_func=lambda value: "Any status" if value == "Any status" else value.replace("_", " ").title())
    selected_type = c.selectbox("Resource type", ["All types", *types])
    filtered = [item for item in resources
                if (selected_skill == "All skills" or item["skill"] == selected_skill)
                and (selected_status == "Any status" or item["roadmap_status"] == selected_status)
                and (selected_type == "All types" or item.get("type", "Not specified") == selected_type)]
    st.caption(f"Showing {len(filtered)} of {len(resources)} catalog resources. No ratings, prices, durations, or credentials are inferred.")
    if not filtered:
        st.info("No catalog resources match those filters.")
        return
    for offset in range(0, len(filtered), 2):
        columns = st.columns(2)
        for column, item in zip(columns, filtered[offset:offset + 2]):
            with column, st.container(border=True):
                st.caption(f"{item['skill']} · {item['roadmap_status'].replace('_', ' ').title()}")
                st.subheader(item["title"])
                st.write(f"**{item.get('provider', 'Not specified')}** · {item.get('type', 'Resource')}")
                st.caption(item.get('difficulty', 'Level not specified').title())
                if item.get("description"):
                    st.write(item["description"])
                st.link_button("Open resource", item["url"], width="stretch")
