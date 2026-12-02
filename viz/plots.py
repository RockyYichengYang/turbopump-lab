"""Plotly figures for the turbopump laboratory (visualization layer only, monochrome HUD style)."""
from __future__ import annotations

import math

import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from thermo.turbopump import SystemResult, pump_power_at_flow
from viz.theme import DASHES, GREYS

TEMPLATE = "hud"
W_, G1, G2, G3 = "#ffffff", "#a8a8a8", "#6e6e6e", "#3a3a3a"


def _layout(fig, title, height=360):
    fig.update_layout(template=TEMPLATE, title=dict(text=title.upper(), x=0.01, font=dict(size=13, color="#fff")),
                      height=height, margin=dict(l=60, r=20, t=52, b=48), legend=dict(orientation="h", y=-0.22))
    return fig


def _x_from_Pd(spec, Pd):
    r, f = Pd / spec.Pc_nom, spec.f_feed
    return (-1 + math.sqrt(1 + 4 * f * r)) / (2 * f)


def flow_limits(r: SystemResult):
    s = r.spec
    return s.x_min, _x_from_Pd(s, s.Pd_max)


def operating_point_fig(r: SystemResult):
    s, inp, liq = r.spec, r.inputs, r.liquid
    x = np.linspace(0.02, 1.6, 240)
    W = np.array([pump_power_at_flow(s, liq, xi * s.mdot_nom, inp) for xi in x]) / 1e6
    fig = go.Figure()
    x_lo, x_hi = flow_limits(r)
    fig.add_vrect(x0=0, x1=x_lo * 100, fillcolor="#ffffff", opacity=0.06, line_width=0,
                  annotation_text="FLAMEOUT", annotation_position="top left", annotation_font_color="#888")
    fig.add_vrect(x0=x_hi * 100, x1=160, fillcolor="#ffffff", opacity=0.06, line_width=0,
                  annotation_text="OVER-LIMIT", annotation_position="top right", annotation_font_color="#888")
    fig.add_vrect(x0=(inp.target_frac - 0.03) * 100, x1=(inp.target_frac + 0.03) * 100,
                  fillcolor="#ffffff", opacity=0.16, line_width=0, annotation_text="TARGET",
                  annotation_position="bottom", annotation_font_color="#fff")
    fig.add_trace(go.Scatter(x=x * 100, y=np.maximum(W, 0), name="Pump power demand W_p(ṁ)",
                             line=dict(color=W_, width=3)))
    fig.add_trace(go.Scatter(x=[0, 160], y=[r.W_shaft / 1e6] * 2, name="Shaft supply η_m·W_t",
                             line=dict(color=G1, width=2, dash="dash")))
    fig.add_trace(go.Scatter(x=[min(r.x * 100, 160)], y=[r.W_shaft / 1e6], mode="markers+text",
                             name="Operating point", text=[f"  {r.x*100:.1f}%"], textposition="middle right",
                             marker=dict(size=15, color="#000", symbol="diamond", line=dict(color=W_, width=3))))
    fig.update_xaxes(title="Delivered propellant flow (% nominal)", range=[0, 160])
    fig.update_yaxes(title="Power (MW)", rangemode="tozero")
    return _layout(fig, "Shaft power balance · turbine supply vs pump demand")


def ts_turbine_fig(r: SystemResult):
    gas, t, inp = r.gas, r.turbine, r.inputs
    fig = go.Figure()
    Tlo = min(t.T_out_s, t.T_out, inp.T_supply) * 0.92
    T = np.linspace(Tlo, inp.T_t_in * 1.05, 120)
    for P, name, col, d in ((inp.P_supply, f"Ps {inp.P_supply/1e5:.0f} bar", G2, "dot"),
                            (inp.P_t_in, f"P1 {inp.P_t_in/1e5:.1f} bar", G1, "dash"),
                            (inp.P_t_out, f"P2 {inp.P_t_out/1e5:.1f} bar", G1, "dot"),
                            (inp.P_amb, f"Pamb {inp.P_amb/1e5:.1f} bar", G3, "dot")):
        fig.add_trace(go.Scatter(x=[gas.s(Ti, P) / 1e3 for Ti in T], y=T, name=name,
                                 line=dict(color=col, dash=d, width=1)))
    pts = [("S", inp.T_supply, inp.P_supply), ("R", inp.T_supply, inp.P_t_in), ("1", inp.T_t_in, inp.P_t_in),
           ("2s", t.T_out_s, inp.P_t_out), ("2", t.T_out, inp.P_t_out), ("X", t.T_out, inp.P_amb)]
    path = ["S", "R", "1", "2", "X"]
    P = {k: (gas.s(Tk, Pk) / 1e3, Tk) for k, Tk, Pk in pts}
    fig.add_trace(go.Scatter(x=[P[k][0] for k in path], y=[P[k][1] for k in path], name="Process path",
                             line=dict(color=W_, width=3)))
    fig.add_trace(go.Scatter(x=[P["1"][0], P["2s"][0]], y=[P["1"][1], P["2s"][1]], name="Isentropic",
                             line=dict(color=G1, width=1.5, dash="dash")))
    fig.add_trace(go.Scatter(x=[p[0] for p in P.values()], y=[p[1] for p in P.values()], mode="markers+text",
                             text=list(P.keys()), textposition="middle right", showlegend=False,
                             marker=dict(size=9, color="#000", line=dict(color="#fff", width=2))))
    fig.update_xaxes(title="s − s0 (kJ/kg·K)")
    fig.update_yaxes(title="T (K)")
    return _layout(fig, "Drive-gas T–s path · regulator → burner → turbine → exhaust valve", height=380)


def energy_sankey(r: SystemResult):
    t, p, b = r.turbine, r.pump, r.burner
    kw = 1e-3
    exh_h = t.mdot * r.gas.cp * (t.T_out - r.inputs.T_supply) * kw
    exh_ke = t.mdot * (t.V_out**2 - t.V_in**2) / 2 * kw
    labels = ["BURNER HEAT Q̇", "TURBINE SHAFT", "CASING HEAT LOSS", "EXHAUST ENTHALPY", "EXHAUST KE GAIN",
              "PUMP INPUT", "BEARING / SEAL LOSS", "PRESSURE RISE", "KE + PE OF PROPELLANT", "PUMP LOSS (HEATING)"]
    src = [0, 0, 0, 0, 1, 1, 5, 5, 5]
    tgt = [1, 2, 3, 4, 5, 6, 7, 8, 9]
    val = [max(r.W_turbine, 0) * kw, t.Q_loss * kw, exh_h, exh_ke, r.W_shaft * kw, r.W_bearing_loss * kw,
           p.pressure_power * kw, (p.hydraulic_power - p.pressure_power) * kw, (p.power - p.hydraulic_power) * kw]
    val = [max(v, 0) for v in val]
    loss = "rgba(140,140,140,0.35)"
    good = "rgba(255,255,255,0.55)"
    fig = go.Figure(go.Sankey(
        node=dict(label=labels, pad=16, thickness=14, color=["#fff", "#fff", "#555", "#777", "#777", "#fff", "#555",
                                                              "#fff", "#bbb", "#555"],
                  line=dict(color="#000", width=0.5)),
        link=dict(source=src, target=tgt, value=val,
                  color=[good, loss, loss, loss, good, loss, good, good, loss],
                  hovertemplate="%{value:,.1f} kW<extra></extra>"),
        valueformat=",.1f", valuesuffix=" kW", textfont=dict(color="#fff", family="JetBrains Mono", size=11)))
    return _layout(fig, "Energy transfer (kW) · first-law bookkeeping", height=360)


def device_conditions_fig(r: SystemResult):
    inp, t, p = r.inputs, r.turbine, r.pump
    devs = ["REGULATOR", "BURNER", "TURBINE", "EXH VALVE", "PUMP"]
    Pin = [inp.P_supply, inp.P_t_in, inp.P_t_in, inp.P_t_out, p.P_in]
    Pout = [inp.P_t_in, inp.P_t_in, inp.P_t_out, inp.P_amb, p.P_out]
    Tin = [inp.T_supply, inp.T_supply, inp.T_t_in, t.T_out, p.T_in]
    Tout = [inp.T_supply, inp.T_t_in, t.T_out, t.T_out, p.T_out]
    fig = make_subplots(rows=1, cols=2, subplot_titles=("PRESSURE (bar)", "TEMPERATURE (K)"))
    fig.add_trace(go.Bar(name="Inlet", x=devs, y=[v / 1e5 for v in Pin], marker_color="#555",
                         marker_line=dict(color="#fff", width=1)), 1, 1)
    fig.add_trace(go.Bar(name="Outlet", x=devs, y=[v / 1e5 for v in Pout], marker_color="#fff"), 1, 1)
    fig.add_trace(go.Bar(name="Inlet", x=devs, y=Tin, marker_color="#555", showlegend=False,
                         marker_line=dict(color="#fff", width=1)), 1, 2)
    fig.add_trace(go.Bar(name="Outlet", x=devs, y=Tout, marker_color="#fff", showlegend=False), 1, 2)
    fig.update_layout(barmode="group")
    fig.update_yaxes(type="log", row=1, col=1)
    fig.update_annotations(font=dict(size=11, color="#aaa"))
    return _layout(fig, "Inlet vs outlet of every SSSF device", height=360)


def margins_fig(r: SystemResult):
    names = [n.upper() for n in r.margins.keys()]
    vals = [max(min(v, 1.0), -0.5) * 100 for v in r.margins.values()]
    cols = ["#fff" if v < 0 else "#8a8a8a" if v < 5 else "#d9d9d9" for v in vals]
    pats = ["/" if v < 0 else "" for v in vals]
    fig = go.Figure(go.Bar(x=vals, y=names, orientation="h", marker=dict(color=cols, pattern_shape=pats),
                           text=[f"{v:+.1f}%" for v in vals], textposition="auto", textfont=dict(color="#000")))
    fig.add_vline(x=0, line_color="#fff", line_width=2)
    fig.add_vline(x=5, line_color="#666", line_dash="dot")
    fig.update_xaxes(title="Margin to limit (%) · negative = exceeded", range=[-50, 100])
    return _layout(fig, "Operating-limit margins", height=340)


def sweep_fig(xs, series: dict, xlabel: str, ylabel: str, title: str, hlines=None, vline=None):
    fig = go.Figure()
    for i, (name, ys) in enumerate(series.items()):
        fig.add_trace(go.Scatter(x=xs, y=ys, name=name, mode="lines",
                                 line=dict(width=2.6, color=GREYS[i % len(GREYS)], dash=DASHES[i % len(DASHES)])))
    for y, txt in (hlines or []):
        fig.add_hline(y=y, line_dash="dot", line_color="#777", annotation_text=txt)
    if vline is not None:
        fig.add_vline(x=vline, line_dash="dot", line_color="#fff", annotation_text="CURRENT")
    fig.update_xaxes(title=xlabel)
    fig.update_yaxes(title=ylabel)
    return _layout(fig, title, height=400)


def comparison_bars(df, metrics: list[str]):
    fig = make_subplots(rows=1, cols=len(metrics), subplot_titles=[m.upper() for m in metrics])
    for j, m in enumerate(metrics, start=1):
        fig.add_trace(go.Bar(x=df["Case"], y=df[m], marker=dict(color=GREYS[:len(df)], line=dict(color="#fff", width=1),
                                                                 pattern_shape=["", "/", ".", "x", "-", "+"][:len(df)]),
                             showlegend=False, text=[f"{v:.3g}" for v in df[m]], textposition="outside"), 1, j)
    fig.update_yaxes(rangemode="tozero")
    fig.update_annotations(font=dict(size=10, color="#aaa"))
    return _layout(fig, "Case comparison", height=380)


def comparison_operating_fig(named_results):
    fig = go.Figure()
    x = np.linspace(0.02, 1.6, 160)
    for i, (name, r) in enumerate(named_results):
        c, d = GREYS[i % len(GREYS)], DASHES[i % len(DASHES)]
        s, inp = r.spec, r.inputs
        W = [pump_power_at_flow(s, r.liquid, xi * s.mdot_nom, inp) / 1e6 for xi in x]
        fig.add_trace(go.Scatter(x=x * 100, y=np.maximum(W, 0), name=f"{name} · demand", line=dict(color=c, width=2, dash=d)))
        fig.add_trace(go.Scatter(x=[0, 160], y=[r.W_shaft / 1e6] * 2, name=f"{name} · supply",
                                 line=dict(color=c, width=1, dash="dot"), opacity=0.7))
        fig.add_trace(go.Scatter(x=[r.x * 100], y=[r.W_shaft / 1e6], mode="markers", showlegend=False,
                                 marker=dict(size=13, color="#000", symbol="diamond", line=dict(color=c, width=3))))
    fig.update_xaxes(title="Delivered propellant flow (% nominal)", range=[0, 160])
    fig.update_yaxes(title="Power (MW)", rangemode="tozero")
    return _layout(fig, "Operating points of the compared cases", height=420)


def flight_fig(fr):
    fig = make_subplots(rows=1, cols=2, subplot_titles=("ALTITUDE (km)", "VELOCITY (m/s) · FUEL (%)"))
    fig.add_trace(go.Scatter(x=fr.t, y=[h / 1e3 for h in fr.h], name="Altitude", line=dict(color="#fff", width=2.5)), 1, 1)
    fig.add_trace(go.Scatter(x=fr.t, y=fr.v, name="Velocity", line=dict(color="#fff", width=2.5)), 1, 2)
    fig.add_trace(go.Scatter(x=fr.t, y=[f * 100 * max(max(fr.v), 1) / 100 for f in fr.fuel], name="Fuel (scaled)",
                             line=dict(color="#888", width=2, dash="dash")), 1, 2)
    if fr.goal_type == "apogee":
        fig.add_hline(y=fr.goal_value, line_dash="dot", line_color="#888", annotation_text="GOAL", row=1, col=1)
    fig.update_xaxes(title="Mission elapsed time (s)")
    fig.update_annotations(font=dict(size=11, color="#aaa"))
    return _layout(fig, "Flight telemetry", height=330)
