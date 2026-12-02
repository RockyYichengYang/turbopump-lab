"""
TURBOPUMP · VIRTUAL THERMODYNAMICS LAB
AME 310 Final Project · Category 3, Option 2: combination of SSSF devices
(regulator valve + burner + turbine + exhaust valve + shaft + pump driving a rocket engine)

Run locally:   streamlit run app.py

Program structure (thermodynamic model separate from the interface):
    thermo/properties.py      fluid property models (ideal gas, incompressible liquid)
    thermo/components.py      throttling valves and burner (SSSF)
    thermo/turbine.py         turbine SSSF balance with heat loss and kinetic energy
    thermo/pump.py            pump SSSF balance with suction line, KE and PE
    thermo/engine.py          engine system curve, hardware and launch-vehicle data
    thermo/turbopump.py       coupled shaft balance + numerical solution (Brent)
    thermo/flight.py          launch consequence model (RK4 vertical ascent)
    thermo/validation.py      conservation checks and textbook benchmarks
    thermo/investigations.py  parametric studies, Monte-Carlo validation
    thermo/problems.py        exam-practice problem generator
    game/operator.py          valve / burner console mapping, hidden faults
    game/missions.py          missions, scoring, stars
    viz/*                     theme, animated plant diagram, launch animation, charts
    ui/*                      Streamlit control panels and shared dashboard
"""
from __future__ import annotations

import copy

import pandas as pd
import streamlit as st

from thermo.engine import ENGINES
from thermo.properties import GASES, LIQUIDS
from thermo.turbopump import OperatingInputs, simulate, default_inputs, required_drive_flow
from thermo.validation import validate_operating_point, textbook_benchmarks, constant_vs_variable_cp
from thermo.investigations import INVESTIGATIONS, SWEEPABLE, OUTPUTS, custom_sweep, monte_carlo_validation
from thermo.problems import GENERATORS, make_problem, check
from game.missions import MISSIONS, MISSION_BY_KEY, evaluate_mission, score_result
from game.operator import (VALVES, FAULTS, FAULT_CHOICES, ValveState, ranges, valves_to_inputs,
                           inputs_to_valves, random_fault)
from ui.controls import (ENG, load_valves, operator_panel, load_engineer, engineer_panel, eng_bounds,
                         render_gas_select, run_buttons)
from ui.dashboard import render_live, render_diagram, render_launch, summary_row, state_table, device_ledger
from viz import plots, theme
from viz.schematics import SCHEMATICS

st.set_page_config(page_title="TURBOPUMP // VIRTUAL LAB", page_icon="◆", layout="wide")
theme.inject(st)

PAGES = ["00 · MAIN MENU", "01 · MISSIONS", "02 · FREE PLAY", "03 · COMPARISON", "04 · INVESTIGATIONS",
         "05 · EXAM PRACTICE", "06 · VALIDATION", "07 · THEORY"]

ss = st.session_state
ss.setdefault("page", PAGES[0])
ss.setdefault("progress", {})      # mission key -> {"passed", "score", "stars"}
ss.setdefault("cases", [])
ss.setdefault("exam", {"attempted": 0, "correct": 0})


def goto(page: str):
    ss.page = page


def total_stars() -> int:
    return sum(v.get("stars", 0) for v in ss.progress.values())


# ===========================================================================
# 00 MAIN MENU
# ===========================================================================
def page_home():
    st.markdown(f"""
    <div class="hud-hero">
      <span class="hud-corner hc-tl"></span><span class="hud-corner hc-tr"></span>
      <span class="hud-corner hc-bl"></span><span class="hud-corner hc-br"></span>
      <div class="hud-kicker">AME 310 // VIRTUAL THERMODYNAMICS LAB // SSSF SYSTEMS</div>
      <div class="hud-title">TURBOPUMP<br>COMMAND</div>
      <div class="hud-sub">Run the machine that feeds a rocket engine. Five steady-flow devices share one drive-gas line:
      <b>regulator valve → burner → turbine → exhaust valve</b>, and a shaft spins the <b>propellant pump</b>.
      Turn the valves, size the burner and balance the shaft. Then launch and watch what your thermodynamics does to
      the rocket.</div>
      <div style="margin-top:18px">
        <span class="chip">MISSIONS {sum(1 for v in ss.progress.values() if v.get('passed'))}/{len(MISSIONS)}</span>
        <span class="chip">STARS {total_stars()}/{3*len(MISSIONS)}</span>
        <span class="chip">EXAM {ss.exam['correct']}/{ss.exam['attempted']}</span>
        <span class="chip">SAVED CASES {len(ss.cases)}</span>
      </div>
    </div>""", unsafe_allow_html=True)
    st.write("")
    cards = [
        ("01", "MISSIONS", "Seven missions flown from the valve console: first light, throttling, efficiency, hydrogen "
                           "cavitation, a worn turbine, a thrust uprate, and a hidden-fault hunt.", PAGES[1]),
        ("02", "FREE PLAY", "Operator console or full engineer console: set every pressure, temperature, mass flow, "
                            "heat rate, area and efficiency. Launch any time.", PAGES[2]),
        ("03", "COMPARISON", "Save operating cases and compare pressures, temperatures, work, heat, efficiency and "
                             "flight results.", PAGES[3]),
        ("04", "INVESTIGATIONS", "Eight guided parametric studies plus custom sweeps with families of curves.", PAGES[4]),
        ("05", "EXAM PRACTICE", "Randomized SSSF problems in midterm style: turbines, couplings, pumps, nozzles, "
                                "heat exchangers, valves and mixing chambers.", PAGES[5]),
        ("06", "VALIDATION", "Mass, energy and entropy balances on every device, solver checks and textbook "
                             "benchmarks.", PAGES[6]),
    ]
    for row in (cards[:3], cards[3:]):
        cols = st.columns(3)
        for col, (num, title, text, target) in zip(cols, row):
            with col:
                st.markdown(f"<div class='hud-card'><div class='num'>{num}</div><h4>{title}</h4><p>{text}</p></div>",
                            unsafe_allow_html=True)
                st.button(f"OPEN {title}", key=f"go_{num}", on_click=goto, args=(target,), width="stretch")
    st.write("")
    c1, c2 = st.columns([1.25, 1])
    with c1:
        theme.head(st, "//", "HOW IT WORKS")
        st.markdown(
            "1. **Valve A** meters drive-gas mass flow ṁ_t; **Valve B** throttles the supply to turbine inlet pressure P1.\n"
            "2. The **burner** adds heat: $\\dot Q = \\dot m_t c_p (T_1 - T_s)$, so the burner dial sets turbine inlet temperature.\n"
            "3. The **turbine** expands the gas to P2 (set by **Valve C**): "
            "$\\dot W_t = \\dot m_t[(h_1-h_2) + \\tfrac{V_1^2-V_2^2}{2}] - \\dot Q_{loss}$.\n"
            "4. The **shaft** passes $\\eta_m \\dot W_t$ to the **pump**: "
            "$\\dot W_p = \\dot m_p[v(P_4-P_3) + \\Delta KE + g\\Delta z]/\\eta_p$.\n"
            "5. The engine needs more discharge pressure at higher flow, so delivered flow is set where pump demand = "
            "turbine supply. Too little power starves the engine; too much over-speeds the pump.")
    with c2:
        theme.head(st, "//", "MISSION LOG")
        rows = []
        for m in MISSIONS:
            ev = ss.progress.get(m.key, {})
            rows.append({"Mission": f"{m.code} {m.title}", "Stars": theme.stars(ev.get("stars", 0)),
                         "Best": f"{ev['score']['Total']:.0f}" if ev else "—"})
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


# ===========================================================================
# 01 MISSIONS
# ===========================================================================
def page_missions():
    theme.head(st, "01", "MISSIONS", "Fly each mission from the operator console. Pressures are valves; temperature is the burner.")
    labels = [f"{m.code} · {m.title}" for m in MISSIONS]
    strip = "  ".join(f"{m.code} {theme.stars(ss.progress.get(m.key, {}).get('stars', 0))}" for m in MISSIONS)
    st.markdown(f"<div class='readout' style='margin:0 0 6px 0'>{strip}</div>", unsafe_allow_html=True)
    label = st.selectbox("Select mission", labels, key="mission_sel")
    m = MISSIONS[labels.index(label)]
    mk, spec, prefix = m.key, m.spec(), f"ms_{m.key}"

    with st.container(border=True):
        c1, c2 = st.columns([2, 1])
        c1.markdown(f"### {m.code} · {m.title}")
        c1.markdown(f"**BRIEFING** · {m.briefing}")
        c1.markdown(f"**OBJECTIVE** · {m.objective}")
        goal = m.launch_goal()
        gtxt = f"apogee ≥ {goal:,.0f} km" if spec.goal_type == "apogee" else f"burnout velocity ≥ {goal:.2f} km/s"
        c2.markdown(f"<div class='readout' style='margin:0;line-height:1.9'>"
                    f"ENGINE <b>{spec.name}</b><br>VEHICLE <b>{spec.vehicle} · {spec.n_eng} engine(s)</b><br>"
                    f"PROPELLANT <b>{LIQUIDS[spec.liquid_key].name}</b><br>"
                    f"TARGET <b>{m.target_frac*100:.0f} % ± {m.tolerance*100:.1f} %</b><br>"
                    f"BLADE LIMIT <b>{spec.T_turb_max:.0f} K</b><br>★★★ LAUNCH GOAL <b>{gtxt}</b></div>",
                    unsafe_allow_html=True)

    diag = st.container()
    left, right = st.columns([1.1, 2.2], gap="large")
    with left:
        st.markdown("#### CONSOLE")
        running, reset = run_buttons(prefix)
        if reset or f"{prefix}_init" not in ss:
            load_valves(prefix, m.initial_valves())
            ss[f"{prefix}_init"] = True
            ss[f"{prefix}_running"] = True
            ss[f"{prefix}_fault"] = random_fault() if m.anomaly else None
            for k in ("fb", "launch"):
                ss.pop(f"{prefix}_{k}", None)
            running = True
        cap = m.supply_max_kgs / ranges(spec).mdot_max if m.supply_max_kgs else None
        vs = operator_panel(prefix, spec, m.controls, m.initial_valves(), supply_cap=cap)
        fault = ss.get(f"{prefix}_fault")
        inp = m.build_inputs(vs, fault)
        inp.running = running
        r = simulate(spec, inp)

        diagnosis = None
        if m.anomaly:
            st.markdown("#### DIAGNOSIS")
            diagnosis = st.radio("What is wrong with the machine?", FAULT_CHOICES, key=f"{prefix}_diag",
                                 format_func=lambda k: FAULTS[k], index=None)
        if st.button("▶ TEST FIRE · EVALUATE", type="primary", width="stretch", key=f"{prefix}_eval"):
            ev = evaluate_mission(m, r, diagnosis, fault)
            ss[f"{prefix}_fb"] = ev
            _record(mk, ev)
        if st.button("🚀 LAUNCH VEHICLE", width="stretch", key=f"{prefix}_launchbtn"):
            ss[f"{prefix}_launch"] = True
        with st.expander("HINTS"):
            for h in m.hints:
                st.markdown(f"- {h}")
        with st.expander("SCORING"):
            st.markdown("Scores use engineering criteria only:\n"
                        "- **Target accuracy (40)**: delivered vs required flow\n"
                        "- **Safety margin (20)**: smallest margin to any limit (full at ≥ 10 %)\n"
                        "- **Drive-gas economy (25)**: % of propellant burned to drive the turbine\n"
                        "- **Second-law efficiency (15)**: hydraulic power ÷ drive-gas exergy\n\n"
                        "A limit violation multiplies the score by 0.25.\n\n"
                        "★ pass · ★★ pass with score ≥ 70 · ★★★ also hit the launch goal")

    with right:
        fb = ss.get(f"{prefix}_fb")
        if fb:
            _mission_feedback(m, fb)
        render_live(r, key=prefix, valves=vs, active=m.controls, diagram=False)
    with diag:
        render_diagram(r, vs, m.controls)

    if ss.get(f"{prefix}_launch"):
        theme.head(st, "▲", "LAUNCH SEQUENCE", "Flight uses the turbopump operating point shown above for every engine on the vehicle.")
        fr = render_launch(r, key=prefix, goal_value=m.launch_goal())
        ev = evaluate_mission(m, r, diagnosis, fault)
        if ev["passed"] and ev["stars"] == 2 and fr.goal_met:
            ev["stars"] = 3
        if ev["passed"]:
            _record(mk, ev)
        if fr.goal_met and ev["passed"] and ev["stars"] == 3:
            theme.alert(st, "success", "★★★ MISSION MASTERED", "Clean operating point, high score and launch goal achieved.")
        elif fr.goal_met and not ev["passed"]:
            theme.alert(st, "caution", "LAUNCH GOAL MET", "The flight worked but the mission objective is not satisfied "
                        "yet. Test fire to see why.")


def _record(mk, ev):
    best = ss.progress.get(mk)
    if (best is None or ev["stars"] > best["stars"]
            or (ev["stars"] == best["stars"] and ev["score"]["Total"] > best["score"]["Total"])):
        ss.progress[mk] = {k: ev[k] for k in ("passed", "score", "stars")}


def _mission_feedback(m, fb):
    sc = fb["score"]
    if fb["passed"]:
        theme.alert(st, "success", f"MISSION COMPLETE · {theme.stars(fb['stars'])}",
                    f"Score {sc['Total']:.0f}/100 (grade {sc['Grade']}). Launch to try for the third star.")
        st.markdown(f"<div class='readout' style='margin:4px 0 10px 0'>DEBRIEF · {m.lesson}</div>", unsafe_allow_html=True)
    else:
        theme.alert(st, "danger", "MISSION FAILED", f"Score {sc['Total']:.0f}/100")
        for rsn in fb["reasons"]:
            theme.alert(st, "caution", "REASON", rsn)
    maxes = {"Target accuracy": 40, "Safety margin": 20, "Drive-gas economy": 25, "Second-law efficiency": 15}
    cols = st.columns(4)
    for c, (k, mx) in zip(cols, maxes.items()):
        c.metric(k, f"{sc[k]:.1f} / {mx}", border=True)


# ===========================================================================
# 02 FREE PLAY
# ===========================================================================
def _fp_base(spec, gas_key):
    return default_inputs(spec).copy(gas_key=gas_key)


def _fp_automatch():
    spec = ENGINES[ss.fp_engine]
    cur = ss.get("fp_current_inp")
    if cur is None:
        return
    T1 = ss.get("fp_T1", cur.T_t_in)
    m = required_drive_flow(spec, cur.copy(running=True, temp_mode="direct", T_t_in=T1))
    if m != m:
        ss["fp_msg"] = "No drive-gas flow can meet the target with these settings."
        return
    Q = m * GASES[cur.gas_key].cp * (T1 - cur.T_supply)
    rg = ranges(spec)
    if ss.get("fp_mode", "").startswith("OPERATOR"):
        ss["fp_v_supply"] = float(min(100.0, round(m / rg.mdot_max * 100, 1)))
        ss["fp_v_burner"] = float(min(100.0, max(0.0, round(Q / rg.Q_max * 100, 1))))
    else:
        lo, hi, _ = eng_bounds("mdot_t", spec)
        ss["fp_e_mdot_t"] = float(min(max(m, lo), hi))
        if cur.temp_mode == "burner":
            lo, hi, _ = eng_bounds("burner_Q", spec)
            ss["fp_e_burner_Q"] = float(min(max(Q / 1e6, lo), hi))
    ss["fp_msg"] = f"Drive-gas flow set to {m:.4g} kg/s at T1 = {T1:.0f} K (burner heat scaled to match)."


def page_free_play():
    theme.head(st, "02", "FREE PLAY", "No mission limits. Operator console = valves & burner; engineer console = every physical input.")
    diag = st.container()
    left, right = st.columns([1.1, 2.2], gap="large")
    with left:
        ek = st.selectbox("Engine", list(ENGINES.keys()), key="fp_engine", format_func=lambda k: ENGINES[k].name)
        spec = ENGINES[ek]
        mode = st.radio("Console", ["OPERATOR · valves & burner", "ENGINEER · all physical inputs"],
                        key="fp_mode", horizontal=False)
        running, reset = run_buttons("fp")
        prev = ss.get("fp_current_inp")
        if reset or ss.get("fp_loaded_engine") != ek:
            base0 = default_inputs(spec)
            load_valves("fp", inputs_to_valves(spec, base0))
            load_engineer("fp", base0, spec)
            ss.fp_loaded_engine = ek
            ss.fp_last_mode = mode
            ss.fp_target = 100.0
            prev = None
        elif ss.get("fp_last_mode") != mode and prev is not None:
            if mode.startswith("ENGINEER"):
                load_engineer("fp", prev, spec)
            else:
                load_valves("fp", inputs_to_valves(spec, prev))
            ss.fp_last_mode = mode
        gas_key = render_gas_select("fp", spec.gas_key)
        ss.setdefault("fp_target", 100.0)
        target = st.slider("Required propellant flow (% nominal)", 40.0, 120.0, step=1.0, key="fp_target")
        st.button("◎ AUTO-MATCH DRIVE-GAS FLOW", on_click=_fp_automatch, width="stretch",
                  help="Inverse problem: finds the drive-gas mass flow that exactly meets the target.")
        if ss.get("fp_msg"):
            st.caption(ss.pop("fp_msg"))
        base = _fp_base(spec, gas_key)
        if mode.startswith("OPERATOR"):
            vs = operator_panel("fp", spec, list(VALVES.keys()), inputs_to_valves(spec, base))
            inp = valves_to_inputs(spec, vs, base)
        else:
            inp = engineer_panel("fp", spec, base)
            vs = inputs_to_valves(spec, inp)
        inp = inp.copy(gas_key=gas_key, target_frac=target / 100, running=running)
        r = simulate(spec, inp)
        ss.fp_current_inp = inp
        ss.fp_T1 = r.inputs.T_t_in
        ss.fp_current = (ek, copy.deepcopy(inp))

        st.markdown("#### SAVE CASE")
        name = st.text_input("Case name", value=f"Case {len(ss.cases) + 1}", key="fp_case_name")
        if st.button("◆ SAVE FOR COMPARISON", width="stretch"):
            ss.cases.append({"name": name, "engine": ek, "inputs": copy.deepcopy(inp)})
            st.toast(f"Saved '{name}'.")

    with right:
        ref = simulate(spec, default_inputs(spec, target_frac=inp.target_frac)).drive_gas_fraction
        sc = score_result(r, inp.target_frac, 0.03, ref)
        cols = st.columns(5)
        cols[0].metric("Score", f"{sc['Total']:.0f}", f"grade {sc['Grade']}", delta_color="off", border=True,
                       help="Engineering score out of 100")
        cols[1].metric("Target", f"{sc['Target accuracy']:.0f}/40", border=True, help="Target accuracy")
        cols[2].metric("Safety", f"{sc['Safety margin']:.0f}/20", border=True, help="Smallest limit margin")
        cols[3].metric("Economy", f"{sc['Drive-gas economy']:.0f}/25", border=True, help="Drive-gas economy")
        cols[4].metric("2nd law", f"{sc['Second-law efficiency']:.0f}/15", border=True, help="Second-law efficiency")
        render_live(r, key="fp", diagram=False)
        if st.button("🚀 LAUNCH VEHICLE", key="fp_launchbtn", type="primary"):
            ss.fp_launch = True
    with diag:
        render_diagram(r, vs, list(VALVES.keys()) if mode.startswith("OPERATOR") else [])
    if ss.get("fp_launch"):
        theme.head(st, "▲", "LAUNCH SEQUENCE")
        render_launch(r, key="fp")


# ===========================================================================
# 03 COMPARISON
# ===========================================================================
def _demo_cases():
    b = ENGINES["booster"]
    nominal = default_inputs(b)
    hot = nominal.copy(T_t_in=1020.0); hot = hot.copy(mdot_t=required_drive_flow(b, hot))
    hipr = nominal.copy(P_t_in=110e5, P_t_out=1.0e5); hipr = hipr.copy(mdot_t=required_drive_flow(b, hipr))
    worn = nominal.copy(eta_t=0.48, P_t_out=9e5)
    leak = nominal.copy(turb_Q_loss=500e3, A_t_out=nominal.A_t_out * 0.45)
    ss.cases.extend([
        {"name": "Nominal", "engine": "booster", "inputs": nominal},
        {"name": "Hot turbine 1020 K", "engine": "booster", "inputs": hot},
        {"name": "High PR 110:1", "engine": "booster", "inputs": hipr},
        {"name": "Worn + blocked exhaust", "engine": "booster", "inputs": worn},
        {"name": "Heat leak + small duct", "engine": "booster", "inputs": leak},
    ])


def page_comparison():
    theme.head(st, "03", "COMPARISON", "Compare two or more operating cases side by side.")
    c1, c2, _ = st.columns([1, 1, 3])
    c1.button("＋ LOAD DEMO CASES", on_click=_demo_cases, width="stretch")
    if c2.button("✕ CLEAR ALL", width="stretch"):
        ss.cases = []
    if len(ss.cases) < 2:
        theme.alert(st, "info", "NEED 2+ CASES", "Save cases in Free Play (◆ SAVE FOR COMPARISON) or load the demo cases.")
        return
    names = [f"{i+1}. {c['name']}" for i, c in enumerate(ss.cases)]
    sel = st.multiselect("Cases to compare", names, default=names[: min(4, len(names))])
    if len(sel) < 2:
        theme.alert(st, "caution", "SELECT 2+", "Select at least two cases.")
        return
    results = []
    for s in sel:
        c = ss.cases[names.index(s)]
        results.append((c["name"], simulate(ENGINES[c["engine"]], c["inputs"])))
    df = pd.DataFrame([summary_row(n, r) for n, r in results])
    st.markdown("#### SIDE BY SIDE")
    st.dataframe(df.set_index("Case").T.astype(str), width="stretch")
    st.markdown("#### DIFFERENCE VS FIRST CASE")
    num = df.select_dtypes("number")
    st.dataframe((num - num.iloc[0]).set_index(df["Case"]).T.style.format("{:+.3g}"), width="stretch")
    chosen = st.multiselect("Metrics to chart", list(num.columns),
                            default=["Delivered flow (%)", "Turbine power (MW)", "Drive-gas fraction (%)", "2nd-law eff. (%)"])
    if chosen:
        st.plotly_chart(plots.comparison_bars(df, chosen), width="stretch", theme=None)
    st.plotly_chart(plots.comparison_operating_fig(results), width="stretch", theme=None)
    best_eff = df.loc[df["2nd-law eff. (%)"].idxmax(), "Case"]
    best_dgf = df.loc[df["Drive-gas fraction (%)"].idxmin(), "Case"]
    faults = df[df["Status"].str.startswith("FAULT")]["Case"].tolist()
    theme.alert(st, "info", "READOUT", f"Highest 2nd-law efficiency: {best_eff} · Lowest drive-gas fraction: {best_dgf} · "
                f"Limit violations: {', '.join(faults) if faults else 'none'}")


# ===========================================================================
# 04 INVESTIGATIONS
# ===========================================================================
INTERP = {
    "1": "Required drive-gas flow falls roughly as 1/T1 because w = η·cp·T1·[1 − (P2/P1)^((k−1)/k)] scales with T1. "
         "Higher turbine efficiency shifts every curve down by the same ratio.",
    "2": "Specific work rises steeply at low pressure ratio and flattens at high ratio. Light gases (high R and cp), such "
         "as hydrogen-rich gas and helium, give far more work per kilogram.",
    "3": "Delivered flow grows sub-linearly with drive-gas flow because the required discharge pressure also rises "
         "(x + f·x²). Higher pump efficiency lifts every curve.",
    "4": "Pump power varies between about x² and x³ with throttle setting: 70 % flow needs only ≈ 45–50 % power.",
    "5": "NPSH rises linearly with tank pressure with slope 1/(ρg). Cryogens sit at P_v ≈ 1 bar, so they need "
         "pressurized tanks.",
    "6": "The constant-cp model under-predicts air turbine work by < 1 % below 600 K but 3–6 % at 1200–1500 K.",
    "7": "A small exhaust duct makes V2 = ṁ·v2/A2 large, so exit kinetic energy is wasted (and the duct can choke). "
         "Casing heat loss subtracts directly from shaft power.",
    "8": "At fixed heat, adding drive-gas flow cools the gas (T1 = Ts + Q/(ṁ·cp)), so delivered flow is limited. Heat "
         "and mass flow must rise together, which is the gas-generator mixture-ratio problem.",
}


def page_investigations():
    theme.head(st, "04", "INVESTIGATIONS", "Parametric studies for the report: multiple parameter variations per chart.")
    c1, c2 = st.columns([2, 1])
    ek = c1.selectbox("Engine", list(ENGINES.keys()), format_func=lambda k: ENGINES[k].name, key="inv_engine")
    spec = ENGINES[ek]
    can_use = "fp_current" in ss and ss.fp_current[0] == ek
    use_fp = c2.toggle("Use my Free Play case as base", value=False, disabled=not can_use)
    base = copy.deepcopy(ss.fp_current[1]) if use_fp and can_use else default_inputs(spec)
    base.running = True
    t1, t2 = st.tabs(["Guided investigations", "Custom sweep"])
    with t1:
        name = st.selectbox("Investigation", list(INVESTIGATIONS.keys()))
        xs, series, xl, yl, title = INVESTIGATIONS[name](spec, base)
        st.plotly_chart(plots.sweep_fig(xs, series, xl, yl, title), width="stretch", theme=None)
        theme.alert(st, "info", "INTERPRETATION", INTERP[name[0]])
        st.download_button("⬇ DOWNLOAD CSV", pd.DataFrame({xl: xs, **series}).to_csv(index=False),
                           file_name=f"investigation_{name[0]}.csv")
    with t2:
        c = st.columns(3)
        var = c[0].selectbox("Sweep variable", list(SWEEPABLE.keys()), format_func=lambda k: SWEEPABLE[k][0])
        label, scale, lo_d, hi_d = SWEEPABLE[var]
        if var == "mdot_t":
            nom = required_drive_flow(spec, base)
            lo_d, hi_d = 0.1 * nom, 2.0 * nom
        rng = c[1].slider("Range", float(lo_d), float(hi_d), (float(lo_d), float(hi_d)))
        out = c[2].selectbox("Output", list(OUTPUTS.keys()))
        c = st.columns(2)
        svar = c[0].selectbox("Second parameter (family of curves)", ["(none)"] + [k for k in SWEEPABLE if k != var],
                              format_func=lambda k: k if k == "(none)" else SWEEPABLE[k][0])
        vals = ()
        if svar != "(none)":
            defaults = {"T_t_in": "800, 900, 1000", "P_t_in": "40, 60, 90", "P_t_out": "1, 3, 6", "eta_t": "0.5, 0.6, 0.7",
                        "eta_p": "0.6, 0.7, 0.8", "P_tank": "2, 3.5, 5", "mdot_t": "2, 4, 6", "turb_Q_loss": "0, 100, 300",
                        "h_tank": "0, 10, 20", "dz_pump": "-3, 0, 3"}
            txt = c[1].text_input("Values (comma separated, display units)", value=defaults.get(svar, "1, 2, 3"))
            try:
                vals = tuple(float(v) for v in txt.split(","))
            except ValueError:
                theme.alert(st, "caution", "INPUT", "Could not read the values.")
        xs, series, xl, yl = custom_sweep(spec, base, var, rng[0], rng[1], out,
                                          None if svar == "(none)" else svar, vals)
        st.plotly_chart(plots.sweep_fig(xs, series, xl, yl, f"{yl} vs {xl}", vline=getattr(base, var) / scale),
                        width="stretch", theme=None)
        st.download_button("⬇ DOWNLOAD CSV", pd.DataFrame({xl: xs, **series}).to_csv(index=False), file_name="custom_sweep.csv")


# ===========================================================================
# 05 EXAM PRACTICE
# ===========================================================================
def page_exam():
    theme.head(st, "05", "EXAM PRACTICE",
               "Randomized SSSF problems in AME 310 midterm style, set on turbopump hardware. Answers are checked to ±2 %.")
    c1, c2, c3 = st.columns([2, 1, 1])
    kind = c1.selectbox("Problem type", list(GENERATORS.keys()), key="ex_kind")
    ss.setdefault("ex_seed", 1)
    if c2.button("⟳ NEW PROBLEM", width="stretch"):
        ss.ex_seed += 1
        ss.pop("ex_checked", None)
    c3.metric("Score", f"{ss.exam['correct']} / {ss.exam['attempted']}", border=True)
    p = make_problem(kind, ss.ex_seed)
    with st.container(border=True):
        st.markdown(f"### {p.title}")
        st.markdown(SCHEMATICS.get(p.figure, ""), unsafe_allow_html=True)
        st.markdown(p.statement)
    st.markdown("#### YOUR ANSWERS")
    cols = st.columns(min(len(p.answers), 3))
    answers = []
    for i, (lab, val, unit) in enumerate(p.answers):
        answers.append(cols[i % len(cols)].number_input(f"{lab} ({unit})", value=None, format="%.4f",
                                                        key=f"ex_{kind}_{ss.ex_seed}_{i}", placeholder="enter value"))
    b1, b2 = st.columns(2)
    if b1.button("✓ CHECK ANSWERS", type="primary", width="stretch"):
        res = [(a is not None and check(a, v, p.tolerance)) for a, (_, v, _) in zip(answers, p.answers)]
        ss.ex_checked = (kind, ss.ex_seed, res, answers)
        ss.exam["attempted"] += len(res)
        ss.exam["correct"] += sum(res)
    show = b2.toggle("Show worked solution", key=f"ex_sol_{kind}_{ss.ex_seed}")
    chk = ss.get("ex_checked")
    if chk and chk[0] == kind and chk[1] == ss.ex_seed:
        for (lab, val, unit), ok, a in zip(p.answers, chk[2], chk[3]):
            if a is None:
                theme.alert(st, "caution", lab.upper(), "no answer entered")
            elif ok:
                theme.alert(st, "success", lab.upper(), f"{a:.4g} {unit} ✓ correct")
            else:
                theme.alert(st, "danger", lab.upper(), f"{a:.4g} {unit} ✗ ({(a-val)/val*100:+.1f} % off)")
    if show:
        with st.container(border=True):
            st.markdown("#### SOLUTION")
            for line in p.solution:
                st.markdown(line)
            st.markdown("**Answers:** " + " · ".join(f"{lab} = {val:.4g} {unit}" for lab, val, unit in p.answers))


# ===========================================================================
# 06 VALIDATION
# ===========================================================================
def page_validation():
    theme.head(st, "06", "VALIDATION", "Quantitative evidence that every device satisfies mass, energy and entropy balances.")
    if "fp_current" in ss:
        ek, inp = ss.fp_current
        inp = inp.copy(running=True)
        src = "your current Free Play operating point"
    else:
        ek, inp = "booster", default_inputs(ENGINES["booster"])
        src = "the nominal booster point (open Free Play to validate your own)"
    spec = ENGINES[ek]
    r = simulate(spec, inp)
    df = pd.DataFrame(validate_operating_point(r))
    st.markdown(f"#### 1 · OPERATING-POINT CHECKS · {int(df['Pass'].sum())}/{len(df)} PASSED")
    st.caption(f"Evaluated at {src}: {spec.name}, delivered flow {r.x*100:.1f} %.")
    show = df.copy()
    show["Value"] = show["Value"].map(lambda v: f"{v:.3e}")
    show["Tolerance"] = show["Tolerance"].map(lambda v: f"{v:.0e}")
    show["Pass"] = show["Pass"].map(lambda p: "✓" if p else "✗")
    st.dataframe(show, hide_index=True, width="stretch", height=36 * (len(show) + 1) + 3)
    st.markdown("#### 2 · TEXTBOOK & MIDTERM-STYLE BENCHMARKS")
    b = pd.DataFrame(textbook_benchmarks())
    b["Relative error"] = b["Value"].map(lambda v: f"{v:.2e}")
    b["Pass"] = b["Pass"].map(lambda p: "✓" if p else "✗")
    st.dataframe(b[["Check", "Note", "Relative error", "Pass"]], hide_index=True, width="stretch")
    st.markdown("#### 3 · CONSTANT-cp ASSUMPTION (AIR)")
    c = st.columns(3)
    T = c[0].slider("Turbine inlet T (K)", 400, 1500, 1000, 25)
    PR = c[1].slider("Pressure ratio", 2.0, 40.0, 10.0, 0.5)
    eta = c[2].slider("Efficiency", 0.4, 1.0, 0.85, 0.01)
    st.dataframe(pd.DataFrame([constant_vs_variable_cp(T, PR, eta)]).style.format("{:.3f}"), hide_index=True, width="stretch")
    st.markdown("#### 4 · MONTE-CARLO ROBUSTNESS")
    n = st.select_slider("Random operating points", [100, 300, 1000], value=300)
    if st.button("RUN MONTE-CARLO VALIDATION"):
        res = monte_carlo_validation(n)
        theme.alert(st, "success" if res["failed_checks"] == 0 else "danger", "RESULT",
                    f"{res['points']} random operating points (all engines, both console modes); failed checks: {res['failed_checks']}.")
        st.dataframe(pd.DataFrame({"Check": list(res["worst"].keys()),
                                   "Worst |residual|": [f"{v:.2e}" for v in res["worst"].values()]}),
                     hide_index=True, width="stretch")
    st.markdown("#### 5 · DEVICE LEDGER AND STATE TABLE")
    st.dataframe(device_ledger(r).style.format(precision=3, na_rep="—"), hide_index=True, width="stretch")
    st.dataframe(state_table(r).style.format(precision=4, na_rep="—"), hide_index=True, width="stretch")


# ===========================================================================
# 07 THEORY
# ===========================================================================
def page_theory():
    theme.head(st, "07", "THEORY & ASSUMPTIONS")
    st.markdown("#### STATES")
    st.markdown("| State | Location | Model |\n|---|---|---|\n"
                "| S | Gas-generator supply | Ideal gas, constant cp |\n| R | Regulator exit | Ideal gas |\n"
                "| 1 | Burner exit = turbine inlet | Ideal gas |\n| 2 | Turbine exit | Ideal gas |\n"
                "| X | Exhaust-valve exit (ambient) | Ideal gas |\n| 0 | Tank free surface | Incompressible liquid |\n"
                "| 3 | Pump inlet | Incompressible liquid |\n| 4 | Pump discharge | Incompressible liquid |")
    st.markdown("#### GENERAL SSSF BALANCES (EVERY DEVICE)")
    st.latex(r"\sum \dot m_{in}=\sum \dot m_{out},\qquad \dot Q-\dot W=\sum \dot m_{out}\Big(h+\tfrac{V^2}{2}+gz\Big)_{out}-\sum \dot m_{in}\Big(h+\tfrac{V^2}{2}+gz\Big)_{in}")
    st.latex(r"\dot S_{gen}=\sum \dot m_{out}s_{out}-\sum \dot m_{in}s_{in}-\sum \frac{\dot Q_k}{T_k}\;\ge\;0")
    st.markdown("#### REGULATOR & EXHAUST VALVES (THROTTLING)")
    st.latex(r"h_{in}=h_{out}\;\Rightarrow\;T_{out}=T_{in}\ (\text{ideal gas}),\qquad \dot S_{gen}=\dot m R\ln\frac{P_{in}}{P_{out}}")
    st.markdown("#### BURNER (HEAT ADDITION)")
    st.latex(r"\dot Q=\dot m_t c_p (T_1-T_s),\qquad \dot S_{gen}=\dot m_t c_p\ln\frac{T_1}{T_s}-\frac{\dot Q}{T_{source}}")
    st.markdown("#### TURBINE")
    st.latex(r"\dot W_t=\dot m_t\Big[c_p(T_1-T_2)+\frac{V_1^2-V_2^2}{2}\Big]-\dot Q_{loss},\quad T_{2s}=T_1\Big(\frac{P_2}{P_1}\Big)^{\frac{k-1}{k}},\quad \eta_t=\frac{T_1-T_2}{T_1-T_{2s}},\quad V=\frac{\dot m R T}{P A}")
    st.markdown("#### PUMP AND SUCTION LINE")
    st.latex(r"P_3=P_{tank}+\rho g h-\tfrac12\rho V_3^2,\qquad \dot W_p=\frac{\dot m_p\big[v(P_4-P_3)+\frac{V_4^2-V_3^2}{2}+g\Delta z\big]}{\eta_p},\qquad T_4-T_3=\frac{w_s}{c}\Big(\frac1{\eta_p}-1\Big)")
    st.latex(r"\mathrm{NPSH}_a=\frac{P_{tank}+\rho g h-P_v}{\rho g}")
    st.markdown("#### SHAFT COUPLING AND ENGINE")
    st.latex(r"\eta_m\dot W_t=\dot W_p(\dot m_p),\qquad P_4=P_{c,nom}(x+f x^2),\qquad x=\dot m_p/\dot m_{p,nom}")
    st.latex(r"\Big(\tfrac{fP_{c}}{\dot m_{nom}^2}+\tfrac{1}{2\rho A_4^2}\Big)\dot m_p^3+\tfrac{P_c}{\dot m_{nom}}\dot m_p^2+(\rho g\Delta z-P_{tank}-\rho g h)\dot m_p-\rho\eta_p\eta_m\dot W_t=0")
    st.markdown("Solved with Brent's method (`scipy.optimize.brentq`, xtol 1e-10 kg/s) and cross-checked against `numpy.roots`. "
                "Shaft speed from the affinity law N ∝ √(head).")
    st.markdown("#### LAUNCH CONSEQUENCE MODEL (TRANSIENT, ONE-WAY)")
    st.latex(r"m\frac{dV}{dt}=nF-\tfrac12\rho_{air}V|V|C_DA-mg(h),\quad \frac{dm}{dt}=-n(\dot m_{main}+\dot m_t),\quad g=g_0\Big(\frac{R_E}{R_E+h}\Big)^2")
    st.markdown("#### ASSUMPTIONS")
    st.markdown("""
1. Steady state, steady flow in every device: no mass or energy storage, constant shaft speed.
2. Drive gas is an ideal gas with constant cp, k. The error is quantified on the Validation page (≈ 2–3 % for air at 900–1000 K).
3. Combustion in the gas generator is modeled as heat addition Q̇ to the drive gas (air-standard approach).
4. Valves are adiabatic throttles (isenthalpic); the regulator cannot raise pressure above supply.
5. Turbine: enthalpy-based isentropic efficiency; casing heat loss Q̇_loss to surroundings at T0; KE from duct areas; no PE change.
6. Propellant is an incompressible liquid (constant ρ, c). The suction line is frictionless (Bernoulli from the tank free surface).
7. Constant efficiencies η_t, η_p, η_m over the operating range; mechanical loss leaves as heat.
8. Choked main nozzle with constant c*, so Pc ∝ ṁ; orifice-type injector and cooling losses ∝ ṁ²; constant mixture ratio.
9. Open gas-generator cycle: exhaust is dumped with negligible thrust; main-chamber Isp is constant.
10. No leakage; every device has mass in = mass out.
11. Launch model: 1-D vertical flight, exponential atmosphere, all engines at the same operating point. Used only to show consequences.
""")
    st.markdown("#### OPERATOR CONSOLE MAPPING")
    st.markdown("| Control | Physical quantity |\n|---|---|\n"
                "| Valve A | ṁ_t = A·ṁ_max |\n| Valve B | P1 = P_amb + B·(P_s − P_amb) |\n"
                "| Burner | Q̇ = burner·Q̇_max  → T1 = Ts + Q̇/(ṁ_t·cp) |\n"
                "| Valve C | P2 = P_amb + (1 − C)·(P2,closed − P_amb) |\n| Valve D | P_tank = P_lo + D·(P_hi − P_lo) |")


# ===========================================================================
# NAVIGATION
# ===========================================================================
with st.sidebar:
    st.markdown("<div class='hud-kicker' style='letter-spacing:.3em'>AME 310 // SSSF</div>"
                "<div style=\"font-family:'Orbitron';font-weight:900;font-size:22px;letter-spacing:.12em;margin:6px 0 14px\">"
                "TURBOPUMP<br>COMMAND</div>", unsafe_allow_html=True)
    st.radio("Navigate", PAGES, key="page", label_visibility="collapsed")
    st.divider()
    st.markdown(f"<div class='readout' style='margin:0;line-height:1.9'>STARS <b>{total_stars()}/{3*len(MISSIONS)}</b><br>"
                f"EXAM <b>{ss.exam['correct']}/{ss.exam['attempted']}</b><br>CASES <b>{len(ss.cases)}</b></div>",
                unsafe_allow_html=True)
    st.caption("Model: ideal-gas drive line (valves, burner, turbine), incompressible pump, shaft balance by Brent's method.")

{
    PAGES[0]: page_home, PAGES[1]: page_missions, PAGES[2]: page_free_play, PAGES[3]: page_comparison,
    PAGES[4]: page_investigations, PAGES[5]: page_exam, PAGES[6]: page_validation, PAGES[7]: page_theory,
}[ss.page]()
