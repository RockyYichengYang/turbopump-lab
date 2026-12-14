"""
Pre-launch and flight transients that sit around the steady-flow turbine.

The turbine itself stays a steady-state steady-flow (SSSF) device: at every instant it is
solved with the SSSF balance (quasi-steady). The time-dependent parts are

1. PROPELLANT LOAD and MIXTURE RATIO
   O/F = m_ox / m_fuel. Specific impulse falls off away from the optimum O/F:
        Isp(O/F) = Isp_opt [1 - c (O/F / OF_opt - 1)^2]
   Outside a prescribed window the engine will not light (fuel-rich) or burns through
   (oxidizer-rich).

2. PRESSURANT BOTTLE CHARGING (unsteady flow into a rigid tank, ideal gas, helium)
        dm/dt = m_in
        d(m u)/dt = m_in h_in + Q_wall          (no work, no exit)
     => dT/dt = [m_in (cp T_in - cv T) + hA (T_wall - T)] / (m cv),   P = m R T / V
   Filling fast is nearly adiabatic and the gas heats toward k T_in; filling slowly lets the
   walls cool it, so the same pressure holds more helium.

3. PRESSURANT BOTTLE DISCHARGE in flight (regulated tank pressurization)
   Helium keeps the propellant-tank ullage at the regulator pressure while propellant drains:
        m_tank = P_reg V_ullage / (R T_ullage)
   The bottle expands adiabatically, T_b = T_b0 (m_b / m_b0)^(k-1), P_b = m_b R T_b / V_b.
   When P_b can no longer exceed P_reg the tank pressure falls and the pump cavitates.

4. TURBINE SPIN-UP (rotor inertia, quasi-steady SSSF turbine)
        I omega domega/dt = eta_mech W_turbine(t) - tau_pump omega
   with the gas generator power ramping as W(t) = W_ss (1 - exp(-t/tau_gg)) and a constant
   pump torque tau_pump = eta_mech W_req / omega_nom (fixed dP, flow proportional to speed).
   The steady speed is omega_ss = eta_mech W_ss / tau_pump, so omega_ss/omega_nom = W/W_req = x,
   the same fuel delivery as the steady model.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np

from .properties import GASES

HE = GASES["helium"]
T_AMB = 300.0


# ---------------------------------------------------------------- vehicle propellant data
@dataclass(frozen=True)
class Propellants:
    fuel: str
    oxidizer: str
    rho_fuel: float          # kg/m^3
    rho_ox: float            # kg/m^3
    of_opt: float            # mixture ratio of best Isp
    of_min: float            # below: engine will not sustain combustion (prescribed)
    of_max: float            # above: oxidizer-rich burn-through (prescribed)
    isp_sl: float            # s, sea level at optimum O/F
    isp_vac: float           # s, vacuum at optimum O/F
    c_isp: float = 0.45      # Isp penalty coefficient


RP1_LOX = Propellants("RP-1", "LOX", 810.0, 1141.0, 2.56, 1.8, 3.4, 282.0, 311.0)
LH2_LOX = Propellants("LH2", "LOX", 71.0, 1141.0, 6.0, 4.0, 8.0, 380.0, 450.0)


def isp(p: Propellants, of: float, p_ambient_frac: float = 1.0) -> float:
    """Specific impulse (s) at mixture ratio O/F; p_ambient_frac = 1 at sea level, 0 in vacuum."""
    base = p.isp_vac - (p.isp_vac - p.isp_sl) * p_ambient_frac
    return max(base * (1 - p.c_isp * (of / p.of_opt - 1) ** 2), 0.0)


def mixture_status(p: Propellants, of: float) -> str:
    if of < p.of_min:
        return "fuel_rich"
    if of > p.of_max:
        return "ox_rich"
    return "ok"


# ---------------------------------------------------------------- pressurant system
@dataclass(frozen=True)
class PressurantSystem:
    V_bottle: float          # m^3
    P_supply: float          # Pa, ground supply line
    P_burst: float           # Pa, bottle burst pressure (prescribed)
    P_reg: float             # Pa, propellant-tank regulator setting
    P_npsh: float            # Pa, minimum tank pressure for the pump (prescribed)
    CdA: float               # m^2, fill valve effective area at full opening
    hA: float                # W/K, bottle wall heat transfer coefficient x area
    V_tanks: float           # m^3, total propellant tank volume


def fill_rate(ps: PressurantSystem, P: float, opening: float) -> float:
    """Mass flow into the bottle, kg/s (incompressible orifice approximation)."""
    if P >= ps.P_supply or opening <= 0:
        return 0.0
    rho_in = ps.P_supply / (HE.R * T_AMB)
    return ps.CdA * opening * math.sqrt(2 * rho_in * (ps.P_supply - P))


def charge_rhs(ps: PressurantSystem, m: float, T: float, opening: float):
    P = m * HE.R * T / ps.V_bottle
    mi = fill_rate(ps, P, opening)
    cv = HE.cp - HE.R
    dT = (mi * (HE.cp * T_AMB - cv * T) + ps.hA * (T_AMB - T)) / (m * cv)
    return mi, dT


def charge_bottle(ps: PressurantSystem, opening: float, t_end: float, dt: float = 0.05,
                  P0: float = 1e5, T0: float = T_AMB, stop_P: float | None = None):
    """Integrate the charging transient with RK4. Returns arrays t, m, T, P."""
    m = P0 * ps.V_bottle / (HE.R * T0)
    T = T0
    t = 0.0
    out = [(t, m, T, m * HE.R * T / ps.V_bottle)]
    while t < t_end - 1e-12:
        o = opening if (stop_P is None or out[-1][3] < stop_P) else 0.0
        k1 = charge_rhs(ps, m, T, o)
        k2 = charge_rhs(ps, m + dt / 2 * k1[0], T + dt / 2 * k1[1], o)
        k3 = charge_rhs(ps, m + dt / 2 * k2[0], T + dt / 2 * k2[1], o)
        k4 = charge_rhs(ps, m + dt * k3[0], T + dt * k3[1], o)
        m += dt / 6 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0])
        T += dt / 6 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1])
        t += dt
        out.append((t, m, T, m * HE.R * T / ps.V_bottle))
    a = np.array(out)
    return a[:, 0], a[:, 1], a[:, 2], a[:, 3]


def adiabatic_charge_T2(ps: PressurantSystem, P2: float, P1: float = 1e5, T1: float = T_AMB) -> float:
    """Closed-form final temperature for adiabatic charging of a rigid tank from P1, T1 to P2
    with supply at T_AMB:  m2 cv T2 - m1 cv T1 = (m2 - m1) cp T_in,  m2 T2 = P2 V / R."""
    cv, cp = HE.cp - HE.R, HE.cp
    m1 = P1 * ps.V_bottle / (HE.R * T1)
    m2T2 = P2 * ps.V_bottle / HE.R
    m2 = (cv * m2T2 - cv * m1 * T1 + cp * m1 * T_AMB) / (cp * T_AMB)
    return m2T2 / m2


def helium_required(ps: PressurantSystem) -> float:
    """Helium mass that must end up in the propellant tanks at burnout (kg)."""
    return ps.P_reg * ps.V_tanks / (HE.R * T_AMB)


def usable_helium(ps: PressurantSystem, m_b: float, T_b: float) -> float:
    """Helium the bottle can deliver before its pressure falls to the regulator setting
    (adiabatic expansion of the remaining gas)."""
    k = HE.k
    P_b = m_b * HE.R * T_b / ps.V_bottle
    if P_b <= ps.P_reg:
        return 0.0
    m_end = m_b * (ps.P_reg / P_b) ** (1 / k)
    return m_b - m_end


# ---------------------------------------------------------------- turbine spin-up
@dataclass(frozen=True)
class Rotor:
    rpm_nom: float           # rpm at 100 % fuel delivery
    I: float                 # kg m^2
    tau_gg: float = 0.6      # s, gas-generator light-off time constant
    rpm_start: float = 0.05  # fraction of nominal given by the spin-start


def spin_up(W_ss: float, W_req: float, eta_mech: float, rotor: Rotor, t_end: float = 8.0,
            dt: float = 0.01):
    """I w dw/dt = eta_mech W(t) - tau_p w. Returns t, rpm arrays."""
    w_nom = rotor.rpm_nom * 2 * math.pi / 60
    tau_p = eta_mech * W_req / w_nom

    def f(t, w):
        W = W_ss * (1 - math.exp(-t / rotor.tau_gg))
        return (eta_mech * W / max(w, 1e-6) - tau_p) / rotor.I

    w = rotor.rpm_start * w_nom
    t = 0.0
    ts, ws = [0.0], [w]
    while t < t_end - 1e-12:
        k1 = f(t, w)
        k2 = f(t + dt / 2, w + dt / 2 * k1)
        k3 = f(t + dt / 2, w + dt / 2 * k2)
        k4 = f(t + dt, w + dt * k3)
        w = max(w + dt / 6 * (k1 + 2 * k2 + 2 * k3 + k4), 0.0)
        t += dt
        ts.append(t)
        ws.append(w)
    return np.array(ts), np.array(ws) * 60 / (2 * math.pi)


def rotor_for(sc, spin_time: float = 1.5) -> Rotor:
    """Rotor inertia chosen so the kinetic energy at nominal speed takes about spin_time
    seconds of nominal pump power: 1/2 I w^2 = eta_mech W_req spin_time / 2."""
    rpm = {"sounding": 30000.0, "booster": 36000.0, "upper": 42000.0}.get(sc.key, 30000.0)
    w = rpm * 2 * math.pi / 60
    I = sc.eta_mech * sc.W_req * spin_time / w ** 2
    return Rotor(rpm_nom=rpm, I=I)


# ---------------------------------------------------------------- per-scenario setup
def propellants_for(sc) -> Propellants:
    return LH2_LOX if sc.key == "upper" else RP1_LOX


def pressurant_for(sc) -> PressurantSystem:
    """Size tanks for the nominal load (+12 % margin) and the helium bottle for the regulated
    blow-down, so that a slow fill to about 200 bar is enough."""
    p = propellants_for(sc)
    m_f = sc.m_prop / (1 + p.of_opt)
    m_o = sc.m_prop - m_f
    V_tanks = 1.12 * (m_f / p.rho_fuel + m_o / p.rho_ox)
    P_reg = 3.5e5
    m_req = P_reg * V_tanks / (HE.R * T_AMB)
    V_b = 1.25 * m_req * HE.R * 330.0 / 200e5
    # valve sized so a full-open fill to 200 bar takes about 12 s
    rho_in = 300e5 / (HE.R * T_AMB)
    m_fill = 200e5 * V_b / (HE.R * 450.0)
    CdA = m_fill / 12.0 / math.sqrt(2 * rho_in * 150e5)
    hA = m_fill * (HE.cp - HE.R) / 10.0          # wall cooling time constant about 10 s
    return PressurantSystem(V_bottle=V_b, P_supply=300e5, P_burst=280e5, P_reg=P_reg, P_npsh=3.0e5,
                            CdA=CdA, hA=hA, V_tanks=V_tanks)


def tank_capacity(sc) -> tuple[float, float]:
    """Maximum fuel and oxidizer masses the tanks hold (kg)."""
    p = propellants_for(sc)
    m_f = sc.m_prop / (1 + p.of_opt)
    m_o = sc.m_prop - m_f
    return 1.12 * m_f, 1.12 * m_o


def vehicle_params(sc, r) -> dict:
    """Everything the interactive launch needs, in SI units."""
    p = propellants_for(sc)
    ps = pressurant_for(sc)
    rotor = rotor_for(sc)
    cap_f, cap_o = tank_capacity(sc)
    m_f = sc.m_prop / (1 + p.of_opt)
    # overspeed / flameout are shown by the spin-up transient itself; anything else stops the turbine
    hard = [w for w in r.danger if w.code not in ("PUMP OVERSPEED", "FLAMEOUT")]
    return {
        "scenario": sc.key, "vehicle": sc.vehicle, "n_eng": sc.n_eng,
        "F_nom": sc.F_nom, "mdot_nom": sc.mdot_main_nom, "m_dry": sc.m0 - sc.m_prop,
        "Cd": sc.Cd, "A_ref": sc.A_ref, "h0": sc.h0, "v0": sc.v0,
        "fuel": p.fuel, "ox": p.oxidizer, "rho_f": p.rho_fuel, "rho_o": p.rho_ox,
        "of_opt": p.of_opt, "of_min": p.of_min, "of_max": p.of_max,
        "isp_sl": p.isp_sl, "isp_vac": p.isp_vac, "c_isp": p.c_isp,
        "m_f_nom": m_f, "m_o_nom": sc.m_prop - m_f, "cap_f": cap_f, "cap_o": cap_o,
        "V_tanks": ps.V_tanks, "V_b": ps.V_bottle, "P_supply": ps.P_supply, "P_burst": ps.P_burst,
        "P_reg": ps.P_reg, "P_npsh": ps.P_npsh, "CdA": ps.CdA, "hA": ps.hA,
        "R_he": HE.R, "cp_he": HE.cp, "k_he": HE.k, "T_amb": T_AMB,
        "x": r.x, "x_min": sc.x_min, "x_max": sc.x_max, "W": r.W, "W_req": sc.W_req,
        "eta_mech": sc.eta_mech, "rpm_nom": rotor.rpm_nom, "I_rotor": rotor.I, "tau_gg": rotor.tau_gg,
        "rpm_start": rotor.rpm_start, "turbine_ok": not hard, "turbine_msg": "; ".join(f"{w.code}: {w.message}" for w in hard),
        "mdot_gg": r.inp.mdot if r.inp.running else 0.0,
    }


# ---------------------------------------------------------------- autopilot reference flight
MU_EARTH = 3.986004418e14
R_EARTH = 6.371e6


def autopilot_flight(sc, r, dt: float = 0.05) -> dict:
    """Straight-up flight at full throttle with the best mixture and full pressurant, using the
    same model as the interactive flight (Isp varies from sea level to vacuum with
    p_ambient/p0 = exp(-h/8500 m), gravity mu/r^2, drag 1/2 rho V^2 Cd A). Returns apogee (km),
    burnout speed (km/s) and lift-off T/W. The vehicle is held on the pad until T/W > 1."""
    p = propellants_for(sc)
    m_dry = sc.m0 - sc.m_prop
    m_p = sc.m_prop
    md_eng = r.x * sc.n_eng * sc.mdot_main_nom
    md = md_eng + sc.n_eng * (r.inp.mdot if r.inp.running else 0.0)
    h, v = sc.h0, sc.v0
    landed = sc.h0 == 0
    tw0 = 0.0
    max_h = h
    vb = 0.0
    if md_eng <= 0 or r.x < sc.x_min or r.x > sc.x_max:
        return {"apogee_km": h / 1e3, "burnout_v": v / 1e3, "liftoff_tw": 0.0, "ok": False}

    def acc(h, v, m, F):
        rr = R_EARTH + h
        a = F / m - MU_EARTH / rr ** 2
        if sc.Cd > 0:
            a -= 0.5 * 1.225 * math.exp(-max(h, 0) / 8500) * v * abs(v) * sc.Cd * sc.A_ref / m
        return a

    t = 0.0
    while t < 20000:
        m = m_dry + m_p
        burning = m_p > 0
        F = md_eng * isp(p, p.of_opt, math.exp(-max(h, 0) / 8500)) * 9.80665 if burning else 0.0
        if landed:
            W = m * MU_EARTH / R_EARTH ** 2
            if F > W:
                landed = False
                tw0 = F / W
            elif not burning:
                return {"apogee_km": 0.0, "burnout_v": 0.0, "liftoff_tw": 0.0, "ok": False}
        if not landed:
            k1 = (v, acc(h, v, m, F))
            k2 = (v + dt / 2 * k1[1], acc(h + dt / 2 * k1[0], v + dt / 2 * k1[1], m, F))
            k3 = (v + dt / 2 * k2[1], acc(h + dt / 2 * k2[0], v + dt / 2 * k2[1], m, F))
            k4 = (v + dt * k3[1], acc(h + dt * k3[0], v + dt * k3[1], m, F))
            h += dt / 6 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0])
            v += dt / 6 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1])
        if burning:
            m_p = max(m_p - md * dt, 0.0)
            if m_p == 0.0:
                vb = v
        max_h = max(max_h, h)
        t += dt
        if not burning and v < 0:
            break
        if not burning and h > 150e3:
            # above the atmosphere: finish with the energy equation (vertical ballistic arc)
            rr = R_EARTH + h
            eps = v * v / 2 - MU_EARTH / rr
            max_h = max(max_h, (-MU_EARTH / eps - R_EARTH) if eps < 0 else float("inf"))
            break
    return {"apogee_km": max_h / 1e3, "burnout_v": vb / 1e3, "liftoff_tw": tw0, "ok": True}


def game_goal(sc, r_ref, factor: float = 0.97) -> float:
    """Launch goal for the interactive flight: 97 % of the autopilot reference."""
    a = autopilot_flight(sc, r_ref)
    return (a["apogee_km"] if sc.goal_type == "apogee" else a["burnout_v"]) * factor
