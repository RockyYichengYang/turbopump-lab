"""
Interactive launch sequence (components.v2, renders inline).

01 Load propellant   -> mixture ratio O/F sets Isp; outside the window: no ignition / burn-through
02 Pressurize        -> unsteady charging of the helium bottle (heats up, then cools)
03 Spin-up           -> turbopump rotor transient, settles at the steady SSSF delivery x
04 Flight            -> live 3D flight with steering and throttle

The JavaScript runs the same equations as thermo/transient.py. At the end of a flight it
reports a result dict back to Python (state key 'result').
"""
from __future__ import annotations

from pathlib import Path

import streamlit as st

from thermo.transient import vehicle_params

_HERE = Path(__file__).parent
_game = st.components.v2.component(
    "launch_game",
    css=(_HERE / "launch_game.css").read_text(encoding="utf-8"),
    js=(_HERE / "launch_game.js").read_text(encoding="utf-8"),
)


def launch_game(key: str, r, goal_type: str, goal_value: float):
    """Mount the launch sequence for turbine result r. Returns the last flight result dict or None."""
    p = vehicle_params(r.sc, r)
    sig = f"{r.sc.key}|{p['x']:.6f}|{p['W']:.2f}|{int(p['turbine_ok'])}|{goal_value:.4f}"
    _game(key=key, data={"p": p, "goal": {"type": goal_type, "value": goal_value}, "sig": sig},
          default={"result": None}, on_result_change=lambda: None)
    v = st.session_state.get(key)
    if v is None:
        return None
    res = v.get("result") if isinstance(v, dict) else getattr(v, "result", None)
    if not res or res.get("sig") != sig:
        return None
    return res
