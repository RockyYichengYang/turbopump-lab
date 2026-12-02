"""Monochrome 'mission control' visual theme: CSS, HUD components and Plotly template."""
from __future__ import annotations

import html as _html

import plotly.graph_objects as go
import plotly.io as pio

FONTS = ("@import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@500;700;900"
         "&family=JetBrains+Mono:wght@300;400;600;700&family=Inter:wght@300;400;500;600&display=swap');")

CSS = """
<style>
%FONTS%
:root { --fg:#f4f4f4; --mut:#8c8c8c; --line:#262626; }
.stApp {
  background:#000;
  background-image:
     radial-gradient(ellipse at 50% -20%, rgba(255,255,255,.07), transparent 60%),
     linear-gradient(rgba(255,255,255,.035) 1px, transparent 1px),
     linear-gradient(90deg, rgba(255,255,255,.035) 1px, transparent 1px);
  background-size: 100% 100%, 44px 44px, 44px 44px;
}
html, body, .stMarkdown, .stMarkdown p, label, li { font-family:'Inter', sans-serif; }
h1, h2, h3, h4 { font-family:'Orbitron', sans-serif !important; letter-spacing:.09em;
                 text-transform:uppercase; font-weight:700 !important; }
h1 { font-weight:900 !important; }
[data-testid="stMetricValue"], code, .mono { font-family:'JetBrains Mono', monospace !important; }
[data-testid="stMetricValue"] { font-size:1.35rem !important; font-weight:600; }
[data-testid="stMetricLabel"] p { text-transform:uppercase; letter-spacing:.14em; font-size:10.5px !important;
                                  color:#9a9a9a; font-family:'JetBrains Mono', monospace; }
[data-testid="stMetric"] { background:linear-gradient(180deg, rgba(255,255,255,.035), rgba(255,255,255,0));
                           border:1px solid #262626 !important; border-radius:0 !important; padding:10px 14px; }
[data-testid="stSidebar"] { background:#020202; border-right:1px solid #1c1c1c; }
[data-testid="stSidebar"] label p { font-family:'JetBrains Mono', monospace; letter-spacing:.12em;
                                    text-transform:uppercase; font-size:12px; }
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {
  border-radius:0 !important; border:1px solid #f4f4f4 !important; background:transparent; color:#f4f4f4;
  text-transform:uppercase; letter-spacing:.1em; font-family:'JetBrains Mono', monospace; font-size:11.5px; padding-left:6px; padding-right:6px;
  transition: all .15s ease; }
.stButton > button:hover, .stDownloadButton > button:hover { background:#fff !important; color:#000 !important; }
.stButton > button[kind="primary"] { background:#fff !important; color:#000 !important; font-weight:700; }
.stButton > button[kind="primary"]:hover { background:#000 !important; color:#fff !important; }
.stButton > button p { font-family:'JetBrains Mono', monospace; }
[data-testid="stVerticalBlockBorderWrapper"], [data-testid="stExpander"] details { border-radius:0 !important; }
div[data-baseweb="select"] > div, .stTextInput input, .stNumberInput input {
  border-radius:0 !important; background:#060606 !important; font-family:'JetBrains Mono', monospace; }
.stTabs [data-baseweb="tab"] p { font-family:'JetBrains Mono', monospace; text-transform:uppercase;
                                 letter-spacing:.12em; font-size:12px; }
.stSlider label p, .stSelectbox label p, .stRadio label p, .stNumberInput label p, .stToggle label p {
  font-family:'JetBrains Mono', monospace; letter-spacing:.06em; font-size:12.5px; }
[data-testid="stCaptionContainer"] { font-family:'JetBrains Mono', monospace; letter-spacing:.03em; }
hr { border-color:#222 !important; }
[data-testid="stDataFrame"] { border:1px solid #222; }

/* HUD blocks */
.hud-hero { position:relative; padding:34px 36px; border:1px solid #2c2c2c;
  background:linear-gradient(135deg, rgba(255,255,255,.06), rgba(255,255,255,0) 55%); overflow:hidden; }
.hud-hero:before { content:""; position:absolute; inset:0;
  background:repeating-linear-gradient(0deg, rgba(255,255,255,.025) 0 1px, transparent 1px 4px); pointer-events:none; }
.hud-kicker { font-family:'JetBrains Mono', monospace; font-size:12px; letter-spacing:.42em; color:#9a9a9a; }
.hud-title { font-family:'Orbitron', sans-serif; font-weight:900; font-size:52px; letter-spacing:.06em;
             color:#fff; line-height:1.02; margin:10px 0 12px; }
.hud-sub { font-family:'Inter', sans-serif; font-size:16px; color:#cfcfcf; max-width:900px; line-height:1.6; }
.hud-corner { position:absolute; width:18px; height:18px; border-color:#fff; border-style:solid; }
.hc-tl { top:-1px; left:-1px; border-width:2px 0 0 2px; } .hc-tr { top:-1px; right:-1px; border-width:2px 2px 0 0; }
.hc-bl { bottom:-1px; left:-1px; border-width:0 0 2px 2px; } .hc-br { bottom:-1px; right:-1px; border-width:0 2px 2px 0; }
.hud-head { display:flex; align-items:baseline; gap:16px; margin:4px 0 6px; }
.hud-head .idx { font-family:'JetBrains Mono', monospace; color:#777; font-size:14px; letter-spacing:.2em; }
.hud-head .ttl { font-family:'Orbitron', sans-serif; font-weight:900; font-size:34px; letter-spacing:.08em; color:#fff; }
.hud-line { height:1px; background:linear-gradient(90deg, #fff, rgba(255,255,255,0)); margin:4px 0 18px; }
.hud-alert { border:1px solid #3a3a3a; padding:10px 14px; margin:6px 0; font-family:'JetBrains Mono', monospace;
             font-size:12.5px; line-height:1.55; color:#e6e6e6; background:rgba(255,255,255,.02); }
.hud-alert b { letter-spacing:.14em; }
.hud-alert.danger { background:#fff; color:#000; border-color:#fff; animation: hudblink 1.2s steps(2) infinite; }
.hud-alert.caution { border:1px dashed #cfcfcf; }
.hud-alert.success { border:1px solid #fff; box-shadow: inset 4px 0 0 #fff; }
.hud-alert.info { color:#bdbdbd; }
@keyframes hudblink { 50% { background:#d9d9d9; } }
.hud-card { border:1px solid #2a2a2a; padding:16px 18px; background:rgba(255,255,255,.02); min-height:150px; }
.hud-card h4 { margin:0 0 6px 0; font-size:16px; }
.hud-card .num { font-family:'JetBrains Mono', monospace; color:#777; font-size:12px; letter-spacing:.2em; }
.hud-card p { color:#bbb; font-size:13.5px; line-height:1.5; }
.stars { font-size:20px; letter-spacing:4px; }
.readout { font-family:'JetBrains Mono', monospace; font-size:11.5px; color:#9d9d9d; margin:-10px 0 8px 2px;
           letter-spacing:.04em; }
.readout b { color:#fff; font-weight:600; }
.chip { display:inline-block; border:1px solid #444; padding:2px 8px; margin:2px 4px 2px 0;
        font-family:'JetBrains Mono', monospace; font-size:11px; letter-spacing:.1em; color:#ddd; }
</style>
""".replace("%FONTS%", FONTS)


def inject(st):
    st.markdown(CSS, unsafe_allow_html=True)


def head(st, idx: str, title: str, sub: str | None = None):
    st.markdown(f"<div class='hud-head'><span class='idx'>{idx}</span><span class='ttl'>{_html.escape(title)}</span></div>"
                f"<div class='hud-line'></div>", unsafe_allow_html=True)
    if sub:
        st.caption(sub)


def alert(st, level: str, code: str, msg: str):
    icon = {"danger": "▲", "caution": "◆", "success": "●", "info": "○"}.get(level, "○")
    st.markdown(f"<div class='hud-alert {level}'>{icon} <b>{_html.escape(code)}</b> &nbsp;·&nbsp; "
                f"{_html.escape(msg)}</div>", unsafe_allow_html=True)


def stars(n: int, total: int = 3) -> str:
    return "★" * n + "☆" * (total - n)


# --------------------------------------------------------------------------- plotly
pio.templates["hud"] = go.layout.Template(layout=dict(
    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family="JetBrains Mono, Menlo, monospace", color="#e6e6e6", size=12),
    colorway=["#ffffff", "#9a9a9a", "#d6d6d6", "#5e5e5e", "#bcbcbc", "#7a7a7a"],
    xaxis=dict(gridcolor="#1b1b1b", zerolinecolor="#3a3a3a", linecolor="#4a4a4a", ticks="outside",
               tickcolor="#4a4a4a", title_font=dict(size=12)),
    yaxis=dict(gridcolor="#1b1b1b", zerolinecolor="#3a3a3a", linecolor="#4a4a4a", ticks="outside",
               tickcolor="#4a4a4a", title_font=dict(size=12)),
    hoverlabel=dict(bgcolor="#000", bordercolor="#fff", font=dict(family="JetBrains Mono", color="#fff")),
    legend=dict(bgcolor="rgba(0,0,0,0)", font=dict(size=11)),
))
DASHES = ["solid", "dash", "dot", "dashdot", "longdash", "longdashdot"]
GREYS = ["#ffffff", "#a8a8a8", "#d9d9d9", "#6e6e6e", "#c2c2c2", "#858585"]
