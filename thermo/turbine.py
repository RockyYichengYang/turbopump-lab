"""
Steady-state, steady-flow (SSSF) model of the turbopump TURBINE.

Control volume: turbine casing, one inlet (1) and one outlet (2).

Mass:    m_dot_1 = m_dot_2 = m_dot_t,   V = m_dot v / A,   v = R T / P   (ideal gas)
Energy:  0 = -Q_dot_loss - W_dot_t + m_dot_t [ (h1 - h2) + (V1^2 - V2^2)/2 + g (z1 - z2) ]
         ->  W_dot_t = m_dot_t [ (h1 - h2) + (V1^2 - V2^2)/2 ] - Q_dot_loss    (z1 = z2)
Ideal exit (reversible adiabatic expansion, P v^k = const):  T2s = T1 (P2/P1)^((k-1)/k)
Turbine efficiency (actual / ideal work):                     eta = (h1 - h2) / (h1 - h2s)
"""
from __future__ import annotations

from dataclasses import dataclass
import math

from .properties import GasModel


@dataclass
class TurbineResult:
    T_in: float
    P_in: float
    T_out: float
    P_out: float
    T_out_s: float
    mdot: float
    eta: float
    Q_loss: float           # W  heat lost through the casing
    A_in: float
    A_out: float
    v_in: float             # m^3/kg
    v_out: float
    V_in: float             # m/s
    V_out: float
    mach_out: float
    w_ideal: float          # J/kg  h1 - h2s
    dh: float               # J/kg  h1 - h2
    dke: float              # J/kg  (V1^2 - V2^2)/2
    power: float            # W  shaft power output
    h_in: float
    h_out: float

    @property
    def pressure_ratio(self) -> float:
        return self.P_in / self.P_out

    @property
    def w_actual(self) -> float:
        """Specific shaft work, J/kg."""
        return self.power / self.mdot if self.mdot > 0 else self.dh + self.dke


def ideal_outlet_temperature(gas: GasModel, T_in: float, P_in: float, P_out: float) -> float:
    """Reversible adiabatic ideal-gas expansion, P v^k = const."""
    return T_in * (P_out / P_in) ** ((gas.k - 1.0) / gas.k)


def solve_turbine(gas: GasModel, T_in: float, P_in: float, P_out: float, mdot: float, eta: float,
                  Q_loss: float = 0.0, A_in: float | None = None, A_out: float | None = None) -> TurbineResult:
    """Turbine SSSF balance. A_in/A_out = None means kinetic energy is neglected."""
    if P_out <= 0 or P_in <= 0 or T_in <= 0:
        raise ValueError("Pressures and temperature must be positive.")
    if not 0.0 < eta <= 1.0:
        raise ValueError("Turbine efficiency must be in (0, 1].")
    if P_out >= P_in:
        T2s = T2 = T_in
    else:
        T2s = ideal_outlet_temperature(gas, T_in, P_in, P_out)
        T2 = T_in - eta * (T_in - T2s)

    h1, h2, h2s = gas.h(T_in), gas.h(T2), gas.h(T2s)
    v1, v2 = gas.R * T_in / P_in, gas.R * T2 / P_out
    V1 = mdot * v1 / A_in if A_in else 0.0
    V2 = mdot * v2 / A_out if A_out else 0.0
    dke = (V1**2 - V2**2) / 2.0
    power = mdot * ((h1 - h2) + dke) - Q_loss
    mach2 = V2 / math.sqrt(gas.k * gas.R * T2)
    return TurbineResult(
        T_in=T_in, P_in=P_in, T_out=T2, P_out=P_out, T_out_s=T2s, mdot=mdot, eta=eta, Q_loss=Q_loss,
        A_in=A_in or 0.0, A_out=A_out or 0.0, v_in=v1, v_out=v2, V_in=V1, V_out=V2, mach_out=mach2,
        w_ideal=h1 - h2s, dh=h1 - h2, dke=dke, power=power,
        h_in=h1, h_out=h2,
    )
