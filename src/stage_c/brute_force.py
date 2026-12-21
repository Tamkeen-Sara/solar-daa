"""Brute-force search over every schedule of a small day (C4, cross-check).

Every job is either dropped or started at one slot in its window, and every
combination is tried. Combinations that exceed the power cap or the import
budget are rejected and the cheapest of the rest is kept. The search space
grows as the product of (window size + 1) over jobs, so this is only meant for
days with at most 6 jobs and is used only to test the ILP.
"""

from __future__ import annotations

import numpy as np

from src.common.types import DaySchedule, Job
from src.stage_c.model import POWER_TOL_KW, build_day_schedule, grid_flows, slot_cost_rate

# Default limit on the number of jobs, matching config/stage_c.yaml.
DEFAULT_MAX_JOBS = 6

# Tolerance, in kWh, when comparing imports with the budget.
BUDGET_TOL_KWH = 1e-9


def brute_force_schedule(
    jobs: list[Job],
    fixed_load: np.ndarray,
    solar: np.ndarray,
    price: np.ndarray,
    buyback: float,
    p_max: float,
    budget_kwh: float,
    *,
    slot_hours: float = 1.0,
    max_jobs: int = DEFAULT_MAX_JOBS,
) -> DaySchedule:
    """Return the cheapest schedule found by full enumeration.

    Inputs use the same units as schedule_day: kW per slot for loads and
    solar, Rs/kWh for prices, kW for p_max, kWh for the budget and hours for
    slot_hours. The cost compared is energy cost plus comfort cost, in Rs.
    If no combination meets the budget and the power cap, the result has
    feasible=False and every job dropped.
    """
    if len(jobs) > max_jobs:
        raise ValueError(f"Brute force is limited to {max_jobs} jobs, got {len(jobs)}.")

    load = np.array(fixed_load, dtype=float, copy=True)
    current: dict[int, int] = {}
    best_cost = np.inf
    best_starts: dict[int, int] | None = None

    def total_cost() -> float:
        energy = float(np.sum(slot_cost_rate(load, solar, price, buyback)) * slot_hours)
        comfort = 0.0
        for job in jobs:
            start = current.get(job.id)
            if start is None:
                comfort += job.drop_penalty
            else:
                comfort += job.defer_weight * slot_hours * abs(start - job.pref_start)
        return energy + comfort

    def visit(index: int) -> None:
        nonlocal best_cost, best_starts
        if index == len(jobs):
            import_kw, _ = grid_flows(load, solar)
            if float(np.sum(import_kw) * slot_hours) > budget_kwh + BUDGET_TOL_KWH:
                return
            cost = total_cost()
            if cost < best_cost:
                best_cost = cost
                best_starts = dict(current)
            return

        job = jobs[index]
        # Option 1: drop the job.
        visit(index + 1)
        # Option 2: start it at each slot of its window. The cap is checked on
        # the slots the job covers, so a fixed load above the cap in some
        # other slot does not make the day infeasible, as in the greedy step.
        for start in range(job.win_lo, job.win_hi + 1):
            run = slice(start, start + job.duration)
            load[run] += job.power_kw
            if np.all(load[run] <= p_max + POWER_TOL_KW):
                current[job.id] = start
                visit(index + 1)
                del current[job.id]
            load[run] -= job.power_kw

    visit(0)

    feasible = best_starts is not None
    return build_day_schedule(
        jobs, best_starts if feasible else {}, fixed_load, solar, price, buyback, slot_hours,
        feasible=feasible, method="brute_force",
    )
