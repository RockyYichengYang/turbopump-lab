# TURBINE COMMAND

**AME 310 Final Project · Steady-State Steady-Flow device: the gas turbine**

A gas turbine drives a rocket's fuel pump. Missions are played with physical controls:
a **pressure valve** and a **flow valve** (handwheels you drag to turn) and a **wood fire** (drag sticks from the pile into it)
(heat added before the turbine, which sets the inlet temperature). In the **Playground** every
turbine variable can be adjusted: inlet pressure and temperature, outlet pressure, mass flow
rate, heat transfer rate (casing loss) and turbine efficiency. Shaft work is the result.
Every run can end with a full **launch sequence**: load the propellant tanks (mixture ratio),
fill the helium pressurant bottle (an unsteady charging transient), spin up the turbopump (a rotor
transient that settles at the steady-flow turbine result), then fly the rocket yourself in 3D with live
steering and throttle. A wrong mixture won't light or burns through, too little pressurant makes the
pump cavitate, and a turbine outside its limits stalls or overspeeds.

## Run locally
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Pages
| Page | What it does |
|---|---|
| Home | Overview and star count |
| Missions | 7 missions; ★ pass · ★★ score ≥ 70 · ★★★ also hit the launch goal |
| Playground | All turbine inputs, live diagram, inlet vs outlet comparison, energy balance, parameter sweeps (CSV export), launch, save runs |
| Compare | Saved runs side by side |
| Theory | Governing equations and assumptions |

## Physics
- Mass: ṁ1 = ṁ2, V = ṁRT/(PA)
- Energy: Ẇ = ṁ[(h1 − h2) + (V1² − V2²)/2] − Q̇loss
- Efficiency: T2s = T1(P2/P1)^((k−1)/k), η = (T1 − T2)/(T1 − T2s)
- Fire (heater): Q̇ = ṁ cp (T1 − Ts)
- Pump load: Ẇpump = η_mech·Ẇ (η_mech = 0.90) and Ẇpump = ṁ_fuel·v·ΔP/η_pump, so fuel delivered x = Ẇ/Ẇreq

Launch sequence (time-dependent, the turbine stays SSSF at each instant):
- Mixture: O/F = m_ox/m_fuel, Isp = Isp_opt[1 − c(O/F ÷ O/F_opt − 1)²]
- Pressurant bottle: dm/dt = ṁ_in, d(mu)/dt = ṁ_in h_in + Q̇_wall, P = mRT/V
- Spin-up: I ω dω/dt = η_mech Ẇ(t) − τ_pump ω, settles at ω/ω_nom = Ẇ/Ẇreq
- Flight: 2-D around a round Earth (RK4), thrust along the steered pitch, gravity μ/r², drag ½ρV²CdA

## Validation (for the report)
```bash
python -m thermo.validation
```
This prints the conservation checks, hand-calculation benchmarks, the constant-cp error and a
Monte-Carlo test (1000 random points, 0 failures), and the transient models against
closed-form limits (adiabatic fill temperature, wall cool-down, rotor settling speed).

## Code layout
```
app.py                 pages
thermo/properties.py   ideal-gas properties
thermo/turbine.py      turbine SSSF balance
thermo/turbopump.py    fire + turbine + pump load
thermo/engine.py       scenarios (turbine nominal point, rocket data)
thermo/flight.py       1-D launch reference (report numbers)
thermo/transient.py    mixture, pressurant fill, spin-up, autopilot reference flight
thermo/validation.py   checks for the report
game/missions.py       missions and scoring
ui/console_component.py  turnable valves + drag-and-drop fire
ui/dashboard.py        shared displays
ui/launch_component.py launch sequence component (Python side)
ui/launch_game.js      launch sequence + 3D flight (three.js, loaded from jsDelivr)
ui/launch_game.css     launch sequence styles
viz/                   theme, diagram, launch animation, charts
```
