"""Job dropping when a day's grid imports exceed its budget (Section 5.5).

Each scheduled job is an item. Its weight is the grid energy it adds at its
current placement, given the other kept jobs, in integer units (default
0.01 kWh). Its value is its drop penalty in Rs, which is the cost avoided by
keeping it. The capacity is the budget left after the fixed load's own
imports. Two selectors are offered: the knapsack DP (C1, Algorithm 5) and the
value-density greedy (C2). The ILP in ilp.py is the third method.

Weights are only an approximation, because jobs share the same solar output.
After selection the kept jobs are rescheduled, and if the budget still does
not hold, the kept job with the lowest value per kWh is dropped and the day is
rescheduled again. This is the repair loop.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

from src.common.types import Job
from src.stage_c.model import fixed_import_kwh, grid_flows, load_from_starts

logger = logging.getLogger(__name__)

DEFAULT_UNIT_KWH = 0.01
SELECTORS = ("knapsack", "density")

# Tolerance, in kWh, when comparing imports with the budget.
BUDGET_TOL_KWH = 1e-9


@dataclass
class KnapsackResult:
    """The chosen items (indices into the input lists) and their total value."""

    chosen: list[int]
    value: float


@dataclass
class DropOutcome:
    """The result of dropping jobs to meet the budget.

    starts maps kept job ids to start slots after the final reschedule.
    selected lists the ids the selector chose to keep, before any repair.
    repair_rounds counts how many extra drops the repair loop needed, which is
    also the number of times it ran past the first reschedule. import_kwh is
    the final day's grid import in kWh.
    """

    starts: dict[int, int]
    selected: list[int]
    selector: str
    capacity_units: int
    repair_rounds: int
    import_kwh: float
    repair_dropped: list[int] = field(default_factory=list)


def knapsack_dp(weights: list[int], values: list[float], capacity: int) -> KnapsackResult:
    """Solve the 0/1 knapsack exactly and return the chosen items (Algorithm 5).

    weights are non-negative integers and capacity is a non-negative integer
    in the same units. A 1D value array is updated item by item in descending
    capacity order; the update is written with numpy slices, which read the
    values from before the current item and so give the same result as the
    descending loop. A keep table records each improvement so the chosen set
    can be recovered. Time is O(nW) and space is O(nW).
    """
    if capacity < 0:
        raise ValueError("capacity must be non-negative.")
    n = len(weights)
    best = np.zeros(capacity + 1)
    keep = np.zeros((n, capacity + 1), dtype=bool)
    for i, (weight, value) in enumerate(zip(weights, values)):
        if weight < 0:
            raise ValueError("weights must be non-negative.")
        if weight > capacity:
            continue
        candidate = best[: capacity + 1 - weight] + value
        # An item of zero weight costs nothing, so it is always kept.
        improves = candidate >= best[weight:] if weight == 0 else candidate > best[weight:]
        best[weight:] = np.where(improves, candidate, best[weight:])
        keep[i, weight:] = improves

    # Walk the items backwards from full capacity to recover the chosen set.
    chosen: list[int] = []
    remaining = capacity
    for i in range(n - 1, -1, -1):
        if keep[i, remaining]:
            chosen.append(i)
            remaining -= weights[i]
    chosen.reverse()
    return KnapsackResult(chosen=chosen, value=float(best[capacity]))


def density_greedy(weights: list[int], values: list[float], capacity: int) -> KnapsackResult:
    """Keep items in order of value per unit weight, descending, while they fit (C2).

    Items of zero weight come first. An item that does not fit is skipped and
    later, lighter items are still tried. Ties are broken by index.
    """
    def density(i: int) -> float:
        return math.inf if weights[i] == 0 else values[i] / weights[i]

    order = sorted(range(len(weights)), key=lambda i: (-density(i), i))
    chosen: list[int] = []
    used = 0
    for i in order:
        if used + weights[i] <= capacity:
            chosen.append(i)
            used += weights[i]
    chosen.sort()
    return KnapsackResult(chosen=chosen, value=float(sum(values[i] for i in chosen)))


def import_kwh(load_kw: np.ndarray, solar: np.ndarray, slot_hours: float) -> float:
    """Return the day's grid import in kWh for a given total load."""
    imports, _ = grid_flows(load_kw, solar)
    return float(np.sum(imports) * slot_hours)


def marginal_imports(
    jobs: list[Job],
    starts: dict[int, int],
    fixed_load: np.ndarray,
    solar: np.ndarray,
    slot_hours: float,
) -> dict[int, float]:
    """Return, for every kept job, the grid energy in kWh it adds given the other kept jobs.

    This is the day's import with all kept jobs minus the import with that
    one job removed. It is never negative.
    """
    load = load_from_starts(jobs, starts, fixed_load)
    total = import_kwh(load, solar, slot_hours)
    result: dict[int, float] = {}
    for job in jobs:
        start = starts.get(job.id)
        if start is None:
            continue
        without = load.copy()
        without[start : start + job.duration] -= job.power_kw
        result[job.id] = max(0.0, total - import_kwh(without, solar, slot_hours))
    return result


def to_units(energy_kwh: float, unit_kwh: float) -> int:
    """Convert an item weight in kWh to integer units, rounding up so the budget stays safe."""
    return max(0, math.ceil(energy_kwh / unit_kwh - 1e-9))


def drop_to_budget(
    jobs: list[Job],
    starts: dict[int, int],
    fixed_load: np.ndarray,
    solar: np.ndarray,
    budget_kwh: float,
    reschedule: Callable[[list[Job]], dict[int, int]],
    *,
    slot_hours: float = 1.0,
    selector: str = "knapsack",
    unit_kwh: float = DEFAULT_UNIT_KWH,
) -> DropOutcome:
    """Choose which scheduled jobs to keep so the day's imports fit the budget.

    starts is the current schedule (job id to start slot). reschedule takes a
    list of jobs and returns new starts for them; it is the greedy step,
    optionally followed by annealing. The budget is in kWh and must be at
    least the fixed load's own imports. Jobs missing from starts stay dropped.
    """
    if selector not in SELECTORS:
        raise ValueError(f"Unknown selector {selector!r}. Expected one of {SELECTORS}.")
    base_kwh = fixed_import_kwh(fixed_load, solar, slot_hours)
    if base_kwh > budget_kwh + BUDGET_TOL_KWH:
        raise ValueError("The fixed load alone exceeds the budget; the day is infeasible.")

    by_id = {job.id: job for job in jobs}
    placed = [job for job in jobs if job.id in starts]
    weights_kwh = marginal_imports(placed, starts, fixed_load, solar, slot_hours)
    weights = [to_units(weights_kwh[job.id], unit_kwh) for job in placed]
    values = [job.drop_penalty for job in placed]
    capacity = int(math.floor((budget_kwh - base_kwh) / unit_kwh + 1e-9))

    choose = knapsack_dp if selector == "knapsack" else density_greedy
    picked = choose(weights, values, capacity)
    kept_ids = [placed[i].id for i in picked.chosen]
    selected = list(kept_ids)

    repair_dropped: list[int] = []
    while True:
        kept_jobs = [by_id[job_id] for job_id in kept_ids]
        new_starts = reschedule(kept_jobs)
        load = load_from_starts(kept_jobs, new_starts, fixed_load)
        day_import = import_kwh(load, solar, slot_hours)
        if day_import <= budget_kwh + BUDGET_TOL_KWH:
            break
        # Drop the kept job with the lowest value per kWh of added import.
        # Some placed job always adds a positive amount while imports exceed
        # the fixed load's own imports, so this loop ends.
        placed_now = [by_id[job_id] for job_id in kept_ids if job_id in new_starts]
        current = marginal_imports(placed_now, new_starts, fixed_load, solar, slot_hours)
        victim = min(
            (job for job in placed_now if current[job.id] > 0.0),
            key=lambda job: (job.drop_penalty / current[job.id], job.id),
        )
        kept_ids.remove(victim.id)
        repair_dropped.append(victim.id)

    if repair_dropped:
        logger.debug("Repair loop dropped %d extra job(s): %s", len(repair_dropped), repair_dropped)
    return DropOutcome(
        starts=new_starts,
        selected=selected,
        selector=selector,
        capacity_units=capacity,
        repair_rounds=len(repair_dropped),
        import_kwh=day_import,
        repair_dropped=repair_dropped,
    )
