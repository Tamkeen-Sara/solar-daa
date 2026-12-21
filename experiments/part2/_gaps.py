"""Helpers shared by the Part 2 experiments that compare heuristics with the ILP.

The day set is built from the synthetic generator, so every result is based
on synthetic days and illustrative prices. Each day belongs to one budget
group:

- "unconstrained": no import budget (budget_kwh is infinite), so no job is
  dropped for budget reasons.
- "budget": a binding budget, set to the fixed load's own imports plus a
  fraction of the total job energy (see synthetic.budget_from_fraction).

Importing this module also puts src/ on the import path.
"""

from __future__ import annotations

import math
import statistics
import time
from dataclasses import dataclass, replace

import _common  # noqa: F401  (puts src/ on the import path)
from _common import make_day

from src.common.types import DaySchedule, Job  # noqa: E402
from src.stage_c.schedule import ScheduleDetails, schedule_day_detailed  # noqa: E402
from src.stage_c.synthetic import SyntheticDay, budget_from_fraction  # noqa: E402

BUDGET_GROUPS = ("unconstrained", "budget")

# Fraction of the total job energy added to the fixed load's own imports to
# form the budget of a "budget" day. Illustrative.
DEFAULT_BUDGET_FRACTION = 0.3


@dataclass
class GapDay:
    """One day of an experiment, with its budget in kWh and its budget group."""

    index: int
    day: SyntheticDay
    budget_kwh: float
    group: str


def total_cost(schedule: DaySchedule) -> float:
    """Return the full daily objective in Rs: energy cost plus comfort cost."""
    return schedule.energy_cost + schedule.comfort_cost


def relative_gap(heuristic_cost: float, ilp_cost: float) -> float:
    """Return (heuristic - ILP) / |ILP| as a fraction, or NaN if the ILP cost is 0."""
    if ilp_cost == 0.0:
        return math.nan
    return (heuristic_cost - ilp_cost) / abs(ilp_cost)


def make_day_set(n_days: int, seed: int, group: str,
                 budget_fraction: float = DEFAULT_BUDGET_FRACTION,
                 price_case: str = "flat") -> list[GapDay]:
    """Build n_days synthetic days with 1 to 12 jobs each, deterministic for a given seed.

    Seeds are offset by group so the two groups use different days.
    """
    if group not in BUDGET_GROUPS:
        raise ValueError(f"Unknown group {group!r}. Expected one of {BUDGET_GROUPS}.")
    offset = 0 if group == "unconstrained" else 500_000
    days = []
    for i in range(n_days):
        day = make_day(seed + offset + i, price_case=price_case)
        budget = math.inf if group == "unconstrained" else budget_from_fraction(day, budget_fraction)
        days.append(GapDay(index=i, day=day, budget_kwh=budget, group=group))
    return days


def run_method(gap_day: GapDay, method: str, *, jobs: list[Job] | None = None,
               seed: int | None = None, **kwargs) -> tuple[ScheduleDetails, float]:
    """Run schedule_day_detailed on a day and return the details and the wall time in seconds.

    jobs replaces the day's jobs when given (used by the sensitivity
    experiments). Extra keyword arguments go to schedule_day_detailed.
    """
    day = gap_day.day
    started = time.perf_counter()
    details = schedule_day_detailed(
        jobs if jobs is not None else day.jobs, day.fixed_load, day.solar, day.price, day.buyback,
        day.p_max, gap_day.budget_kwh, slot_hours=day.slot_hours, method=method,
        seed=day.seed if seed is None else seed, **kwargs,
    )
    return details, time.perf_counter() - started


def scale_defer_weights(jobs: list[Job], factor: float) -> list[Job]:
    """Return copies of the jobs with every defer_weight multiplied by factor."""
    return [replace(job, defer_weight=job.defer_weight * factor) for job in jobs]


def change_windows(jobs: list[Job], delta: int, n_slots: int) -> list[Job]:
    """Return copies of the jobs with each side of every window moved out by delta slots.

    A positive delta widens the window and a negative delta shrinks it. The
    result is clipped so the window stays inside the day and still contains
    the preferred start.
    """
    changed = []
    for job in jobs:
        lo = min(job.pref_start, max(0, job.win_lo - delta))
        hi = max(job.pref_start, min(n_slots - job.duration, job.win_hi + delta))
        changed.append(replace(job, win_lo=lo, win_hi=hi))
    return changed


def summarise(values: list[float]) -> dict[str, float]:
    """Return the count, mean, median, 95th percentile and maximum of a list of numbers."""
    clean = sorted(v for v in values if not math.isnan(v))
    if not clean:
        return {"n": 0, "mean": math.nan, "median": math.nan, "p95": math.nan, "max": math.nan}
    p95_index = min(len(clean) - 1, math.ceil(0.95 * len(clean)) - 1)
    return {
        "n": len(clean),
        "mean": statistics.fmean(clean),
        "median": statistics.median(clean),
        "p95": clean[p95_index],
        "max": clean[-1],
    }
