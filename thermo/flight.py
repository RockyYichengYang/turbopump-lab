"""
Launch consequence model: a 1-D vertical ascent of the vehicle powered by the
engines at the solved turbopump operating point.

This is the only TIME-DEPENDENT part of the program and is used to show the
physical consequence of the steady-flow operating point (it does not feed back
into the SSSF solution). Equations (RK4 integration, dt = 0.2 s):

    dm/dt = -n (m_dot_main + m_dot_drive)                  propellant consumption
    m dV/dt = n F - D - m g(h),   D = 1/2 rho_air(h) V|V| Cd A
    dh/dt = V,   g(h) = g0 (Re/(Re+h))^2,   rho_air = 1.225 exp(-h / 8500 m)

The vehicle is held on the pad until thrust exceeds weight.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math

from .properties import G0
from .turbopump import SystemResult

R_EARTH = 6.371e6


@dataclass
class FlightResult:
    outcome: str                 # 'flight' | 'no_liftoff' | 'explosion' | 'abort'
    message: str
    t: list = field(default_factory=list)
    h: list = field(default_factory=list)
    v: list = field(default_factory=list)
    a_g: list = field(default_factory=list)
    fuel: list = field(default_factory=list)      # remaining propellant fraction
    q: list = field(default_factory=list)         # dynamic pressure, Pa
    thrust_on: list = field(default_factory=list)
    apogee_km: float = 0.0
    burnout_time: float = 0.0
    burnout_v: float = 0.0
    max_g: float = 0.0
    max_q_kpa: float = 0.0
    liftoff_tw: float = 0.0
    liftoff_time: float = 0.0
    goal_type: str = "apogee"
    goal_value: float = 0.0       # km (apogee) or km/s (burnout velocity)
    event_time: float = 0.0

    @property
    def achieved(self) -> float:
        return self.apogee_km if self.goal_type == "apogee" else self.burnout_v / 1e3

    @property
    def goal_text(self) -> str:
        return (f"apogee >= {self.goal_value:,.0f} km" if self.goal_type == "apogee"
                else f"burnout velocity >= {self.goal_value:.2f} km/s")

    @property
    def achieved_text(self) -> str:
        return (f"{self.apogee_km:,.1f} km" if self.goal_type == "apogee" else f"{self.burnout_v/1e3:.2f} km/s")

    @property
    def goal_met(self) -> bool:
        return self.outcome == "flight" and self.achieved >= self.goal_value


def _rho_air(h):
    return 1.225 * math.exp(-max(h, 0.0) / 8500.0)


def _g(h):
    return G0 * (R_EARTH / (R_EARTH + h)) ** 2


def simulate_flight(r: SystemResult, dt: float = 0.2, goal_value: float | None = None) -> FlightResult:
    s = r.spec
    n = s.n_eng
    F = n * r.thrust
    mdot = n * (r.mdot_p * s.total_flow_factor + r.inputs.mdot_t)
    m0, m_dry = s.m0, s.m0 - s.m_prop
    gv = goal_value if goal_value is not None else (s.apogee_goal_km if s.goal_type == "apogee" else s.burnout_v_goal)
    fr = FlightResult(outcome="flight", message="", goal_type=s.goal_type, goal_value=gv,
                      liftoff_tw=F / (m0 * _g(s.h0)) if m0 > 0 else 0.0)

    codes = {w.code for w in r.hard_violations}
    if not r.inputs.running:
        fr.outcome, fr.message = "abort", "Turbopump offline: no ignition."
    elif codes & {"FLAMEOUT", "NO EXPANSION"}:
        fr.outcome, fr.message = "abort", "Ignition failure: the chamber never reached stable combustion. Pad abort."
    elif codes:
        fr.outcome = "explosion"
        fr.event_time = 2.8
        fr.message = (f"Rapid unscheduled disassembly at T+{fr.event_time:.1f} s: "
                      + ", ".join(sorted(codes)) + ".")
    if fr.outcome != "flight":
        t = 0.0
        while t <= (fr.event_time if fr.outcome == "explosion" else 3.0) + 1e-9:
            fr.t.append(t); fr.h.append(s.h0); fr.v.append(0.0); fr.a_g.append(0.0)
            fr.fuel.append(1.0); fr.q.append(0.0); fr.thrust_on.append(fr.outcome == "explosion")
            t += dt
        fr.apogee_km = s.h0 / 1e3
        return fr

    h, v, m, t = s.h0, s.v0, m0, 0.0
    on_pad = s.v0 == 0.0
    burn_end = s.m_prop / mdot if mdot > 0 else 0.0
    lifted = not on_pad

    def accel(h, v, m, burning):
        thrust = F if burning else 0.0
        drag = 0.5 * _rho_air(h) * v * abs(v) * s.Cd * s.A_ref
        return (thrust - drag) / m - _g(h)

    max_t = burn_end + 1200.0
    while t < max_t:
        burning = t < burn_end
        a = accel(h, v, m, burning)
        if not lifted:
            if a <= 0:
                a, v = 0.0, 0.0
            else:
                lifted = True
                fr.liftoff_time = t
        fr.t.append(t); fr.h.append(h); fr.v.append(v)
        fr.a_g.append(a / G0); fr.fuel.append(max(0.0, (m - m_dry) / s.m_prop))
        fr.q.append(0.5 * _rho_air(h) * v * v); fr.thrust_on.append(burning)
        if not lifted:
            m -= mdot * dt if burning else 0.0
            t += dt
            if not burning:
                break
            continue
        # RK4 on (h, v); mass is linear in time
        mdot_now = mdot if burning else 0.0
        def f(hh, vv, mm):
            return vv, accel(hh, vv, mm, burning)
        k1h, k1v = f(h, v, m)
        k2h, k2v = f(h + 0.5 * dt * k1h, v + 0.5 * dt * k1v, m - 0.5 * dt * mdot_now)
        k3h, k3v = f(h + 0.5 * dt * k2h, v + 0.5 * dt * k2v, m - 0.5 * dt * mdot_now)
        k4h, k4v = f(h + dt * k3h, v + dt * k3v, m - dt * mdot_now)
        h += dt / 6 * (k1h + 2 * k2h + 2 * k3h + k4h)
        v += dt / 6 * (k1v + 2 * k2v + 2 * k3v + k4v)
        m = max(m - mdot_now * dt, m_dry)
        t += dt
        if burning and t >= burn_end:
            fr.burnout_time, fr.burnout_v = burn_end, v
        if not burning and v < 0:
            break
        if h < s.h0 - 1.0 and not burning:
            break

    fr.apogee_km = max(fr.h) / 1e3
    fr.max_g = max(fr.a_g) + (1.0 if s.v0 == 0 else 0.0)
    fr.max_q_kpa = max(fr.q) / 1e3
    if not lifted:
        fr.outcome = "no_liftoff"
        fr.message = (f"Thrust-to-weight {fr.liftoff_tw:.2f} < 1: the vehicle never left the pad. "
                      "The engines burned all their propellant sitting on the launch mount.")
    elif fr.liftoff_time > 0.5:
        fr.message = (f"Thrust-to-weight only {fr.liftoff_tw:.2f} at ignition: the vehicle sat on the pad for "
                      f"{fr.liftoff_time:.0f} s burning propellant until it became light enough to rise. "
                      f"Apogee {fr.apogee_km:,.1f} km.")
    else:
        fr.message = f"Clean ascent. Burnout at T+{fr.burnout_time:.0f} s, apogee {fr.apogee_km:,.1f} km."
    return fr
