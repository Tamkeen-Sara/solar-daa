"""The daily model of Section 4: slot costs, grid flows and schedule evaluation.

Power is in kW, energy in kWh, prices in Rs/kWh and slot_hours is the slot
length in hours. Grid flows are taken from the net load in each slot, so a
slot never imports and exports at the same time.
"""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np

from src.common.types import DaySchedule, Job

# Numerical tolerance, in kW, used when comparing a load with the power cap.
POWER_TOL_KW = 1e-9


def slot_cost_rate(load_kw: np.ndarray, solar_kw: np.ndarray, price: np.ndarray, buyback: float) -> np.ndarray:
    """Return f(tau, l) for every slot, in Rs per hour.

    f(tau, l) = c_tau * max(0, l - S_tau) - r * max(0, S_tau - l). Multiply by
    the slot length in hours to get Rs for the slot.
    """
    net = load_kw - solar_kw
    return price * np.maximum(0.0, net) - buyback * np.maximum(0.0, -net)


def grid_flows(load_kw: np.ndarray, solar_kw: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return the grid import and export power in kW for every slot."""
    net = load_kw - solar_kw
    return np.maximum(0.0, net), np.maximum(0.0, -net)


def fixed_import_kwh(fixed_load: np.ndarray, solar: np.ndarray, slot_hours: float) -> float:
    """Return the grid energy in kWh that the fixed load alone imports in the day.

    No budget below this value can be met, even with every job dropped.
    """
    import_kw, _ = grid_flows(np.asarray(fixed_load, dtype=float), solar)
    return float(np.sum(import_kw) * slot_hours)


def load_from_starts(jobs: Iterable[Job], starts: dict[int, int], fixed_load: np.ndarray) -> np.ndarray:
    """Return the total load in kW: the fixed load plus every kept job at its start slot."""
    load = np.array(fixed_load, dtype=float, copy=True)
    for job in jobs:
        start = starts.get(job.id)
        if start is not None:
            load[start : start + job.duration] += job.power_kw
    return load


def comfort_cost(jobs: Iterable[Job], starts: dict[int, int], slot_hours: float) -> float:
    """Return the deferral cost of kept jobs plus the drop penalties of dropped jobs, in Rs.

    Deferral is measured in hours, so each kept job costs
    defer_weight * slot_hours * |start - pref_start|.
    """
    total = 0.0
    for job in jobs:
        start = starts.get(job.id)
        if start is None:
            total += job.drop_penalty
        else:
            total += job.defer_weight * slot_hours * abs(start - job.pref_start)
    return total


def build_day_schedule(
    jobs: list[Job],
    starts: dict[int, int],
    fixed_load: np.ndarray,
    solar: np.ndarray,
    price: np.ndarray,
    buyback: float,
    slot_hours: float,
    *,
    feasible: bool,
    method: str,
) -> DaySchedule:
    """Evaluate a set of start slots and return the matching DaySchedule.

    Jobs that do not appear in starts are reported as dropped. Energy totals
    are in kWh and costs in Rs, all before any battery action.
    """
    load = load_from_starts(jobs, starts, fixed_load)
    import_kw, export_kw = grid_flows(load, solar)
    energy = float(np.sum(slot_cost_rate(load, solar, price, buyback)) * slot_hours)
    return DaySchedule(
        starts=dict(starts),
        dropped=[job.id for job in jobs if job.id not in starts],
        load_kw=load,
        import_kwh=float(np.sum(import_kw) * slot_hours),
        export_kwh=float(np.sum(export_kw) * slot_hours),
        energy_cost=energy,
        comfort_cost=comfort_cost(jobs, starts, slot_hours),
        feasible=feasible,
        method=method,
    )
