"""
Streamlit wrapper for the Structure Note calculator.

The actual application is the self-contained index.html (HTML + CSS + vanilla JS,
payoff engine per StructureNote_Payoff_Spec.md). This wrapper just hosts that file
full-screen so it can be deployed to Streamlit Community Cloud and opened on a phone.
index.html remains the single source of truth — edit it, not this file.
"""
from pathlib import Path
import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(
    page_title="Structure Note Calculator",
    page_icon="📈",
    layout="centered",
    initial_sidebar_state="collapsed",
)

# Strip Streamlit's default chrome/padding so the embedded app fills the screen.
st.markdown(
    """
    <style>
      #MainMenu, header, footer {visibility: hidden;}
      .stApp {background: #0d1117;}
      .block-container {padding: 0 !important; max-width: 100% !important;}
      .stMainBlockContainer {padding: 0 !important;}
      iframe {border: none !important;}
    </style>
    """,
    unsafe_allow_html=True,
)

html = Path(__file__).with_name("index.html").read_text(encoding="utf-8")

# Tall fixed height + internal scrolling so all results/timeline are reachable on mobile.
components.html(html, height=2000, scrolling=True)
