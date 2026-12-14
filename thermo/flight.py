"""
Launch consequence model: 1-D vertical ascent powered at the turbine's operating point.
(Time-dependent, one-way: it only shows the consequence of the steady-flow result.)

    dm/dt = -n (x m_main,nom + m_dot_turbine)
    m dV/dt = n F_nom x - 1/2 rho_air(h) V|V| Cd A - m g(h)      (RK4, dt = 0.2 s)
    g(h) = g0 (Re/(Re+h))^2,  rho_air = 1.225 exp(-h/8500 m)
The vehicle is held on the pad until thrust exceeds weight.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math

from .properties import G0
from .turbopump import PlantResult

R_EARTH = 6.371e6


@dataclass
class FlightResult:
    outcome: str                 # 'flight' | 'no_liftoff' | 'explosion' | 'abort'
    message: str
    t: list = field(default_factory=list)
    h: list = field(default_factory=list)
    v: list = field(default_factory=list)
    a_g: list = field(default_factory=list)
    fuel: list = field(default_factory=list)
    q: list = field(default_factory=list)
    thrust_on: list = field(default_factory=list)
    apogee_km: float = 0.0
    burnout_time: float = 0.0
    burnout_v: float = 0.0
    liftoff_tw: float = 0.0
    liftoff_time: float = 0.0
    goal_type: str = "apogee"
    goal_value: float = 0.0
    event_time: float = 0.0

    @property
    def achieved(self) -> float:
        return self.apogee_km if self.goal_type == "apogee" else self.burnout_v / 1e3

    @property
    def goal_text(self) -> str:
        return (f"apogee ≥ {self.goal_value:,.0f} km" if self.goal_type == "apogee"
                else f"burnout speed ≥ {self.goal_value:.2f} km/s")

    @property
    def achieved_text(self) -> str:
        return f"{self.apogee_km:,.0f} km" if self.goal_type == "apogee" else f"{self.burnout_v/1e3:.2f} km/s"

    @property
    def goal_met(self) -> bool:
        return self.outcome == "flight" and self.achieved >= self.goal_value


def _rho(h):
    return 1.225 * math.exp(-max(h, 0.0) / 8500.0)


def _g(h):
    return G0 * (R_EARTH / (R_EARTH + h)) ** 2


def simulate_flight(r: PlantResult, goal_value: float = 0.0, dt: float = 0.2) -> FlightResult:
    s = r.sc
    F = r.thrust
    mdot = s.n_eng * (r.x * s.mdot_main_nom + r.inp.mdot)
    m0, m_dry = s.m0, s.m0 - s.m_prop
    fr = FlightResult(outcome="flight", message="", goal_type=s.goal_type, goal_value=goal_value,
                      liftoff_tw=F / (m0 * _g(s.h0)))
    codes = {w.code for w in r.danger}
    if not r.inp.running:
        fr.outcome, fr.message = "abort", "Turbine offline: no ignition."
    elif codes & {"FLAMEOUT", "NO EXPANSION"}:
        fr.outcome, fr.message = "abort", "Not enough shaft power to feed the engine. Ignition failed, pad abort."
    elif codes:
        fr.outcome, fr.event_time = "explosion", 2.8
        fr.message = "Vehicle lost at T+2.8 s: " + ", ".join(sorted(codes)).lower() + "."
    if fr.outcome != "flight":
        t = 0.0
        while t <= (fr.event_time or 3.0) + 1e-9:
            fr.t.append(t); fr.h.append(s.h0); fr.v.append(0.0); fr.a_g.append(0.0)
            fr.fuel.append(1.0); fr.q.append(0.0); fr.thrust_on.append(fr.outcome == "explosion")
            t += dt
        fr.apogee_km = s.h0 / 1e3
        return fr

    h, v, m, t = s.h0, s.v0, m0, 0.0
    lifted = s.v0 > 0
    burn_end = s.m_prop / mdot

    def acc(h, v, m, burning):
        return ((F if burning else 0.0) - 0.5 * _rho(h) * v * abs(v) * s.Cd * s.A_ref) / m - _g(h)

    while t < burn_end + 1500.0:
        burning = t < burn_end
        a = acc(h, v, m, burning)
        if not lifted:
            if a <= 0:
                a, v = 0.0, 0.0
            else:
                lifted, fr.liftoff_time = True, t
        fr.t.append(t); fr.h.append(h); fr.v.append(v); fr.a_g.append(a / G0)
        fr.fuel.append(max(0.0, (m - m_dry) / s.m_prop)); fr.q.append(0.5 * _rho(h) * v * v)
        fr.thrust_on.append(burning)
        md = mdot if burning else 0.0
        if not lifted:
            m -= md * dt
            t += dt
            if not burning:
                break
            continue
        f = lambda hh, vv, mm: (vv, acc(hh, vv, mm, burning))
        k1 = f(h, v, m)
        k2 = f(h + dt / 2 * k1[0], v + dt / 2 * k1[1], m - dt / 2 * md)
        k3 = f(h + dt / 2 * k2[0], v + dt / 2 * k2[1], m - dt / 2 * md)
        k4 = f(h + dt * k3[0], v + dt * k3[1], m - dt * md)
        h += dt / 6 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0])
        v += dt / 6 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1])
        m = max(m - md * dt, m_dry)
        t += dt
        if burning and t >= burn_end:
            fr.burnout_time, fr.burnout_v = burn_end, v
        if not burning and (v < 0 or h < s.h0 - 1):
            break
    fr.apogee_km = max(fr.h) / 1e3
    if not lifted:
        fr.outcome = "no_liftoff"
        fr.message = f"Thrust-to-weight {fr.liftoff_tw:.2f} < 1: the rocket never left the pad."
    elif fr.liftoff_time > 0.5:
        fr.message = (f"Thrust-to-weight only {fr.liftoff_tw:.2f}: the rocket sat on the pad for {fr.liftoff_time:.0f} s "
                      f"burning fuel before it could rise. Apogee {fr.apogee_km:,.0f} km.")
    else:
        fr.message = f"Clean ascent. Burnout at T+{fr.burnout_time:.0f} s, apogee {fr.apogee_km:,.0f} km."
    return fr


def reference_goal(r_nominal: PlantResult, factor: float = 0.97) -> float:
    return simulate_flight(r_nominal).achieved * factor
