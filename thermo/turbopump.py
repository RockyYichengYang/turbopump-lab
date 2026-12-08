"""
The plant: FIRE (heater) -> TURBINE -> shaft -> pump load -> rocket engine.

The turbine is the SSSF device being studied. Its inlet temperature can be set
directly, or produced by the fire (a heater on the inlet line):

    Q_fire = m_dot cp (T1 - Ts)          ->   T1 = Ts + Q_fire / (m_dot cp)

The turbine shaft power drives the pump:  W_pump = eta_mech * W_turbine, and the
pump work  W_pump = m_fuel v dP / eta_pump  gives the fuel delivered. At a fixed dP
the delivery fraction is  x = m_fuel / m_fuel,nom = W_pump / W_pump,nom = W / W_req.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
import math

import numpy as np
from scipy.optimize import brentq

from .engine import Scenario
from .properties import GASES, GasModel
from .turbine import solve_turbine, TurbineResult

T_CAP = 4000.0


@dataclass
class TurbineInputs:
    P1: float                 # Pa   inlet pressure
    T1: float                 # K    inlet temperature (used when mode == 'direct')
    P2: float                 # Pa   outlet pressure
    mdot: float               # kg/s mass flow rate
    eta: float                # turbine efficiency (actual / ideal work)
    Q_loss: float = 0.0       # W    casing heat loss (heat transfer rate out of the turbine)
    gas_key: str = "rp1_gg"
    A1: float = 0.0           # m^2  0 -> KE neglected
    A2: float = 0.0
    T_supply: float = 300.0
    Q_fire: float = 0.0       # W    used when mode == 'fire'
    mode: str = "direct"      # 'direct' (T1 given) or 'fire' (Q_fire given)
    running: bool = True

    def copy(self, **kw) -> "TurbineInputs":
        return replace(self, **kw)


@dataclass
class Warning_:
    level: str      # 'danger' | 'caution'
    code: str
    message: str


@dataclass
class PlantResult:
    sc: Scenario
    inp: TurbineInputs
    gas: GasModel
    T1: float
    Q_fire: float
    turbine: TurbineResult
    W: float                 # shaft power
    power_ratio: float       # W / W_req
    x: float                 # propellant delivery fraction
    thrust: float            # N, all engines
    warnings: list = field(default_factory=list)
    status: str = ""
    level: str = "info"

    @property
    def danger(self):
        return [w for w in self.warnings if w.level == "danger"]

    @property
    def blade_margin(self) -> float:
        return 1.0 - self.T1 / self.sc.T_max

    @property
    def specific_work(self) -> float:
        return self.W / self.inp.mdot if self.inp.mdot > 0 else 0.0


def delivery_from_power(sc: Scenario, W: float) -> float:
    """Fuel delivered as a fraction of nominal.

    W_pump = eta_mech * W ;  m_fuel = eta_pump * W_pump / (v dP)
    x = m_fuel / m_fuel,nom
    """
    W_pump = sc.eta_mech * max(W, 0.0)
    m_fuel = sc.eta_pump * W_pump * sc.rho_fuel / sc.dP_pump
    return float(m_fuel / sc.mdot_main_nom)


def turbine_inlet_temperature(inp: TurbineInputs) -> tuple[float, float]:
    """Return (T1, Q_fire) for either input mode."""
    gas = GASES[inp.gas_key]
    if inp.mode == "fire":
        if inp.mdot <= 1e-9:
            return (T_CAP if inp.Q_fire > 0 else inp.T_supply), inp.Q_fire
        return min(inp.T_supply + inp.Q_fire / (inp.mdot * gas.cp), T_CAP), inp.Q_fire
    return inp.T1, inp.mdot * gas.cp * (inp.T1 - inp.T_supply)


def simulate(sc: Scenario, inp: TurbineInputs, target_W: float | None = None) -> PlantResult:
    gas = GASES[inp.gas_key]
    T1, Q = turbine_inlet_temperature(inp)
    m = inp.mdot if inp.running else 0.0
    t = solve_turbine(gas, T1, inp.P1, inp.P2, m, inp.eta,
                      inp.Q_loss if m > 0 else 0.0, inp.A1 or None, inp.A2 or None)
    W = t.power
    x = delivery_from_power(sc, W) if inp.running else 0.0
    on = inp.running and x >= sc.x_min
    r = PlantResult(sc=sc, inp=inp, gas=gas, T1=T1, Q_fire=Q, turbine=t, W=W,
                    power_ratio=W / sc.W_req, x=x, thrust=sc.n_eng * sc.F_nom * x if on else 0.0)
    _assess(r, target_W)
    return r


def _assess(r: PlantResult, target_W: float | None):
    sc, inp, t = r.sc, r.inp, r.turbine
    W = []
    if not inp.running:
        r.status, r.level = "STANDBY", "info"
        return
    if r.T1 > sc.T_max:
        W.append(Warning_("danger", "BLADES OVERHEATING", f"Inlet temperature {r.T1:,.0f} K is above the "
                                                          f"{sc.T_max:,.0f} K blade limit."))
    if inp.P2 >= inp.P1:
        W.append(Warning_("danger", "NO EXPANSION", "Outlet pressure is not below inlet pressure. The turbine can't do work."))
    if t.mach_out > 1.0:
        W.append(Warning_("danger", "EXHAUST CHOKED", f"Exit velocity {t.V_out:,.0f} m/s is supersonic."))
    if r.x > sc.x_max:
        W.append(Warning_("danger", "PUMP OVERSPEED", f"Too much shaft power: the pump would deliver {r.x*100:.0f} %."))
    if r.x < sc.x_min:
        W.append(Warning_("danger", "FLAMEOUT", f"Too little shaft power: only {r.x*100:.0f} % propellant reaches the engine."))
    if 0 <= r.blade_margin < 0.05:
        W.append(Warning_("caution", "BLADES HOT", f"Only {r.blade_margin*100:.1f} % below the blade limit."))
    r.warnings = W
    goal = target_W if target_W is not None else sc.W_req
    err = (r.W - goal) / goal
    if r.danger:
        r.status, r.level = r.danger[0].code, "danger"
    elif abs(err) <= 0.03:
        r.status, r.level = "ON TARGET", "success"
    elif err < 0:
        r.status, r.level = "UNDER-POWERED", "caution"
    else:
        r.status, r.level = "OVER-POWERED", "caution"


def nominal_inputs(sc: Scenario, mode: str = "direct") -> TurbineInputs:
    return TurbineInputs(P1=sc.P1, T1=sc.T1, P2=sc.P2, mdot=sc.mdot, eta=sc.eta, gas_key=sc.gas_key,
                         A1=sc.A1, A2=sc.A2, T_supply=sc.T_supply, Q_fire=sc.Q_nom, mode=mode)


def required_mdot(sc: Scenario, inp: TurbineInputs, W_target: float) -> float:
    """Mass flow giving the target shaft power at the current T1 (inverse problem)."""
    gas = GASES[inp.gas_key]
    T1, _ = turbine_inlet_temperature(inp)
    f = lambda m: solve_turbine(gas, T1, inp.P1, inp.P2, m, inp.eta, inp.Q_loss,
                                inp.A1 or None, inp.A2 or None).power - W_target
    grid = np.geomspace(1e-5, 500.0, 200)
    for a, b in zip(grid[:-1], grid[1:]):
        if f(a) < 0 <= f(b):
            return brentq(f, a, b, xtol=1e-12)
    return float("nan")
