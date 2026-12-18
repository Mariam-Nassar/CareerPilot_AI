"""Theme setup using Streamlit's supported theme and component APIs."""

from __future__ import annotations

import streamlit as st


def apply_styles() -> None:
    st.markdown(
        """
        <style>
        :root { color-scheme: light; }
        .stApp { background: #F0FDF4; color: #142D24; }
        [data-testid="stSidebar"] { background: #FFFFFF; border-right: 1px solid #D1E5DB; }
        .brand-kicker { color: #047857; font-weight: 750; letter-spacing: .09em;
                        text-transform: uppercase; font-size: .76rem; margin-bottom: .35rem; }
        .brand-muted { color: #527365; }
        [data-testid="stMetric"] { background: #FFFFFF; border: 1px solid #D1E5DB;
          border-radius: 14px; padding: 1rem 1.1rem; }
        [data-testid="stMetricValue"] { color: #142D24; }
        div[data-testid="stVerticalBlockBorderWrapper"] { border-radius: 16px; }
        .stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {
          background: #047857; border-color: #047857; }
        @media (max-width: 700px) {
          [data-testid="stMetric"] { padding: .75rem; }
          h1 { font-size: 1.8rem !important; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
