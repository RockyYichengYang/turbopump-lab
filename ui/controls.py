"""Streamlit control panels.

* Operator console (missions + free play): valve handwheels and burner dial (%).
* Engineer console (free play): every physical input of every SSSF device.
Widget values live in st.session_state under '<prefix>_<name>'.
"""
from __future__ import annotations

import math

import streamlit as st

from thermo.engine import EngineSpec
from thermo.properties import GASES, LIQUIDS
from thermo.turbopump import OperatingInputs, default_inputs, simulate
from game.operator import VALVES, ValveState, ranges

# ---------------------------------------------------------------------------- operator


def _readout(name: str, spec: EngineSpec, frac: float, vs: ValveState | None = None) -> str:
    rg = ranges(spec)
    if name == "supply":
        return f"ṁ<sub>t</sub> = <b>{frac*rg.mdot_max:.3g} kg/s</b>"
    if name == "regulator":
        return f"P<sub>1</sub> = <b>{(rg.P_amb + frac*(rg.P_supply-rg.P_amb))/1e5:.1f} bar</b> (supply {rg.P_supply/1e5:.0f} bar)"
    if name == "burner":
        T1 = ""
        if vs is not None and vs.supply > 0:
            cp = GASES[spec.gas_key].cp
            T1 = f" → T<sub>1</sub> ≈ <b>{spec.T_supply + frac*rg.Q_max/(vs.supply*rg.mdot_max*cp):.0f} K</b> (commanded)"
        return f"Q̇ = <b>{frac*rg.Q_max/1e6:.3f} MW</b>{T1}"
    if name == "exhaust":
        return f"P<sub>2</sub> = <b>{(rg.P_amb + (1-frac)*(rg.P2_closed-rg.P_amb))/1e5:.2f} bar</b>"
    if name == "tank":
        return f"P<sub>tank</sub> = <b>{(rg.P_tank_lo + frac*(rg.P_tank_hi-rg.P_tank_lo))/1e5:.2f} bar</b>"
    return ""


def load_valves(prefix: str, vs: ValveState):
    for k in VALVES:
        st.session_state[f"{prefix}_v_{k}"] = round(getattr(vs, k) * 100, 1)


def operator_panel(prefix: str, spec: EngineSpec, unlocked: list[str], vs0: ValveState,
                   supply_cap: float | None = None) -> ValveState:
    vs = ValveState(**vars(vs0))
    for k, (label, help_) in VALVES.items():
        key = f"{prefix}_v_{k}"
        if key not in st.session_state:
            st.session_state[key] = round(getattr(vs0, k) * 100, 1)
        if k in unlocked:
            hi = 100.0
            if k == "supply" and supply_cap is not None:
                hi = round(min(100.0, supply_cap * 100), 1)
                st.session_state[key] = min(st.session_state[key], hi)
            val = st.slider(label, 0.0, hi, step=0.5, key=key, format="%.1f %%", help=help_)
            setattr(vs, k, val / 100)
            st.markdown(f"<div class='readout'>{_readout(k, spec, val/100, vs)}</div>", unsafe_allow_html=True)
        else:
            st.markdown(f"<div class='readout'>🔒 {label} · <b>{getattr(vs0, k)*100:.0f} %</b> · "
                        f"{_readout(k, spec, getattr(vs0, k), vs)}</div>", unsafe_allow_html=True)
    return vs


# ---------------------------------------------------------------------------- engineer
# name: (label, to_display(SI)->disp, from_display(disp)->SI, fmt, help)
def _area_to_mm(a):
    return math.sqrt(4 * a / math.pi) * 1000 if a > 0 else 0.0


def _mm_to_area(d):
    return math.pi * (d / 1000) ** 2 / 4


ENG = {
    "mdot_t":     ("ṁ_t · drive-gas mass flow (kg/s)", lambda v: v, lambda d: d, "%.3f", "Drive-gas mass flow."),
    "P_supply":   ("P_s · gas-generator supply pressure (bar)", lambda v: v / 1e5, lambda d: d * 1e5, "%.1f", None),
    "T_supply":   ("T_s · drive-gas supply temperature (K)", lambda v: v, lambda d: d, "%.0f", None),
    "burner_Q":   ("Q̇ · burner heat-release rate (MW)", lambda v: v / 1e6, lambda d: d * 1e6, "%.3f", "Heat transfer rate into the drive gas."),
    "T_t_in":     ("T1 · turbine inlet temperature (K)", lambda v: v, lambda d: d, "%.0f", None),
    "P_t_in":     ("P1 · turbine inlet pressure (bar)", lambda v: v / 1e5, lambda d: d * 1e5, "%.1f", "Regulator outlet. Cannot exceed P_s."),
    "P_t_out":    ("P2 · turbine outlet pressure (bar)", lambda v: v / 1e5, lambda d: d * 1e5, "%.2f", None),
    "turb_Q_loss": ("Q̇_loss · turbine casing heat loss (kW)", lambda v: v / 1e3, lambda d: d * 1e3, "%.0f", None),
    "A_t_in":     ("A1 · turbine inlet duct area (cm²)", lambda v: v * 1e4, lambda d: d / 1e4, "%.1f", "Sets V1 = ṁ v1 / A1."),
    "A_t_out":    ("A2 · turbine exhaust duct area (cm²)", lambda v: v * 1e4, lambda d: d / 1e4, "%.1f", "Sets V2 = ṁ v2 / A2."),
    "eta_t":      ("η_t · turbine isentropic efficiency", lambda v: v, lambda d: d, "%.2f", None),
    "eta_m":      ("η_m · shaft / coupling efficiency", lambda v: v, lambda d: d, "%.3f", None),
    "eta_p":      ("η_p · pump isentropic efficiency", lambda v: v, lambda d: d, "%.2f", None),
    "P_tank":     ("P_tank · tank ullage pressure (bar)", lambda v: v / 1e5, lambda d: d * 1e5, "%.2f", None),
    "h_tank":     ("h · liquid level above pump inlet (m)", lambda v: v, lambda d: d, "%.1f", "Potential energy helps suction."),
    "A_p_in":     ("D3 · suction line diameter (mm)", _area_to_mm, _mm_to_area, "%.0f", None),
    "A_p_out":    ("D4 · discharge line diameter (mm)", _area_to_mm, _mm_to_area, "%.0f", None),
    "dz_pump":    ("Δz · injector elevation above pump (m)", lambda v: v, lambda d: d, "%.1f", None),
}

GROUPS = {
    "DRIVE-GAS SUPPLY · VALVES · BURNER": ["mdot_t", "P_supply", "T_supply", "burner_Q", "T_t_in", "P_t_in"],
    "TURBINE": ["P_t_out", "eta_t", "turb_Q_loss", "A_t_in", "A_t_out"],
    "SHAFT": ["eta_m"],
    "PUMP · PROPELLANT LINES": ["eta_p", "P_tank", "h_tank", "A_p_in", "A_p_out", "dz_pump"],
}


def eng_bounds(name: str, spec: EngineSpec):
    nom = default_inputs(spec)
    W_nom = simulate(spec, nom).W_turbine
    d = ENG[name][1]
    b = {
        "mdot_t": (0.0, 3.0 * nom.mdot_t, nom.mdot_t / 400),
        "P_supply": (10.0, 220.0, 1.0),
        "T_supply": (200.0, 700.0, 5.0),
        "burner_Q": (0.0, d(2.6 * nom.burner_Q), d(nom.burner_Q) / 300),
        "T_t_in": (350.0, 1400.0, 5.0),
        "P_t_in": (2.0, 220.0, 0.5),
        "P_t_out": (1.0, 20.0, 0.05),
        "turb_Q_loss": (0.0, round(max(50.0, 0.4 * W_nom / 1e3)), max(1.0, round(W_nom / 1e3 / 400))),
        "A_t_in": (d(nom.A_t_in) * 0.3, d(nom.A_t_in) * 3, d(nom.A_t_in) / 100),
        "A_t_out": (d(nom.A_t_out) * 0.3, d(nom.A_t_out) * 3, d(nom.A_t_out) / 100),
        "eta_t": (0.30, 0.95, 0.01), "eta_m": (0.85, 1.0, 0.005), "eta_p": (0.40, 0.95, 0.01),
        "P_tank": (1.0, round(spec.P_tank_max * 1.3e-5, 1), 0.05),
        "h_tank": (0.0, 30.0, 0.5),
        "A_p_in": (round(d(nom.A_p_in) * 0.4), round(d(nom.A_p_in) * 2.5), 1.0),
        "A_p_out": (round(d(nom.A_p_out) * 0.4), round(d(nom.A_p_out) * 2.5), 1.0),
        "dz_pump": (-5.0, 5.0, 0.1),
    }[name]
    lo, hi, step = (float(x) for x in b)
    return lo, hi, max(step, 1e-4)


def load_engineer(prefix: str, inp: OperatingInputs, spec: EngineSpec):
    for name, (_, to_d, *_r) in ENG.items():
        lo, hi, _ = eng_bounds(name, spec)
        st.session_state[f"{prefix}_e_{name}"] = float(min(max(to_d(getattr(inp, name)), lo), hi))
    st.session_state[f"{prefix}_gas_key"] = inp.gas_key
    st.session_state[f"{prefix}_tmode"] = "Set T1 directly" if inp.temp_mode == "direct" else "Set burner heat Q̇"


def engineer_panel(prefix: str, spec: EngineSpec, base: OperatingInputs) -> OperatingInputs:
    inp = base.copy()
    key = f"{prefix}_tmode"
    st.session_state.setdefault(key, "Set T1 directly")
    mode = st.radio("Turbine inlet temperature from", ["Set T1 directly", "Set burner heat Q̇"], key=key, horizontal=True)
    inp.temp_mode = "direct" if mode.startswith("Set T1") else "burner"
    for group, names in GROUPS.items():
        with st.expander(group, expanded=(group.startswith("DRIVE"))):
            for name in names:
                if name == "burner_Q" and inp.temp_mode == "direct":
                    continue
                if name == "T_t_in" and inp.temp_mode == "burner":
                    continue
                label, to_d, from_d, fmt, hlp = ENG[name]
                lo, hi, step = eng_bounds(name, spec)
                k = f"{prefix}_e_{name}"
                if k not in st.session_state:
                    st.session_state[k] = float(min(max(to_d(getattr(base, name)), lo), hi))
                val = st.slider(label, lo, hi, step=step, key=k, format=fmt, help=hlp)
                setattr(inp, name, from_d(val))
    return inp


def render_gas_select(prefix: str, default_key: str) -> str:
    key = f"{prefix}_gas_key"
    st.session_state.setdefault(key, default_key)
    return st.selectbox("Turbine drive gas", list(GASES.keys()), key=key, format_func=lambda k: GASES[k].name)


def run_buttons(prefix: str):
    rk = f"{prefix}_running"
    st.session_state.setdefault(rk, True)
    c1, c2, c3 = st.columns(3)
    if c1.button("▶ RUN", key=f"{prefix}_start", width="stretch",
                 type="primary" if not st.session_state[rk] else "secondary"):
        st.session_state[rk] = True
    if c2.button("■ STOP", key=f"{prefix}_stop", width="stretch"):
        st.session_state[rk] = False
    reset = c3.button("↺ RESET", key=f"{prefix}_reset", width="stretch")
    return st.session_state[rk], reset
