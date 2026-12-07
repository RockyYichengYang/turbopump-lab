"""
Fluid property models for the turbopump virtual laboratory.

Two kinds of working fluid appear in a turbopump:

* The turbine DRIVE GAS (hot gas from a gas generator / preburner) is modeled as
  an IDEAL GAS with CONSTANT SPECIFIC HEATS (cp, k evaluated at a representative
  temperature).  For air, a variable-specific-heat model (Cengel Table A-2c
  polynomial) is also provided so the constant-cp assumption can be validated.

* The PUMPED PROPELLANT is modeled as an INCOMPRESSIBLE LIQUID with constant
  density and constant specific heat, so that  h = c*T + P*v  and
  s2 - s1 = c*ln(T2/T1).

All quantities are SI: K, Pa, kg/s, J/kg, J/(kg K), W.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

R_UNIVERSAL = 8314.462618  # J/(kmol K)
G0 = 9.80665               # m/s^2
T_DEAD = 298.15            # K   dead-state temperature for exergy
P_DEAD = 101_325.0         # Pa  dead-state pressure for exergy


# ---------------------------------------------------------------------------
# Ideal-gas drive gases
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class GasModel:
    """Ideal gas with constant specific heats."""
    key: str
    name: str
    molar_mass: float     # kg/kmol
    k: float              # cp/cv
    note: str = ""

    @property
    def R(self) -> float:
        """Specific gas constant, J/(kg K)."""
        return R_UNIVERSAL / self.molar_mass

    @property
    def cp(self) -> float:
        """Constant-pressure specific heat, J/(kg K):  cp = k R / (k - 1)."""
        return self.k * self.R / (self.k - 1.0)

    @property
    def cv(self) -> float:
        return self.cp - self.R

    def h(self, T: float) -> float:
        """Specific enthalpy relative to 0 K reference (constant cp)."""
        return self.cp * T

    def s(self, T: float, P: float) -> float:
        """Specific entropy relative to dead state (T0, P0)."""
        return self.cp * math.log(T / T_DEAD) - self.R * math.log(P / P_DEAD)

    def flow_exergy(self, T: float, P: float) -> float:
        """Specific flow exergy psi = (h - h0) - T0 (s - s0), J/kg (KE, PE neglected)."""
        return self.cp * (T - T_DEAD) - T_DEAD * self.s(T, P)


GASES: dict[str, GasModel] = {
    "rp1_gg": GasModel(
        "rp1_gg", "Fuel-rich LOX/RP-1 gas-generator gas", 22.0, 1.15,
        "Representative values for fuel-rich combustion products near 900-1000 K."),
    "h2_pb": GasModel(
        "h2_pb", "Fuel-rich H2/O2 preburner gas (H2 + steam)", 7.0, 1.35,
        "Hydrogen-rich steam mixture; low molar mass gives very high specific work."),
    "ch4_gg": GasModel(
        "ch4_gg", "Fuel-rich LOX/CH4 gas-generator gas", 19.0, 1.18,
        "Representative values for fuel-rich methane combustion products."),
    "air": GasModel(
        "air", "Air (textbook reference)", 28.97, 1.40,
        "Used for validation against textbook ideal-gas results."),
    "helium": GasModel(
        "helium", "Helium (cold-gas drive)", 4.003, 5.0 / 3.0,
        "Monatomic ideal gas, cp essentially constant."),
}


# ---------------------------------------------------------------------------
# Variable-cp air model (for validation of the constant-cp assumption)
# Cengel & Boles, Table A-2c: cp_bar = a + bT + cT^2 + dT^3  [kJ/(kmol K)]
# valid 273-1800 K
# ---------------------------------------------------------------------------
_AIR_A, _AIR_B, _AIR_C, _AIR_D = 28.11, 0.1967e-2, 0.4802e-5, -1.966e-9
_AIR_M = 28.97


def air_cp_variable(T: float) -> float:
    """cp(T) for air, J/(kg K)."""
    cp_bar = _AIR_A + _AIR_B * T + _AIR_C * T**2 + _AIR_D * T**3  # kJ/(kmol K)
    return cp_bar * 1000.0 / _AIR_M


def air_h_variable(T: float, T_ref: float = 298.15) -> float:
    """h(T) - h(T_ref) for air by analytic integration of cp(T), J/kg."""
    def H(t):
        return (_AIR_A * t + _AIR_B * t**2 / 2 + _AIR_C * t**3 / 3 + _AIR_D * t**4 / 4)
    return (H(T) - H(T_ref)) * 1000.0 / _AIR_M


def air_s0_variable(T: float, T_ref: float = 298.15) -> float:
    """Standard-state entropy function s0(T) - s0(T_ref) for air, J/(kg K)."""
    def S(t):
        return (_AIR_A * math.log(t) + _AIR_B * t + _AIR_C * t**2 / 2 + _AIR_D * t**3 / 3)
    return (S(T) - S(T_ref)) * 1000.0 / _AIR_M


# ---------------------------------------------------------------------------
# Incompressible liquid propellants
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class LiquidModel:
    """Incompressible liquid: constant density and specific heat."""
    key: str
    name: str
    rho: float          # kg/m^3
    c: float            # J/(kg K)
    T_storage: float    # K   typical tank temperature
    P_vapor: float      # Pa  vapor pressure at storage temperature
    note: str = ""

    @property
    def v(self) -> float:
        """Specific volume, m^3/kg."""
        return 1.0 / self.rho

    def h(self, T: float, P: float) -> float:
        """h = c T + P v  (incompressible substance)."""
        return self.c * T + P * self.v

    def s(self, T: float) -> float:
        """s = c ln(T / T0) relative to dead-state temperature."""
        return self.c * math.log(T / T_DEAD)


LIQUIDS: dict[str, LiquidModel] = {
    "rp1": LiquidModel("rp1", "RP-1 (rocket kerosene)", 810.0, 2010.0, 293.0, 2.0e3,
                       "Storable hydrocarbon fuel."),
    "lox": LiquidModel("lox", "Liquid oxygen (LOX)", 1141.0, 1700.0, 90.2, 1.0e5,
                       "Cryogenic oxidizer stored near its normal boiling point."),
    "lh2": LiquidModel("lh2", "Liquid hydrogen (LH2)", 70.8, 9690.0, 20.3, 1.0e5,
                       "Very low density: enormous pump head per unit pressure rise."),
    "lch4": LiquidModel("lch4", "Liquid methane (LCH4)", 422.0, 3480.0, 111.7, 1.0e5,
                        "Cryogenic hydrocarbon fuel."),
    "water": LiquidModel("water", "Water (test-stand simulant)", 998.0, 4180.0, 293.0, 2.34e3,
                         "Used for cold-flow testing and textbook validation."),
}
