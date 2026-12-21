"""The public Stage C entry point: schedule one day (Section 5.6).

Methods:
- "greedy_sa" (production): greedy, then annealing. If imports exceed the
  budget, the knapsack DP picks the kept jobs, which are rescheduled and
  repaired until the budget holds.
- "greedy": the same without annealing.
- "ilp": the exact model, with dropping built in.
- "brute_force": full enumeration, for days with at most 6 jobs.

If the fixed load alone imports more than the budget, every method returns
feasible=False with every job dropped.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import numpy as np

from src.common.types import DaySchedule, Job
from src.stage_c.annealing import AnnealParams, anneal
from src.stage_c.brute_force import brute_force_schedule
from src.stage_c.config import load_config
from src.stage_c.dropping import BUDGET_TOL_KWH, DropOutcome, drop_to_budget
from src.stage_c.greedy import greedy_place
from src.stage_c.ilp import ILPResult, ilp_schedule
from src.stage_c.model import build_day_schedule, fixed_import_kwh

METHODS = ("greedy", "greedy_sa", "ilp", "brute_force")


@dataclass
class ScheduleDetails:
    """Extra information about one call, for experiments and logs.

    drop is set when the dropping step ran, and ilp is set for the ILP method.
    """

    schedule: DaySchedule
    drop: DropOutcome | None = None
    ilp: ILPResult | None = None


@lru_cache(maxsize=1)
def _default_config() -> dict[str, Any]:
    """Read config/stage_c.yaml once per process."""
    return load_config()


def schedule_day(jobs: list[Job], fixed_load: np.ndarray, solar: np.ndarray,
                 price: np.ndarray, buyback: float, p_max: float, budget_kwh: float,
                 *, slot_hours: float = 1.0, method: str = "greedy_sa",
                 seed: int = 0) -> DaySchedule:
    """Schedule the movable jobs of one day and return the DaySchedule.

    fixed_load and solar are in kW per slot, price is the import price in
    Rs/kWh per slot, buyback is in Rs/kWh, p_max is the inverter cap in kW,
    budget_kwh is the day's import budget G_d in kWh and slot_hours is the
    slot length in hours. The result is deterministic for a given seed.
    When feasible is True, import_kwh is at most budget_kwh.
    """
    return schedule_day_detailed(
        jobs, fixed_load, solar, price, buyback, p_max, budget_kwh,
        slot_hours=slot_hours, method=method, seed=seed,
    ).schedule


def schedule_day_detailed(
    jobs: list[Job],
    fixed_load: np.ndarray,
    solar: np.ndarray,
    price: np.ndarray,
    buyback: float,
    p_max: float,
    budget_kwh: float,
    *,
    slot_hours: float = 1.0,
    method: str = "greedy_sa",
    seed: int = 0,
    selector: str = "knapsack",
    anneal_params: AnnealParams | None = None,
    ilp_time_limit_s: float | None = None,
    config: dict[str, Any] | None = None,
) -> ScheduleDetails:
    """Run schedule_day and also return details of the dropping step or the ILP solve.

    The extra keyword arguments are for experiments: selector chooses the
    dropping method ("knapsack" or "density") for the heuristic methods,
    anneal_params and ilp_time_limit_s override the configuration, and
    config replaces config/stage_c.yaml. Units are as in schedule_day.
    """
    if method not in METHODS:
        raise ValueError(f"Unknown method {method!r}. Expected one of {METHODS}.")
    config = config if config is not None else _default_config()
    fixed_load = np.asarray(fixed_load, dtype=float)
    solar = np.asarray(solar, dtype=float)
    price = np.asarray(price, dtype=float)

    def finish(starts: dict[int, int], feasible: bool) -> DaySchedule:
        return build_day_schedule(
            jobs, starts, fixed_load, solar, price, buyback, slot_hours, feasible=feasible, method=method
        )

    # A budget below the fixed load's own imports cannot be met by any method.
    if fixed_import_kwh(fixed_load, solar, slot_hours) > budget_kwh + BUDGET_TOL_KWH:
        return ScheduleDetails(schedule=finish({}, feasible=False))

    if method == "ilp":
        time_limit = ilp_time_limit_s if ilp_time_limit_s is not None else float(config["ilp"]["time_limit_s"])
        result = ilp_schedule(jobs, fixed_load, solar, price, buyback, p_max, budget_kwh,
                              slot_hours=slot_hours, time_limit_s=time_limit)
        result.schedule.method = method
        return ScheduleDetails(schedule=result.schedule, ilp=result)

    if method == "brute_force":
        schedule = brute_force_schedule(jobs, fixed_load, solar, price, buyback, p_max, budget_kwh,
                                        slot_hours=slot_hours, max_jobs=int(config["brute_force"]["max_jobs"]))
        return ScheduleDetails(schedule=schedule)

    use_annealing = method == "greedy_sa"
    params = anneal_params if anneal_params is not None else AnnealParams.from_config(config)

    def place(subset: list[Job]) -> dict[int, int]:
        """Greedy placement of a set of jobs, refined by annealing for greedy_sa."""
        greedy = greedy_place(subset, fixed_load, solar, price, buyback, p_max, slot_hours=slot_hours)
        if not use_annealing:
            return greedy.starts
        refined = anneal(subset, greedy.starts, fixed_load, solar, price, buyback, p_max,
                         slot_hours=slot_hours, params=params, seed=seed)
        return refined.starts

    starts = place(jobs)
    schedule = finish(starts, feasible=True)
    if not math.isfinite(budget_kwh) or schedule.import_kwh <= budget_kwh + BUDGET_TOL_KWH:
        return ScheduleDetails(schedule=schedule)

    drop = drop_to_budget(
        jobs, starts, fixed_load, solar, budget_kwh, place,
        slot_hours=slot_hours, selector=selector,
        unit_kwh=float(config["dropping"]["knapsack_unit_kwh"]),
    )
    return ScheduleDetails(schedule=finish(drop.starts, feasible=True), drop=drop)
