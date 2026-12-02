"""
Auxiliary steady-flow devices on the drive-gas line.

THROTTLING VALVE (regulator and exhaust valve)
    SSSF, adiabatic, no work, negligible KE/PE change  ->  h_in = h_out
    Ideal gas: h = h(T) only, so T_out = T_in.
    Entropy generation:  S_gen = m_dot R ln(P_in / P_out) > 0

BURNER / HEATER (gas-generator heat release)
    Combustion is modeled air-standard style as a heat addition to the drive gas.
    SSSF, no work, negligible KE/PE:  Q_dot = m_dot cp (T_out - T_in)
    Entropy generation with heat supplied from a source at T_source:
        S_gen = m_dot cp ln(T_out/T_in) - Q_dot / T_source
"""
from __future__ import annotations

from dataclasses import dataclass
import math

from .properties import GasModel, T_DEAD

T_FLAME_SOURCE = 2200.0   # K  effective temperature of the heat source in the burner
T_CAP = 4000.0            # K  numerical cap on burner exit temperature


@dataclass
class ValveResult:
    P_in: float
    P_out: float
    T: float
    mdot: float
    s_gen_rate: float
    exergy_destroyed: float

    @property
    def dP(self) -> float:
        return self.P_in - self.P_out


def throttle_valve(gas: GasModel, T: float, P_in: float, P_out: float, mdot: float) -> ValveResult:
    P_out = min(P_out, P_in)
    s_gen = mdot * gas.R * math.log(P_in / P_out) if mdot > 0 else 0.0
    return ValveResult(P_in, P_out, T, mdot, s_gen, T_DEAD * s_gen)


@dataclass
class BurnerResult:
    T_in: float
    T_out: float
    P: float
    mdot: float
    Q: float
    s_gen_rate: float
    exergy_destroyed: float
    capped: bool = False


def burner_from_heat(gas: GasModel, T_in: float, P: float, mdot: float, Q: float) -> BurnerResult:
    """Exit temperature for a given heat-release rate Q (W)."""
    capped = False
    if mdot <= 1e-9:
        T_out = T_CAP if Q > 0 else T_in
        capped = Q > 0
    else:
        T_out = T_in + Q / (mdot * gas.cp)
        if T_out > T_CAP:
            T_out, capped = T_CAP, True
        T_out = max(T_out, 50.0)
    return _burner(gas, T_in, T_out, P, mdot, Q, capped)


def burner_from_temperature(gas: GasModel, T_in: float, P: float, mdot: float, T_out: float) -> BurnerResult:
    """Heat-release rate needed to reach T_out."""
    Q = mdot * gas.cp * (T_out - T_in)
    return _burner(gas, T_in, T_out, P, mdot, Q, False)


def _burner(gas, T_in, T_out, P, mdot, Q, capped):
    s_gen = (mdot * gas.cp * math.log(T_out / T_in) - Q / T_FLAME_SOURCE) if mdot > 0 else 0.0
    return BurnerResult(T_in, T_out, P, mdot, Q, s_gen, T_DEAD * s_gen, capped)
