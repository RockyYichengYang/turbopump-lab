"""
Exam-practice problem generator.

Randomised SSSF problems written in the style of AME 310 midterm questions
(turbine with heat loss and KE, coupled turbine-driven machine, pump lifting
to a nozzle, nozzles, heat exchangers, throttling valves and mixing chambers),
but set on turbopump hardware.  Ideal-gas and incompressible-liquid models
only, so every answer can be computed exactly and checked.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
import random

import numpy as np

from .properties import GASES, LIQUIDS, G0


@dataclass
class Problem:
    kind: str
    title: str
    statement: str
    answers: list                 # [(label, value, unit)]
    solution: list                # markdown / latex lines (strings beginning with '$$' are rendered as latex)
    figure: str = ""              # schematic key
    tolerance: float = 0.02


def _r(rng, lo, hi, nd=0):
    v = rng.uniform(lo, hi)
    return round(v, nd) if nd else round(v)


def p_turbine_ke(rng) -> Problem:
    g = GASES["rp1_gg"]
    m = _r(rng, 2.0, 6.0, 2)
    P1, T1, V1 = _r(rng, 30, 70) * 1e5, _r(rng, 820, 1000), _r(rng, 30, 70)
    P2 = _r(rng, 1.5, 4.0, 1) * 1e5
    T2 = round(T1 * (P2 / P1) ** ((g.k - 1) / g.k) + rng.uniform(0.3, 0.45) * T1 * (1 - (P2 / P1) ** ((g.k - 1) / g.k)))
    V2 = _r(rng, 120, 220)
    dz = _r(rng, 1, 4, 1)
    Q = _r(rng, 20, 90)
    W = m * (g.cp * (T1 - T2) + (V1**2 - V2**2) / 2 + G0 * dz) - Q * 1e3
    A1 = m * g.R * T1 / (P1 * V1)
    A2 = m * g.R * T2 / (P2 * V2)
    st = (f"Fuel-rich gas-generator gas (ideal gas, R = {g.R:.1f} J/kg·K, cp = {g.cp:.0f} J/kg·K) flows through a "
          f"turbopump turbine at **{m} kg/s**. The inlet state is **{P1/1e5:.0f} bar, {T1} K** with a velocity of "
          f"**{V1} m/s**, **{dz} m** above the exit. The exit state is **{P2/1e5:.1f} bar, {T2} K** with velocity "
          f"**{V2} m/s**. The turbine casing loses heat at **{Q} kW**.\n\n"
          "Determine the turbine power output and the inlet and exit flow areas.")
    sol = [
        "**Energy balance (SSSF, one inlet, one exit):**",
        r"$$\dot W_t = \dot m\left[c_p(T_1-T_2)+\tfrac{V_1^2-V_2^2}{2}+g(z_1-z_2)\right]-\dot Q_{loss}$$",
        f"Δh = cp(T1 − T2) = {g.cp*(T1-T2)/1e3:.2f} kJ/kg · ΔKE = {(V1**2-V2**2)/2/1e3:.3f} kJ/kg · "
        f"ΔPE = {G0*dz/1e3:.4f} kJ/kg",
        f"**W_t = {W/1e3:,.1f} kW**",
        r"**Areas:** $v=RT/P$,  $A=\dot m v/V$",
        f"v1 = {g.R*T1/P1:.5f} m³/kg → **A1 = {A1*1e4:.2f} cm²** · v2 = {g.R*T2/P2:.4f} m³/kg → **A2 = {A2*1e4:.1f} cm²**",
    ]
    return Problem("turbine_ke", "Turbine with heat loss, KE and PE", st,
                   [("Turbine power", W / 1e3, "kW"), ("Inlet area", A1 * 1e4, "cm²"), ("Exit area", A2 * 1e4, "cm²")],
                   sol, "turbine")


def p_coupled(rng) -> Problem:
    g = GASES["rp1_gg"]
    liq = LIQUIDS["rp1"]
    Vdot = _r(rng, 0.03, 0.12, 3)
    P3, P4 = _r(rng, 2, 4, 1) * 1e5, _r(rng, 80, 140) * 1e5
    eta_p = _r(rng, 0.62, 0.78, 2)
    eta_c = _r(rng, 0.95, 0.98, 2)
    T1, P1, P2 = _r(rng, 850, 980), _r(rng, 40, 70) * 1e5, _r(rng, 1.5, 3, 1) * 1e5
    eta_t = _r(rng, 0.55, 0.70, 2)
    m_p = liq.rho * Vdot
    W_p = m_p * liq.v * (P4 - P3) / eta_p
    W_t = W_p / eta_c
    T2s = T1 * (P2 / P1) ** ((g.k - 1) / g.k)
    w_t = eta_t * g.cp * (T1 - T2s)
    m_t = W_t / w_t
    st = (f"A turbine drives an RP-1 fuel pump through a coupling that transmits **{eta_c*100:.0f} %** of the turbine "
          f"shaft output. RP-1 (ρ = {liq.rho:.0f} kg/m³, incompressible) enters the pump at **{P3/1e5:.1f} bar** with a "
          f"volumetric flow of **{Vdot} m³/s** and leaves at **{P4/1e5:.0f} bar**. Pump isentropic efficiency is "
          f"**{eta_p:.2f}**. Drive gas (cp = {g.cp:.0f} J/kg·K, k = {g.k}) enters the adiabatic turbine at "
          f"**{P1/1e5:.0f} bar, {T1} K** and expands to **{P2/1e5:.1f} bar** with isentropic efficiency **{eta_t:.2f}**. "
          "Neglect KE and PE.\n\nDetermine the propellant mass flow, pump shaft power, required turbine output, "
          "drive-gas mass flow and the power dissipated in the coupling.")
    sol = [
        f"ṁ_p = ρ·V̇ = **{m_p:.2f} kg/s**",
        r"$$\dot W_p=\frac{\dot m_p\,v\,(P_4-P_3)}{\eta_p}$$" + f" → **{W_p/1e3:,.1f} kW**",
        f"Coupling: W_t = W_p / η_c = **{W_t/1e3:,.1f} kW**",
        r"$$T_{2s}=T_1\left(P_2/P_1\right)^{(k-1)/k}$$" + f" = {T2s:.1f} K → w_t = η_t·cp·(T1 − T2s) = {w_t/1e3:.1f} kJ/kg",
        f"ṁ_t = W_t / w_t = **{m_t:.3f} kg/s** · coupling loss = W_t − W_p = **{(W_t-W_p)/1e3:.1f} kW**",
    ]
    return Problem("coupled", "Turbine-driven pump through a coupling", st,
                   [("Propellant mass flow", m_p, "kg/s"), ("Pump shaft power", W_p / 1e3, "kW"),
                    ("Turbine output", W_t / 1e3, "kW"), ("Drive-gas flow", m_t, "kg/s"),
                    ("Coupling loss", (W_t - W_p) / 1e3, "kW")], sol, "coupled")


def p_pump_nozzle(rng) -> Problem:
    rho = 997.0
    W = _r(rng, 8, 25, 1) * 1e3
    dz = _r(rng, 6, 20, 1)
    d3 = _r(rng, 15, 30) / 1000
    d2 = _r(rng, 40, 70) / 1000
    A3, A2 = math.pi * d3**2 / 4, math.pi * d2**2 / 4
    roots = np.roots([1 / (2 * rho**2 * A3**2), 0, G0 * dz, -W])
    m = max(r.real for r in roots if abs(r.imag) < 1e-9 and r.real > 0)
    V3, V2 = m / (rho * A3), m / (rho * A2)
    P2 = 100e3 + rho * (V3**2 - V2**2) / 2 + rho * G0 * dz
    st = (f"A test-stand pump draws water from a large open tank and supplies a nozzle located **{dz} m** above the "
          f"free surface. Both the free surface and the nozzle exit are at **100 kPa**. The pump receives **{W/1e3:.1f} kW** "
          f"of shaft power. The nozzle exit diameter is **{d3*1000:.0f} mm**. Immediately downstream of the pump (state 2) "
          f"the pipe diameter is **{d2*1000:.0f} mm** at the free-surface elevation. Friction is negligible; ρ = 997 kg/m³, "
          "constant internal energy, adiabatic.\n\nDetermine the mass flow, nozzle exit velocity, velocity after the pump "
          "and the absolute pressure after the pump.")
    sol = [
        r"$$\dot W=\dot m\left(\tfrac{V_3^2}{2}+g\,\Delta z\right),\qquad V_3=\frac{\dot m}{\rho A_3}$$",
        "This is a cubic in ṁ; solving numerically:",
        f"**ṁ = {m:.3f} kg/s**, **V3 = {V3:.2f} m/s**, **V2 = {V2:.2f} m/s**",
        r"Bernoulli from 2 to 3: $$P_2=P_3+\rho\tfrac{V_3^2-V_2^2}{2}+\rho g\Delta z$$" + f" = **{P2/1e3:,.1f} kPa**",
    ]
    return Problem("pump_nozzle", "Pump lifting liquid to a nozzle", st,
                   [("Mass flow", m, "kg/s"), ("Nozzle exit velocity", V3, "m/s"),
                    ("Velocity after pump", V2, "m/s"), ("Pressure after pump", P2 / 1e3, "kPa")], sol, "pump_nozzle")


def p_nozzle(rng) -> Problem:
    g = GASES[rng.choice(["rp1_gg", "h2_pb", "helium"])]
    m = _r(rng, 0.5, 3.0, 2)
    P1, T1, V1 = _r(rng, 2, 6, 1) * 1e5, _r(rng, 550, 800), _r(rng, 20, 60)
    P2 = _r(rng, 1.0, 1.4, 2) * 1e5
    T2s = T1 * (P2 / P1) ** ((g.k - 1) / g.k)
    T2 = round(T2s + rng.uniform(0.04, 0.12) * (T1 - T2s))
    q = _r(rng, 5, 25)
    V2 = math.sqrt(V1**2 + 2 * (g.cp * (T1 - T2) - q * 1e3))
    A2 = m * g.R * T2 / (P2 * V2)
    st = (f"Turbine exhaust is accelerated in a dump nozzle to recover a little thrust. {g.name.split('(')[0].strip()} "
          f"(ideal gas, R = {g.R:.1f} J/kg·K, cp = {g.cp:.0f} J/kg·K) enters at **{P1/1e5:.1f} bar, {T1} K, {V1} m/s** "
          f"and leaves at **{P2/1e5:.2f} bar, {T2} K**. The mass flow is **{m} kg/s** and the nozzle loses heat at "
          f"**{q} kJ/kg**. No shaft work; neglect elevation change.\n\nDetermine the exit velocity, exit area and rate "
          "of heat loss.")
    sol = [
        r"$$0=-q+(h_1-h_2)+\tfrac{V_1^2-V_2^2}{2}\;\Rightarrow\;V_2=\sqrt{V_1^2+2[c_p(T_1-T_2)-q]}$$",
        f"**V2 = {V2:.1f} m/s**",
        f"v2 = R·T2/P2 = {g.R*T2/P2:.4f} m³/kg → **A2 = ṁ v2 / V2 = {A2*1e4:.2f} cm²**",
        f"**Q̇ = ṁ·q = {m*q:.2f} kW** (lost)",
    ]
    return Problem("nozzle", "Exhaust nozzle with heat loss", st,
                   [("Exit velocity", V2, "m/s"), ("Exit area", A2 * 1e4, "cm²"), ("Heat-loss rate", m * q, "kW")],
                   sol, "nozzle")


def p_heat_exchanger(rng) -> Problem:
    g = GASES["rp1_gg"]
    liq = LIQUIDS["rp1"]
    m_g = _r(rng, 2.0, 6.0, 1)
    Ta, Tb = _r(rng, 650, 800), _r(rng, 420, 520)
    dT = _r(rng, 20, 60)
    Q = m_g * g.cp * (Ta - Tb)
    m_f = Q / (liq.c * dT)
    st = (f"Turbine exhaust gas (cp = {g.cp:.0f} J/kg·K) flowing at **{m_g} kg/s** is cooled from **{Ta} K** to "
          f"**{Tb} K** in a heat exchanger that preheats RP-1 fuel (c = {liq.c:.0f} J/kg·K). The fuel temperature rise "
          f"is limited to **{dT} K** to avoid coking. The exchanger is insulated; no work; neglect KE and PE.\n\n"
          "Determine the heat transferred to the fuel each second and the minimum fuel mass flow.")
    sol = [
        r"Gas side: $$\dot Q=\dot m_g c_p (T_a-T_b)$$" + f" = **{Q/1e3:,.1f} kW**",
        r"Fuel side: $$\dot m_f=\frac{\dot Q}{c\,\Delta T_{max}}$$" + f" = **{m_f:.2f} kg/s**",
    ]
    return Problem("hx", "Heat exchanger (exhaust → fuel)", st,
                   [("Heat transfer rate", Q / 1e3, "kW"), ("Minimum fuel flow", m_f, "kg/s")], sol, "hx")


def p_throttle(rng) -> Problem:
    g = GASES["rp1_gg"]
    m = _r(rng, 2.0, 6.0, 2)
    Ps, P1, T = _r(rng, 100, 140) * 1e5, _r(rng, 35, 70) * 1e5, _r(rng, 850, 950)
    S = m * g.R * math.log(Ps / P1)
    X = 298.15 * S
    st = (f"Drive gas (ideal gas, R = {g.R:.1f} J/kg·K) at **{Ps/1e5:.0f} bar, {T} K** is throttled by the turbine "
          f"inlet regulator to **{P1/1e5:.0f} bar** at **{m} kg/s**. The valve is adiabatic with negligible KE change.\n\n"
          "Determine the exit temperature, the entropy generation rate and the exergy destroyed (T0 = 298.15 K).")
    sol = [
        "Throttling: h_in = h_out. For an ideal gas h = h(T), so **T_out = T_in = " + f"{T} K**.",
        r"$$\dot S_{gen}=\dot m\,R\ln\frac{P_s}{P_1}$$" + f" = **{S:.1f} W/K** → exergy destroyed T0·S_gen = **{X/1e3:.1f} kW**",
    ]
    return Problem("throttle", "Throttling regulator", st,
                   [("Exit temperature", T, "K"), ("Entropy generation", S, "W/K"), ("Exergy destroyed", X / 1e3, "kW")],
                   sol, "throttle")


def p_mixing(rng) -> Problem:
    g = GASES["rp1_gg"]
    m1, T1 = _r(rng, 2.0, 5.0, 1), _r(rng, 1150, 1350)
    T2, T3 = _r(rng, 300, 420), _r(rng, 850, 950)
    Wf = _r(rng, 5, 30)
    m2 = (m1 * g.cp * (T1 - T3) + Wf * 1e3) / (g.cp * (T3 - T2))
    st = (f"Gas-generator products at **{T1} K** flow at **{m1} kg/s** into an insulated mixing chamber where they are "
          f"tempered by a bypass stream at **{T2} K** so the mixture reaches the turbine blade limit of **{T3} K**. "
          f"A mixing fan uses **{Wf} kW**. Both streams are the same ideal gas, cp = {g.cp:.0f} J/kg·K; neglect KE and PE.\n\n"
          "Determine the bypass mass flow and the total flow to the turbine.")
    sol = [
        r"$$\dot m_1 h_1+\dot m_2 h_2+\dot W_{fan}=(\dot m_1+\dot m_2)h_3$$",
        r"$$\dot m_2=\frac{\dot m_1 c_p (T_1-T_3)+\dot W_{fan}}{c_p (T_3-T_2)}$$" + f" = **{m2:.3f} kg/s**",
        f"Total flow = **{m1+m2:.3f} kg/s**",
    ]
    return Problem("mixing", "Mixing chamber (temper the drive gas)", st,
                   [("Bypass flow", m2, "kg/s"), ("Total flow", m1 + m2, "kg/s")], sol, "mixing")


GENERATORS = {
    "Turbine with heat loss, KE and PE": p_turbine_ke,
    "Turbine-driven pump through a coupling": p_coupled,
    "Pump lifting liquid to a nozzle": p_pump_nozzle,
    "Exhaust nozzle with heat loss": p_nozzle,
    "Heat exchanger (exhaust → fuel)": p_heat_exchanger,
    "Throttling regulator": p_throttle,
    "Mixing chamber (temper the drive gas)": p_mixing,
}


def make_problem(kind: str, seed: int) -> Problem:
    return GENERATORS[kind](random.Random(seed))


def check(answer: float, truth: float, tol: float = 0.02) -> bool:
    return abs(answer - truth) <= tol * max(abs(truth), 1e-9)
