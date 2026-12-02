"""
Mission definitions, mission management and engineering-based scoring.

Missions are flown from the OPERATOR CONSOLE: valve handwheels and the
gas-generator burner (see game/operator.py).  Every score is built only from
engineering quantities computed by the thermodynamic model:

  * Target accuracy (40 pts)    - delivered flow vs. required flow
  * Safety margin   (20 pts)    - smallest margin to any operating limit
  * Drive-gas economy (25 pts)  - propellant burned just to drive the turbine
  * Second-law efficiency (15)  - hydraulic power delivered / exergy of drive gas

Stars:  ★ mission passed · ★★ score >= 70 · ★★★ launch objective also achieved
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache

from thermo.engine import ENGINES, EngineSpec, derated
from thermo.turbopump import OperatingInputs, SystemResult, default_inputs, required_drive_flow, simulate
from thermo.flight import simulate_flight
from game.operator import ValveState, nominal_valves, valves_to_inputs, apply_fault


@dataclass
class Mission:
    key: str
    code: str
    title: str
    engine_key: str
    briefing: str
    objective: str
    target_frac: float
    tolerance: float
    controls: list                                   # valve names unlocked
    valve_scale: dict = field(default_factory=dict)  # multiply nominal valve openings
    valve_set: dict = field(default_factory=dict)    # absolute valve openings (0-1)
    input_changes: dict = field(default_factory=dict)  # locked physical changes (e.g. worn turbine)
    spec_changes: dict = field(default_factory=dict)
    supply_max_kgs: float | None = None              # mechanical stop on Valve A
    max_dgf: float | None = None
    min_margin: float | None = None
    anomaly: bool = False
    hints: list = field(default_factory=list)
    lesson: str = ""
    launch_factor: float = 0.98

    def spec(self) -> EngineSpec:
        return _mission_spec(self.engine_key, tuple(sorted(self.spec_changes.items())))

    def base_inputs(self) -> OperatingInputs:
        spec = self.spec()
        return default_inputs(spec, target_frac=self.target_frac).copy(**self.input_changes)

    def initial_valves(self) -> ValveState:
        vs = nominal_valves(self.spec(), 1.0)
        for k, f in self.valve_scale.items():
            setattr(vs, k, min(1.0, getattr(vs, k) * f))
        for k, v in self.valve_set.items():
            setattr(vs, k, v)
        return vs

    def build_inputs(self, vs: ValveState, fault: str | None = None) -> OperatingInputs:
        spec = self.spec()
        inp = valves_to_inputs(spec, vs, self.base_inputs())
        if fault:
            inp = apply_fault(fault, spec, inp)
        return inp

    def reference_dgf(self) -> float:
        """'As-found' configuration with the supply valve simply opened to meet the target."""
        return _reference_dgf(self.key)

    def _reference_dgf_uncached(self) -> float:
        spec = self.spec()
        inp = self.build_inputs(self.initial_valves())
        m = required_drive_flow(spec, inp)
        if m != m:   # NaN
            return 0.02
        return simulate(spec, inp.copy(mdot_t=m)).drive_gas_fraction

    def launch_goal(self) -> float:
        return _launch_goal(self.key)


@lru_cache(maxsize=32)
def _mission_spec(engine_key: str, changes: tuple) -> EngineSpec:
    base = ENGINES[engine_key]
    return derated(base, **dict(changes)) if changes else base


MISSIONS: list[Mission] = [
    Mission(
        key="m1", code="M-01", title="FIRST LIGHT", engine_key="trainer",
        briefing=("Sounding-rocket pad 3. The gas-generator supply valve and burner are both barely cracked open. "
                  "The turbine cannot spin the fuel pump fast enough, so the chamber is starving."),
        objective="Bring RP-1 delivery to 100 % (± 3 %) using Valve A and the burner.",
        target_frac=1.00, tolerance=0.03, controls=["supply", "burner"],
        valve_scale={"supply": 0.55, "burner": 0.55},
        hints=["Turbine power W = m·[cp(T1 − T2) + ΔKE] − Q_loss. Both mass flow (Valve A) and T1 (burner) raise it.",
               "The burner sets T1 = Ts + Q/(m·cp). Open Valve A without adding heat and T1 DROPS.",
               "Watch the operating-point chart: the dashed supply line must cross the pump-demand curve at 100 %."],
        lesson=("Turbine inlet temperature comes from an energy balance on the burner: Q = m·cp·(T1 − Ts). "
                "Adding mass flow at fixed heat cools the gas, so flow and heat must rise together. That is "
                "the same reason a gas generator is run at a fixed mixture ratio."),
    ),
    Mission(
        key="m2", code="M-02", title="THROTTLE THROUGH MAX-Q", engine_key="booster",
        briefing=("Max-Q is approaching. Flight control commands a throttle-down to 70 % to limit aerodynamic loads. "
                  "Do not drop below the 55 % combustion-stability limit."),
        objective="Deliver 70 % of nominal fuel flow (± 3 %) with every limit respected.",
        target_frac=0.70, tolerance=0.03, controls=["supply", "burner", "regulator"],
        hints=["At 70 % flow the pump needs far less than 70 % of the power. Use the operating-point chart.",
               "Closing the regulator throttles P1 and wastes exergy; cutting gas flow and heat together is cleaner."],
        lesson=("Chamber pressure and feed-line losses both fall with flow, so pump power at 70 % flow is only "
                "≈ 45 % of nominal. Throttling a turbopump is strongly non-linear."),
    ),
    Mission(
        key="m3", code="M-03", title="LEAN MACHINE", engine_key="booster",
        briefing=("In an open gas-generator cycle every kilogram of drive gas is dumped overboard. "
                  "Management wants the turbine run at a more efficient operating point."),
        objective="Deliver 100 % (± 2 %) while burning ≤ 1.0 % of total propellant in the gas generator.",
        target_frac=1.00, tolerance=0.02, max_dgf=0.010,
        controls=["supply", "burner", "regulator", "exhaust"],
        hints=["Raise the specific work so less gas is needed: hotter T1, higher P1, lower P2.",
               "Valve B partly closed means a throttling loss: open it.",
               "w_s = cp·T1·[1 − (P2/P1)^((k−1)/k)]. Respect the blade-temperature limit."],
        lesson=("Specific turbine work rises with inlet temperature and pressure ratio, so the drive-gas fraction "
                "falls. Throttling across the regulator destroys exergy (S_gen = m·R·ln(P_s/P1)) that the turbine "
                "could have used."),
    ),
    Mission(
        key="m4", code="M-04", title="HYDROGEN UPPER STAGE", engine_key="upper_lh2",
        briefing=("Stage separation complete. The LH2 pump is cavitating because tank pressure was cut to save helium, "
                  "and the turbine is under-powered. LH2 density is only 71 kg/m³, so every bar of pressure rise "
                  "costs about 16 times more pump work than water."),
        objective="Restore 100 % LH2 flow (± 3 %) with no cavitation and every limit respected.",
        target_frac=1.00, tolerance=0.03, controls=["tank", "supply", "burner", "regulator"],
        valve_scale={"supply": 0.72, "burner": 0.72}, valve_set={"tank": 0.0},
        hints=["NPSH_a = (P_tank + ρ·g·h − P_v)/(ρ·g). LH2 sits at its boiling point, so P_v ≈ 1 bar.",
               "Pump work per kg is v·ΔP: a low density means a large specific volume and a large work."],
        lesson=("Cryogens are stored at saturation, so tank pressurization is the only way to keep NPSH above the "
                "requirement. Low-density LH2 needs enormous head, which is why hydrogen pumps spin so fast."),
    ),
    Mission(
        key="m5", code="M-05", title="THE WORN TURBINE", engine_key="booster",
        briefing=("A reused booster reports low thrust. Turbine blades are worn (η_t = 0.48, cannot be fixed on the pad) "
                  "and the blade-temperature limit is derated to 950 K. Something else in the turbine circuit is wrong "
                  "too. Valve A is mechanically limited to 5.0 kg/s."),
        objective="Find the inefficient condition and restore 100 % flow (± 3 %).",
        target_frac=1.00, tolerance=0.03, controls=["supply", "burner", "regulator", "exhaust"],
        input_changes={"eta_t": 0.48}, spec_changes={"T_turb_max": 950.0},
        valve_set={"exhaust": 0.40}, valve_scale={"supply": 0.95, "burner": 0.98},
        supply_max_kgs=5.0,
        hints=["Compare the turbine pressure ratio with a healthy engine (50 bar / 2 bar = 25).",
               "A half-shut exhaust valve raises back pressure and kills the pressure ratio."],
        lesson=("Turbine work depends on the pressure RATIO. A high back pressure can halve the specific work. "
                "Fixing it beats burning more drive gas."),
    ),
    Mission(
        key="m6", code="M-06", title="THRUST UPRATE", engine_key="methalox",
        briefing=("Abort-to-orbit: you need a 6 % thrust uprate on the methalox engines. "
                  "Every valve is yours, but the discharge-pressure and shaft-speed limits are close."),
        objective="Deliver 106 % flow (± 1.5 %) with EVERY limit margin ≥ 5 % and drive-gas fraction ≤ 1.7 %.",
        target_frac=1.06, tolerance=0.015, min_margin=0.05, max_dgf=0.017,
        controls=["supply", "burner", "regulator", "exhaust", "tank"],
        hints=["The pump discharge requirement grows like x + f·x². Check the limit-margin chart.",
               "Running the turbine hotter costs temperature margin. Balance it against pressure ratio."],
        lesson=("Uprating is a multi-constraint problem: more flow raises chamber pressure, feed losses, discharge "
                "pressure and shaft speed together, so the safe envelope shrinks fast."),
    ),
    Mission(
        key="m7", code="M-07", title="GHOST IN THE MACHINE", engine_key="booster",
        briefing=("Telemetry shows the booster under-performing, but every valve reads normal. A hidden hardware "
                  "fault has been injected. It is different every time you reset. Read the instruments: inlet and outlet "
                  "pressures, temperatures, heat transfer and efficiencies."),
        objective="Diagnose the fault correctly AND restore 100 % flow (± 3 %) within all limits.",
        target_frac=1.00, tolerance=0.03, controls=["supply", "burner", "regulator", "exhaust", "tank"],
        anomaly=True,
        hints=["Compare the State Table with a healthy engine in Free Play.",
               "Pump temperature rise = w_s(1/η_p − 1)/c. A worn pump heats the propellant more.",
               "If T1 is low for the commanded burner setting, the heat release is not what the dial says.",
               "Look at P2 versus the exhaust-valve opening, and at the turbine heat loss Q_loss."],
        lesson=("Diagnosis uses the SSSF balances backwards: measured inlet and outlet states plus mass flow give "
                "the work and heat of each device, which reveals which device is not behaving."),
    ),
]
MISSION_BY_KEY = {m.key: m for m in MISSIONS}


@lru_cache(maxsize=32)
def _reference_dgf(key: str) -> float:
    return MISSION_BY_KEY[key]._reference_dgf_uncached()


@lru_cache(maxsize=32)
def _launch_goal(key: str) -> float:
    m = MISSION_BY_KEY[key]
    spec = m.spec()
    ref = default_inputs(spec, target_frac=m.target_frac)
    fr = simulate_flight(simulate(spec, ref))
    return fr.achieved * m.launch_factor


# ---------------------------------------------------------------------------
def _clip(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


def score_result(r: SystemResult, target_frac: float, tolerance: float, dgf_ref: float) -> dict:
    """Engineering performance score for any operating point (also used in free play)."""
    err = abs(r.x - target_frac)
    s_acc = 40.0 * _clip(1.0 - err / (2.0 * tolerance))
    m_min = min(r.margins.values()) if r.margins else 0.0
    s_safe = 20.0 * _clip(m_min / 0.10)
    hi, lo = 1.25 * dgf_ref, 0.60 * dgf_ref
    s_econ = 25.0 * _clip((hi - r.drive_gas_fraction) / (hi - lo)) if hi > lo else 0.0
    s_ex = 15.0 * _clip(r.eta_second_law / 0.40)
    total = s_acc + s_safe + s_econ + s_ex
    if r.hard_violations or not r.inputs.running:
        total *= 0.25
    grade = ("A" if total >= 90 else "B" if total >= 80 else "C" if total >= 70
             else "D" if total >= 60 else "F")
    return {"Target accuracy": s_acc, "Safety margin": s_safe, "Drive-gas economy": s_econ,
            "Second-law efficiency": s_ex, "Total": total, "Grade": grade, "min_margin": m_min}


def evaluate_mission(m: Mission, r: SystemResult, diagnosis: str | None = None,
                     fault: str | None = None) -> dict:
    reasons = []
    if not r.inputs.running:
        reasons.append("The turbopump is stopped. Start the equipment first.")
    err = r.x - m.target_frac
    if abs(err) > m.tolerance:
        word = "low" if err < 0 else "high"
        reasons.append(f"Delivered flow {r.x*100:.1f} % is {word} (target {m.target_frac*100:.0f} % "
                       f"± {m.tolerance*100:.1f} %).")
    for w in r.hard_violations:
        reasons.append(f"{w.code}: {w.message}")
    if m.max_dgf is not None and r.drive_gas_fraction > m.max_dgf:
        reasons.append(f"Drive-gas fraction {r.drive_gas_fraction*100:.2f} % exceeds the {m.max_dgf*100:.1f} % allowance.")
    min_margin = min(r.margins.values())
    if m.min_margin is not None and min_margin < m.min_margin:
        worst = min(r.margins, key=r.margins.get)
        reasons.append(f"Smallest limit margin is {min_margin*100:.1f} % ({worst}); mission requires "
                       f"≥ {m.min_margin*100:.0f} %.")
    if m.anomaly:
        if diagnosis is None:
            reasons.append("Submit a diagnosis of the hidden fault.")
        elif diagnosis != fault:
            reasons.append("Diagnosis incorrect: the instruments point to a different device.")
    sc = score_result(r, m.target_frac, m.tolerance, m.reference_dgf())
    passed = not reasons
    if not passed:
        sc["Total"] = min(sc["Total"], 59.0)
        sc["Grade"] = "F"
    stars = 0
    if passed:
        stars = 2 if sc["Total"] >= 70 else 1
    return {"passed": passed, "reasons": reasons, "score": sc, "stars": stars}
