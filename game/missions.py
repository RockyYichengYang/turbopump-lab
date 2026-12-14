"""
Missions, controls and engineering scoring.

Mission controls are physical:
    PRESSURE KNOB  -> turbine inlet pressure P1 (one click = one pressure step)
    FLOW KNOB      -> mass flow rate m_dot (one click = 5 % of nominal flow)
    FIRE           -> logs on the fire; each log adds Q_nom/16 of heat:  T1 = Ts + Q/(m_dot cp)

Score (engineering criteria only, 100 pts):
    accuracy 50   |W - W_target| / W_target
    safety   20   blade-temperature margin (full marks at >= 10 %)
    economy  30   specific work W/m_dot vs. the scenario's nominal (less gas for the same power)
Stars: ★ pass · ★★ score >= 70 · ★★★ also reach the launch goal
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
import random

from thermo.engine import SCENARIOS, Scenario, modified
from thermo.turbopump import TurbineInputs, PlantResult, nominal_inputs, simulate
from thermo.flight import simulate_flight

FLOW_STEPS = 20          # clicks for nominal flow
LOGS_NOMINAL = 16        # logs for nominal heat
FLOW_MAX_CLICKS = 50
LOGS_MAX = 36


def pressure_grid(sc: Scenario):
    """(P_min, step) of the pressure knob in Pa."""
    step = 1e5 if sc.P1_max <= 50e5 else 2.5e5
    lo = 5e5 if sc.P1_max <= 50e5 else 10e5
    return lo, step


def pressure_clicks_max(sc: Scenario) -> int:
    lo, step = pressure_grid(sc)
    return int(round((sc.P1_max - lo) / step))


def nominal_clicks(sc: Scenario) -> dict:
    lo, step = pressure_grid(sc)
    return {"pressure": int(round((sc.P1 - lo) / step)), "flow": FLOW_STEPS, "logs": LOGS_NOMINAL}


FAULTS = {
    "worn": "Worn turbine blades (low efficiency)",
    "exhaust": "Blocked exhaust (high outlet pressure)",
    "wet": "Wet wood (each log gives less heat)",
    "leak": "Casing heat leak (heat lost through the turbine wall)",
    "none": "Nothing is wrong",
}


@dataclass
class Mission:
    key: str
    code: str
    title: str
    scenario: str
    brief: str
    target_x: float            # propellant delivery the pump must reach
    controls: list             # subset of ['pressure', 'flow', 'fire']
    init: dict = field(default_factory=dict)       # click offsets from nominal
    changes: dict = field(default_factory=dict)    # scenario modifications
    flow_cap: float | None = None                  # kg/s
    fault: bool = False
    eta_override: float | None = None              # known turbine efficiency for this mission
    tolerance: float = 0.03
    hint: str = ""
    lesson: str = ""

    def sc(self) -> Scenario:
        return _sc(self.scenario, tuple(sorted(self.changes.items())))

    @property
    def target_W(self) -> float:
        return self.sc().power_for_delivery(self.target_x)

    def start_clicks(self) -> dict:
        c = nominal_clicks(self.sc())
        for k, v in self.init.items():
            c[k] = v
        return c

    def inputs(self, clicks: dict, fault: str | None = None) -> TurbineInputs:
        sc = self.sc()
        lo, step = pressure_grid(sc)
        q_log = sc.Q_nom / LOGS_NOMINAL
        inp = nominal_inputs(sc, mode="fire").copy(
            P1=lo + clicks["pressure"] * step,
            mdot=clicks["flow"] * sc.mdot / FLOW_STEPS,
            Q_fire=clicks["logs"] * q_log)
        if self.eta_override is not None:
            inp = inp.copy(eta=self.eta_override)
        if fault == "worn":
            inp = inp.copy(eta=inp.eta * 0.70)
        elif fault == "exhaust":
            inp = inp.copy(P2=inp.P2 + 5e5)
        elif fault == "wet":
            inp = inp.copy(Q_fire=inp.Q_fire * 0.6)
        elif fault == "leak":
            inp = inp.copy(Q_loss=0.20 * sc.W_req)
        return inp

    def launch_goal(self) -> float:
        return _goal(self.key)


@lru_cache(maxsize=32)
def _sc(key, changes):
    base = SCENARIOS[key]
    return modified(base, **dict(changes)) if changes else base


MISSIONS = [
    Mission("m1", "01", "LIGHT THE FIRE", "sounding",
            "The sounding rocket's turbine is barely warm. The fuel pump needs more shaft power before the engine can fire.",
            target_x=1.0, controls=["fire"], init={"logs": 6},
            hint="Each log adds heat Q to the gas: T1 = Ts + Q/(ṁ·cp). Hotter gas means more work per kilogram.",
            lesson="Shaft work comes from the enthalpy drop, Ẇ = ṁ·cp·(T1 − T2). Raising T1 with heat raises the work."),
    Mission("m2", "02", "TOO HOT TO HANDLE", "sounding",
            "Someone piled the fire high but nearly closed the flow valve. The gas is glowing and the blades are about to melt.",
            target_x=1.0, controls=["flow", "fire"], init={"flow": 11},
            hint="With the same fire, more mass flow means a lower T1, because the heat is shared by more gas.",
            lesson="Heat and mass flow must rise together. T1 = Ts + Q/(ṁ·cp) is an energy balance on the heater."),
    Mission("m3", "03", "PRESSURE IS POWER", "booster",
            "The booster's inlet regulator was set too low. The valve feeding the turbine can't open past 1.2× nominal flow.",
            target_x=1.0, controls=["pressure", "flow", "fire"], init={"pressure": 4}, flow_cap=1.2 * 4.2,
            hint="Ideal (Pv^k) exit temperature T2s = T1·(P2/P1)^((k−1)/k). A bigger pressure ratio drops T2 further.",
            lesson="Turbine work depends on the pressure ratio P1/P2, not just on temperature and flow."),
    Mission("m4", "04", "THROTTLE TO 70 %", "booster",
            "Max-Q is coming. Flight control wants 70 % propellant flow. Don't go below the 55 % flameout limit.",
            target_x=0.70, controls=["flow", "fire"],
            hint="Fuel flow is proportional to pump power (W_pump = 0.9 W_turbine), so 70 % fuel needs 70 % of the shaft work.",
            lesson="W_pump = 0.9·W_turbine and W_pump = ṁ_fuel·v·ΔP/η_pump, so fuel flow scales directly with shaft work."),
    Mission("m5", "05", "LEAN MACHINE", "booster",
            "Drive gas is dumped overboard after the turbine. Deliver full power using at most 3.2 kg/s of gas (nominal is 4.2).",
            target_x=1.0, controls=["pressure", "flow", "fire"], flow_cap=3.2, init={"flow": 15},
            hint="Get more work out of every kilogram: hotter inlet AND higher pressure ratio, below the blade limit.",
            lesson="Specific work w = Ẇ/ṁ = η·cp·T1·[1 − (P2/P1)^((k−1)/k)]. Maximizing it saves propellant."),
    Mission("m6", "06", "SOMETHING'S OFF", "booster",
            "The booster turbine is under-performing, but the controls look normal. Read the gauges, find what's wrong, then fix the power.",
            target_x=1.0, controls=["pressure", "flow", "fire"], fault=True,
            hint="Compare outlet pressure, outlet temperature, heat loss and T1 with what the knobs should give.",
            lesson="Inlet and outlet states plus the energy balance tell you which term changed: η, P2, Q_fire or Q_loss."),
    Mission("m7", "07", "WORN BLADES", "booster",
            "Inspection found eroded turbine blades: efficiency has dropped from η = 0.60 to 0.42. "
            "The pump still needs full power. Make up for the lost efficiency without melting the blades.",
            target_x=1.0, controls=["pressure", "flow", "fire"], eta_override=0.42,
            hint="T2 = T1 − η(T1 − T2s): with a lower η the gas leaves hotter and each kilogram gives less work. "
                 "Raise the pressure ratio and the heat, and watch the fire-to-shaft ratio Ẇ/Q̇.",
            lesson="Turbine efficiency sets how much of the ideal enthalpy drop becomes work. "
                   "Lower η means more heat (or a higher pressure ratio) for the same shaft power."),
]
MISSION_BY_KEY = {m.key: m for m in MISSIONS}


@lru_cache(maxsize=32)
def _goal(key: str) -> float:
    m = MISSION_BY_KEY[key]
    sc = m.sc()
    from thermo.turbopump import required_mdot
    ref = nominal_inputs(sc)
    ref = ref.copy(mdot=required_mdot(sc, ref, m.target_W))
    from thermo.transient import game_goal
    return game_goal(sc, simulate(sc, ref, m.target_W))


def random_fault() -> str:
    return random.choice(["worn", "exhaust", "wet", "leak"])


def _clip(v):
    return max(0.0, min(1.0, v))


def score(r: PlantResult, target_W: float, tol: float = 0.03) -> dict:
    err = abs(r.W - target_W) / target_W
    s_acc = 50 * _clip(1 - err / (2 * tol))
    s_safe = 20 * _clip(r.blade_margin / 0.10)
    w_ref = r.sc.W_req / r.sc.mdot
    s_eco = 30 * _clip((r.specific_work / w_ref - 0.85) / (1.30 - 0.85))
    total = s_acc + s_safe + s_eco
    if r.danger or not r.inp.running:
        total *= 0.25
    return {"Accuracy": s_acc, "Safety": s_safe, "Economy": s_eco, "Total": total}


def evaluate(m: Mission, r: PlantResult, diagnosis: str | None = None, fault: str | None = None) -> dict:
    reasons = []
    err = (r.W - m.target_W) / m.target_W
    if not r.inp.running:
        reasons.append("The turbine is stopped.")
    if abs(err) > m.tolerance:
        reasons.append(f"Shaft power is {abs(err)*100:.1f} % {'low' if err < 0 else 'high'}.")
    for w in r.danger:
        reasons.append(w.message)
    if m.flow_cap and r.inp.mdot > m.flow_cap + 1e-9:
        reasons.append(f"Mass flow {r.inp.mdot:.2f} kg/s is above the {m.flow_cap:.1f} kg/s allowed.")
    if m.fault and diagnosis != fault:
        reasons.append("Diagnosis missing or incorrect." if diagnosis else "Pick a diagnosis first.")
    sc = score(r, m.target_W, m.tolerance)
    passed = not reasons
    if not passed:
        sc["Total"] = min(sc["Total"], 59)
    stars = (2 if sc["Total"] >= 70 else 1) if passed else 0
    return {"passed": passed, "reasons": reasons, "score": sc, "stars": stars}
