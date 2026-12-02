"""
Operator console: maps physical controls (valve handwheels, burner dial) to the
thermodynamic inputs.  This is part of the game layer, not the physics.

    Valve A  drive-gas supply valve   -> m_dot_t   = A * m_dot_max
    Valve B  turbine inlet regulator  -> P1        = P_amb + B (P_supply - P_amb)
    Burner   gas-generator burner     -> Q_dot     = burner * Q_max        (sets T1 via Q = m cp dT)
    Valve C  turbine exhaust valve    -> P2        = P_amb + (1 - C)(P2_closed - P_amb)
    Valve D  tank pressurization      -> P_tank    = P_lo + D (P_hi - P_lo)
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from functools import lru_cache
import random

from thermo.engine import EngineSpec
from thermo.properties import GASES
from thermo.turbopump import OperatingInputs, default_inputs

VALVES = {
    "supply":    ("VALVE A · DRIVE-GAS SUPPLY", "Meters drive-gas mass flow into the turbine line."),
    "regulator": ("VALVE B · TURBINE INLET REGULATOR", "Throttles the gas-generator supply down to turbine inlet pressure P1."),
    "burner":    ("BURNER · GAS-GENERATOR HEAT RELEASE", "Heat added to the drive gas. Sets turbine inlet temperature T1 = Ts + Q/(m cp)."),
    "exhaust":   ("VALVE C · TURBINE EXHAUST", "Opening it lowers turbine back pressure P2 (more expansion)."),
    "tank":      ("VALVE D · TANK PRESSURIZATION", "Helium pressurant into the propellant tank. Sets ullage pressure."),
}


@dataclass
class ValveState:
    supply: float = 0.4
    regulator: float = 0.4
    burner: float = 0.45
    exhaust: float = 0.9
    tank: float = 0.5


@dataclass(frozen=True)
class Ranges:
    mdot_max: float
    Q_max: float
    P_supply: float
    P2_closed: float
    P_amb: float
    P_tank_lo: float
    P_tank_hi: float


@lru_cache(maxsize=64)
def ranges(spec: EngineSpec) -> Ranges:
    nom = default_inputs(spec)
    return Ranges(mdot_max=2.5 * nom.mdot_t, Q_max=2.2 * nom.burner_Q, P_supply=spec.P_supply,
                  P2_closed=spec.P2_closed, P_amb=spec.P_amb, P_tank_lo=1.0e5,
                  P_tank_hi=spec.P_tank_max * 1.15)


def valves_to_inputs(spec: EngineSpec, vs: ValveState, base: OperatingInputs) -> OperatingInputs:
    rg = ranges(spec)
    return base.copy(
        temp_mode="burner",
        mdot_t=vs.supply * rg.mdot_max,
        burner_Q=vs.burner * rg.Q_max,
        P_supply=rg.P_supply,
        P_t_in=max(rg.P_amb + vs.regulator * (rg.P_supply - rg.P_amb), 1.02 * rg.P_amb),
        P_t_out=rg.P_amb + (1.0 - vs.exhaust) * (rg.P2_closed - rg.P_amb),
        P_tank=rg.P_tank_lo + vs.tank * (rg.P_tank_hi - rg.P_tank_lo),
    )


def inputs_to_valves(spec: EngineSpec, inp: OperatingInputs) -> ValveState:
    rg = ranges(spec)
    gas = GASES[inp.gas_key]
    Q = inp.burner_Q if inp.temp_mode == "burner" else inp.mdot_t * gas.cp * (inp.T_t_in - inp.T_supply)
    clip = lambda v: max(0.0, min(1.0, v))
    return ValveState(
        supply=clip(inp.mdot_t / rg.mdot_max),
        regulator=clip((inp.P_t_in - rg.P_amb) / (rg.P_supply - rg.P_amb)),
        burner=clip(Q / rg.Q_max),
        exhaust=clip(1.0 - (inp.P_t_out - rg.P_amb) / (rg.P2_closed - rg.P_amb)),
        tank=clip((inp.P_tank - rg.P_tank_lo) / (rg.P_tank_hi - rg.P_tank_lo)),
    )


def nominal_valves(spec: EngineSpec, target_frac: float = 1.0) -> ValveState:
    return inputs_to_valves(spec, default_inputs(spec, target_frac=target_frac))


# ---------------------------------------------------------------------------
# Hidden faults for the anomaly-hunt mission
# ---------------------------------------------------------------------------
FAULTS = {
    "pump_wear": "Pump impeller erosion (low pump efficiency)",
    "exhaust_stuck": "Exhaust valve actuator stuck partly closed",
    "burner_clog": "Burner injector clogging (heat release lower than commanded)",
    "casing_leak": "Turbine casing insulation failure (large heat loss)",
    "none": "No fault - the system is healthy",
}
FAULT_CHOICES = ["pump_wear", "exhaust_stuck", "burner_clog", "casing_leak", "none"]


def apply_fault(fault: str, spec: EngineSpec, inp: OperatingInputs) -> OperatingInputs:
    if fault == "pump_wear":
        return inp.copy(eta_p=inp.eta_p * 0.68)
    if fault == "exhaust_stuck":
        return inp.copy(P_t_out=max(inp.P_t_out, 7.5e5))
    if fault == "burner_clog":
        return inp.copy(burner_Q=inp.burner_Q * 0.6)
    if fault == "casing_leak":
        nom = default_inputs(spec)
        from thermo.turbopump import simulate
        return inp.copy(turb_Q_loss=0.22 * simulate(spec, nom).W_turbine)
    return inp


def random_fault(seed: int | None = None) -> str:
    return random.Random(seed).choice(FAULT_CHOICES[:-1])
