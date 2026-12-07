"""Monochrome mission-control theme: CSS, small HUD helpers and a Plotly template."""
from __future__ import annotations

import html as _html

import plotly.graph_objects as go
import plotly.io as pio

FONTS = ("@import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@500;700;900"
         "&family=JetBrains+Mono:wght@300;400;600&family=Inter:wght@300;400;500;600&display=swap');")

CSS = """
<style>
%FONTS%
.stApp { background:#000;
  background-image: radial-gradient(ellipse at 50% -10%, rgba(255,255,255,.08), transparent 55%),
                    linear-gradient(rgba(255,255,255,.025) 1px, transparent 1px),
                    linear-gradient(90deg, rgba(255,255,255,.025) 1px, transparent 1px);
  background-size: 100% 100%, 56px 56px, 56px 56px; }
.block-container { max-width: 1280px; padding-top: 2.2rem; }
html, body, .stMarkdown p, li, label { font-family:'Inter', sans-serif; }
h1, h2, h3, h4 { font-family:'Orbitron', sans-serif !important; letter-spacing:.08em; text-transform:uppercase; }
[data-testid="stSidebar"] { background:#000; border-right:1px solid #161616; }
[data-testid="stSidebar"] label p { font-family:'JetBrains Mono', monospace; letter-spacing:.16em; font-size:12px; }
.stButton > button, .stDownloadButton > button {
  border-radius:999px !important; border:1px solid #3a3a3a !important; background:transparent; color:#f2f2f2;
  font-family:'JetBrains Mono', monospace; letter-spacing:.12em; font-size:12px; text-transform:uppercase;
  transition: all .15s ease; }
.stButton > button:hover { border-color:#fff !important; background:#fff !important; color:#000 !important; }
.stButton > button[kind="primary"] { background:#fff !important; color:#000 !important; border-color:#fff !important; font-weight:600; }
.stButton > button[kind="primary"]:hover { background:#000 !important; color:#fff !important; }
.stButton > button p { font-family:'JetBrains Mono', monospace; }
[data-testid="stMetricLabel"] p { font-family:'JetBrains Mono', monospace; letter-spacing:.16em; font-size:10.5px !important;
                                  text-transform:uppercase; color:#8a8a8a; }
[data-testid="stMetricValue"] { font-family:'JetBrains Mono', monospace !important; font-size:1.7rem !important; font-weight:400; }
[data-testid="stExpander"] details { border-radius:14px !important; border-color:#222 !important; }
div[data-baseweb="select"] > div { border-radius:10px !important; background:#070707 !important; }
.stSlider label p, .stSelectbox label p, .stRadio label p, .stNumberInput label p {
  font-family:'JetBrains Mono', monospace; font-size:12px; letter-spacing:.06em; color:#cfcfcf; }
.stTabs [data-baseweb="tab"] p { font-family:'JetBrains Mono', monospace; letter-spacing:.12em; text-transform:uppercase; font-size:11.5px; }
[data-testid="stCaptionContainer"] { color:#8a8a8a; }
hr { border-color:#1c1c1c !important; }
span[data-baseweb="tag"] { background:#1e1e1e !important; border:1px solid #555 !important; border-radius:999px !important; }
span[data-baseweb="tag"] span { color:#fff !important; font-family:'JetBrains Mono',monospace; font-size:11.5px; }
[data-testid="stButtonGroup"] > div, [data-testid="stButtonGroup"] [role="radiogroup"], div[data-baseweb="button-group"] { flex-wrap:wrap !important; row-gap:6px; }
[data-testid="stButtonGroup"] button { border-radius:999px !important; font-family:'JetBrains Mono',monospace !important; }

.kicker { font-family:'JetBrains Mono', monospace; font-size:11.5px; letter-spacing:.45em; color:#8a8a8a; text-transform:uppercase; }
.hero { text-align:center; padding:56px 0 30px; }
.hero .t { font-family:'Orbitron', sans-serif; font-weight:900; font-size:64px; letter-spacing:.07em; line-height:1.02; color:#fff; margin:14px 0; }
.hero .s { font-size:18px; color:#bdbdbd; max-width:680px; margin:0 auto; line-height:1.6; font-weight:300; }
.title { font-family:'Orbitron', sans-serif; font-weight:900; font-size:38px; letter-spacing:.07em; color:#fff; margin:2px 0 6px; }
.lead { font-size:16.5px; color:#bdbdbd; font-weight:300; line-height:1.6; max-width:860px; }
.card { border:1px solid #1f1f1f; border-radius:18px; padding:26px 24px; background:rgba(255,255,255,.02); min-height:170px; }
.card .n { font-family:'JetBrains Mono', monospace; color:#6f6f6f; font-size:12px; letter-spacing:.3em; }
.card .h { font-family:'Orbitron', sans-serif; font-weight:700; font-size:19px; letter-spacing:.1em; margin:10px 0 8px; color:#fff; }
.card .p { color:#a9a9a9; font-size:14px; line-height:1.55; }
.pill { display:inline-block; padding:10px 16px; border-radius:999px; font-family:'JetBrains Mono', monospace;
        font-size:12px; letter-spacing:.14em; margin:4px 0; }
.pill.success { background:#fff; color:#000; }
.pill.caution { border:1px dashed #bbb; color:#eee; }
.pill.danger  { background:#fff; color:#000; animation: blink 1s steps(2) infinite; }
.pill.info    { border:1px solid #333; color:#aaa; }
.note { font-family:'JetBrains Mono', monospace; font-size:12.5px; color:#cfcfcf; line-height:1.6; padding:10px 0; }
.note b { color:#fff; }
.ctl { text-align:center; }
.ctl .lab { font-family:'JetBrains Mono', monospace; font-size:11px; letter-spacing:.24em; color:#9a9a9a; margin-top:4px; }
.ctl .val { font-family:'JetBrains Mono', monospace; font-size:13px; color:#fff; margin-top:2px; }
.flk { transform-box: fill-box; transform-origin: 50% 100%; animation: flk .16s ease-in-out infinite alternate; }
.flk2 { transform-box: fill-box; transform-origin: 50% 100%; animation: flk .23s ease-in-out infinite alternate-reverse; }
@keyframes flk { from { transform: scale(1,1); } to { transform: scale(.9,.86); } }
@keyframes blink { 50% { background:#cfcfcf; } }
</style>
""".replace("%FONTS%", FONTS)


def inject(st):
    st.markdown(CSS, unsafe_allow_html=True)


def header(st, kicker: str, title: str, lead: str | None = None):
    st.markdown(f"<div class='kicker'>{_html.escape(kicker)}</div><div class='title'>{_html.escape(title)}</div>"
                + (f"<div class='lead'>{lead}</div>" if lead else ""), unsafe_allow_html=True)


def pill(st, level: str, text: str):
    st.markdown(f"<span class='pill {level}'>{_html.escape(text)}</span>", unsafe_allow_html=True)


def note(st, text: str):
    st.markdown(f"<div class='note'>{text}</div>", unsafe_allow_html=True)


def stars(n: int) -> str:
    return "★" * n + "☆" * (3 - n)


pio.templates["hud"] = go.layout.Template(layout=dict(
    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family="JetBrains Mono, Menlo, monospace", color="#e6e6e6", size=12),
    colorway=["#ffffff", "#9a9a9a", "#d6d6d6", "#5e5e5e", "#bcbcbc"],
    xaxis=dict(gridcolor="#161616", zerolinecolor="#333", linecolor="#3a3a3a"),
    yaxis=dict(gridcolor="#161616", zerolinecolor="#333", linecolor="#3a3a3a"),
    hoverlabel=dict(bgcolor="#000", bordercolor="#fff", font=dict(family="JetBrains Mono", color="#fff")),
    legend=dict(bgcolor="rgba(0,0,0,0)", font=dict(size=11)),
))
DASHES = ["solid", "dash", "dot", "dashdot", "longdash"]
GREYS = ["#ffffff", "#a8a8a8", "#d9d9d9", "#6e6e6e", "#c2c2c2"]
