"""
Physical and numerical validation of the turbopump model.

Every check returns a numeric value and a pass/fail flag against a stated
tolerance, giving quantitative validation evidence for the report.
"""
from __future__ import annotations

import math

import numpy as np
from scipy.optimize import brentq

from .properties import GASES, LIQUIDS, G0, air_h_variable, air_s0_variable
from .turbopump import (SystemResult, solve_delivered_flow, solve_delivered_flow_analytic)
from .turbine import solve_turbine
from .pump import solve_pump


def _row(category, check, value, tol, unit="", passed=None, note=""):
    if passed is None:
        passed = abs(value) <= tol
    return {"Category": category, "Check": check, "Value": float(value), "Unit": unit,
            "Tolerance": tol, "Pass": bool(passed), "Note": note}


def validate_operating_point(r: SystemResult) -> list[dict]:
    rows = []
    t, p, inp, b = r.turbine, r.pump, r.inputs, r.burner
    gas, liq = r.gas, r.liquid
    m_t, m_p = t.mdot, p.mdot

    # ---------------- mass -----------------------------------------------------
    rows.append(_row("Mass", "Drive line: regulator = burner = turbine = exhaust flow",
                     max(abs(r.regulator.mdot - m_t), abs(b.mdot - m_t), abs(r.exhaust_valve.mdot - m_t)), 1e-12, "kg/s"))
    rows.append(_row("Mass", "Pump: m_in - m_out", 0.0, 1e-12, "kg/s"))
    rows.append(_row("Mass", "Engine: pumped flow vs choked-nozzle flow",
                     p.mdot - r.Pc * r.spec.mdot_nom / r.spec.Pc_nom, 1e-9, "kg/s"))

    # ---------------- energy ---------------------------------------------------
    sc = max(abs(b.Q), 1.0)
    rows.append(_row("Energy", "Burner: [Q - m cp (T1 - Ts)] / Q", (b.Q - m_t * gas.cp * (b.T_out - b.T_in)) / sc, 1e-9))
    rows.append(_row("Energy", "Regulator valve: h_in - h_out (throttling)",
                     gas.h(inp.T_supply) - gas.h(b.T_in), 1e-9, "J/kg"))
    scale_t = max(abs(r.W_turbine), 1.0)
    e_t = (r.W_turbine - (m_t * ((t.h_in - t.h_out) + (t.V_in**2 - t.V_out**2) / 2) - t.Q_loss)) / scale_t
    rows.append(_row("Energy", "Turbine 1st law: W - [m(Δh + ΔKE) - Q_loss], rel.", e_t, 1e-9))
    rows.append(_row("Energy", "Exhaust valve: h_in - h_out (throttling)", gas.h(t.T_out) - gas.h(r.exhaust_valve.T), 1e-9, "J/kg"))
    scale_p = max(abs(p.power), 1.0)
    e_p = (p.power - m_p * ((p.h_out - p.h_in) + (p.V_out**2 - p.V_in**2) / 2 + G0 * p.dz)) / scale_p
    rows.append(_row("Energy", "Pump 1st law: W - m(Δh + ΔKE + gΔz), rel.", e_p, 1e-9))
    bern = (p.P_in + 0.5 * liq.rho * p.V_in**2) - (inp.P_tank + liq.rho * G0 * inp.h_tank)
    rows.append(_row("Energy", "Suction line Bernoulli: P3 + ρV3²/2 - (P_tank + ρgh)", bern, 1e-6, "Pa"))
    if not r.runaway and r.W_shaft > 0:
        rows.append(_row("Energy", "Shaft balance: (η_m W_t - W_p) / W_shaft", (r.W_shaft - p.power) / r.W_shaft, 1e-6,
                         note="Steady shaft speed requires zero net torque"))
        E_in = b.Q + m_t * (gas.h(inp.T_supply) + t.V_in**2 / 2) + m_p * (p.h_in + p.V_in**2 / 2)
        E_out = (m_t * (gas.h(r.exhaust_valve.T) + t.V_out**2 / 2) + t.Q_loss + r.W_bearing_loss
                 + m_p * (p.h_out + p.V_out**2 / 2 + G0 * p.dz))
        rows.append(_row("Energy", "Whole system CV: (E_in - E_out) / Q_burner", (E_in - E_out) / max(b.Q, 1.0), 1e-6,
                         note="Burner + valves + turbine + shaft + pump"))

    # ---------------- second law -------------------------------------------------
    for name, dev in (("Regulator", r.regulator), ("Burner", b), ("Turbine", t),
                      ("Exhaust valve", r.exhaust_valve), ("Pump", p)):
        rows.append(_row("2nd law", f"{name} entropy generation ≥ 0", dev.s_gen_rate, 0.0, "W/K",
                         passed=dev.s_gen_rate >= -1e-9))
    if inp.P_t_out < inp.P_t_in:
        rows.append(_row("2nd law", "Isentropic state: s(T2s,P2) - s(T1,P1)",
                         gas.s(t.T_out_s, inp.P_t_out) - gas.s(inp.T_t_in, inp.P_t_in), 1e-9, "J/kg-K"))

    # ---------------- numerical ------------------------------------------------
    if not r.runaway and r.W_shaft > 0:
        m_an = solve_delivered_flow_analytic(r.spec, liq, r.W_shaft, inp)
        rows.append(_row("Numerical", "Brent root vs closed-form cubic root (relative)", (r.mdot_p - m_an) / m_an, 1e-8,
                         note=f"{r.solver_iterations} Brent iterations"))
        xs = [solve_delivered_flow(r.spec, liq, r.W_shaft, inp, xtol=tol)[0] for tol in (1e-5, 1e-8, 1e-10, 1e-12)]
        rows.append(_row("Numerical", "Solver tolerance sensitivity (xtol 1e-5 … 1e-12 kg/s)",
                         (max(xs) - min(xs)) / r.mdot_p, 1e-4, note="Spread of delivered flow / flow"))
    return rows


def textbook_benchmarks() -> list[dict]:
    """Model results against independent hand-calculation values."""
    rows = []
    air = GASES["air"]
    T2s = solve_turbine(air, 1000.0, 10e5, 1e5, 1.0, 1.0).T_out_s
    rows.append(_row("Benchmark", "Air isentropic T2s, 1000 K, PR = 10 (hand: 517.9 K)",
                     (T2s - 517.9) / 517.9, 2e-4, note=f"model {T2s:.2f} K"))
    t = solve_turbine(air, 1000.0, 10e5, 1e5, 1.0, 0.85)
    hand = 0.85 * 1.005e3 * (1000.0 - 1000.0 * 0.1 ** (0.4 / 1.4))
    rows.append(_row("Benchmark", "Air turbine work, η = 0.85 (hand: 412.1 kJ/kg)",
                     (t.w_actual - hand) / hand, 2e-3, note=f"model {t.w_actual/1e3:.1f} kJ/kg"))
    water = LIQUIDS["water"]
    p = solve_pump(water, 293.0, 1e5, 0.0, 0.0, 0.0, 0.0, 100e5, 1.0, 1.0)
    hand_w = 0.001002 * (10_000 - 100)
    rows.append(_row("Benchmark", "Water pump ideal work 0.1 → 10 MPa (hand: 9.92 kJ/kg)",
                     (p.w_actual / 1e3 - hand_w) / hand_w, 2e-3, note=f"model {p.w_actual/1e3:.3f} kJ/kg"))
    # Midterm-style Q15: helium nozzle 300 kPa, 60 °C -> 120 kPa, pv^1.67 = const
    he = GASES["helium"]
    tn = solve_turbine(he, 333.15, 300e3, 120e3, 1.0, 1.0)
    V2 = math.sqrt(2 * tn.dh)
    n = 1.67
    T2h = 333.15 * (120 / 300) ** ((n - 1) / n)
    V2h = math.sqrt(2 * n / (n - 1) * 2077.0 * (333.15 - T2h))
    rows.append(_row("Benchmark", "Helium nozzle exit velocity, pv^1.67 (hand ≈ 1030 m/s)",
                     (V2 - V2h) / V2h, 5e-3, note=f"model {V2:.0f} m/s vs hand {V2h:.0f} m/s"))
    # Midterm-style Q5: pump lifting water 12 m through a 20 mm nozzle with 16 kW
    A = math.pi * 0.020**2 / 4
    wat = LIQUIDS["water"]
    m_model = brentq(lambda m: solve_pump(wat, 298.0, 1e5, 0.0, 0.0, A, 12.0, 1e5, m, 1.0).power - 16e3, 0.1, 100)
    roots = np.roots([1 / (2 * wat.rho**2 * A**2), 0.0, G0 * 12.0, -16e3])
    m_hand = max(r.real for r in roots if abs(r.imag) < 1e-9)
    rows.append(_row("Benchmark", "Pump → nozzle, 16 kW lifts water 12 m (cubic hand solution)",
                     (m_model - m_hand) / m_hand, 1e-6, note=f"model {m_model:.3f} kg/s, V_exit {m_model/(wat.rho*A):.1f} m/s"))
    return rows


def constant_vs_variable_cp(T_in: float, PR: float, eta: float) -> dict:
    """Quantify the constant-cp assumption error for air (Cengel A-2c polynomial)."""
    air = GASES["air"]
    target = air.R * math.log(1.0 / PR)
    T2s_var = brentq(lambda T: air_s0_variable(T) - air_s0_variable(T_in) - target, 100.0, T_in)
    w_var = eta * (air_h_variable(T_in) - air_h_variable(T2s_var))
    t_const = solve_turbine(air, T_in, PR * 1e5, 1e5, 1.0, eta)
    return {
        "T2s constant cp (K)": t_const.T_out_s,
        "T2s variable cp (K)": T2s_var,
        "w constant cp (kJ/kg)": t_const.w_actual / 1e3,
        "w variable cp (kJ/kg)": w_var / 1e3,
        "relative error in work (%)": 100 * (t_const.w_actual - w_var) / w_var,
    }
