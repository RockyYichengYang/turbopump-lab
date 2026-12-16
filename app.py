"""TURBINE COMMAND: the app is the first-person 3D game. ?view=lab opens the classic lab (graphs, playground, theory)."""
from pathlib import Path

import streamlit as st

if st.query_params.get("view") == "lab":
    _classic = Path(__file__).with_name("app_classic.py")
    exec(compile(_classic.read_text(encoding="utf-8"), str(_classic), "exec"), {"__name__": "__main__", "__file__": str(_classic)})
    st.stop()

st.set_page_config(page_title="TURBINE COMMAND", page_icon="◆", layout="wide", initial_sidebar_state="collapsed")

from ui.ship_component import engine_room  # noqa: E402

st.markdown("""<style>
header, footer, [data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], [data-testid="stToolbar"],
[data-testid="stDecoration"], [data-testid="stStatusWidget"] { display: none !important; }
html, body, [data-testid="stAppViewContainer"], [data-testid="stMain"] { background: #000 !important; }
.block-container { padding: 12px 12px 0 12px !important; max-width: 100% !important; }
</style>""", unsafe_allow_html=True)

engine_room()
