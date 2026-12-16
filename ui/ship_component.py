"""
First-person 3D engine room (components.v2, renders inline so mouse-look can use pointer lock).

Lesson (heat input) -> hangar: carry the parts into the ship -> sealed engine room:
feed the furnace (coal / chopped wood), turn the flow and pressure wheels, launch.
The turbine is the same SSSF model as the rest of the app; mission data comes from game/missions.py.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import streamlit as st

from game.missions import MISSIONS, pressure_grid, pressure_clicks_max, FLOW_STEPS, LOGS_NOMINAL
from thermo.properties import GASES

_HERE = Path(__file__).parent
_ship = st.components.v2.component(
    "ship_engine_room",
    css=(_HERE / "ship_game.css").read_text(encoding="utf-8"),
    js=(_HERE / "ship_game.js").read_text(encoding="utf-8"),
)


@lru_cache(maxsize=1)
def mission_data() -> list[dict]:
    out = []
    for m in MISSIONS:
        sc = m.sc()
        g = GASES[sc.gas_key]
        lo, step = pressure_grid(sc)
        c = m.start_clicks()
        out.append(dict(
            key=m.key, code=m.code, title=m.title, scenario=sc.key, vehicle=sc.vehicle, brief=m.brief, hint=m.hint,
            lesson=m.lesson, target_x=m.target_x, target_W=m.target_W, controls=m.controls, flow_cap=m.flow_cap,
            fault=m.fault, eta_override=m.eta_override, tol=m.tolerance, cp=g.cp, R=g.R, k=g.k, gas=sc.gas_key,
            Ts=sc.T_supply, P2=sc.P2, eta=sc.eta, mdot_nom=sc.mdot, A1=sc.A1, A2=sc.A2, W_req=sc.W_req, T_max=sc.T_max,
            x_min=sc.x_min, x_max=sc.x_max, eta_mech=sc.eta_mech, Q_nom=sc.Q_nom, P1_nom=sc.P1, P_lo=lo, P_step=step,
            P_clicks_max=pressure_clicks_max(sc), start_flow=c["flow"] / FLOW_STEPS * sc.mdot,
            start_P=lo + c["pressure"] * step, start_Q=c["logs"] / LOGS_NOMINAL * sc.Q_nom,
            flow_max=50 / FLOW_STEPS * sc.mdot, T_cap=4000.0))
    return out


def engine_room(key: str = "ship"):
    _ship(key=key, data={"missions": mission_data_full(), "lab": True})


def _plant_W(d: dict, mdot: float, P1: float, Q: float, eta: float) -> tuple[float, float]:
    """Same formulas as the game (and thermo.turbine): returns (W, T1)."""
    T1 = min(d["Ts"] + Q / (mdot * d["cp"]), 4000.0)
    P2, k, R, cp = d["P2"], d["k"], d["R"], d["cp"]
    T2s = T1 * (P2 / P1) ** ((k - 1) / k) if P2 < P1 else T1
    T2 = T1 - eta * (T1 - T2s)
    V1 = mdot * R * T1 / (P1 * d["A1"]) if d["A1"] else 0.0
    V2 = mdot * R * T2 / (P2 * d["A2"]) if d["A2"] else 0.0
    return mdot * (cp * (T1 - T2) + (V1 * V1 - V2 * V2) / 2), T1


def _solution(d: dict) -> dict:
    """A setting of the player's controls that reaches the target with blade margin, closest to nominal."""
    eta = d["eta_override"] if d["eta_override"] is not None else d["eta"]
    cap = min(d["flow_cap"] or d["flow_max"], d["flow_max"])
    flows = [d["start_flow"]] if "flow" not in d["controls"] else \
        [min(cap, d["mdot_nom"] * f / 20) for f in range(6, 31)]
    Ps = [d["start_P"]] if "pressure" not in d["controls"] else \
        [d["P_lo"] + i * d["P_step"] for i in range(d["P_clicks_max"] + 1)]
    best = None
    for mdot in sorted(set(flows)):
        for P1 in Ps:
            if P1 <= d["P2"]:
                continue
            lo, hi = 0.0, (4000 - d["Ts"]) * mdot * d["cp"]
            if _plant_W(d, mdot, P1, hi, eta)[0] < d["target_W"]:
                continue
            for _ in range(80):
                mid = (lo + hi) / 2
                lo, hi = (mid, hi) if _plant_W(d, mdot, P1, mid, eta)[0] < d["target_W"] else (lo, mid)
            Q = (lo + hi) / 2
            T1 = _plant_W(d, mdot, P1, Q, eta)[1]
            if T1 > 0.95 * d["T_max"]:
                continue
            cost = abs(mdot / d["mdot_nom"] - 1) + abs(P1 / d["P1_nom"] - 1)
            if best is None or cost < best[0]:
                best = (cost, mdot, P1, Q, T1)
    if best is None:
        return {"sol_mdot": d["start_flow"], "sol_P": d["start_P"], "sol_Q": d["Q_nom"], "sol_T1": d["T_max"]}
    return {"sol_mdot": best[1], "sol_P": best[2], "sol_Q": best[3], "sol_T1": best[4]}


def mission_data_full() -> list[dict]:
    return [{**d, **_solution(d)} for d in mission_data()]
