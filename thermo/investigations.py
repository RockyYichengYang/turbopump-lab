"""
Parametric investigations (numerical studies), kept separate from the UI.

Each function returns (x_values, {series_name: y_values}, x_label, y_label, title)
so that the interface only has to plot the result.
"""
from __future__ import annotations

import copy
import math
import random

import numpy as np

from .engine import ENGINES, EngineSpec
from .properties import GASES, LIQUIDS
from .turbopump import (OperatingInputs, simulate, required_drive_flow,
                        pump_power_at_flow, default_inputs)
from .turbine import solve_turbine
from .validation import validate_operating_point, constant_vs_variable_cp


def _with(inp: OperatingInputs, **kw) -> OperatingInputs:
    return inp.copy(**kw)


def inv_tit_vs_drive_flow(spec: EngineSpec, base: OperatingInputs):
    """1. Turbine inlet temperature -> drive-gas flow required for 100 % delivery."""
    T = np.linspace(600, 1250, 60)
    series = {}
    for eta in (0.45, 0.60, 0.75):
        series[f"eta_t = {eta:.2f}"] = [required_drive_flow(spec, _with(base, temp_mode="direct", T_t_in=Ti, eta_t=eta, target_frac=1.0))
                                        for Ti in T]
    return T, series, "Turbine inlet temperature T1 (K)", "Required drive-gas flow (kg/s)", \
        "Inv. 1 - Hotter drive gas needs less mass flow for the same pump"


def inv_pr_vs_specific_work(spec: EngineSpec, base: OperatingInputs):
    """2. Pressure ratio -> turbine specific work for different drive gases."""
    PR = np.linspace(1.5, 80, 80)
    series = {}
    for key in ("rp1_gg", "ch4_gg", "h2_pb", "air", "helium"):
        g = GASES[key]
        series[g.name.split("(")[0].strip()] = [
            solve_turbine(g, base.T_t_in, pr * 1e5, 1e5, 1.0, base.eta_t).w_actual / 1e3 for pr in PR]
    return PR, series, "Turbine pressure ratio P1/P2", "Specific work w_t (kJ/kg)", \
        f"Inv. 2 - Specific work vs pressure ratio (T1 = {base.T_t_in:.0f} K, eta_t = {base.eta_t:.2f})"


def inv_drive_flow_vs_delivery(spec: EngineSpec, base: OperatingInputs):
    """3. Drive-gas flow -> delivered propellant flow, for several pump efficiencies."""
    m_nom = required_drive_flow(spec, _with(base, target_frac=1.0))
    M = np.linspace(0.05, 2.0, 70) * m_nom
    series = {}
    for eta_p in (0.55, 0.70, 0.85):
        series[f"eta_p = {eta_p:.2f}"] = [simulate(spec, _with(base, mdot_t=m, eta_p=eta_p)).x * 100 for m in M]
    return M, series, "Drive-gas flow m_dot_t (kg/s)", "Delivered propellant flow (% nominal)", \
        "Inv. 3 - Turbine supply vs. propellant delivery (diminishing returns)"


def inv_throttle_power(spec: EngineSpec, base: OperatingInputs):
    """4. Throttle setting -> pump power required, for several feed-loss fractions."""
    from dataclasses import replace
    X = np.linspace(0.3, 1.2, 60)
    liq = LIQUIDS[spec.liquid_key]
    series = {}
    for f in (0.0, 0.25, 0.45, 0.70):
        s2 = replace(spec, dp_inj_frac=f / 2, dp_cool_frac=f / 2)
        W_nom = pump_power_at_flow(s2, liq, s2.mdot_nom, base)
        series[f"feed losses = {f*100:.0f}% of Pc"] = [
            100 * pump_power_at_flow(s2, liq, x * s2.mdot_nom, base) / W_nom for x in X]
    series["linear (reference)"] = list(X * 100)
    return X * 100, series, "Throttle setting (% nominal flow)", "Pump power (% of nominal)", \
        "Inv. 4 - Pump power is strongly non-linear in throttle setting"


def inv_tank_pressure_npsh(spec: EngineSpec, base: OperatingInputs):
    """5. Tank pressure -> NPSH available for each propellant."""
    P = np.linspace(1.0, 6.0, 60)
    series = {}
    for key in ("rp1", "lox", "lch4", "lh2"):
        l = LIQUIDS[key]
        series[l.name.split("(")[0].strip()] = [(p * 1e5 - l.P_vapor) / (l.rho * 9.80665) for p in P]
    return P, series, "Tank (pump inlet) pressure (bar)", "NPSH available (m)", \
        "Inv. 5 - Cavitation margin: cryogens need tank pressurisation"


def inv_exhaust_duct(spec: EngineSpec, base: OperatingInputs):
    """7. Exhaust duct area -> turbine shaft power (kinetic-energy loss) for several heat losses."""
    gas = GASES[base.gas_key]
    A_nom = base.A_t_out
    F = np.linspace(0.35, 2.0, 70)
    W0 = None
    series = {}
    for qfrac in (0.0, 0.05, 0.15):
        ys = []
        for fa in F:
            r = simulate(spec, _with(base, A_t_out=A_nom * fa))
            if W0 is None:
                W0 = simulate(spec, base).W_turbine
            r2 = simulate(spec, _with(base, A_t_out=A_nom * fa, turb_Q_loss=qfrac * W0))
            ys.append(r2.W_turbine / 1e6)
        series[f"Q_loss = {qfrac*100:.0f}% of nominal W_t"] = ys
    return F * A_nom * 1e4, series, "Turbine exhaust duct area A2 (cm²)", "Turbine shaft power (MW)", \
        "Inv. 7 · Small exhaust ducts waste power as exit kinetic energy (V2 = m v2 / A2)"


def inv_burner_map(spec: EngineSpec, base: OperatingInputs):
    """8. Burner heat release -> delivered flow, for several drive-gas flows (operator map)."""
    Q_nom = base.burner_Q
    Qs = np.linspace(0.2, 2.0, 60) * Q_nom
    series = {}
    for f in (0.7, 1.0, 1.3):
        series[f"m_dot_t = {base.mdot_t*f:.3g} kg/s"] = [
            simulate(spec, _with(base, temp_mode="burner", burner_Q=q, mdot_t=base.mdot_t * f)).x * 100 for q in Qs]
    return Qs / 1e6, series, "Burner heat release Q (MW)", "Delivered propellant flow (% nominal)", \
        "Inv. 8 · Operator map: heat and mass flow must rise together (T1 = Ts + Q/(m cp))"


def inv_cp_assumption(spec: EngineSpec, base: OperatingInputs):
    """6. Error of the constant-cp assumption (air) vs turbine inlet temperature."""
    T = np.linspace(400, 1500, 45)
    series = {}
    for pr in (3, 10, 30):
        series[f"PR = {pr}"] = [constant_vs_variable_cp(t, pr, base.eta_t)["relative error in work (%)"] for t in T]
    return T, series, "Turbine inlet temperature (K)", "Error in turbine work (%)", \
        "Inv. 6 - Constant-cp vs variable-cp (air): model accuracy"


INVESTIGATIONS = {
    "1. Turbine inlet temperature vs required drive-gas flow": inv_tit_vs_drive_flow,
    "2. Pressure ratio vs turbine specific work (drive-gas choice)": inv_pr_vs_specific_work,
    "3. Drive-gas flow vs delivered propellant flow (pump efficiency)": inv_drive_flow_vs_delivery,
    "4. Throttle setting vs pump power (feed-system losses)": inv_throttle_power,
    "5. Tank pressure vs cavitation margin (propellant choice)": inv_tank_pressure_npsh,
    "6. Accuracy of constant-cp assumption": inv_cp_assumption,
    "7. Exhaust duct area & casing heat loss vs shaft power": inv_exhaust_duct,
    "8. Burner heat release vs delivered flow (operator map)": inv_burner_map,
}

SWEEPABLE = {
    "T_t_in": ("Turbine inlet temperature (K)", 1.0, 500.0, 1300.0),
    "P_t_in": ("Turbine inlet pressure (bar)", 1e5, 5.0, 150.0),
    "P_t_out": ("Turbine exhaust pressure (bar)", 1e5, 1.0, 15.0),
    "mdot_t": ("Drive-gas flow (kg/s)", 1.0, None, None),
    "eta_t": ("Turbine efficiency (-)", 1.0, 0.3, 0.9),
    "eta_p": ("Pump efficiency (-)", 1.0, 0.4, 0.9),
    "P_tank": ("Tank pressure (bar)", 1e5, 1.0, 8.0),
    "turb_Q_loss": ("Turbine casing heat loss (kW)", 1e3, 0.0, 500.0),
    "h_tank": ("Tank liquid level above pump (m)", 1.0, 0.0, 30.0),
    "dz_pump": ("Injector elevation above pump (m)", 1.0, -5.0, 5.0),
}

OUTPUTS = {
    "Delivered flow (% nominal)": lambda r: r.x * 100,
    "Turbine power (MW)": lambda r: r.W_turbine / 1e6,
    "Chamber pressure (bar)": lambda r: r.Pc / 1e5,
    "Thrust (kN)": lambda r: r.thrust / 1e3,
    "Shaft speed (rpm)": lambda r: r.N_rpm,
    "Drive-gas fraction (%)": lambda r: r.drive_gas_fraction * 100,
    "Effective Isp (s)": lambda r: r.isp_eff,
    "Turbine exhaust T (K)": lambda r: r.turbine.T_out,
    "Second-law efficiency (%)": lambda r: r.eta_second_law * 100,
    "Turbopump overall efficiency (%)": lambda r: r.eta_overall * 100,
    "Exergy destroyed, all devices (kW)": lambda r: r.exergy_destroyed_total / 1e3,
    "Turbine exit velocity (m/s)": lambda r: r.turbine.V_out,
    "Pump inlet static pressure (bar)": lambda r: r.pump.P_in / 1e5,
}


def custom_sweep(spec, base, var, lo, hi, out_key, series_var=None, series_vals=(), n=50):
    label, scale, *_ = SWEEPABLE[var]
    xs = np.linspace(lo, hi, n)
    f = OUTPUTS[out_key]
    series = {}
    groups = [(None, None)] if not series_var else [(series_var, v) for v in series_vals]
    for sv, val in groups:
        name = "current case" if sv is None else f"{SWEEPABLE[sv][0].split('(')[0].strip()} = {val:g}"
        ys = []
        for xv in xs:
            kw = {var: xv * scale}
            if sv:
                kw[sv] = val * SWEEPABLE[sv][1]
            ys.append(f(simulate(spec, _with(base, **kw))))
        series[name] = ys
    return xs, series, label, out_key


def monte_carlo_validation(n: int = 300, seed: int = 7) -> dict:
    """Validate conservation laws at many random operating points across all engines."""
    rng = random.Random(seed)
    worst = {}
    fails = 0
    count = 0
    for _ in range(n):
        spec = rng.choice(list(ENGINES.values()))
        inp = default_inputs(spec)
        P1 = rng.uniform(10e5, spec.P_supply)
        inp = inp.copy(T_t_in=rng.uniform(600, 1250), P_t_in=P1, P_t_out=rng.uniform(1e5, 0.5 * P1),
                       eta_t=rng.uniform(0.35, 0.85), eta_p=rng.uniform(0.45, 0.85),
                       P_tank=rng.uniform(1.5e5, spec.P_tank_max), turb_Q_loss=rng.uniform(0, 2e5),
                       h_tank=rng.uniform(0, 20), dz_pump=rng.uniform(-3, 3))
        m = required_drive_flow(spec, inp)
        if m != m:
            continue
        inp = inp.copy(mdot_t=m * rng.uniform(0.3, 1.5))
        if rng.random() < 0.5:   # operator (burner) mode
            gas = GASES[inp.gas_key]
            inp = inp.copy(temp_mode="burner", burner_Q=inp.mdot_t * gas.cp * (inp.T_t_in - inp.T_supply))
        r = simulate(spec, inp)
        if r.runaway:
            continue
        count += 1
        for row in validate_operating_point(r):
            key = row["Check"]
            v = abs(row["Value"]) if row["Category"] in ("Energy", "Mass", "Numerical") else 0.0
            worst[key] = max(worst.get(key, 0.0), v)
            if not row["Pass"]:
                fails += 1
    return {"points": count, "failed_checks": fails, "worst": worst}
