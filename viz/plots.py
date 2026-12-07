"""Monochrome Plotly charts for the turbine lab."""
from __future__ import annotations

import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from thermo.turbopump import PlantResult
from viz.theme import DASHES, GREYS


def _lay(fig, title, h=360):
    fig.update_layout(template="hud", height=h, margin=dict(l=60, r=20, t=50, b=50),
                      title=dict(text=title.upper(), x=0.01, font=dict(size=12, color="#fff")),
                      legend=dict(orientation="h", y=-0.22))
    return fig


def ts_fig(r: PlantResult):
    g, t, inp = r.gas, r.turbine, r.inp
    T = np.linspace(min(t.T_out_s, inp.T_supply) * 0.92, r.T1 * 1.06, 100)
    fig = go.Figure()
    for P, nm, d in ((inp.P1, f"P1 = {inp.P1/1e5:.1f} bar", "dash"), (inp.P2, f"P2 = {inp.P2/1e5:.2f} bar", "dot")):
        fig.add_trace(go.Scatter(x=[g.s(x, P) / 1e3 for x in T], y=T, name=nm, line=dict(color="#666", dash=d, width=1)))
    s0, s1 = g.s(inp.T_supply, inp.P1) / 1e3, g.s(r.T1, inp.P1) / 1e3
    s2s, s2 = g.s(t.T_out_s, inp.P2) / 1e3, g.s(t.T_out, inp.P2) / 1e3
    fig.add_trace(go.Scatter(x=[s0, s1], y=[inp.T_supply, r.T1], name="Heater (Q in)", line=dict(color="#9a9a9a", width=2)))
    fig.add_trace(go.Scatter(x=[s1, s2s], y=[r.T1, t.T_out_s], name="Isentropic 1→2s", line=dict(color="#9a9a9a", dash="dash")))
    fig.add_trace(go.Scatter(x=[s1, s2], y=[r.T1, t.T_out], name="Actual 1→2", line=dict(color="#fff", width=3)))
    fig.add_trace(go.Scatter(x=[s1, s2s, s2], y=[r.T1, t.T_out_s, t.T_out], mode="markers+text", text=["1", "2s", "2"],
                             textposition="middle right", showlegend=False,
                             marker=dict(size=9, color="#000", line=dict(color="#fff", width=2))))
    fig.update_xaxes(title="s − s0 (kJ/kg·K)")
    fig.update_yaxes(title="T (K)")
    fig = _lay(fig, "T–s diagram", h=400)
    fig.update_layout(legend=dict(orientation="v", x=0.01, y=0.99, xanchor="left", yanchor="top",
                                  bgcolor="rgba(0,0,0,.6)", font=dict(size=10)))
    return fig


def energy_fig(r: PlantResult):
    t = r.turbine
    m = t.mdot
    items = [("ṁ·Δh", m * t.dh / 1e3), ("ṁ·ΔKE", m * t.dke / 1e3),
             ("−Q̇ loss", -t.Q_loss / 1e3), ("= Ẇ shaft", t.power / 1e3)]
    fig = go.Figure(go.Bar(x=[v for _, v in items], y=[k for k, _ in items], orientation="h",
                           marker=dict(color=["#d9d9d9", "#8a8a8a", "#5e5e5e", "#fff"]),
                           text=[f"{v:,.1f} kW" for _, v in items], textposition="auto", textfont=dict(color="#000")))
    fig.add_vline(x=0, line_color="#fff")
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(title="kW")
    fig = _lay(fig, "Energy balance · Ẇ = ṁ[(h1−h2)+ΔKE] − Q̇loss", h=320)
    fig.update_layout(margin=dict(l=90))
    return fig


def sweep_fig(xs, series: dict, xl, yl, title, vline=None, hline=None):
    fig = go.Figure()
    for i, (n, ys) in enumerate(series.items()):
        fig.add_trace(go.Scatter(x=xs, y=ys, name=n, line=dict(color=GREYS[i % 5], dash=DASHES[i % 5], width=2.6)))
    if vline is not None:
        fig.add_vline(x=vline, line_dash="dot", line_color="#fff", annotation_text="NOW")
    if hline is not None:
        fig.add_hline(y=hline, line_dash="dot", line_color="#777", annotation_text="TARGET")
    fig.update_xaxes(title=xl)
    fig.update_yaxes(title=yl)
    return _lay(fig, title, h=380)


def compare_fig(df, metrics):
    fig = make_subplots(rows=1, cols=len(metrics), subplot_titles=[m.upper() for m in metrics])
    for j, m in enumerate(metrics, 1):
        fig.add_trace(go.Bar(x=df["Case"], y=df[m], showlegend=False,
                             marker=dict(color=GREYS[:len(df)], line=dict(color="#fff", width=1)),
                             text=[f"{v:.3g}" for v in df[m]], textposition="outside"), 1, j)
    fig.update_annotations(font=dict(size=10, color="#999"))
    return _lay(fig, "Comparison", h=380)


def flight_fig(fr):
    fig = make_subplots(rows=1, cols=2, subplot_titles=("ALTITUDE (km)", "VELOCITY (m/s)"))
    fig.add_trace(go.Scatter(x=fr.t, y=[h / 1e3 for h in fr.h], line=dict(color="#fff", width=2.5), showlegend=False), 1, 1)
    fig.add_trace(go.Scatter(x=fr.t, y=fr.v, line=dict(color="#fff", width=2.5), showlegend=False), 1, 2)
    if fr.goal_type == "apogee" and fr.goal_value:
        fig.add_hline(y=fr.goal_value, line_dash="dot", line_color="#777", annotation_text="GOAL", row=1, col=1)
    fig.update_xaxes(title="time (s)")
    fig.update_annotations(font=dict(size=10, color="#999"))
    return _lay(fig, "Flight", h=300)


def io_fig(r: PlantResult):
    """Pressure and temperature comparison: inlet (1), ideal exit (2s) and actual exit (2)."""
    t, inp = r.turbine, r.inp
    fig = make_subplots(rows=1, cols=2, subplot_titles=("PRESSURE (bar)", "TEMPERATURE (K)"))
    fig.add_trace(go.Bar(x=["Inlet 1", "Outlet 2"], y=[inp.P1 / 1e5, inp.P2 / 1e5], marker_color=["#fff", "#777"],
                         text=[f"{inp.P1/1e5:.1f}", f"{inp.P2/1e5:.2f}"], textposition="outside", showlegend=False), 1, 1)
    fig.add_trace(go.Bar(x=["Inlet 1", "Ideal 2s", "Outlet 2"], y=[r.T1, t.T_out_s, t.T_out],
                         marker_color=["#fff", "#444", "#777"], marker_line=dict(color="#fff", width=1),
                         text=[f"{r.T1:.0f}", f"{t.T_out_s:.0f}", f"{t.T_out:.0f}"], textposition="outside",
                         showlegend=False), 1, 2)
    fig.add_hline(y=r.sc.T_max, line_dash="dot", line_color="#999", annotation_text="blade limit", row=1, col=2)
    fig.update_yaxes(rangemode="tozero")
    fig.update_annotations(font=dict(size=10, color="#999"))
    return _lay(fig, f"Inlet vs outlet  ·  pressure ratio {inp.P1/inp.P2:.1f}  ·  ΔT = {r.T1 - t.T_out:.0f} K", h=340)


def performance_fig(r: PlantResult, target_W: float):
    """Performance curves at the current state: shaft work vs mass flow and vs inlet temperature."""
    from thermo.turbopump import simulate
    sc, inp = r.sc, r.inp
    fig = make_subplots(rows=1, cols=2, subplot_titles=("Ẇ vs MASS FLOW ṁ (kW)", "Ẇ vs INLET TEMP T1 (kW)"))
    ms = np.linspace(0.05, 2.0, 50) * sc.mdot
    base = inp.copy(mode="direct", T1=r.T1, running=True)
    fig.add_trace(go.Scatter(x=ms, y=[simulate(sc, base.copy(mdot=m)).W / 1e3 for m in ms],
                             line=dict(color="#fff", width=2.6), showlegend=False), 1, 1)
    Ts = np.linspace(400, 1300, 50)
    fig.add_trace(go.Scatter(x=Ts, y=[simulate(sc, base.copy(T1=T)).W / 1e3 for T in Ts],
                             line=dict(color="#fff", width=2.6), showlegend=False), 1, 2)
    for col, x in ((1, inp.mdot), (2, r.T1)):
        fig.add_trace(go.Scatter(x=[x], y=[r.W / 1e3], mode="markers", showlegend=False,
                                 marker=dict(size=12, color="#000", symbol="diamond", line=dict(color="#fff", width=2))), 1, col)
        fig.add_hline(y=target_W / 1e3, line_dash="dot", line_color="#888", annotation_text="target", row=1, col=col)
    fig.add_vline(x=sc.T_max, line_dash="dash", line_color="#666", annotation_text="blade limit", row=1, col=2)
    fig.update_xaxes(nticks=4)
    fig.update_xaxes(title_text="kg/s", row=1, col=1)
    fig.update_xaxes(title_text="K", row=1, col=2)
    fig.update_annotations(font=dict(size=10, color="#999"))
    return _lay(fig, "Performance  ·  ◆ = you are here", h=340)
