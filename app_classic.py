"""
TURBINE COMMAND · AME 310 virtual thermodynamics lab
Single SSSF device: a gas turbine that drives a rocket's fuel pump.

Run:  streamlit run app.py

thermo/   physics (turbine SSSF balance, heater, pump load, launch model, validation)
game/     missions and scoring
viz/      theme, animated diagram, launch animation, charts
ui/       knobs, fire and shared displays
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from thermo.engine import SCENARIOS
from thermo.properties import GASES
from thermo.turbopump import simulate, nominal_inputs, required_mdot
from thermo.flight import reference_goal
from game.missions import (MISSIONS, FAULTS, FLOW_STEPS, FLOW_MAX_CLICKS, LOGS_MAX, LOGS_NOMINAL,
                           pressure_grid, pressure_clicks_max, evaluate, random_fault)
from ui.console_component import console
from thermo.transient import game_goal
from ui.dashboard import is_assembled, diagram, readouts, details, launch, kw, failure_report, start_stop
from game.feedback import explain
from ui.ship_component import engine_room
from viz import plots, theme

st.set_page_config(page_title="TURBINE COMMAND", page_icon="◆", layout="wide")
theme.inject(st)

PAGES = ["HOME", "MISSIONS", "PLAYGROUND", "COMPARE", "THEORY"]
ss = st.session_state
ss.setdefault("page", "HOME")
ss.setdefault("best", {})     # mission key -> best stars
ss.setdefault("cases", [])


def goto(p):
    ss.page = p


# ============================================================================ HOME
def page_home():
    done = sum(ss.best.values())
    st.markdown(f"""<div class="hero"><div class="kicker">AME 310 · steady-state steady-flow</div>
      <div class="t">TURBINE<br>COMMAND</div>
      <div class="s">One turbine. One rocket. Turn the valves, feed the fire, and make exactly the shaft work
      the fuel pump needs. Then launch and see what your thermodynamics did.</div>
      <div style="margin-top:22px" class="kicker">{done} / {3*len(MISSIONS)} stars</div></div>""",
                unsafe_allow_html=True)
    cards = [("01", "MISSIONS", "Seven challenges. Turn valves for pressure and flow; drag wood onto the fire for heat.", "MISSIONS"),
             ("02", "PLAYGROUND", "Every turbine variable is yours: P, T, ṁ, Q̇, η. Then launch.", "PLAYGROUND"),
             ("03", "COMPARE", "Save runs and put them side by side.", "COMPARE")]
    cols = st.columns(3, gap="medium")
    for c, (n, h, p, target) in zip(cols, cards):
        with c:
            st.markdown(f"<div class='card'><div class='n'>{n}</div><div class='h'>{h}</div><div class='p'>{p}</div></div>",
                        unsafe_allow_html=True)
            st.button(f"Open {h.lower()}", key=f"go{n}", on_click=goto, args=(target,), width="stretch")
    st.write("")
    st.markdown("<div style='text-align:center'>", unsafe_allow_html=True)
    st.latex(r"\dot W=\dot m\Big[(h_1-h_2)+\tfrac{V_1^2-V_2^2}{2}\Big]-\dot Q_{loss}")
    st.markdown("</div>", unsafe_allow_html=True)


# ============================================================================ ENGINE ROOM (3D)
def page_engine_room():
    st.markdown("<div class='kicker'>FIRST-PERSON · 3D</div>", unsafe_allow_html=True)
    st.caption("Click the view to take the mouse (Esc to let go). F for fullscreen. Lesson → build the engine in the hangar → "
               "tutorial in the sealed engine room → missions 01–07 (TAB).")
    engine_room()


# ============================================================================ MISSIONS
def page_missions():
    codes = [m.code for m in MISSIONS]
    code = st.radio("Mission", codes, horizontal=True, key="msel", label_visibility="collapsed")
    st.markdown("<div class='kicker' style='letter-spacing:.18em'>" + " &nbsp; ".join(
        f"{mm.code} {theme.stars(ss.best.get(mm.key, 0))}" for mm in MISSIONS) + "</div>", unsafe_allow_html=True)
    m = MISSIONS[codes.index(code)]
    sc = m.sc()
    k = m.key
    lo, step = pressure_grid(sc)
    pmax = pressure_clicks_max(sc)
    fmax = int(m.flow_cap / (sc.mdot / FLOW_STEPS) + 1e-9) if m.flow_cap else FLOW_MAX_CLICKS

    if f"{k}_init" not in ss or ss.get(f"{k}_reset"):
        for name, v in m.start_clicks().items():
            ss[f"{k}_{name}"] = v
        ss[f"{k}_fault"] = random_fault() if m.fault else None
        ss[f"{k}_init"], ss[f"{k}_reset"] = True, False
        ss.pop(f"{k}_eval", None)
        ss.pop(f"{k}_launch", None)

    # pull the latest knob / fire values from the console component
    ss.setdefault(f"{k}_rev", 0)
    ck = f"{k}_console_{ss[f'{k}_rev']}"
    cv = ss.get(ck)
    cv = cv.get("value") if isinstance(cv, dict) else getattr(cv, "value", None)
    if cv:
        for name in ("pressure", "flow", "logs"):
            ss[f"{k}_{name}"] = int(cv[name])

    theme.header(st, f"Mission {m.code} · {sc.name}", m.title, m.brief)
    clicks = {"pressure": ss[f"{k}_pressure"], "flow": ss[f"{k}_flow"], "logs": ss[f"{k}_logs"]}
    fault = ss.get(f"{k}_fault")
    inp = m.inputs(clicks, fault).copy(running=ss.get(f"{k}_running", True))
    r = simulate(sc, inp, m.target_W)
    live_fail = explain(r, m.target_W) if (r.danger or not inp.running) else []
    failed_slots = [f["slot"] for f in live_fail if f["slot"]]

    st.write("")
    if not is_assembled():
        theme.note(st, "<b>Step 1 · build the system.</b> Follow the gas: in → valve → heater → turbine → "
                       "shaft → fuel pump → engine. Once it's assembled the turbine starts up and the controls appear.")
        diagram(r, m.target_W, clicks["pressure"] / max(pmax, 1), key=k)
        st.stop()
    diagram(r, m.target_W, clicks["pressure"] / max(pmax, 1), key=k, failed=failed_slots)
    readouts(r, m.target_W)
    failure_report(live_fail, "LIVE FAULT · WHAT FAILED")

    st.write("")
    q_log = sc.Q_nom / LOGS_NOMINAL
    big = q_log * LOGS_MAX >= 1e6
    console(ck, clicks, [
        {"id": "pressure", "label": "Pressure valve", "sub": "inlet pressure P1", "locked": "pressure" not in m.controls,
         "min": 0, "max": pmax, "lo": lo / 1e5, "step": step / 1e5, "unit": "bar", "dec": 1},
        {"id": "flow", "label": "Flow valve", "locked": "flow" not in m.controls,
         "sub": "mass flow rate ṁ" + (f" · max {m.flow_cap:.1f} kg/s" if m.flow_cap else ""),
         "min": 0, "max": fmax, "lo": 0.0, "step": sc.mdot / FLOW_STEPS, "unit": "kg/s",
         "dec": 3 if sc.mdot < 1 else 2},
    ], {"locked": "fire" not in m.controls, "max": LOGS_MAX, "nominal": LOGS_NOMINAL,
        "q_log": q_log / (1e6 if big else 1e3), "q_unit": "MW" if big else "kW", "q_dec": 2 if big else 1,
        "sub": "T1 = Ts + Q̇ / (ṁ·cp)"}, lambda: None)

    diag = None
    if m.fault:
        st.write("")
        diag = st.selectbox("Your diagnosis", list(FAULTS.keys()), index=None, key=f"{k}_diag",
                            format_func=lambda f: FAULTS[f], placeholder="What's wrong with the turbine?")

    st.write("")
    b = st.columns([1.2, 1, 1, 1, 0.8])
    with b[0]:
        start_stop(k)
    if b[1].button("Test fire", type="primary", key=f"{k}_test", width="stretch"):
        ev = evaluate(m, r, diag, fault)
        ev["report"] = explain(r, m.target_W, m.flow_cap, diag, fault, m.fault)
        ss[f"{k}_eval"] = ev
        ss.pop(f"{k}_launch", None)
    if b[2].button("Launch", key=f"{k}_go", width="stretch"):
        ss[f"{k}_launch"] = True
    if b[3].button("Reset", key=f"{k}_rs", width="stretch"):
        ss[f"{k}_reset"] = True
        ss[f"{k}_rev"] = ss.get(f"{k}_rev", 0) + 1
        st.rerun()

    ev = ss.get(f"{k}_eval")
    if ev:
        if ev["passed"]:
            theme.pill(st, "success", f"MISSION COMPLETE  {theme.stars(ev['stars'])}  ·  SCORE {ev['score']['Total']:.0f}")
            theme.note(st, f"{m.lesson}<br>Launch for the third star.")
        else:
            theme.pill(st, "danger", f"MISSION FAILED  ·  SCORE {ev['score']['Total']:.0f}")
            failure_report(ev.get("report") or [dict(part="MISSION", slot=None, what=x, why="", fix="")
                                                for x in ev["reasons"]], "FAILURE REPORT · TEST FIRE")
        ss.best[k] = max(ss.best.get(k, 0), ev["stars"])

    st.write("")
    st.markdown("#### Graphs")
    details(r, k, m.target_W)

    with st.expander("Hint"):
        st.write(m.hint)

    if ss.get(f"{k}_launch"):
        st.write("")
        theme.header(st, "Launch", sc.vehicle.upper())
        fr = launch(r, m.launch_goal(), k)
        ev2 = evaluate(m, r, diag, fault)
        if fr and ev2["passed"] and ev2["stars"] == 2 and fr.goal_met:
            ss.best[k] = 3
            theme.pill(st, "success", "★★★  MISSION MASTERED")


# ============================================================================ PLAYGROUND
SLIDERS = {
    # key: (label, lo, hi, step, to_display, from_display, fmt)
    "P1": ("Inlet pressure P1 (bar)", 2.0, 150.0, 0.5, lambda v: v / 1e5, lambda d: d * 1e5, "%.1f"),
    "T1": ("Inlet temperature T1 (K)", 350.0, 1500.0, 5.0, lambda v: v, lambda d: d, "%.0f"),
    "P2": ("Outlet pressure P2 (bar)", 0.5, 40.0, 0.1, lambda v: v / 1e5, lambda d: d * 1e5, "%.2f"),
    "mdot": ("Mass flow rate ṁ (kg/s)", 0.0, 1.0, 0.001, lambda v: v, lambda d: d, "%.3f"),
    "Q_loss": ("Heat transfer rate, casing loss Q̇ (kW)", 0.0, 1.0, 0.5, lambda v: v / 1e3, lambda d: d * 1e3, "%.1f"),
    "eta": ("Turbine efficiency η", 0.30, 1.00, 0.01, lambda v: v, lambda d: d, "%.2f"),
}


def _pg_load(sc):
    nom = nominal_inputs(sc)
    for key, (_, *_r, to_d, _f, _fmt) in SLIDERS.items():
        ss[f"pg_{key}"] = float(to_d(getattr(nom, key)))
    ss.pg_gas = sc.gas_key
    ss.pg_ke = True
    ss.pg_loaded = sc.key


def page_playground():
    theme.header(st, "Playground", "THE TURBINE",
                 "Set the inlet state, outlet pressure, mass flow, heat loss and efficiency. Everything updates live.")
    c = st.columns([1, 1, 1])
    skey = c[0].selectbox("Rocket", list(SCENARIOS.keys()), format_func=lambda s: SCENARIOS[s].name, key="pg_sc")
    sc = SCENARIOS[skey]
    if ss.get("pg_loaded") != skey:
        _pg_load(sc)
    gas = c[1].selectbox("Working gas", list(GASES.keys()), key="pg_gas", format_func=lambda g: GASES[g].name)
    c[2].write("")
    c[2].button("Reset to nominal", on_click=_pg_load, args=(sc,), width="stretch")

    bounds = dict(SLIDERS)
    bounds["mdot"] = (*SLIDERS["mdot"][:1], 0.0, round(3 * sc.mdot, 3), sc.mdot / 200, *SLIDERS["mdot"][4:])
    qmax = max(5.0, round(0.4 * sc.W_req / 1e3))
    bounds["Q_loss"] = (*SLIDERS["Q_loss"][:1], 0.0, float(qmax), qmax / 200, *SLIDERS["Q_loss"][4:])

    if not is_assembled():
        theme.note(st, "<b>Build the system first.</b> Drag the parts from the bin into the empty slots.")
        diagram(simulate(sc, nominal_inputs(sc)), sc.W_req, key="pg")
        st.stop()
    dslot = st.container()
    st.write("")
    gslot = st.container()
    st.write("")
    left, right = st.columns([1, 1.1], gap="large")
    vals = {}
    with left:
        for key, (lab, lo, hi, stp, _t, from_d, fmt) in bounds.items():
            vals[key] = from_d(st.slider(lab, float(lo), float(hi), step=float(stp), key=f"pg_{key}", format=fmt))
        with st.expander("Advanced · kinetic energy"):
            ke = st.toggle("Include inlet/exit kinetic energy (duct areas sized at nominal)", key="pg_ke")
    inp = nominal_inputs(sc).copy(gas_key=gas, A1=sc.A1 if ke else 0.0, A2=sc.A2 if ke else 0.0, **vals)
    inp = inp.copy(running=ss.get("pg_running", True))
    r = simulate(sc, inp, sc.W_req)
    live_fail = explain(r, sc.W_req) if (r.danger or not inp.running) else []
    with dslot:
        diagram(r, sc.W_req, (inp.P1 / 1e5 - 2) / 148, key="pg", failed=[f["slot"] for f in live_fail if f["slot"]])
        readouts(r, sc.W_req)
        failure_report(live_fail, "LIVE FAULT · WHAT FAILED")
    with gslot:
        g = st.columns([4, 1])
        with g[1]:
            start_stop("pg")
        with g[0]:
            st.markdown("#### Graphs")
        details(r, "pg", sc.W_req)
    with right:
        need = required_mdot(sc, inp, sc.W_req)
        theme.note(st, f"Pump needs <b>{kw(sc.W_req)}</b> for 100 % fuel. At this T1, P1 and P2 that takes "
                       f"<b>ṁ = {need:.4g} kg/s</b>. Heat the fire must add: <b>{kw(r.Q_fire)}</b>.")

        st.markdown("#### Sweep a variable")
        _sweep(sc, inp)

    st.write("")
    b = st.columns([1, 1, 2])
    name = b[2].text_input("Case name", value=f"Run {len(ss.cases) + 1}", label_visibility="collapsed")
    if b[1].button("Save to compare", width="stretch"):
        ss.cases.append((name, skey, inp))
        st.toast(f"Saved {name}")
    if b[0].button("Launch", type="primary", width="stretch"):
        ss.pg_launch = True
    if ss.get("pg_launch"):
        goal = game_goal(sc, simulate(sc, nominal_inputs(sc)))
        launch(r, goal, "pg")


SWEEP_OUT = {"Shaft work Ẇ (kW)": lambda r: r.W / 1e3, "Exit temperature T2 (K)": lambda r: r.turbine.T_out,
             "Specific work w (kJ/kg)": lambda r: r.specific_work / 1e3, "Fuel delivered (%)": lambda r: r.x * 100}


def _sweep(sc, inp):
    c = st.columns(3)
    by_label = {v[0]: k for k, v in SLIDERS.items()}
    var = by_label[c[0].selectbox("Vary", list(by_label), key="sw_var")]
    out = c[1].selectbox("Plot", list(SWEEP_OUT.keys()), key="sw_out")
    fam_lab = c[2].selectbox("Family of curves", ["none"] + [l for l, k in by_label.items() if k != var], key="sw_fam")
    fam = "none" if fam_lab == "none" else by_label[fam_lab]
    lab, lo, hi, _s, to_d, from_d, _f = SLIDERS[var]
    if var == "mdot":
        lo, hi = 0.05 * sc.mdot, 3 * sc.mdot
    if var == "Q_loss":
        lo, hi = 0.0, 0.4 * sc.W_req / 1e3
    import numpy as np
    xs = np.linspace(lo, hi, 60)
    cur = to_d(getattr(inp, var))
    fams = [None]
    if fam != "none":
        base = getattr(inp, fam)
        fams = [base * f for f in (0.8, 1.0, 1.2)]
    series = {}
    for fv in fams:
        name = "current" if fv is None else f"{SLIDERS[fam][0].split(' (')[0]} = {SLIDERS[fam][4](fv):.3g}"
        ys = []
        for x in xs:
            kw_ = {var: from_d(x)}
            if fv is not None:
                kw_[fam] = fv
            ys.append(SWEEP_OUT[out](simulate(sc, inp.copy(**kw_))))
        series[name] = ys
    hl = sc.W_req / 1e3 if out.startswith("Shaft") else None
    st.plotly_chart(plots.sweep_fig(xs, series, lab, out, f"{out} vs {lab}", vline=cur, hline=hl),
                    width="stretch", theme=None)
    st.download_button("Download CSV", pd.DataFrame({lab: xs, **series}).to_csv(index=False), file_name="sweep.csv")


# ============================================================================ COMPARE
def _row(name, skey, inp):
    r = simulate(SCENARIOS[skey], inp)
    return {"Case": name, "P1 (bar)": inp.P1 / 1e5, "T1 (K)": r.T1, "P2 (bar)": inp.P2 / 1e5, "ṁ (kg/s)": inp.mdot,
            "Q̇ loss (kW)": inp.Q_loss / 1e3, "η": inp.eta, "T2 (K)": r.turbine.T_out, "Ẇ (kW)": r.W / 1e3,
            "w (kJ/kg)": r.specific_work / 1e3, "Fuel (%)": r.x * 100,
            "Status": r.status}


def _demo():
    sc = SCENARIOS["booster"]
    n = nominal_inputs(sc)
    ss.cases += [("Nominal", "booster", n), ("Hotter inlet", "booster", n.copy(T1=1000.0)),
                 ("Higher pressure", "booster", n.copy(P1=80e5)), ("Worn blades", "booster", n.copy(eta=0.45)),
                 ("Heat leak", "booster", n.copy(Q_loss=300e3))]


def page_compare():
    theme.header(st, "Compare", "SIDE BY SIDE", "Save runs from the Playground, or load examples.")
    b = st.columns([1, 1, 3])
    b[0].button("Load examples", on_click=_demo, width="stretch")
    if b[1].button("Clear", width="stretch"):
        ss.cases = []
    if len(ss.cases) < 2:
        theme.note(st, "Save at least two runs to compare.")
        return
    df = pd.DataFrame([_row(*c) for c in ss.cases])
    st.dataframe(df.style.format(precision=2), hide_index=True, width="stretch")
    num = [c for c in df.columns if c not in ("Case", "Status")]
    st.markdown("<div class='kicker' style='letter-spacing:.2em'>▸ Click to choose what to chart</div>", unsafe_allow_html=True)
    pick = st.pills("Chart", num, selection_mode="multi", default=["Ẇ (kW)", "T2 (K)", "w (kJ/kg)"],
                    label_visibility="collapsed") or []
    if pick:
        st.plotly_chart(plots.compare_fig(df, pick), width="stretch", theme=None)


# ============================================================================ THEORY
def page_theory():
    theme.header(st, "Theory", "HOW THE TURBINE IS SOLVED",
                 "Project category: SSSF systems, Option 1 · individual device (gas turbine). The heater sets the "
                 "inlet temperature and the fuel pump is the turbine's load; neither is the device being studied.")
    st.markdown("**Mass** (one inlet, one exit, steady):")
    st.latex(r"\dot m_1=\dot m_2=\dot m,\qquad V=\frac{\dot m\,RT}{P\,A}")
    st.markdown("**Energy** (SSSF first law):")
    st.latex(r"\dot W=\dot m\Big[(h_1-h_2)+\frac{V_1^2-V_2^2}{2}+g(z_1-z_2)\Big]-\dot Q_{loss},\qquad h_1-h_2=c_p(T_1-T_2)")
    st.markdown("**Efficiency**: the ideal exit follows a reversible adiabatic expansion, Pv^k = const (ideal gas):")
    st.latex(r"T_{2s}=T_1\Big(\frac{P_2}{P_1}\Big)^{\frac{k-1}{k}},\qquad \eta=\frac{T_1-T_2}{T_1-T_{2s}}")
    st.markdown("**The fire** (heater before the turbine):")
    st.latex(r"\dot Q=\dot m\,c_p\,(T_1-T_s)\;\Rightarrow\;T_1=T_s+\frac{\dot Q}{\dot m\,c_p}")
    st.markdown("**The load**: the shaft passes 90 % of the turbine work to the fuel pump, and the pump work sets the fuel flow:")
    st.latex(r"\dot W_{pump}=\eta_{mech}\,\dot W_{turbine},\qquad \dot W_{pump}=\frac{\dot m_{fuel}\,v\,\Delta P}{\eta_{pump}}\;\Rightarrow\;\frac{\dot m_{fuel}}{\dot m_{fuel,nom}}=\frac{\dot W}{\dot W_{req}}")
    st.markdown("""
**Assumptions**
- Steady state, steady flow: no storage of mass or energy in the turbine.
- Ideal gas with constant cp and k. The error versus variable cp is about 2 % at 900 K (see report).
- No elevation change across the turbine. KE is included when duct areas are given.
- Heat loss goes to surroundings at T0 = 298 K. The fire is modeled as heat addition (air-standard style).
- The pump is the turbine's load, not a modeled device.
""")
    st.markdown("#### Launch sequence (time-dependent, around the steady turbine)")
    st.markdown("**Propellant load**: the mixture ratio sets the specific impulse. Outside a window the engine will not light "
                "(fuel-rich) or burns through (oxidizer-rich).")
    st.latex(r"O/F=\frac{m_{ox}}{m_{fuel}},\qquad I_{sp}=I_{sp,opt}\Big[1-c\Big(\frac{O/F}{(O/F)_{opt}}-1\Big)^2\Big]")
    st.markdown("**Pressurant bottle** (rigid tank filling, unsteady, ideal gas helium):")
    st.latex(r"\frac{dm}{dt}=\dot m_{in},\qquad \frac{d(mu)}{dt}=\dot m_{in}h_{in}+\dot Q_{wall}\;\Rightarrow\;"
             r"\frac{dT}{dt}=\frac{\dot m_{in}(c_pT_{in}-c_vT)+hA(T_{wall}-T)}{m\,c_v},\qquad P=\frac{mRT}{V}")
    st.markdown("A fast fill is nearly adiabatic and heats the gas toward k·T_in; the walls then cool it and the pressure drops. "
                "In flight the helium keeps the tanks at the regulator pressure until it runs out; below the pump inlet limit "
                "the pump cavitates.")
    st.markdown("**Turbine spin-up** (rotor inertia, turbine solved as SSSF at each instant):")
    st.latex(r"I\,\omega\frac{d\omega}{dt}=\eta_{mech}\dot W_{turbine}(t)-\tau_{pump}\,\omega,\qquad "
             r"\dot W_{turbine}(t)=\dot W_{ss}\big(1-e^{-t/\tau_{gg}}\big)\;\Rightarrow\;\frac{\omega_{ss}}{\omega_{nom}}=\frac{\dot W}{\dot W_{req}}")
    st.markdown("**Flight** (2-D around a round Earth, RK4): thrust along the pitch angle you steer, gravity μ/r², drag "
                "½ρV²C_dA, and I_sp blending from sea level to vacuum with ambient pressure.")
    st.latex(r"\dot m=x\,\theta\,n\,\dot m_{nom},\quad F=\dot m\,I_{sp}\,g_0,\quad "
             r"m\frac{d\vec V}{dt}=F\hat e_\theta-\frac{\mu m}{r^2}\hat r-\tfrac12\rho V^2C_dA\,\hat V")


# ============================================================================ NAV
with st.sidebar:
    st.markdown("<div class='kicker' style='letter-spacing:.3em'>AME 310</div>"
                "<div style=\"font-family:Orbitron;font-weight:900;font-size:20px;letter-spacing:.14em;margin:8px 0 20px\">"
                "TURBINE<br>COMMAND</div>", unsafe_allow_html=True)
    st.markdown("<a href='./' target='_self' style='display:block;text-align:center;padding:9px 12px;border:1px solid #fff;"
                "border-radius:999px;color:#000;background:#fff;text-decoration:none;font-size:12px;letter-spacing:.14em;"
                "margin-bottom:14px'>◀ BACK TO THE 3D GAME</a>", unsafe_allow_html=True)
    st.radio("nav", PAGES, key="page", label_visibility="collapsed")
    st.write("")
    if ss.get("assembled") and st.button("Rebuild system", width="stretch"):
        ss.assembled = False
        ss.build_rev = ss.get("build_rev", 0) + 1
        st.rerun()

{"HOME": page_home, "ENGINE ROOM 3D": page_engine_room, "MISSIONS": page_missions, "PLAYGROUND": page_playground,
 "COMPARE": page_compare, "THEORY": page_theory}[ss.page]()
