"""Greedy construction of a day schedule (C2, Algorithm 3).

Jobs are placed one at a time, largest and most tightly windowed first. Each
job goes to the cheapest start slot that keeps the load within the power cap.
A job with no feasible start is dropped.

The greedy step guarantees windows, a single continuous run per job and the
power cap (Lemma 3). It does not enforce the daily import budget, which the
dropping step in dropping.py handles.

Time is O(n log n + nT) and extra space is O(T + n).
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import numpy as np

from src.common.types import Job
from src.stage_c.model import POWER_TOL_KW, slot_cost_rate

# Two start costs closer than this, in Rs, are treated as a tie.
COST_TIE_TOL_RS = 1e-9


@dataclass
class GreedyResult:
    """The outcome of the greedy step.

    starts maps job id to start slot for kept jobs, dropped lists the ids of
    jobs with no feasible start, and load_kw is the total load in kW per slot.
    """

    starts: dict[int, int]
    dropped: list[int]
    load_kw: np.ndarray


def sliding_window_max(values: np.ndarray, width: int) -> np.ndarray:
    """Return the maximum of every window of `width` consecutive values.

    The result has length len(values) - width + 1, and entry t is
    max(values[t : t + width]). A monotone deque keeps candidate indices in
    decreasing order of value, so the whole pass is O(len(values)).
    """
    n = len(values)
    if width < 1 or width > n:
        raise ValueError(f"width must be between 1 and {n}, got {width}.")
    result = np.empty(n - width + 1, dtype=float)
    window: deque[int] = deque()
    for i in range(n):
        # Drop indices whose values can never be a window maximum again.
        while window and values[window[-1]] <= values[i]:
            window.pop()
        window.append(i)
        # Drop the front index once it has left the current window.
        if window[0] <= i - width:
            window.popleft()
        if i >= width - 1:
            result[i - width + 1] = values[window[0]]
    return result


def placement_order(jobs: list[Job], slot_hours: float) -> list[Job]:
    """Return the jobs sorted by E_j / (slack_j + 1), descending.

    E_j = power_kw * duration * slot_hours is the job's energy in kWh and
    slack_j = win_hi - win_lo is its window width in slots. Ties are broken by
    job id so the order is deterministic.
    """
    def priority(job: Job) -> float:
        energy_kwh = job.power_kw * job.duration * slot_hours
        return energy_kwh / (job.win_hi - job.win_lo + 1)

    return sorted(jobs, key=lambda job: (-priority(job), job.id))


def best_start(
    job: Job,
    load_kw: np.ndarray,
    solar: np.ndarray,
    price: np.ndarray,
    buyback: float,
    p_max: float,
    slot_hours: float,
) -> int | None:
    """Return the cheapest feasible start slot for one job, or None if none fits.

    The cost of start t is the change in energy cost in Rs from running the
    job in slots t to t + duration - 1, plus the deferral cost
    defer_weight * slot_hours * |t - pref_start|. A start is feasible when
    the load plus the job's power stays at or below p_max in every slot it
    covers. Ties go to the start closest to the preferred start, then to the
    earliest start.
    """
    d, lo, hi = job.duration, job.win_lo, job.win_hi
    p = job.power_kw

    # Marginal energy cost of adding power p in each slot, in Rs, and its prefix sums.
    delta = slot_hours * (
        slot_cost_rate(load_kw + p, solar, price, buyback) - slot_cost_rate(load_kw, solar, price, buyback)
    )
    prefix = np.concatenate(([0.0], np.cumsum(delta)))

    # Peak existing load over each candidate run, for starts lo to hi only.
    peak = sliding_window_max(load_kw[lo : hi + d], d)
    candidates = np.arange(lo, hi + 1)
    feasible = peak + p <= p_max + POWER_TOL_KW
    if not np.any(feasible):
        return None

    deviation = np.abs(candidates - job.pref_start)
    cost = prefix[candidates + d] - prefix[candidates] + job.defer_weight * slot_hours * deviation
    cost = np.where(feasible, cost, np.inf)

    best_cost = cost.min()
    tied = np.flatnonzero(cost <= best_cost + COST_TIE_TOL_RS)
    # Among tied starts, prefer the smallest deviation, then the earliest slot.
    chosen = tied[np.lexsort((candidates[tied], deviation[tied]))[0]]
    return int(candidates[chosen])


def greedy_place(
    jobs: list[Job],
    fixed_load: np.ndarray,
    solar: np.ndarray,
    price: np.ndarray,
    buyback: float,
    p_max: float,
    *,
    slot_hours: float = 1.0,
) -> GreedyResult:
    """Place every job greedily and return the starts, dropped ids and final load.

    fixed_load and solar are in kW per slot, price is in Rs/kWh per slot,
    buyback is in Rs/kWh, p_max is in kW and slot_hours is the slot length in
    hours. The import budget is not checked here.
    """
    load = np.array(fixed_load, dtype=float, copy=True)
    starts: dict[int, int] = {}
    dropped: list[int] = []
    for job in placement_order(jobs, slot_hours):
        start = best_start(job, load, solar, price, buyback, p_max, slot_hours)
        if start is None:
            dropped.append(job.id)
        else:
            starts[job.id] = start
            load[start : start + job.duration] += job.power_kw
    dropped.sort()
    return GreedyResult(starts=starts, dropped=dropped, load_kw=load)
