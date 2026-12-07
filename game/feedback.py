"""
Failure reports: when something goes wrong, say WHICH PART failed, what happened,
the physics behind it and how to fix it. Used live (warnings) and after a test fire.
"""
from __future__ import annotations

from thermo.turbopump import PlantResult


def _kw(w):
    return f"{w/1e6:,.2f} MW" if abs(w) >= 1e6 else f"{w/1e3:,.1f} kW"


def explain(r: PlantResult, target_W: float, flow_cap: float | None = None,
            diagnosis: str | None = None, fault: str | None = None, fault_mission: bool = False) -> list[dict]:
    """List of {part, slot, what, why, fix}. 'slot' is the diagram part to highlight."""
    sc, inp, t = r.sc, r.inp, r.turbine
    out = []
    codes = {w.code for w in r.warnings}

    if not inp.running:
        return [dict(part="TURBINE", slot="turbine", what="The turbine is stopped.",
                     why="With no gas flowing, ṁ = 0, so Ẇ = 0 and the fuel pump gets no shaft power.",
                     fix="Press ▶ START TURBINE.")]
    if "BLADES OVERHEATING" in codes:
        out.append(dict(part="TURBINE BLADES", slot="turbine",
                        what=f"Inlet gas is {r.T1:,.0f} K, above the {sc.T_max:,.0f} K blade limit. The blades would soften and fail.",
                        why=f"T1 = Ts + Q̇/(ṁ·cp) = {inp.T_supply:.0f} + {r.Q_fire/1e3:,.1f} kW / ({inp.mdot:.3g} kg/s × "
                            f"{r.gas.cp/1e3:.2f} kJ/kg·K): too much heat for this mass flow.",
                        fix="Take wood off the fire, or open the flow valve so the heat is shared by more gas."))
    if "NO EXPANSION" in codes:
        out.append(dict(part="TURBINE", slot="turbine",
                        what=f"Outlet pressure {inp.P2/1e5:.2f} bar is not below inlet pressure {inp.P1/1e5:.2f} bar.",
                        why="Gas only flows through a turbine and does work when it expands from high to low pressure.",
                        fix="Raise the inlet pressure (pressure valve)."))
    if "EXHAUST CHOKED" in codes:
        out.append(dict(part="EXHAUST DUCT", slot="exhaust",
                        what=f"Gas leaves at {t.V_out:,.0f} m/s, faster than sound (Mach {t.mach_out:.2f}).",
                        why="V2 = ṁ·R·T2/(P2·A2). Too much mass flow for the exhaust duct.",
                        fix="Close the flow valve a little."))
    if "PUMP OVERSPEED" in codes:
        out.append(dict(part="FUEL PUMP", slot="pump",
                        what=f"Turbine gives {_kw(r.W)} but the pump only needs {_kw(target_W)}. The pump over-speeds "
                             f"and would deliver {r.x*100:.0f} % fuel (limit {sc.x_max*100:.0f} %).",
                        why="The shaft has nowhere else to send the extra power, so the pump spins faster.",
                        fix="Take wood off the fire or close the flow valve to cut the shaft work."))
    if "FLAMEOUT" in codes:
        out.append(dict(part="ENGINE", slot="engine",
                        what=f"Only {r.x*100:.0f} % of the fuel reaches the engine (minimum {sc.x_min*100:.0f} %). The flame goes out.",
                        why=f"The turbine makes {_kw(r.W)}, not enough shaft work for the pump to push fuel.",
                        fix="Add wood (raise T1), open the flow valve (more ṁ), or raise the inlet pressure."))
    if not r.danger:
        err = (r.W - target_W) / target_W
        if err < -0.03:
            out.append(dict(part="FUEL PUMP", slot="pump",
                            what=f"Under-powered: the turbine makes {_kw(r.W)}, {abs(err)*100:.1f} % below the {_kw(target_W)} "
                                 f"the pump needs. The engine only gets {r.x*100:.0f} % fuel.",
                            why="Ẇ = ṁ·cp·(T1 − T2). Not enough mass flow or temperature drop.",
                            fix="Add wood, open the flow valve or raise the pressure."))
        elif err > 0.03:
            out.append(dict(part="FUEL PUMP", slot="pump",
                            what=f"Over-powered: the turbine makes {_kw(r.W)}, {err*100:.1f} % above the {_kw(target_W)} "
                                 f"the pump needs. The engine gets {r.x*100:.0f} % fuel.",
                            why="Extra shaft work pushes extra fuel and wastes drive gas.",
                            fix="Take wood off or close the flow valve a little."))
    if flow_cap and inp.mdot > flow_cap + 1e-9:
        out.append(dict(part="FLOW VALVE", slot="valve",
                        what=f"Mass flow {inp.mdot:.2f} kg/s is above the {flow_cap:.1f} kg/s allowed in this mission.",
                        why="Drive gas is dumped overboard; using too much wastes propellant.",
                        fix="Close the flow valve and get the power from a hotter inlet instead."))
    if fault_mission and diagnosis != fault:
        out.append(dict(part="DIAGNOSIS", slot=None,
                        what="No diagnosis picked yet." if diagnosis is None else "The diagnosis doesn't match the gauges.",
                        why="Each hidden fault changes a different term of the energy balance.",
                        fix="Compare η, P2, T2, Q̇ loss and T1 with what the controls should give."))
    return out
