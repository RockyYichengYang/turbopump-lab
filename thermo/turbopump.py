"""
Integrated turbopump system.

Drive-gas line (all SSSF devices):
    supply (P_s, T_s) -> REGULATOR VALVE (throttle) -> BURNER (heat Q_dot) ->
    TURBINE (W_t, casing heat loss) -> EXHAUST VALVE (throttle) -> ambient
Propellant line:
    tank (P_tank, liquid level h) -> suction line -> PUMP -> feed lines -> injector -> chamber
Mechanical coupling: common SHAFT with mechanical efficiency eta_m.

In steady operation the shaft speed is constant, so

        eta_m * W_dot_turbine  =  W_dot_pump(m_dot_p)                      (1)

with  W_dot_pump = m_dot_p [ v (P4 - P3) + (V4^2 - V3^2)/2 + g dz ] / eta_p  and
P4 = P_c,nom (x + f x^2)  (engine system curve).  After substituting the
suction-line Bernoulli relation, (1) is a cubic in m_dot_p:

    (b + 1/(2 rho A4^2)) m^3 + a m^2 + (rho g dz - P0) m - rho eta_p eta_m W_t = 0
    a = Pc/m_nom,  b = f Pc/m_nom^2,  P0 = P_tank + rho g h_tank

It is solved with Brent's bracketing method; numpy.roots gives an independent check.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from functools import lru_cache
import math

import numpy as np
from scipy.optimize import brentq

from .properties import GASES, LIQUIDS, G0, GasModel, LiquidModel
from .engine import EngineSpec
from .turbine import solve_turbine, TurbineResult
from .pump import solve_pump, PumpResult
from .components import (throttle_valve, burner_from_heat, burner_from_temperature,
                         ValveResult, BurnerResult)


@dataclass
class OperatingInputs:
    """Everything the user can set (SI units)."""
    T_t_in: float            # K   turbine inlet temperature (input in 'direct' mode)
    P_t_in: float            # Pa  turbine inlet pressure (regulator outlet)
    P_t_out: float           # Pa  turbine back pressure (set by exhaust valve)
    mdot_t: float            # kg/s drive-gas flow
    eta_t: float
    eta_p: float
    eta_m: float
    P_tank: float            # Pa  tank ullage pressure
    gas_key: str
    target_frac: float = 1.0
    running: bool = True
    temp_mode: str = "direct"   # 'direct' (T1 given) or 'burner' (Q_dot given)
    burner_Q: float = 0.0       # W
    T_supply: float = 300.0     # K
    P_supply: float = 100e5     # Pa
    turb_Q_loss: float = 0.0    # W  casing heat loss
    A_t_in: float = 0.0         # m^2 (0 -> kinetic energy neglected)
    A_t_out: float = 0.0
    h_tank: float = 0.0         # m
    A_p_in: float = 0.0         # m^2
    A_p_out: float = 0.0
    dz_pump: float = 0.0        # m
    P_amb: float = 1.0e5

    def copy(self, **kw) -> "OperatingInputs":
        return replace(self, **kw)


@dataclass
class Warning_:
    level: str     # "danger" | "caution" | "info"
    code: str
    message: str


@dataclass
class SystemResult:
    inputs: OperatingInputs      # effective inputs (T1 and burner_Q both filled in)
    raw: OperatingInputs         # as entered
    spec: EngineSpec
    gas: GasModel
    liquid: LiquidModel
    regulator: ValveResult
    burner: BurnerResult
    turbine: TurbineResult
    exhaust_valve: ValveResult
    pump: PumpResult
    mdot_p: float
    x: float
    Pc: float
    Pd: float
    thrust: float               # one engine
    isp_eff: float
    N_rpm: float
    W_turbine: float
    W_shaft: float
    W_bearing_loss: float
    W_req_target: float
    power_ratio: float
    drive_gas_fraction: float
    eta_overall: float
    eta_second_law: float
    margins: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)
    status: str = ""
    status_level: str = "info"
    runaway: bool = False
    solver_iterations: int = 0
    solver_residual: float = 0.0

    @property
    def flow_error(self) -> float:
        return self.x - self.inputs.target_frac

    @property
    def hard_violations(self) -> list:
        return [w for w in self.warnings if w.level == "danger"]

    @property
    def exergy_destroyed_total(self) -> float:
        return (self.regulator.exergy_destroyed + self.burner.exergy_destroyed + self.turbine.exergy_destroyed
                + self.exhaust_valve.exergy_destroyed + self.pump.exergy_destroyed)


# ---------------------------------------------------------------------------
def pump_power_at_flow(spec: EngineSpec, liq: LiquidModel, mdot: float, inp: OperatingInputs) -> float:
    """Shaft power the pump needs to deliver m_dot into the engine system curve."""
    Pd = spec.discharge_pressure_required(mdot)
    p = solve_pump(liq, liq.T_storage, inp.P_tank, inp.h_tank, inp.A_p_in, inp.A_p_out,
                   inp.dz_pump, Pd, mdot, inp.eta_p)
    return p.power


def _cubic_coeffs(spec, liq, inp):
    mn, Pc, f, rho = spec.mdot_nom, spec.Pc_nom, spec.f_feed, liq.rho
    ke4 = 1.0 / (2 * rho * inp.A_p_out**2) if inp.A_p_out > 0 else 0.0
    P0 = inp.P_tank + rho * G0 * inp.h_tank
    return f * Pc / mn**2 + ke4, Pc / mn, rho * G0 * inp.dz_pump - P0


def mdot_zero_head(spec, liq, inp) -> float:
    """Flow at which the reversible pump work is zero (tank + gravity alone could push it)."""
    c3, c2, c1 = _cubic_coeffs(spec, liq, inp)
    if c1 >= 0:
        return 0.0
    return (-c2 + math.sqrt(c2 * c2 - 4 * c3 * c1)) / (2 * c3)


def solve_delivered_flow(spec, liq, W_avail, inp, xtol=1e-10, x_cap=3.0):
    """Root-find m_dot_p such that pump power = available shaft power.
    Returns (mdot, iterations, residual_W, runaway_flag)."""
    m0 = mdot_zero_head(spec, liq, inp)
    if W_avail <= 0.0:
        return m0, 0, 0.0, False
    m_hi = spec.mdot_nom * x_cap
    f = lambda m: pump_power_at_flow(spec, liq, m, inp) - W_avail
    if f(m_hi) < 0.0:
        return m_hi, 0, f(m_hi), True
    m, info = brentq(f, max(m0, 1e-12), m_hi, xtol=xtol, full_output=True)
    return m, info.iterations, f(m), False


def solve_delivered_flow_analytic(spec, liq, W_avail, inp) -> float:
    """Closed-form cubic root (validation of the numerical solver)."""
    c3, c2, c1 = _cubic_coeffs(spec, liq, inp)
    roots = np.roots([c3, c2, c1, -liq.rho * inp.eta_p * W_avail])
    real = [r.real for r in roots if abs(r.imag) < 1e-6 * max(1.0, abs(r.real)) and r.real > 0]
    m0 = mdot_zero_head(spec, liq, inp)
    real = [r for r in real if r >= m0 - 1e-9]
    return max(real) if real else float("nan")


# ---------------------------------------------------------------------------
def drive_line(gas: GasModel, inp: OperatingInputs, mdot_t: float):
    """Regulator -> burner -> turbine -> exhaust valve for a given drive-gas flow."""
    reg = throttle_valve(gas, inp.T_supply, inp.P_supply, inp.P_t_in, mdot_t)
    P1 = reg.P_out
    if inp.temp_mode == "burner":
        bur = burner_from_heat(gas, inp.T_supply, P1, mdot_t, inp.burner_Q)
    else:
        bur = burner_from_temperature(gas, inp.T_supply, P1, mdot_t, inp.T_t_in)
    T1 = bur.T_out
    Q_loss = inp.turb_Q_loss if mdot_t > 0 else 0.0
    turb = solve_turbine(gas, T1, P1, inp.P_t_out, mdot_t, inp.eta_t, Q_loss,
                         inp.A_t_in or None, inp.A_t_out or None)
    exh = throttle_valve(gas, turb.T_out, inp.P_t_out, inp.P_amb, mdot_t)
    return reg, bur, turb, exh


@lru_cache(maxsize=64)
def nominal_pump_ws(spec: EngineSpec) -> float:
    inp = default_inputs(spec)
    liq = LIQUIDS[spec.liquid_key]
    p = solve_pump(liq, liq.T_storage, inp.P_tank, inp.h_tank, inp.A_p_in, inp.A_p_out,
                   inp.dz_pump, spec.Pd_nom, spec.mdot_nom, inp.eta_p)
    return p.w_isentropic


def simulate(spec: EngineSpec, inp: OperatingInputs, xtol: float = 1e-10) -> SystemResult:
    """Solve the complete coupled turbopump operating point."""
    gas = GASES[inp.gas_key]
    liq = LIQUIDS[spec.liquid_key]
    run_inp = inp if inp.running else inp.copy(burner_Q=0.0, T_t_in=inp.T_supply)
    mdot_t = max(inp.mdot_t, 0.0) if inp.running else 0.0

    reg, bur, turb, exh = drive_line(gas, run_inp, mdot_t)
    W_t = turb.power
    W_shaft = inp.eta_m * max(W_t, 0.0)

    mdot_p, iters, resid, runaway = solve_delivered_flow(spec, liq, W_shaft, inp, xtol=xtol)
    x = mdot_p / spec.mdot_nom
    Pd = spec.discharge_pressure_required(mdot_p)
    Pc = spec.chamber_pressure(mdot_p)
    pump = solve_pump(liq, liq.T_storage, inp.P_tank, inp.h_tank, inp.A_p_in, inp.A_p_out,
                      inp.dz_pump, Pd, mdot_p, inp.eta_p)

    ws_nom = nominal_pump_ws(spec)
    N = spec.N_nom_rpm * math.sqrt(max(pump.w_isentropic, 0.0) / ws_nom) if ws_nom > 0 else 0.0
    if runaway:
        N = spec.N_nom_rpm * 2.0

    on = inp.running and x >= spec.x_min
    thrust = spec.thrust(mdot_p) if on else 0.0
    m_main = mdot_p * spec.total_flow_factor
    isp_eff = thrust / (G0 * (m_main + mdot_t)) if (m_main + mdot_t) > 0 else 0.0
    dgf = mdot_t / (m_main + mdot_t) if (m_main + mdot_t) > 0 else 0.0

    W_req_target = pump_power_at_flow(spec, liq, inp.target_frac * spec.mdot_nom, inp)
    power_ratio = W_shaft / W_req_target if W_req_target > 0 else float("inf")
    turb_isen = turb.mdot * turb.w_isentropic
    eta_overall = pump.hydraulic_power / turb_isen if turb_isen > 0 else 0.0
    eta_II = pump.hydraulic_power / turb.exergy_in if turb.exergy_in > 0 else 0.0

    eff = inp.copy(T_t_in=bur.T_out, burner_Q=bur.Q, P_t_in=reg.P_out)
    res = SystemResult(
        inputs=eff, raw=inp, spec=spec, gas=gas, liquid=liq, regulator=reg, burner=bur, turbine=turb,
        exhaust_valve=exh, pump=pump, mdot_p=mdot_p, x=x, Pc=Pc, Pd=Pd, thrust=thrust, isp_eff=isp_eff,
        N_rpm=N, W_turbine=W_t, W_shaft=W_shaft, W_bearing_loss=max(W_t, 0) - W_shaft,
        W_req_target=W_req_target, power_ratio=power_ratio, drive_gas_fraction=dgf,
        eta_overall=eta_overall, eta_second_law=eta_II, runaway=runaway,
        solver_iterations=iters, solver_residual=resid)
    _assess(res)
    return res


# ---------------------------------------------------------------------------
def _assess(r: SystemResult) -> None:
    s, inp, raw = r.spec, r.inputs, r.raw
    N_max = s.N_nom_rpm * s.N_max_frac
    m = {
        "Shaft speed": 1.0 - r.N_rpm / N_max,
        "Pump discharge pressure": 1.0 - r.Pd / s.Pd_max,
        "Turbine inlet temperature": 1.0 - inp.T_t_in / s.T_turb_max,
        "Cavitation (NPSH)": (r.pump.npsh_available - s.npsh_req) / s.npsh_req,
        "Combustion stability (min flow)": r.x / s.x_min - 1.0,
        "Tank structural pressure": 1.0 - inp.P_tank / s.P_tank_max,
        "Exhaust duct Mach number": 1.0 - r.turbine.mach_out,
    }
    r.margins = m
    W = []
    if not inp.running:
        r.status, r.status_level = "STANDBY · TURBOPUMP OFFLINE", "info"
        r.warnings = W
        return

    def add(level, code, msg):
        W.append(Warning_(level, code, msg))

    if r.runaway or m["Shaft speed"] < 0:
        add("danger", "OVERSPEED", f"Shaft speed {r.N_rpm:,.0f} rpm exceeds limit {N_max:,.0f} rpm: "
                                   "turbine power far exceeds pump demand.")
    if m["Pump discharge pressure"] < 0:
        add("danger", "OVERPRESSURE", f"Pump discharge {r.Pd/1e5:,.1f} bar exceeds feed-line limit "
                                      f"{s.Pd_max/1e5:,.1f} bar.")
    if m["Turbine inlet temperature"] < 0:
        add("danger", "BLADE OVERTEMP", f"Turbine inlet {inp.T_t_in:,.0f} K exceeds blade limit "
                                        f"{s.T_turb_max:,.0f} K. Turn the burner down or add drive-gas flow.")
    if m["Cavitation (NPSH)"] < 0:
        add("danger", "CAVITATION", f"NPSH available {r.pump.npsh_available:,.1f} m < required "
                                    f"{s.npsh_req:,.1f} m. Raise tank pressure.")
    if r.pump.P_in < r.liquid.P_vapor and r.mdot_p > 0:
        add("danger", "SUCTION FLASHING", f"Static pressure at the pump inlet ({r.pump.P_in/1e5:.2f} bar) is "
                                          "below the vapor pressure: the suction line boils.")
    if m["Combustion stability (min flow)"] < 0:
        add("danger", "FLAMEOUT", f"Delivered flow {r.x*100:,.1f}% is below the stable minimum "
                                  f"{s.x_min*100:.0f}%. Chamber cannot sustain combustion.")
    if m["Tank structural pressure"] < 0:
        add("danger", "TANK OVERPRESSURE", f"Tank pressure {inp.P_tank/1e5:,.2f} bar exceeds structural limit "
                                           f"{s.P_tank_max/1e5:,.2f} bar.")
    if m["Exhaust duct Mach number"] < 0:
        add("danger", "CHOKED EXHAUST", f"Turbine exit velocity {r.turbine.V_out:,.0f} m/s is supersonic "
                                        f"(Mach {r.turbine.mach_out:.2f}). Enlarge the exhaust duct.")
    if inp.P_t_out >= inp.P_t_in:
        add("danger", "NO EXPANSION", "Turbine back pressure >= inlet pressure: no work can be extracted.")
    if raw.P_t_in > raw.P_supply * (1 + 1e-9):
        add("caution", "REGULATOR WIDE OPEN", f"Requested turbine inlet {raw.P_t_in/1e5:.1f} bar exceeds supply "
                                              f"{raw.P_supply/1e5:.1f} bar. A valve cannot raise pressure.")
    if r.burner.Q < 0:
        add("caution", "BURNER COOLING", "Turbine inlet temperature is below supply temperature (negative Q).")
    for name, val in m.items():
        if 0 <= val < 0.05:
            add("caution", "LOW MARGIN", f"{name}: only {val*100:.1f}% margin left.")
    if r.turbine.T_out < 400 and inp.gas_key in ("rp1_gg", "ch4_gg") and inp.mdot_t > 0:
        add("caution", "SOOT / CONDENSATION", f"Turbine exhaust {r.turbine.T_out:.0f} K is cold for hydrocarbon "
                                              "gas (soot deposition risk).")
    r.warnings = W

    err = r.x - inp.target_frac
    if r.hard_violations:
        r.status = "FAULT · " + " / ".join(w.code for w in r.hard_violations)
        r.status_level = "danger"
    elif abs(err) <= 0.03:
        r.status, r.status_level = "NOMINAL · PROPELLANT DEMAND MET", "success"
    elif err < 0:
        r.status, r.status_level = "UNDER-POWERED · ENGINE STARVING", "caution"
    else:
        r.status, r.status_level = "OVER-POWERED · EXCESS DELIVERY", "caution"


# ---------------------------------------------------------------------------
def required_drive_flow(spec: EngineSpec, inp: OperatingInputs) -> float:
    """Drive-gas flow that exactly meets the target propellant flow (inverse problem),
    holding the turbine inlet temperature fixed. In 'burner' mode T1 is taken from the
    current burner heat and flow, and the burner heat is assumed to scale with the flow
    (constant gas-generator mixture ratio)."""
    gas = GASES[inp.gas_key]
    if inp.temp_mode == "burner":
        T1 = inp.T_supply + inp.burner_Q / (inp.mdot_t * gas.cp) if inp.mdot_t > 0 else inp.T_t_in
        inp = inp.copy(temp_mode="direct", T_t_in=min(T1, 4000.0))
    liq = LIQUIDS[spec.liquid_key]
    W_req = pump_power_at_flow(spec, liq, inp.target_frac * spec.mdot_nom, inp) / inp.eta_m

    def g(m):
        return drive_line(gas, inp, m)[2].power - W_req

    grid = np.geomspace(1e-5, 200.0, 220)
    prev_m, prev_v = None, None
    for mm in grid:
        v = g(mm)
        if prev_v is not None and prev_v < 0 <= v:
            return brentq(g, prev_m, mm, xtol=1e-12)
        prev_m, prev_v = mm, v
    return float("nan")


def default_inputs(spec: EngineSpec, mdot_t: float | None = None, target_frac: float = 1.0) -> OperatingInputs:
    """Engine catalog operating point, with line areas sized from design velocities (cached)."""
    inp = _default_inputs_cached(spec, round(target_frac, 6)).copy()
    if mdot_t is not None:
        gas = GASES[spec.gas_key]
        inp = inp.copy(mdot_t=mdot_t, burner_Q=mdot_t * gas.cp * (inp.T_t_in - inp.T_supply))
    return inp


@lru_cache(maxsize=128)
def _default_inputs_cached(spec: EngineSpec, target_frac: float) -> OperatingInputs:
    mdot_t = None
    gas = GASES[spec.gas_key]
    liq = LIQUIDS[spec.liquid_key]
    inp = OperatingInputs(
        T_t_in=spec.T_t_in, P_t_in=spec.P_t_in, P_t_out=spec.P_t_out, mdot_t=1.0,
        eta_t=spec.eta_t, eta_p=spec.eta_p, eta_m=spec.eta_m, P_tank=spec.P_tank,
        gas_key=spec.gas_key, target_frac=target_frac, temp_mode="direct",
        T_supply=spec.T_supply, P_supply=spec.P_supply, h_tank=spec.h_tank, dz_pump=spec.dz_pump,
        A_p_in=spec.mdot_nom / (liq.rho * spec.V3_design), A_p_out=spec.mdot_nom / (liq.rho * spec.V4_design),
        P_amb=spec.P_amb)
    # size turbine ducts at the KE-free nominal flow, then solve with KE included
    m_guess = required_drive_flow(spec, inp.copy(target_frac=1.0))
    t = solve_turbine(gas, spec.T_t_in, spec.P_t_in, spec.P_t_out, m_guess, spec.eta_t)
    inp.A_t_in = m_guess * t.v_in / spec.V1_design
    inp.A_t_out = m_guess * t.v_out / spec.V2_design
    inp.mdot_t = mdot_t if mdot_t is not None else required_drive_flow(spec, inp)
    inp.burner_Q = inp.mdot_t * gas.cp * (inp.T_t_in - inp.T_supply)
    return inp
