"""Exact finite-state daily battery dispatch (Algorithm 6).

Power is kW, energy kWh, prices Rs/kWh, and costs Rs. The SOC state b
represents b * level_kwh stored energy. A positive SOC transition charges;
a negative transition discharges. The terminal SOC is constrained to be at
least the initial SOC, as required by the project specification.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np


@dataclass(frozen=True)
class BatterySpec:
    levels: int
    level_kwh: float
    power_kw: float
    eta_charge: float
    eta_discharge: float
    wear_rs_per_kwh: float

    def __post_init__(self) -> None:
        values = (self.level_kwh, self.power_kw, self.eta_charge,
                  self.eta_discharge, self.wear_rs_per_kwh)
        if not all(math.isfinite(float(value)) for value in values):
            raise ValueError("battery parameters must all be finite")
        if self.levels < 0:
            raise ValueError("levels must be non-negative")
        if self.level_kwh <= 0 or self.power_kw < 0:
            raise ValueError("level_kwh must be positive and power_kw non-negative")
        if not 0 < self.eta_charge <= 1 or not 0 < self.eta_discharge <= 1:
            raise ValueError("battery efficiencies must be in (0, 1]")
        if self.wear_rs_per_kwh < 0:
            raise ValueError("wear_rs_per_kwh must be non-negative")


@dataclass(frozen=True)
class BatteryDispatch:
    objective_rs: float
    energy_cost_rs: float
    wear_cost_rs: float
    imports_kwh: float
    exports_kwh: float
    soc_levels: np.ndarray  # length T+1
    charge_kw: np.ndarray   # length T, grid-side charging power
    discharge_kw: np.ndarray  # length T, delivered power to household
    import_kw: np.ndarray
    export_kw: np.ndarray


def dispatch_day(
    net_load_kw: np.ndarray,
    price_rs_per_kwh: np.ndarray,
    buyback_rs_per_kwh: float,
    battery: BatterySpec,
    slot_hours: float,
    *,
    initial_level: int = 0,
) -> BatteryDispatch:
    """Minimise daily grid cost plus battery wear using layered-DAG DP.

    ``net_load_kw`` is household load minus PV generation before battery.
    Discharge is prohibited from creating exports (it cannot exceed positive
    net load). Charging may absorb PV surplus. Every feasible path has exactly
    T transitions, and the terminal SOC must be >= initial SOC.
    """
    net = np.asarray(net_load_kw, dtype=float)
    prices = np.asarray(price_rs_per_kwh, dtype=float)
    if net.ndim != 1 or prices.shape != net.shape:
        raise ValueError("net_load_kw and price_rs_per_kwh must be equal-length 1-D arrays")
    if not np.all(np.isfinite(net)) or not np.all(np.isfinite(prices)):
        raise ValueError("net load and prices must be finite")
    if (np.any(prices < 0) or not math.isfinite(float(buyback_rs_per_kwh))
            or buyback_rs_per_kwh < 0):
        raise ValueError("prices and buyback must be finite and non-negative")
    if slot_hours <= 0 or not math.isfinite(slot_hours):
        raise ValueError("slot_hours must be finite and positive")
    if not 0 <= initial_level <= battery.levels:
        raise ValueError("initial_level must be between zero and battery.levels")

    T, B = len(net), battery.levels
    inf = math.inf
    dp = np.full((T + 1, B + 1), inf)
    pred = np.full((T + 1, B + 1), -1, dtype=int)
    dp[0, initial_level] = 0.0

    for t in range(T):
        for b in range(B + 1):
            if not math.isfinite(dp[t, b]):
                continue
            for b2 in range(B + 1):
                delta = b2 - b
                stored_change = delta * battery.level_kwh
                if delta > 0:
                    charge = stored_change / (battery.eta_charge * slot_hours)
                    discharge = 0.0
                elif delta < 0:
                    charge = 0.0
                    discharge = (-stored_change) * battery.eta_discharge / slot_hours
                else:
                    charge = discharge = 0.0
                if charge > battery.power_kw + 1e-10 or discharge > battery.power_kw + 1e-10:
                    continue
                if discharge > max(net[t], 0.0) + 1e-10:
                    continue
                grid_net = net[t] + charge - discharge
                slot_energy_cost = slot_hours * (
                    prices[t] * max(grid_net, 0.0)
                    - buyback_rs_per_kwh * max(-grid_net, 0.0)
                )
                wear = battery.wear_rs_per_kwh * abs(stored_change)
                candidate = dp[t, b] + slot_energy_cost + wear
                if candidate < dp[t + 1, b2] - 1e-12:
                    dp[t + 1, b2] = candidate
                    pred[t + 1, b2] = b

    terminal = np.arange(initial_level, B + 1)
    end_level = int(terminal[np.argmin(dp[T, terminal])])
    if not math.isfinite(dp[T, end_level]):
        raise RuntimeError("no feasible battery dispatch path")

    soc = np.empty(T + 1, dtype=int)
    soc[T] = end_level
    for t in range(T, 0, -1):
        soc[t - 1] = pred[t, soc[t]]

    charge_kw = np.zeros(T)
    discharge_kw = np.zeros(T)
    for t, (b, b2) in enumerate(zip(soc[:-1], soc[1:])):
        change = (int(b2) - int(b)) * battery.level_kwh
        if change > 0:
            charge_kw[t] = change / (battery.eta_charge * slot_hours)
        elif change < 0:
            discharge_kw[t] = -change * battery.eta_discharge / slot_hours

    grid_net = net + charge_kw - discharge_kw
    imp = np.maximum(grid_net, 0.0)
    exp = np.maximum(-grid_net, 0.0)
    energy_cost = float(slot_hours * np.sum(prices * imp - buyback_rs_per_kwh * exp))
    wear_cost = float(battery.wear_rs_per_kwh * battery.level_kwh * np.sum(np.abs(np.diff(soc))))
    return BatteryDispatch(
        objective_rs=float(dp[T, end_level]),
        energy_cost_rs=energy_cost,
        wear_cost_rs=wear_cost,
        imports_kwh=float(slot_hours * imp.sum()),
        exports_kwh=float(slot_hours * exp.sum()),
        soc_levels=soc,
        charge_kw=charge_kw,
        discharge_kw=discharge_kw,
        import_kw=imp,
        export_kw=exp,
    )
