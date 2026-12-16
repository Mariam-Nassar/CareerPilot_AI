"""Theme setup using Streamlit's supported theme and component APIs."""

from __future__ import annotations

import streamlit as st


def apply_styles() -> None:
    st.markdown(
        """
        <style>
        .careerpilot-kicker { color: #4F46E5; font-weight: 700; letter-spacing: .08em;
                              text-transform: uppercase; font-size: .78rem; }
        .careerpilot-muted { color: #64748B; }
        </style>
        """,
        unsafe_allow_html=True,
    )
