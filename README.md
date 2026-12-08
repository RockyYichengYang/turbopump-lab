# TURBINE COMMAND

**AME 310 Final Project · Steady-State Steady-Flow device: the gas turbine**

A gas turbine drives a rocket's fuel pump. Missions are played with physical controls:
a **pressure valve** and a **flow valve** (handwheels you drag to turn) and a **wood fire** (drag sticks from the pile into it)
(heat added before the turbine, which sets the inlet temperature). In the **Playground** every
turbine variable can be adjusted: inlet pressure and temperature, outlet pressure, mass flow
rate, heat transfer rate (casing loss) and turbine efficiency. Shaft work is the result.
Every run can end with an animated rocket launch.

## Run locally
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Pages
| Page | What it does |
|---|---|
| Home | Overview and star count |
| Missions | 6 missions; ★ pass · ★★ score ≥ 70 · ★★★ also hit the launch goal |
| Playground | All turbine inputs, live diagram, inlet vs outlet comparison, energy balance, parameter sweeps (CSV export), launch, save runs |
| Compare | Saved runs side by side |
| Theory | Governing equations and assumptions |

## Physics
- Mass: ṁ1 = ṁ2, V = ṁRT/(PA)
- Energy: Ẇ = ṁ[(h1 − h2) + (V1² − V2²)/2] − Q̇loss
- Efficiency: T2s = T1(P2/P1)^((k−1)/k), η = (T1 − T2)/(T1 − T2s)
- Second law: Ṡgen = ṁ[cp ln(T2/T1) − R ln(P2/P1)] + Q̇loss/T0 ≥ 0
- Fire (heater): Q̇ = ṁ cp (T1 − Ts)
- Pump load: Ẇpump = η_mech·Ẇ (η_mech = 0.90) and Ẇpump = ṁ_fuel·v·ΔP/η_pump, so fuel delivered x = Ẇ/Ẇreq

## Validation (for the report)
```bash
python -m thermo.validation
```
This prints the conservation checks, textbook and midterm-style benchmarks, the constant-cp error and a
Monte-Carlo test (1000 random points, 0 failures).

## Code layout
```
app.py                 pages
thermo/properties.py   ideal-gas properties
thermo/turbine.py      turbine SSSF balance
thermo/turbopump.py    fire + turbine + pump load
thermo/engine.py       scenarios (turbine nominal point, rocket data)
thermo/flight.py       launch model
thermo/validation.py   checks for the report
game/missions.py       missions and scoring
ui/console_component.py  turnable valves + drag-and-drop fire
ui/dashboard.py        shared displays
viz/                   theme, diagram, launch animation, charts
```
