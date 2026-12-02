# TURBOPUMP COMMAND · Virtual Thermodynamics Lab

**AME 310 Final Project** · Category 3, Option 2: combination of SSSF devices

A rocket-engine turbopump plant built from steady-flow devices:

```
GG supply → VALVE B (regulator, throttle) → BURNER (heat Q̇) → TURBINE (Ẇ, Q̇loss, KE) → VALVE C (exhaust) → ambient
                     VALVE A sets ṁ_t                │ shaft (η_m)
tank (VALVE D pressurization) → suction line → PUMP (Ẇ, KE, PE) → feed lines → injector → chamber → LAUNCH
```

Every device is solved with SSSF mass, energy and entropy balances. The same quantities as AME 310
problems are used throughout: inlet and outlet pressure and temperature, mass flow, heat transfer rate,
shaft work and device efficiency.

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

## What's inside

| Page | Contents |
|---|---|
| 00 Main menu | Mission log, stars, exam score |
| 01 Missions | 7 missions flown from the operator console. Pressures are **valve handwheels**; turbine inlet temperature is the **burner dial** (T1 = Ts + Q̇/(ṁ cp)). Stars: ★ pass · ★★ score ≥ 70 · ★★★ also hit the launch goal. M-07 injects a random hidden fault that you must diagnose. |
| 02 Free play | Operator console (valves and burner) or Engineer console: every physical input (ṁ, Ps, Ts, Q̇, T1, P1, P2, Q̇loss, duct areas, η's, tank pressure, liquid head, line diameters, Δz). Auto-match solver. Launch any time. |
| Launch | Animated countdown, ignition and ascent, with propellant visibly draining from the tank. Failure modes: pad abort, T/W < 1 hold-down, explosion. 1-D RK4 flight model. |
| 03 Comparison | Side-by-side cases, difference table, bar charts, overlaid operating points |
| 04 Investigations | 8 guided studies plus custom sweeps with curve families, CSV export |
| 05 Exam practice | Randomized midterm-style SSSF problems (turbine with Q̇ and KE/PE, coupled turbine–pump, pump to nozzle, nozzle, heat exchanger, throttling valve, mixing chamber) with answer checking and worked solutions |
| 06 Validation | Mass, energy and 2nd-law checks on every device, Brent vs. closed-form cubic, tolerance study, textbook and midterm-style benchmarks, constant-cp error, Monte-Carlo test (1000 random points, 0 failures) |
| 07 Theory | Governing equations, assumptions, console mapping |

## Code structure (model separate from interface)

```
app.py                      pages and navigation
thermo/properties.py        ideal gas and incompressible liquid models
thermo/components.py        throttling valves, burner
thermo/turbine.py           turbine SSSF balance (η_t, Q̇loss, KE)
thermo/pump.py              pump SSSF balance (suction line, KE, PE, NPSH)
thermo/engine.py            engine system curve, hardware, launch vehicles
thermo/turbopump.py         coupled shaft balance solved with Brent's method
thermo/flight.py            launch consequence model (RK4)
thermo/validation.py        conservation checks and benchmarks
thermo/investigations.py    parametric studies, Monte-Carlo validation
thermo/problems.py          exam-practice generator
game/operator.py            valve/burner console mapping, hidden faults
game/missions.py            missions, scoring, stars
viz/theme.py                monochrome HUD theme and Plotly template
viz/diagram.py              animated plant diagram (SVG + CSS)
viz/launch.py               launch animation (HTML canvas)
viz/plots.py, schematics.py charts and problem schematics
ui/controls.py, dashboard.py Streamlit panels
```

## Deploy (Streamlit Community Cloud)

Push this folder to GitHub (with `app.py` at the repo root), then go to share.streamlit.io → Create app →
pick the repo, branch `main`, file `app.py`. `requirements.txt` lists every package the app needs.

## Mission walkthrough (instructor reference: one passing setting per mission)

| Mission | Valve A | Valve B | Burner | Valve C | Valve D |
|---|---|---|---|---|---|
| M-01 First light | 40.8 % | locked | 45 % | locked | locked |
| M-02 Throttle 70 % | 15.5 % | 100 % | 15 % | locked | locked |
| M-03 Lean machine | 28.3 % | 90 % | 35 % | 100 % | locked |
| M-04 Hydrogen | 31.3 % | 100 % | 35 % | locked | 62.5 % |
| M-05 Worn turbine | 44.2 % | 80 % | 45 % | 100 % (the blocked exhaust) | locked |
| M-06 Thrust uprate | 33.6 % | 100 % | 40 % | 100 % | 75 % |
| M-07 Hidden fault | depends on the injected fault: read the device ledger |
