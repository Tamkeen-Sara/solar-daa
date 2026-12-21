"""Simulated annealing refinement of the greedy schedule (C3, Algorithm 4).

The search starts from the greedy schedule and tries two kinds of move:
shifting one kept job to another start in its window, or swapping the starts
of two kept jobs when both stay inside their windows. A move that would break
the power cap is rejected. Other moves are accepted by the Metropolis rule.

Cost changes are computed incrementally from the slots the move touches, so
each iteration costs O(d_max) rather than O(T). Dropped jobs stay dropped;
dropping is handled by dropping.py. The best schedule seen is returned, so the
result never costs more than the greedy start.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

from src.common.types import Job
from src.stage_c.model import POWER_TOL_KW, comfort_cost, load_from_starts, slot_cost_rate

COOLING_SCHEDULES = ("geometric", "log")


@dataclass(frozen=True)
class AnnealParams:
    """Annealing settings.

    iterations is the iteration budget I. t0 and log_c are temperatures in
    Rs. alpha is the geometric cooling factor per iteration. shift_prob is the
    probability that a move is a shift rather than a swap.
    """

    iterations: int = 1000
    cooling: str = "geometric"
    t0: float = 50.0
    alpha: float = 0.995
    log_c: float = 50.0
    shift_prob: float = 0.8

    @classmethod
    def from_config(cls, config: dict[str, Any]) -> "AnnealParams":
        """Build the settings from the "annealing" section of config/stage_c.yaml."""
        section = config["annealing"]
        return cls(
            iterations=int(section["iterations"]),
            cooling=str(section["cooling"]),
            t0=float(section["t0"]),
            alpha=float(section["alpha"]),
            log_c=float(section["log_c"]),
            shift_prob=float(section["shift_prob"]),
        )

    def temperature(self, step: int) -> float:
        """Return the temperature in Rs at iteration `step`, counted from 0.

        Geometric cooling gives t0 * alpha ** step. Logarithmic cooling gives
        log_c / log(1 + t) with t = step + 1, so the first value is finite.
        """
        if self.cooling == "geometric":
            return self.t0 * self.alpha**step
        if self.cooling == "log":
            return self.log_c / math.log(2.0 + step)
        raise ValueError(f"Unknown cooling {self.cooling!r}. Expected one of {COOLING_SCHEDULES}.")


@dataclass
class AnnealResult:
    """The outcome of annealing.

    starts and dropped describe the best schedule found, load_kw is its total
    load per slot in kW, and cost is its energy plus comfort cost in Rs.
    initial_cost is the same cost for the starting schedule. accepted counts
    the accepted moves out of `iterations` attempted.
    """

    starts: dict[int, int]
    dropped: list[int]
    load_kw: np.ndarray
    cost: float
    initial_cost: float
    iterations: int
    accepted: int


def schedule_cost(
    jobs: list[Job],
    starts: dict[int, int],
    fixed_load: np.ndarray,
    solar: np.ndarray,
    price: np.ndarray,
    buyback: float,
    slot_hours: float,
) -> float:
    """Return the full daily objective in Rs: energy cost plus deferral and drop costs."""
    load = load_from_starts(jobs, starts, fixed_load)
    energy = float(np.sum(slot_cost_rate(load, solar, price, buyback)) * slot_hours)
    return energy + comfort_cost(jobs, starts, slot_hours)


def anneal(
    jobs: list[Job],
    initial_starts: dict[int, int],
    fixed_load: np.ndarray,
    solar: np.ndarray,
    price: np.ndarray,
    buyback: float,
    p_max: float,
    *,
    slot_hours: float = 1.0,
    params: AnnealParams = AnnealParams(),
    seed: int = 0,
) -> AnnealResult:
    """Refine a feasible schedule by simulated annealing and return the best one found.

    initial_starts maps job id to start slot for kept jobs, usually from the
    greedy step; jobs not in it stay dropped. Loads and solar are in kW per
    slot, prices in Rs/kWh, p_max in kW and slot_hours in hours. The search is
    deterministic for a given seed.
    """
    if params.cooling not in COOLING_SCHEDULES:
        raise ValueError(f"Unknown cooling {params.cooling!r}. Expected one of {COOLING_SCHEDULES}.")

    by_id = {job.id: job for job in jobs}
    kept = sorted(initial_starts)
    dropped = sorted(job.id for job in jobs if job.id not in initial_starts)
    starts = dict(initial_starts)

    # Plain Python lists make the per-slot arithmetic of each move cheap.
    load = [float(v) for v in load_from_starts(jobs, starts, fixed_load)]
    solar_l = [float(v) for v in solar]
    price_l = [float(v) for v in price]
    cap = p_max + POWER_TOL_KW

    def rate(tau: int, value: float) -> float:
        net = value - solar_l[tau]
        return price_l[tau] * net if net > 0.0 else buyback * net

    initial_cost = schedule_cost(jobs, starts, fixed_load, solar, price, buyback, slot_hours)
    current_cost = initial_cost
    best_cost = initial_cost
    best_starts = dict(starts)
    accepted = 0

    # All random numbers are drawn up front from one seeded generator.
    rng = np.random.default_rng(seed)
    n_iter = params.iterations
    u_kind, u_first, u_second, u_accept = rng.random((4, n_iter))

    for step in range(n_iter):
        if not kept:
            break
        # Build the move as a list of (job id, new start).
        if len(kept) < 2 or u_kind[step] < params.shift_prob:
            job = by_id[kept[int(u_first[step] * len(kept))]]
            width = job.win_hi - job.win_lo + 1
            if width < 2:
                continue
            # Pick a new start uniformly among the other starts in the window.
            offset = int(u_second[step] * (width - 1))
            new_start = job.win_lo + offset
            if new_start >= starts[job.id]:
                new_start += 1
            move = [(job.id, new_start)]
        else:
            i = int(u_first[step] * len(kept))
            j = int(u_second[step] * (len(kept) - 1))
            if j >= i:
                j += 1
            a, b = by_id[kept[i]], by_id[kept[j]]
            start_a, start_b = starts[a.id], starts[b.id]
            if start_a == start_b:
                continue
            if not (a.win_lo <= start_b <= a.win_hi and b.win_lo <= start_a <= b.win_hi):
                continue
            move = [(a.id, start_b), (b.id, start_a)]

        # Net power change per touched slot, and the deferral change.
        change: dict[int, float] = {}
        deferral_delta = 0.0
        for job_id, new_start in move:
            job = by_id[job_id]
            old_start = starts[job_id]
            for tau in range(old_start, old_start + job.duration):
                change[tau] = change.get(tau, 0.0) - job.power_kw
            for tau in range(new_start, new_start + job.duration):
                change[tau] = change.get(tau, 0.0) + job.power_kw
            deferral_delta += job.defer_weight * slot_hours * (
                abs(new_start - job.pref_start) - abs(old_start - job.pref_start)
            )

        if any(load[tau] + amount > cap for tau, amount in change.items() if amount > 0.0):
            continue

        energy_delta = slot_hours * sum(
            rate(tau, load[tau] + amount) - rate(tau, load[tau]) for tau, amount in change.items()
        )
        delta = energy_delta + deferral_delta

        temperature = params.temperature(step)
        if delta > 0.0 and (temperature <= 0.0 or u_accept[step] >= math.exp(-delta / temperature)):
            continue

        for tau, amount in change.items():
            load[tau] += amount
        for job_id, new_start in move:
            starts[job_id] = new_start
        current_cost += delta
        accepted += 1
        if current_cost < best_cost - 1e-12:
            best_cost = current_cost
            best_starts = dict(starts)

    # Recompute the best cost exactly, so rounding drift from the running sum
    # cannot leak into the result.
    best_load = load_from_starts(jobs, best_starts, fixed_load)
    exact_best = schedule_cost(jobs, best_starts, fixed_load, solar, price, buyback, slot_hours)
    if exact_best > initial_cost:
        # Only rounding can cause this; fall back to the starting schedule.
        best_starts, exact_best = dict(initial_starts), initial_cost
        best_load = load_from_starts(jobs, best_starts, fixed_load)

    return AnnealResult(
        starts=best_starts,
        dropped=dropped,
        load_kw=best_load,
        cost=exact_best,
        initial_cost=initial_cost,
        iterations=n_iter,
        accepted=accepted,
    )
