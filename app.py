"""TURBINE COMMAND: the whole app is the first-person 3D game (home menu, hangar build, engine room, missions)."""
import streamlit as st

st.set_page_config(page_title="TURBINE COMMAND", page_icon="◆", layout="wide", initial_sidebar_state="collapsed")

from ui.ship_component import engine_room  # noqa: E402

st.markdown("""<style>
header, footer, [data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], [data-testid="stToolbar"],
[data-testid="stDecoration"], [data-testid="stStatusWidget"] { display: none !important; }
html, body, [data-testid="stAppViewContainer"], [data-testid="stMain"] { background: #000 !important; }
.block-container { padding: 12px 12px 0 12px !important; max-width: 100% !important; }
</style>""", unsafe_allow_html=True)

engine_room()
