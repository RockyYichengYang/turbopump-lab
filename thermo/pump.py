"""
Steady-state, steady-flow (SSSF) model of the turbopump PUMP, including the
suction line from the tank and the kinetic/potential energy terms.

Suction line (frictionless, Bernoulli from tank free surface 0 to pump inlet 3):
    P3 = P_tank + rho g h_tank - rho V3^2 / 2,     V3 = m_dot / (rho A3)
Pump control volume, inlet 3 -> discharge 4 (adiabatic):
    W_dot_p = m_dot [ (h4 - h3) + (V4^2 - V3^2)/2 + g (z4 - z3) ]
Incompressible liquid:   h = c T + P v
Reversible (isentropic) specific work:
    w_s = v (P4 - P3) + (V4^2 - V3^2)/2 + g (z4 - z3)
Isentropic efficiency:  eta_p = w_s / w   -> the losses heat the liquid:
    c (T4 - T3) = w - w_s
Entropy generation:     S_gen = m_dot c ln(T4/T3) >= 0
Cavitation margin:      NPSH_a = (P3 + rho V3^2/2 - P_vapor)/(rho g) = (P_tank + rho g h_tank - P_v)/(rho g)
"""
from __future__ import annotations

from dataclasses import dataclass
import math

from .properties import LiquidModel, G0, T_DEAD


@dataclass
class PumpResult:
    T_in: float
    P_in: float           # P3 (static, after suction line)
    T_out: float
    P_out: float          # P4
    mdot: float
    eta: float
    V_in: float
    V_out: float
    dz: float
    w_isentropic: float   # J/kg
    w_actual: float       # J/kg
    power: float          # W  shaft power absorbed
    hydraulic_power: float  # W  m_dot w_s
    pressure_power: float   # W  m_dot v dP
    head: float           # m   w_s / g
    npsh_available: float  # m
    s_gen_rate: float
    exergy_destroyed: float
    h_in: float
    h_out: float
    P_tank: float = 0.0

    @property
    def delta_p(self) -> float:
        return self.P_out - self.P_in


def suction_pressure(liq: LiquidModel, mdot: float, P_tank: float, h_tank: float, A3: float) -> tuple[float, float]:
    V3 = mdot / (liq.rho * A3) if A3 > 0 else 0.0
    return P_tank + liq.rho * G0 * h_tank - 0.5 * liq.rho * V3**2, V3


def solve_pump(liq: LiquidModel, T_in: float, P_tank: float, h_tank: float, A3: float, A4: float,
               dz: float, P_out: float, mdot: float, eta: float) -> PumpResult:
    if not 0.0 < eta <= 1.0:
        raise ValueError("Pump efficiency must be in (0, 1].")
    P3, V3 = suction_pressure(liq, mdot, P_tank, h_tank, A3)
    V4 = mdot / (liq.rho * A4) if A4 > 0 else 0.0
    w_s = liq.v * (P_out - P3) + (V4**2 - V3**2) / 2.0 + G0 * dz
    w = w_s / eta
    T_out = T_in + (w - w_s) / liq.c
    s_gen = mdot * liq.c * math.log(T_out / T_in) if T_out > 0 else 0.0
    return PumpResult(
        T_in=T_in, P_in=P3, T_out=T_out, P_out=P_out, mdot=mdot, eta=eta, V_in=V3, V_out=V4, dz=dz,
        w_isentropic=w_s, w_actual=w, power=mdot * w, hydraulic_power=mdot * w_s,
        pressure_power=mdot * liq.v * (P_out - P3), head=w_s / G0,
        npsh_available=(P_tank + liq.rho * G0 * h_tank - liq.P_vapor) / (liq.rho * G0),
        s_gen_rate=s_gen, exergy_destroyed=T_DEAD * s_gen,
        h_in=liq.h(T_in, P3), h_out=liq.h(T_out, P_out), P_tank=P_tank,
    )
