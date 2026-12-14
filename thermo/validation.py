"""
Validation of the turbine model (for the written report; not shown in the app).

Run:   python -m thermo.validation
It prints conservation checks, textbook benchmarks, the constant-cp error and a
Monte-Carlo robustness test, ready to copy into the report.
"""
from __future__ import annotations

import math
import random


from .properties import GASES, G0, air_h_variable
from .turbine import solve_turbine
from .engine import SCENARIOS
from .turbopump import simulate, nominal_inputs, delivery_from_power


def check_point(r) -> list[tuple[str, float, float, bool]]:
    """(check, value, tolerance, pass) for one solved operating point."""
    t, inp, g = r.turbine, r.inp, r.gas
    rows = []
    if t.mdot > 0 and t.A_in > 0 and t.A_out > 0:
        # mass flow recomputed independently at each port from rho = P/(R T) and V: rho1 A1 V1 - rho2 A2 V2
        m1 = t.P_in / (g.R * t.T_in) * t.A_in * t.V_in
        m2 = t.P_out / (g.R * t.T_out) * t.A_out * t.V_out
        em = (m1 - m2) / t.mdot
        rows.append(("Mass: (rho1 A1 V1 - rho2 A2 V2)/m", em, 1e-12, abs(em) <= 1e-12))
    if t.mdot > 0:
        e = (t.power - (t.mdot * ((t.h_in - t.h_out) + (t.V_in**2 - t.V_out**2) / 2) - t.Q_loss)) / max(abs(t.power), 1)
        rows.append(("Energy: [W - m(dh + dKE) + Q_loss]/W", e, 1e-9, abs(e) <= 1e-9))
        if r.T1 < 3999.0:   # skip points where the numerical 4000 K cap on T1 is active
            e2 = (r.Q_fire - t.mdot * g.cp * (r.T1 - inp.T_supply)) / max(abs(r.Q_fire), 1)
            rows.append(("Heater: [Q - m cp (T1 - Ts)]/Q", e2, 1e-9, abs(e2) <= 1e-9))
        if inp.P2 < inp.P1:
            dp = inp.P2 / inp.P1 - (t.T_out_s / r.T1) ** (g.k / (g.k - 1))
            rows.append(("Ideal exit: P2/P1 - (T2s/T1)^(k/(k-1))  [P v^k]", dp, 1e-9, abs(dp) <= 1e-9))
        rows.append(("Exit hotter than ideal: T2 - T2s >= 0 (K)", t.T_out - t.T_out_s, 0.0, t.T_out - t.T_out_s >= -1e-9))
        eta_back = (r.T1 - t.T_out) / (r.T1 - t.T_out_s) if r.T1 != t.T_out_s else inp.eta
        rows.append(("Efficiency recovered from states - eta", eta_back - inp.eta, 1e-12, abs(eta_back - inp.eta) < 1e-12))
        sc = r.sc
        W_pump = sc.eta_mech * max(r.W, 0)
        resid = (W_pump - r.x * sc.mdot_main_nom * sc.dP_pump / (sc.rho_fuel * sc.eta_pump)) / sc.W_req
        rows.append(("Pump: [W_pump - m_fuel v dP / eta_p] / W_req", resid, 1e-9, abs(resid) <= 1e-9))
    return rows


def benchmarks() -> list[tuple[str, float, float, str]]:
    """(benchmark, model, hand value, note)."""
    air = GASES["air"]
    out = []
    T2s = solve_turbine(air, 1000, 10e5, 1e5, 1, 1).T_out_s
    out.append(("Air ideal exit T2s, 1000 K, PR 10 (K)", T2s, 517.9, "T2s = T1 (P2/P1)^((k-1)/k)"))
    w = solve_turbine(air, 1000, 10e5, 1e5, 1, 0.85).w_actual / 1e3
    out.append(("Air turbine work, eta 0.85 (kJ/kg)", w, 0.85 * 1.005 * (1000 - 517.95), "cp = 1.005 kJ/kg-K"))
    # sounding-rocket turbine at nominal, including kinetic energy (hand values rounded as on paper)
    sc = SCENARIOS["sounding"]
    r = simulate(sc, nominal_inputs(sc))
    T2s_hand = round(850 * (1.5 / 25) ** (0.15 / 1.15), 1)          # K
    T2_hand = round(850 - 0.5 * (850 - T2s_hand), 1)                 # K
    W_hand = 0.11 * (2.8975 * (850 - T2_hand) + (50**2 - 150**2) / 2 / 1000)   # kW
    out.append(("RP-1 gas turbine with KE, sounding nominal (kW)", r.W / 1e3, W_hand,
                "W = m[cp(T1-T2) + (V1^2-V2^2)/2]"))
    tq = solve_turbine(air, 800, 8e5, 1e5, 2.0, 0.8, Q_loss=20e3)
    hand = 2.0 * 0.8 * 1004.5 * (800 - 800 * (1 / 8) ** (0.4 / 1.4)) - 20e3
    out.append(("Air turbine, 2 kg/s, Q_loss 20 kW (kW)", tq.power / 1e3, hand / 1e3, "W = m(h1-h2) - Q_loss"))
    return out


def constant_vs_variable_cp(T_in: float, PR: float, eta: float) -> float:
    """% error in turbine work from the constant-cp assumption (air): first law with cp = 1.005 kJ/kg-K
    versus enthalpies from the variable cp(T) of Cengel Table A-2c, between the same inlet and exit states."""
    air = GASES["air"]
    t = solve_turbine(air, T_in, PR * 1e5, 1e5, 1, eta)
    w_var = air_h_variable(T_in) - air_h_variable(t.T_out)
    w_con = t.w_actual
    return 100 * (w_con - w_var) / w_var


def monte_carlo(n: int = 1000, seed: int = 3, stats: dict | None = None) -> tuple[int, int]:
    """Random operating points. Ranges: scenario random; P1 ~ U(5 bar, P1_max); P2 ~ U(1 bar, 0.6 P1);
    T1 ~ U(500, 1300) K or Q_fire ~ U(0.2, 2) Q_nom (mode random); m ~ U(0.05, 2) m_nom; eta ~ U(0.3, 0.95);
    Q_loss ~ U(0, 0.2) W_req. Points that break an operating limit are still solved and checked."""
    rng = random.Random(seed)
    fails = count = 0
    for _ in range(n):
        sc = rng.choice(list(SCENARIOS.values()))
        P1 = rng.uniform(5e5, sc.P1_max)
        inp = nominal_inputs(sc, mode=rng.choice(["direct", "fire"])).copy(
            P1=P1, P2=rng.uniform(1e5, 0.6 * P1), T1=rng.uniform(500, 1300), mdot=rng.uniform(0.05, 2) * sc.mdot,
            eta=rng.uniform(0.3, 0.95), Q_loss=rng.uniform(0, 0.2) * sc.W_req, Q_fire=rng.uniform(0.2, 2) * sc.Q_nom)
        for row in check_point(simulate(sc, inp)):
            count += 1
            fails += (not row[3])
            if stats is not None and row[2] > 0:
                stats[row[0]] = max(stats.get(row[0], 0.0), abs(row[1]))
    return count, fails


def transient_checks() -> list[tuple[str, float, float, str]]:
    """Time-dependent models against closed-form limits: (name, model, exact, unit)."""
    from .engine import SCENARIOS
    from .turbopump import simulate, nominal_inputs
    import numpy as np
    from . import transient as tr
    out = []
    sc = SCENARIOS["sounding"]
    ps = tr.pressurant_for(sc)
    # 1) adiabatic charging (no wall heat): ODE vs energy balance m2 cv T2 - m1 cv T1 = (m2 - m1) cp T_in
    ad = tr.PressurantSystem(**{**ps.__dict__, "hA": 0.0})
    t, m, T, P = tr.charge_bottle(ad, 1.0, 40.0, dt=0.01, stop_P=200e5)
    i = int(np.argmax(P >= 200e5))
    out.append(("Adiabatic fill: T at 200 bar", float(T[i]), tr.adiabatic_charge_T2(ad, float(P[i])), "K"))
    # 2) after a long hold the wall brings the gas back to ambient
    t, m, T, P = tr.charge_bottle(ps, 1.0, 400.0, stop_P=200e5)
    out.append(("Fill then hold 400 s: gas temperature", float(T[-1]), tr.T_AMB, "K"))
    # 3) spin-up settles at the steady delivery x = W/W_req
    for x_target in (1.0, 0.8):
        inp = nominal_inputs(sc)
        r = simulate(sc, inp)
        W = r.W * x_target
        ts, rpm = tr.spin_up(W, sc.W_req, sc.eta_mech, tr.rotor_for(sc), t_end=20.0)
        out.append((f"Spin-up settles at {x_target:.0%} power", float(rpm[-1]), tr.rotor_for(sc).rpm_nom * W / sc.W_req, "rpm"))
    return out


if __name__ == "__main__":
    sc = SCENARIOS["booster"]
    r = simulate(sc, nominal_inputs(sc))
    print("CONSERVATION CHECKS (booster nominal)")
    for c, v, tol, ok in check_point(r):
        print(f"  {c:48s} {v: .3e}  tol {tol:.0e}  {'PASS' if ok else 'FAIL'}")
    print("\nBENCHMARKS")
    for name, model, hand, note in benchmarks():
        print(f"  {name:45s} model {model:10.3f}  hand {hand:10.3f}  err {100*(model-hand)/hand:+.3f} %  ({note})")
    print("\nCONSTANT-cp ERROR (air, PR 10, eta 0.85)")
    for T in (600, 900, 1200, 1500):
        print(f"  T1 = {T} K: {constant_vs_variable_cp(T, 10, 0.85):+.2f} %")
    st = {}
    c, f = monte_carlo(stats=st)
    print(f"\nMONTE-CARLO: {c} checks at 1000 random points, {f} failures")
    for k, v in st.items():
        print(f"  max |{k}| = {v:.2e}")

    print("\nTRANSIENT MODELS vs CLOSED-FORM LIMITS")
    for name, a, b, u in transient_checks():
        print(f"  {name:38s} model {a:10.3f}  exact {b:10.3f} {u}  diff {100 * (a - b) / b:+.4f} %")
