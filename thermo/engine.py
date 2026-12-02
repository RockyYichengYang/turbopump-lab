"""
Rocket-engine "load" seen by the turbopump, plus the hardware data the
simulator needs (drive-gas supply, valve ranges, line sizes, launch vehicle).

The pump must push propellant through the cooling passages and injector into the
combustion chamber.  Two standard models define the required pump discharge
pressure as a function of delivered mass flow  m_dot:

* Choked nozzle (constant c*):        P_c = m_dot c* / A_t   ->   P_c = P_c,nom * x
* Injector + regen passages (orifice): dP_feed = K m_dot^2   ->   dP_feed = f P_c,nom * x^2

where x = m_dot / m_dot_nom.  Therefore the engine "system curve" is

    P_discharge(x) = P_c,nom ( x + f x^2 )
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import math

from .properties import G0


@dataclass(frozen=True)
class EngineSpec:
    key: str
    name: str
    description: str
    liquid_key: str          # propellant handled by the modeled pump
    gas_key: str             # default turbine drive gas
    mdot_nom: float          # kg/s   nominal pumped-propellant flow (one engine)
    Pc_nom: float            # Pa     nominal chamber pressure
    dp_inj_frac: float       # injector pressure drop / Pc at nominal flow
    dp_cool_frac: float      # regen-cooling line loss / Pc at nominal flow
    P_tank: float            # Pa     default tank ullage pressure
    isp: float               # s      main-chamber specific impulse (assumed constant)
    total_flow_factor: float  # main-chamber total flow / pumped flow (1 + O/F)
    N_nom_rpm: float         # rpm    nominal shaft speed
    N_max_frac: float        # max shaft speed / nominal
    Pd_max_frac: float       # max pump discharge pressure / nominal
    T_turb_max: float        # K      turbine-inlet temperature limit (blade material)
    x_min: float             # minimum stable flow fraction (combustion stability)
    npsh_req: float          # m      required net positive suction head
    # default turbine-side operating point (engineer mode)
    T_t_in: float
    P_t_in: float
    P_t_out: float
    eta_t: float
    eta_p: float
    eta_m: float
    # drive-gas supply and valves
    P_supply: float = 100e5        # Pa  gas-generator supply pressure upstream of regulator
    T_supply: float = 300.0        # K   drive gas temperature entering the burner
    P2_closed: float = 15e5        # Pa  turbine back pressure with exhaust valve nearly shut
    P_amb: float = 1.0e5           # Pa  exhaust dump pressure
    P_tank_max_frac: float = 1.6   # tank structural limit / default tank pressure
    # line geometry (defaults sized from design velocities)
    V1_design: float = 60.0        # m/s turbine inlet duct velocity
    V2_design: float = 160.0       # m/s turbine exhaust duct velocity
    V3_design: float = 6.0         # m/s pump suction line velocity
    V4_design: float = 12.0        # m/s pump discharge line velocity
    h_tank: float = 5.0            # m   liquid level above pump inlet
    dz_pump: float = -1.0          # m   injector elevation minus pump inlet elevation
    # launch vehicle
    vehicle: str = "Vehicle"
    n_eng: int = 1
    m0: float = 10_000.0           # kg  lift-off mass
    m_prop: float = 8_000.0        # kg  usable propellant
    Cd: float = 0.3
    A_ref: float = 1.0             # m^2 drag reference area
    h0: float = 0.0                # m   start altitude
    v0: float = 0.0                # m/s start vertical velocity
    apogee_goal_km: float = 100.0
    goal_type: str = "apogee"      # 'apogee' (km) or 'burnout_v' (km/s)
    burnout_v_goal: float = 6.0    # km/s

    @property
    def P_tank_max(self) -> float:
        return self.P_tank * self.P_tank_max_frac

    # ---------------------------------------------------------------- loads
    @property
    def f_feed(self) -> float:
        return self.dp_inj_frac + self.dp_cool_frac

    def chamber_pressure(self, mdot: float) -> float:
        return self.Pc_nom * mdot / self.mdot_nom

    def discharge_pressure_required(self, mdot: float) -> float:
        x = mdot / self.mdot_nom
        return self.Pc_nom * (x + self.f_feed * x * x)

    @property
    def Pd_nom(self) -> float:
        return self.discharge_pressure_required(self.mdot_nom)

    @property
    def Pd_max(self) -> float:
        return self.Pd_nom * self.Pd_max_frac

    def thrust(self, mdot_pumped: float) -> float:
        """Main-chamber thrust of ONE engine, N (constant Isp assumption)."""
        return self.isp * G0 * mdot_pumped * self.total_flow_factor


ENGINES: dict[str, EngineSpec] = {
    "trainer": EngineSpec(
        key="trainer", name="Trainer engine · RP-1 fuel pump",
        description="Small kerosene engine on a single-stage sounding rocket. Forgiving limits.",
        liquid_key="rp1", gas_key="rp1_gg",
        mdot_nom=5.0, Pc_nom=30e5, dp_inj_frac=0.20, dp_cool_frac=0.15, P_tank=3.0e5,
        isp=280.0, total_flow_factor=1.0 + 2.3, N_nom_rpm=30_000, N_max_frac=1.15,
        Pd_max_frac=1.20, T_turb_max=1000.0, x_min=0.50, npsh_req=20.0,
        T_t_in=850.0, P_t_in=25e5, P_t_out=1.5e5, eta_t=0.50, eta_p=0.60, eta_m=0.95,
        P_supply=40e5, h_tank=2.0, dz_pump=-0.5,
        vehicle="SR-1 sounding rocket", n_eng=1, m0=3300.0, m_prop=2650.0, Cd=0.30, A_ref=0.30,
        apogee_goal_km=560.0,
    ),
    "booster": EngineSpec(
        key="booster", name="Booster engine · gas-generator cycle · RP-1 fuel pump",
        description="First-stage kerosene engine (9 per stage), open gas-generator cycle.",
        liquid_key="rp1", gas_key="rp1_gg",
        mdot_nom=89.0, Pc_nom=97e5, dp_inj_frac=0.20, dp_cool_frac=0.25, P_tank=3.5e5,
        isp=282.0, total_flow_factor=1.0 + 2.36, N_nom_rpm=36_000, N_max_frac=1.10,
        Pd_max_frac=1.15, T_turb_max=1050.0, x_min=0.55, npsh_req=25.0,
        T_t_in=900.0, P_t_in=50e5, P_t_out=2.0e5, eta_t=0.60, eta_p=0.70, eta_m=0.97,
        P_supply=130e5, h_tank=10.0, dz_pump=-1.5,
        vehicle="Heavy booster first stage", n_eng=9, m0=570_000.0, m_prop=480_000.0, Cd=0.35, A_ref=10.5,
        apogee_goal_km=790.0,
    ),
    "methalox": EngineSpec(
        key="methalox", name="Methalox engine · gas-generator cycle · LCH4 fuel pump",
        description="Liquid-methane engine; cryogenic fuel with moderate density.",
        liquid_key="lch4", gas_key="ch4_gg",
        mdot_nom=50.0, Pc_nom=100e5, dp_inj_frac=0.20, dp_cool_frac=0.25, P_tank=4.0e5,
        isp=320.0, total_flow_factor=1.0 + 3.6, N_nom_rpm=32_000, N_max_frac=1.10,
        Pd_max_frac=1.15, T_turb_max=1000.0, x_min=0.50, npsh_req=45.0,
        T_t_in=880.0, P_t_in=55e5, P_t_out=2.0e5, eta_t=0.62, eta_p=0.72, eta_m=0.97,
        P_supply=140e5, h_tank=8.0, dz_pump=-1.2,
        vehicle="Medium-lift methalox stage", n_eng=3, m0=160_000.0, m_prop=132_000.0, Cd=0.32, A_ref=7.0,
        apogee_goal_km=915.0,
    ),
    "upper_lh2": EngineSpec(
        key="upper_lh2", name="Upper-stage engine · LH2 fuel pump",
        description="Hydrogen engine fired in near-vacuum after staging.",
        liquid_key="lh2", gas_key="h2_pb",
        mdot_nom=15.0, Pc_nom=60e5, dp_inj_frac=0.20, dp_cool_frac=0.30, P_tank=2.5e5,
        isp=450.0, total_flow_factor=1.0 + 5.5, N_nom_rpm=27_000, N_max_frac=1.10,
        Pd_max_frac=1.15, T_turb_max=950.0, x_min=0.55, npsh_req=150.0,
        T_t_in=850.0, P_t_in=45e5, P_t_out=6.0e5, eta_t=0.65, eta_p=0.70, eta_m=0.97,
        P_supply=100e5, h_tank=6.0, dz_pump=-1.0,
        vehicle="Hydrogen upper stage (ignites at 70 km)", n_eng=1, m0=48_000.0, m_prop=40_000.0,
        Cd=0.0, A_ref=4.0, h0=70_000.0, v0=1800.0, goal_type="burnout_v", burnout_v_goal=6.0,
    ),
}


def derated(spec: EngineSpec, **changes) -> EngineSpec:
    """Return a copy of an engine spec with modified fields (used by missions)."""
    return replace(spec, **changes)
