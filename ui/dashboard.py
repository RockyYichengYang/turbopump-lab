"""Shared live-results dashboard: animation, numeric displays, warnings, plots, launch."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from thermo.turbopump import SystemResult, default_inputs
from thermo.flight import simulate_flight, FlightResult
from game.operator import ranges
from viz.diagram import engine_diagram_html
from viz.launch import launch_html
from viz import plots
from viz.theme import alert


def show_html(html: str, height: int):
    if hasattr(st, "iframe"):
        st.iframe(html, height=height)
    else:  # Streamlit < 1.52
        import streamlit.components.v1 as components
        components.html(html, height=height)


def fmt_power(w):
    return f"{w/1e6:,.3f} MW" if abs(w) >= 1e6 else f"{w/1e3:,.1f} kW"


def render_metrics(r: SystemResult):
    items = [
        ("Flow delivered", f"{r.x*100:.1f} %", f"{(r.x - r.inputs.target_frac)*100:+.1f} vs target", None),
        ("Ẇ turbine", fmt_power(r.W_turbine), None, "ṁ[(h1−h2)+ΔKE] − Q̇loss"),
        ("Ẇ pump", fmt_power(r.pump.power), None, "ṁ[vΔP + ΔKE + gΔz]/η_p"),
        ("Q̇ burner", fmt_power(r.burner.Q), None, "ṁ cp (T1 − Ts)"),
        ("Pc chamber", f"{r.Pc/1e5:.1f} bar", None, None),
        ("Thrust / eng", f"{r.thrust/1e3:,.0f} kN", None, None),
        ("Shaft rpm", f"{r.N_rpm/1e3:.1f}k", None, f"{r.N_rpm:,.0f} rpm"),
        ("Drive gas", f"{r.drive_gas_fraction*100:.2f} %", None,
         "Share of all propellant burned just to drive the turbine"),
        ("Isp eff", f"{r.isp_eff:.1f} s", None, "Thrust / (g0 · total flow incl. drive gas)"),
        ("η turbopump", f"{r.eta_overall*100:.1f} %", None, "Hydraulic power / isentropic turbine power"),
        ("η 2nd law", f"{r.eta_second_law*100:.1f} %", None, "Hydraulic power / exergy of gas entering turbine"),
        ("X destroyed", fmt_power(r.exergy_destroyed_total), None, "T0 · ΣS_gen over all devices"),
    ]
    for start in range(0, len(items), 4):
        cols = st.columns(4)
        for c, (lab, val, delta, hlp) in zip(cols, items[start:start + 4]):
            c.metric(lab, val, delta, delta_color="off", help=hlp, border=True)


def render_warnings(r: SystemResult):
    if not r.inputs.running:
        alert(st, "info", "STANDBY", "Equipment stopped. Press START to open the gas-generator valve.")
        return
    head = r.status.split(" · ")
    alert(st, r.status_level, head[0], head[1] if len(head) > 1 else r.status)
    if not r.warnings:
        alert(st, "info", "LIMITS", "Every operating limit has more than 5 % margin.")
    for w in r.warnings:
        alert(st, w.level, w.code, w.message)


def state_table(r: SystemResult) -> pd.DataFrame:
    t, p, inp, g = r.turbine, r.pump, r.inputs, r.gas
    rows = [
        ("S  Supply", inp.P_supply, inp.T_supply, g.h(inp.T_supply), g.s(inp.T_supply, inp.P_supply), inp.mdot_t, t.V_in),
        ("R  Regulator exit", inp.P_t_in, inp.T_supply, g.h(inp.T_supply), g.s(inp.T_supply, inp.P_t_in), inp.mdot_t, t.V_in),
        ("1  Turbine inlet", inp.P_t_in, inp.T_t_in, t.h_in, g.s(inp.T_t_in, inp.P_t_in), inp.mdot_t, t.V_in),
        ("2s Turbine exit (isen.)", inp.P_t_out, t.T_out_s, g.h(t.T_out_s), g.s(inp.T_t_in, inp.P_t_in), inp.mdot_t, float("nan")),
        ("2  Turbine exit", inp.P_t_out, t.T_out, t.h_out, g.s(t.T_out, inp.P_t_out), inp.mdot_t, t.V_out),
        ("X  Exhaust valve exit", inp.P_amb, t.T_out, t.h_out, g.s(t.T_out, inp.P_amb), inp.mdot_t, t.V_out),
        ("3  Pump inlet", p.P_in, p.T_in, p.h_in, r.liquid.s(p.T_in), p.mdot, p.V_in),
        ("4  Pump discharge", p.P_out, p.T_out, p.h_out, r.liquid.s(p.T_out), p.mdot, p.V_out),
    ]
    df = pd.DataFrame(rows, columns=["State", "P (bar)", "T (K)", "h (kJ/kg)", "s−s0 (kJ/kg·K)", "ṁ (kg/s)", "V (m/s)"])
    df["P (bar)"] /= 1e5
    df["h (kJ/kg)"] /= 1e3
    df["s−s0 (kJ/kg·K)"] /= 1e3
    return df


def device_ledger(r: SystemResult) -> pd.DataFrame:
    """One row per SSSF device: exactly the quantities used in AME 310 problems."""
    inp, t, p, b = r.inputs, r.turbine, r.pump, r.burner
    rows = [
        ("Regulator valve (throttle)", inp.P_supply, inp.T_supply, inp.P_t_in, inp.T_supply, inp.mdot_t, 0.0, 0.0, "—", r.regulator.s_gen_rate, r.regulator.exergy_destroyed),
        ("Burner (heat addition)", inp.P_t_in, inp.T_supply, inp.P_t_in, inp.T_t_in, inp.mdot_t, b.Q, 0.0, "—", b.s_gen_rate, b.exergy_destroyed),
        ("Turbine", inp.P_t_in, inp.T_t_in, inp.P_t_out, t.T_out, inp.mdot_t, -t.Q_loss, r.W_turbine, f"η_t {inp.eta_t:.2f}", t.s_gen_rate, t.exergy_destroyed),
        ("Exhaust valve (throttle)", inp.P_t_out, t.T_out, inp.P_amb, t.T_out, inp.mdot_t, 0.0, 0.0, "—", r.exhaust_valve.s_gen_rate, r.exhaust_valve.exergy_destroyed),
        ("Shaft / coupling", float("nan"), float("nan"), float("nan"), float("nan"), float("nan"), -r.W_bearing_loss, 0.0, f"η_m {inp.eta_m:.3f}", 0.0, 0.0),
        ("Pump", p.P_in, p.T_in, p.P_out, p.T_out, p.mdot, 0.0, -p.power, f"η_p {inp.eta_p:.2f}", p.s_gen_rate, p.exergy_destroyed),
    ]
    df = pd.DataFrame(rows, columns=["Device", "P_in (bar)", "T_in (K)", "P_out (bar)", "T_out (K)", "ṁ (kg/s)",
                                     "Q̇ in (kW)", "Ẇ out (kW)", "Efficiency", "S_gen (W/K)", "X_dest (kW)"])
    for c in ("P_in (bar)", "P_out (bar)"):
        df[c] /= 1e5
    for c in ("Q̇ in (kW)", "Ẇ out (kW)", "X_dest (kW)"):
        df[c] /= 1e3
    return df


def render_diagram(r: SystemResult, valves=None, active=None):
    spec = r.spec
    show_html(engine_diagram_html(r, default_inputs(spec).mdot_t, ranges(spec).Q_max, valves, active, height=560), height=575)


def render_live(r: SystemResult, key: str, valves=None, active=None, diagram=True):
    if diagram:
        render_diagram(r, valves, active)
    render_warnings(r)
    render_metrics(r)
    tabs = st.tabs(["Operating point", "Device ledger", "T–s path", "Energy flow", "Inlet / outlet",
                    "Limit margins", "State table"])
    with tabs[0]:
        st.plotly_chart(plots.operating_point_fig(r), width="stretch", theme=None, key=f"{key}_op")
        st.caption("Pump demand comes from the engine system curve P4 = Pc,nom(x + f·x²) plus the suction-line, KE and PE "
                   "terms. The operating point is where it meets the shaft power from the turbine.")
    with tabs[1]:
        st.dataframe(device_ledger(r).style.format(precision=2, na_rep="—"), width="stretch", hide_index=True)
        st.caption("Sign convention: Q̇ positive INTO the device, Ẇ positive OUT of the device (pump work is negative).")
    with tabs[2]:
        st.plotly_chart(plots.ts_turbine_fig(r), width="stretch", theme=None, key=f"{key}_ts")
    with tabs[3]:
        st.plotly_chart(plots.energy_sankey(r), width="stretch", theme=None, key=f"{key}_sk")
    with tabs[4]:
        st.plotly_chart(plots.device_conditions_fig(r), width="stretch", theme=None, key=f"{key}_io")
    with tabs[5]:
        st.plotly_chart(plots.margins_fig(r), width="stretch", theme=None, key=f"{key}_mg")
    with tabs[6]:
        st.dataframe(state_table(r).style.format(precision=3, na_rep="—"), width="stretch", hide_index=True)


def render_launch(r: SystemResult, key: str, goal_value: float | None = None) -> FlightResult:
    fr = simulate_flight(r, goal_value=goal_value)
    spec = r.spec
    show_html(launch_html(fr, r.x, spec.vehicle, spec.name.split("·")[0].strip(), spec.n_eng), height=610)
    c = st.columns(5)
    c[0].metric("Outcome", {"flight": "FLIGHT", "no_liftoff": "NO LIFTOFF", "explosion": "LOST", "abort": "ABORT"}[fr.outcome], border=True)
    c[1].metric("Lift-off T/W", f"{fr.liftoff_tw:.2f}", border=True)
    c[2].metric("Apogee", f"{fr.apogee_km:,.1f} km", border=True)
    c[3].metric("Burnout velocity", f"{fr.burnout_v:,.0f} m/s", border=True)
    c[4].metric("Objective", "MET" if fr.goal_met else "MISSED", fr.goal_text, delta_color="off", border=True)
    alert(st, "success" if fr.goal_met else ("danger" if fr.outcome in ("explosion",) else "caution"),
          "FLIGHT REPORT", fr.message)
    if fr.outcome == "flight":
        st.plotly_chart(plots.flight_fig(fr), width="stretch", theme=None, key=f"{key}_fl")
    return fr


def summary_row(name: str, r: SystemResult) -> dict:
    return {
        "Case": name, "Engine": r.spec.name.split("·")[0].strip(),
        "Delivered flow (%)": r.x * 100, "Propellant flow (kg/s)": r.mdot_p,
        "Drive-gas flow (kg/s)": r.inputs.mdot_t, "Burner Q (MW)": r.burner.Q / 1e6,
        "Turbine inlet T (K)": r.inputs.T_t_in, "Turbine exit T (K)": r.turbine.T_out,
        "Turbine inlet P (bar)": r.inputs.P_t_in / 1e5, "Turbine exit P (bar)": r.inputs.P_t_out / 1e5,
        "Turbine PR (-)": r.turbine.pressure_ratio, "Turbine Q loss (kW)": r.turbine.Q_loss / 1e3,
        "Pump discharge P (bar)": r.Pd / 1e5, "Chamber P (bar)": r.Pc / 1e5,
        "Turbine power (MW)": r.W_turbine / 1e6, "Pump power (MW)": r.pump.power / 1e6,
        "Thrust (kN)": r.thrust / 1e3, "Shaft speed (rpm)": r.N_rpm,
        "Drive-gas fraction (%)": r.drive_gas_fraction * 100, "Effective Isp (s)": r.isp_eff,
        "Turbopump eff. (%)": r.eta_overall * 100, "2nd-law eff. (%)": r.eta_second_law * 100,
        "Exergy destroyed (kW)": r.exergy_destroyed_total / 1e3,
        "Min. limit margin (%)": min(r.margins.values()) * 100,
        "Status": r.status,
    }
