"""Lemma 3 property tests for the greedy step.

Every kept job starts inside its window and runs once, continuously, and the
load never exceeds the power cap. Days are synthetic, with illustrative prices.
"""

import numpy as np
import pytest
from hypothesis import given, settings

from src.common.types import Job
from src.stage_c.greedy import best_start, greedy_place, placement_order
from src.stage_c.model import POWER_TOL_KW, build_day_schedule, load_from_starts, slot_cost_rate
from src.stage_c.synthetic import PRICE_CASES, generate_day, validate_day

from .strategies import RandomDay, random_days


def _job_fits(job: Job, start: int, load: np.ndarray, p_max: float) -> bool:
    """Return True if the job can start at `start` on top of `load` without breaking p_max."""
    return bool(np.all(load[start : start + job.duration] + job.power_kw <= p_max + POWER_TOL_KW))


def _check_lemma_3(jobs: list[Job], fixed_load: np.ndarray, p_max: float, result) -> None:
    ids = {job.id for job in jobs}
    # Every job is either kept or dropped, never both.
    assert set(result.starts) | set(result.dropped) == ids
    assert not set(result.starts) & set(result.dropped)

    for job in jobs:
        if job.id in result.starts:
            start = result.starts[job.id]
            assert isinstance(start, int)
            assert job.win_lo <= start <= job.win_hi
            assert start + job.duration <= len(fixed_load)

    # One continuous run per kept job: the returned load equals the fixed load
    # plus each kept job added once over its own slots.
    assert np.allclose(result.load_kw, load_from_starts(jobs, result.starts, fixed_load))
    assert np.all(result.load_kw <= p_max + POWER_TOL_KW)

    # Loads only grow during the greedy pass, so a job dropped for lack of
    # room must still have no feasible start in the final load.
    by_id = {job.id: job for job in jobs}
    for job_id in result.dropped:
        job = by_id[job_id]
        assert not any(
            _job_fits(job, t, result.load_kw, p_max) for t in range(job.win_lo, job.win_hi + 1)
        )


@settings(max_examples=300, deadline=None)
@given(random_days())
def test_greedy_lemma_3_on_random_days(day: RandomDay) -> None:
    result = greedy_place(
        day.jobs, day.fixed_load, day.solar, day.price, day.buyback, day.p_max, slot_hours=day.slot_hours
    )
    _check_lemma_3(day.jobs, day.fixed_load, day.p_max, result)


@pytest.mark.parametrize("slot_hours", [1.0, 0.25])
@pytest.mark.parametrize("price_case", sorted(PRICE_CASES))
def test_greedy_lemma_3_on_synthetic_days(slot_hours: float, price_case: str) -> None:
    for seed in range(100):
        day = generate_day(seed, slot_hours=slot_hours, price_case=price_case)
        assert validate_day(day) == []
        result = greedy_place(
            day.jobs, day.fixed_load, day.solar, day.price, day.buyback, day.p_max, slot_hours=day.slot_hours
        )
        _check_lemma_3(day.jobs, day.fixed_load, day.p_max, result)


@settings(max_examples=200, deadline=None)
@given(random_days(max_jobs=1))
def test_single_job_start_is_optimal(day: RandomDay) -> None:
    """With one job, the greedy start must be the cheapest feasible start found by enumeration."""
    if not day.jobs:
        return
    job = day.jobs[0]
    start = best_start(job, day.fixed_load, day.solar, day.price, day.buyback, day.p_max, day.slot_hours)

    def total_cost(t: int) -> float:
        schedule = build_day_schedule(
            [job], {job.id: t}, day.fixed_load, day.solar, day.price, day.buyback, day.slot_hours,
            feasible=True, method="greedy",
        )
        return schedule.energy_cost + schedule.comfort_cost

    feasible = [t for t in range(job.win_lo, job.win_hi + 1) if _job_fits(job, t, day.fixed_load, day.p_max)]
    if not feasible:
        assert start is None
        return
    assert start in feasible
    assert total_cost(start) <= min(total_cost(t) for t in feasible) + 1e-6


def test_placement_order_puts_large_tight_jobs_first() -> None:
    small_loose = Job(0, "a", 5, 1, 0.5, 0, 10, 1.0, 10.0)
    large_tight = Job(1, "b", 5, 2, 1.0, 5, 5, 1.0, 10.0)
    assert [job.id for job in placement_order([small_loose, large_tight], 1.0)] == [1, 0]


def test_greedy_prefers_solar_slots() -> None:
    """A flexible job should move into the solar slot when imports cost more than deferral."""
    n_slots = 6
    fixed = np.zeros(n_slots)
    solar = np.array([0.0, 0.0, 0.0, 0.0, 2.0, 0.0])
    price = np.full(n_slots, 30.0)
    job = Job(0, "pump", pref_start=1, duration=1, power_kw=1.0, win_lo=0, win_hi=5,
              defer_weight=1.0, drop_penalty=100.0)
    result = greedy_place([job], fixed, solar, price, 11.0, p_max=5.0)
    assert result.starts == {0: 4}
    assert np.all(slot_cost_rate(result.load_kw, solar, price, 11.0) <= 30.0)


def test_greedy_drops_job_that_cannot_fit() -> None:
    fixed = np.array([1.5, 1.5, 1.5])
    job = Job(0, "iron", 1, 1, 1.0, 0, 2, 1.0, 100.0)
    result = greedy_place([job], fixed, np.zeros(3), np.full(3, 30.0), 11.0, p_max=2.0)
    assert result.starts == {}
    assert result.dropped == [0]
