"""
Scenarios: the turbine hardware and the rocket it powers.

Each scenario defines the turbine's nominal operating point and the shaft power
the propellant pump needs at 100 % delivery (W_req). The pump is treated as the
turbine's LOAD, not as a modeled SSSF device.

Pump load (AME 310 style): the shaft passes eta_mech of the turbine work to the pump,
and the incompressible pump work  W_pump = m_fuel v dP / eta_pump  sets the fuel flow:

        W_pump = eta_mech * W_turbine
        m_fuel = eta_pump * W_pump / (v dP)    ->   x = m_fuel / m_fuel,nom = W_turbine / W_req
"""
from __future__ import annotations

from dataclasses import dataclass, replace

from .properties import GASES
from .turbine import solve_turbine


@dataclass(frozen=True)
class Scenario:
    key: str
    name: str
    vehicle: str
    gas_key: str
    # nominal turbine operating point
    P1: float            # Pa
    T1: float            # K
    P2: float            # Pa
    mdot: float          # kg/s
    eta: float
    T_supply: float = 300.0      # K   drive gas temperature before the fire (heater)
    T_max: float = 1000.0        # K   blade temperature limit
    P1_max: float = 60e5         # Pa  top of the pressure knob
    V1: float = 50.0             # m/s design inlet velocity (sizes A1)
    V2: float = 150.0            # m/s design exit velocity (sizes A2)
    # load
    eta_mech: float = 0.90       # shaft/bearing efficiency: W_pump = eta_mech * W_turbine
    eta_pump: float = 0.70       # pump isentropic efficiency
    rho_fuel: float = 810.0      # kg/m^3 RP-1 (v = 1/rho)
    x_min: float = 0.55          # below: engine flames out
    x_max: float = 1.12          # above: pump overspeed
    # rocket
    n_eng: int = 1
    F_nom: float = 45e3          # N per engine at 100 % delivery
    mdot_main_nom: float = 16.5  # kg/s main-chamber propellant per engine at 100 %
    m0: float = 3300.0
    m_prop: float = 2650.0
    Cd: float = 0.3
    A_ref: float = 0.3
    h0: float = 0.0
    v0: float = 0.0
    goal_type: str = "apogee"    # 'apogee' (km) or 'burnout_v' (km/s)

    @property
    def gas(self):
        return GASES[self.gas_key]

    @property
    def A1(self) -> float:
        return self.mdot * self.gas.R * self.T1 / (self.P1 * self.V1)

    @property
    def A2(self) -> float:
        t = solve_turbine(self.gas, self.T1, self.P1, self.P2, self.mdot, self.eta)
        return self.mdot * self.gas.R * t.T_out / (self.P2 * self.V2)

    @property
    def Q_nom(self) -> float:
        """Heat the fire must add at the nominal point: Q = m cp (T1 - Ts)."""
        return self.mdot * self.gas.cp * (self.T1 - self.T_supply)

    @property
    def W_req(self) -> float:
        """Shaft power the pump needs for 100 % delivery (= turbine power at nominal)."""
        return solve_turbine(self.gas, self.T1, self.P1, self.P2, self.mdot, self.eta,
                             0.0, self.A1, self.A2).power

    @property
    def W_pump_req(self) -> float:
        """Pump power at 100 % delivery: W_pump = eta_mech * W_turbine."""
        return self.eta_mech * self.W_req

    @property
    def dP_pump(self) -> float:
        """Pressure rise the pump gives at nominal flow, from W_pump = m v dP / eta_pump."""
        return self.eta_pump * self.W_pump_req * self.rho_fuel / self.mdot_main_nom

    def power_for_delivery(self, x: float) -> float:
        return self.W_req * x


SCENARIOS: dict[str, Scenario] = {
    "sounding": Scenario(
        key="sounding", name="Sounding rocket", vehicle="SR-1 sounding rocket", gas_key="rp1_gg",
        P1=25e5, T1=850.0, P2=1.5e5, mdot=0.11, eta=0.50, T_max=1000.0, P1_max=40e5,
        n_eng=1, F_nom=45e3, mdot_main_nom=16.5, m0=3300.0, m_prop=2650.0, Cd=0.30, A_ref=0.30),
    "booster": Scenario(
        key="booster", name="Booster", vehicle="Heavy booster · 9 engines", gas_key="rp1_gg",
        P1=50e5, T1=900.0, P2=2.0e5, mdot=4.2, eta=0.60, T_max=1050.0, P1_max=120e5,
        n_eng=9, F_nom=827e3, mdot_main_nom=299.0, m0=570_000.0, m_prop=480_000.0, Cd=0.35, A_ref=10.5),
    "upper": Scenario(
        key="upper", name="Hydrogen upper stage", vehicle="Upper stage · ignites at 70 km", gas_key="h2_pb",
        P1=45e5, T1=850.0, P2=6.0e5, mdot=2.7, eta=0.65, T_max=950.0, P1_max=90e5,
        n_eng=1, F_nom=430e3, mdot_main_nom=97.5, m0=48_000.0, m_prop=40_000.0, Cd=0.0, A_ref=4.0,
        h0=70_000.0, v0=1800.0, goal_type="burnout_v"),
}


def modified(sc: Scenario, **changes) -> Scenario:
    return replace(sc, **changes)
