"""Shared displays: diagram, readouts, turbine details and the launch."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from thermo.turbopump import PlantResult
from thermo.flight import simulate_flight, FlightResult
from viz.diagram import turbine_diagram_html
from ui.plant_component import plant, build_done
from viz.launch import launch_html
from viz import plots
from viz.theme import pill, note


def show_html(html: str, height: int):
    if hasattr(st, "iframe"):
        st.iframe(html, height=height)
    else:  # Streamlit < 1.52
        import streamlit.components.v1 as components
        components.html(html, height=height)


def kw(w):
    return f"{w/1e6:,.2f} MW" if abs(w) >= 1e6 else f"{w/1e3:,.1f} kW"


def is_assembled() -> bool:
    ss = st.session_state
    ss.setdefault("build_rev", 0)
    if not ss.get("assembled") and build_done(f"plant_build_{ss.build_rev}"):
        ss.assembled = True
    return bool(ss.get("assembled"))


def diagram(r: PlantResult, target_W: float, pressure_frac: float = 0.5, key: str = "plant") -> bool:
    """Draw the plant. Until the user has assembled it, show the build-it puzzle. Returns True when live."""
    ss = st.session_state
    bkey = f"plant_build_{ss.get('build_rev', 0)}"
    is_assembled()
    html = turbine_diagram_html(r, target_W, pressure_frac)
    if ss.get("assembled"):
        plant(f"{key}_live", html, True)
        return True
    plant(bkey, html, False)
    return False


def readouts(r: PlantResult, target_W: float, wide: bool = True):
    err = (r.W - target_W) / target_W * 100
    items = [("Shaft work Ẇ", kw(r.W), f"{err:+.1f} %"),
             ("Inlet temp T1", f"{r.T1:,.0f} K", f"limit {r.sc.T_max:,.0f} K"),
             ("Fuel delivered", f"{r.x*100:.0f} %", None),
             ("Exit temp T2", f"{r.turbine.T_out:,.0f} K", None)]
    cols = st.columns(len(items) if wide else 2)
    for i, (a, b, d) in enumerate(items):
        cols[i % len(cols)].metric(a, b, d, delta_color="off")
    for w in r.warnings:
        note(st, f"<b>{w.code}</b> · {w.message}")


def ledger(r: PlantResult) -> pd.DataFrame:
    t, inp = r.turbine, r.inp
    rows = [
        ("Inlet pressure P1", f"{inp.P1/1e5:.2f} bar"), ("Inlet temperature T1", f"{r.T1:.1f} K"),
        ("Outlet pressure P2", f"{inp.P2/1e5:.2f} bar"), ("Outlet temperature T2", f"{t.T_out:.1f} K"),
        ("Isentropic outlet T2s", f"{t.T_out_s:.1f} K"), ("Mass flow rate ṁ", f"{inp.mdot:.4g} kg/s"),
        ("Heat added by fire Q̇", kw(r.Q_fire)), ("Casing heat loss Q̇loss", kw(inp.Q_loss)),
        ("Shaft work Ẇ", kw(r.W)), ("Specific work w", f"{r.specific_work/1e3:.1f} kJ/kg"),
        ("Isentropic efficiency η", f"{inp.eta:.3f}"), ("Velocities V1 → V2", f"{t.V_in:.0f} → {t.V_out:.0f} m/s"),
        ("Entropy generation S_gen", f"{t.s_gen_rate:,.1f} W/K"), ("Exergy destroyed T0·S_gen", kw(t.exergy_destroyed)),
    ]
    return pd.DataFrame(rows, columns=["Quantity", "Value"])


def details(r: PlantResult, key: str):
    t1, t2, t3 = st.tabs(["Numbers", "T–s", "Energy"])
    with t1:
        st.dataframe(ledger(r), hide_index=True, width="stretch")
    with t2:
        st.plotly_chart(plots.ts_fig(r), width="stretch", theme=None, key=f"{key}_ts")
    with t3:
        st.plotly_chart(plots.energy_fig(r), width="stretch", theme=None, key=f"{key}_en")


def launch(r: PlantResult, goal: float, key: str) -> FlightResult:
    fr = simulate_flight(r, goal)
    show_html(launch_html(fr, r.x, r.sc.vehicle, r.sc.name, r.sc.n_eng), height=610)
    c = st.columns(4)
    c[0].metric("Outcome", {"flight": "FLIGHT", "no_liftoff": "STUCK ON PAD", "explosion": "LOST", "abort": "ABORT"}[fr.outcome])
    c[1].metric("Lift-off T/W", f"{fr.liftoff_tw:.2f}")
    c[2].metric("Apogee" if fr.goal_type == "apogee" else "Burnout speed", fr.achieved_text)
    c[3].metric("Launch goal", "MET" if fr.goal_met else "MISSED", fr.goal_text, delta_color="off")
    note(st, fr.message)
    return fr
