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
    _ship(key=key, data={"missions": mission_data()})
