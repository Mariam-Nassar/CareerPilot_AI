"""Filterable catalog resources with provenance from the project JSON catalog."""

from __future__ import annotations

import streamlit as st

from memory_store import MemoryStore
from ui.components import page_heading
from ui.services import all_resources


def render(store: MemoryStore, profile: dict) -> None:
    page_heading("Learning resources", "Explore learning links from the CareerPilot resource catalog.")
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
    for item in filtered:
        with st.container(border=True):
            left, right = st.columns([4, 1])
            with left:
                st.subheader(item["title"])
                st.write(f"**Skill:** {item['skill']} · **Provider:** {item.get('provider', 'Not specified')}")
                st.caption(f"{item.get('type', 'Resource')} · {item['roadmap_status'].replace('_', ' ').title()} · {item.get('difficulty', 'Level not specified').title()}")
                if item.get("description"):
                    st.write(item["description"])
            with right:
                st.link_button("Open resource", item["url"], width="stretch")
