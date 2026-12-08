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


def diagram(r: PlantResult, target_W: float, pressure_frac: float = 0.5, key: str = "plant", failed=()) -> bool:
    """Draw the plant. Until the user has assembled it, show the build-it puzzle. Returns True when live."""
    ss = st.session_state
    bkey = f"plant_build_{ss.get('build_rev', 0)}"
    is_assembled()
    html = turbine_diagram_html(r, target_W, pressure_frac, failed=failed)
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
             ("Exit temp T2", f"{r.turbine.T_out:,.0f} K", None),
             ("Fire → shaft Ẇ/Q̇", f"{(r.W / r.Q_fire * 100 if r.Q_fire > 0 else 0):.1f} %", f"turbine η {r.inp.eta:.2f}")]
    cols = st.columns(len(items) if wide else 2)
    for i, (a, b, d) in enumerate(items):
        cols[i % len(cols)].metric(a, b, d, delta_color="off")
    for w in r.warnings:
        if w.level != "danger":
            note(st, f"<b>{w.code}</b> · {w.message}")


def ledger(r: PlantResult) -> pd.DataFrame:
    t, inp = r.turbine, r.inp
    rows = [
        ("Inlet pressure P1", f"{inp.P1/1e5:.2f} bar"), ("Inlet temperature T1", f"{r.T1:.1f} K"),
        ("Outlet pressure P2", f"{inp.P2/1e5:.2f} bar"), ("Outlet temperature T2", f"{t.T_out:.1f} K"),
        ("Ideal exit T2s (P v^k)", f"{t.T_out_s:.1f} K"), ("Mass flow rate ṁ", f"{inp.mdot:.4g} kg/s"),
        ("Heat added by fire Q̇", kw(r.Q_fire)), ("Casing heat loss Q̇loss", kw(inp.Q_loss)),
        ("Shaft work Ẇ", kw(r.W)), ("Specific work w", f"{r.specific_work/1e3:.1f} kJ/kg"),
        ("Turbine efficiency η", f"{inp.eta:.3f}"), ("Fire-to-shaft efficiency Ẇ/Q̇", f"{(r.W / r.Q_fire * 100 if r.Q_fire > 0 else 0):.1f} %"), ("Velocities V1 → V2", f"{t.V_in:.0f} → {t.V_out:.0f} m/s"),
        ("Ideal work ṁ(h1 − h2s)", kw(t.mdot * t.w_ideal)), ("Energy left in exhaust ṁcp(T2 − Ts)", kw(t.mdot * r.gas.cp * (t.T_out - inp.T_supply))),
    ]
    return pd.DataFrame(rows, columns=["Quantity", "Value"])


GRAPHS = ["In vs Out", "Energy", "Performance", "Numbers"]


def details(r: PlantResult, key: str, target_W: float | None = None):
    """Graph panel. A segmented picker (clearly clickable) chooses the view; In vs Out is shown first."""
    st.markdown("<div class='kicker' style='letter-spacing:.2em;margin-bottom:4px'>▸ Click to switch graphs</div>",
                unsafe_allow_html=True)
    choice = st.segmented_control("Graph", GRAPHS, default=GRAPHS[0], key=f"{key}_graph",
                                  label_visibility="collapsed") or GRAPHS[0]
    tW = target_W if target_W is not None else r.sc.W_req
    if choice == "In vs Out":
        st.plotly_chart(plots.io_fig(r), width="stretch", theme=None, key=f"{key}_io")
    elif choice == "Energy":
        st.plotly_chart(plots.energy_fig(r), width="stretch", theme=None, key=f"{key}_en")
    elif choice == "Performance":
        st.plotly_chart(plots.performance_fig(r, tW), width="stretch", theme=None, key=f"{key}_pf")
    else:
        st.dataframe(ledger(r), hide_index=True, width="stretch")


def failure_report(items: list[dict], title: str = "FAILURE REPORT"):
    """Explain, part by part, what failed, why (physics) and how to fix it."""
    if not items:
        return
    rows = "".join(
        f"<div style='border-top:1px solid #333;padding:10px 0'>"
        f"<div style='font:700 12px JetBrains Mono,monospace;letter-spacing:.16em;color:#fff'>✕ {it['part']}</div>"
        f"<div style='color:#ddd;font-size:14px;margin-top:4px'>{it['what']}</div>"
        f"<div style='color:#9a9a9a;font:12px JetBrains Mono,monospace;margin-top:4px'>WHY · {it['why']}</div>"
        f"<div style='color:#fff;font:12px JetBrains Mono,monospace;margin-top:2px'>FIX · {it['fix']}</div></div>"
        for it in items)
    st.markdown(f"<div style='border:1.5px solid #fff;border-radius:16px;padding:12px 18px;margin:8px 0'>"
                f"<div style='font:900 13px Orbitron,sans-serif;letter-spacing:.2em;color:#fff;margin-bottom:4px'>"
                f"{title}</div>{rows}</div>", unsafe_allow_html=True)


def start_stop(key: str) -> bool:
    """START / STOP equipment toggle. Returns running state."""
    ss = st.session_state
    rk = f"{key}_running"
    ss.setdefault(rk, True)

    def flip():
        ss[rk] = not ss[rk]
    st.button("■ STOP TURBINE" if ss[rk] else "▶ START TURBINE", key=f"{key}_ss", on_click=flip,
              type="secondary" if ss[rk] else "primary", width="stretch")
    return ss[rk]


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
