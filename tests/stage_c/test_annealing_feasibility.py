"""Property tests for simulated annealing.

After annealing, every kept job still starts inside its window and runs once,
continuously, and the load never exceeds the power cap. Annealing never
returns a cost above its greedy starting cost. Days are synthetic with
illustrative prices.
"""

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from src.stage_c.annealing import AnnealParams, anneal, schedule_cost
from src.stage_c.config import load_config
from src.stage_c.greedy import greedy_place
from src.stage_c.ilp import ilp_schedule
from src.stage_c.model import POWER_TOL_KW, load_from_starts
from src.stage_c.synthetic import PRICE_CASES, generate_day

from .strategies import RandomDay, random_days

COOLINGS = ("geometric", "log")


def _run(day, cooling: str, seed: int = 0, iterations: int = 500):
    greedy = greedy_place(day.jobs, day.fixed_load, day.solar, day.price, day.buyback, day.p_max,
                          slot_hours=day.slot_hours)
    params = AnnealParams(iterations=iterations, cooling=cooling)
    result = anneal(day.jobs, greedy.starts, day.fixed_load, day.solar, day.price, day.buyback, day.p_max,
                    slot_hours=day.slot_hours, params=params, seed=seed)
    return greedy, result


def _check(day, greedy, result) -> None:
    ids = {job.id for job in day.jobs}
    assert set(result.starts) | set(result.dropped) == ids
    assert not set(result.starts) & set(result.dropped)
    # Annealing only moves jobs; it never drops or adds one.
    assert sorted(result.dropped) == greedy.dropped
    for job in day.jobs:
        if job.id in result.starts:
            start = result.starts[job.id]
            assert isinstance(start, int)
            assert job.win_lo <= start <= job.win_hi
            assert start + job.duration <= len(day.fixed_load)
    assert np.allclose(result.load_kw, load_from_starts(day.jobs, result.starts, day.fixed_load))
    assert np.all(result.load_kw <= day.p_max + POWER_TOL_KW)

    greedy_cost = schedule_cost(day.jobs, greedy.starts, day.fixed_load, day.solar, day.price,
                                day.buyback, day.slot_hours)
    assert result.initial_cost == pytest.approx(greedy_cost, abs=1e-9)
    assert result.cost <= greedy_cost + 1e-9
    # The reported cost must equal a full recomputation, which checks the
    # incremental cost updates.
    assert result.cost == pytest.approx(
        schedule_cost(day.jobs, result.starts, day.fixed_load, day.solar, day.price, day.buyback,
                      day.slot_hours),
        abs=1e-9,
    )


@settings(max_examples=200, deadline=None)
@given(random_days(), st.sampled_from(COOLINGS), st.integers(min_value=0, max_value=1000))
def test_annealing_properties_on_random_days(day: RandomDay, cooling: str, seed: int) -> None:
    greedy, result = _run(day, cooling, seed)
    _check(day, greedy, result)


@pytest.mark.parametrize("cooling", COOLINGS)
@pytest.mark.parametrize("price_case", sorted(PRICE_CASES))
def test_annealing_properties_on_synthetic_days(cooling: str, price_case: str) -> None:
    for seed in range(60):
        day = generate_day(seed, price_case=price_case)
        greedy, result = _run(day, cooling, seed)
        _check(day, greedy, result)


def test_annealing_tracks_running_cost() -> None:
    """The incremental running cost must match a full recomputation after many accepted moves."""
    day = generate_day(7, n_jobs=12)
    greedy, result = _run(day, "log", iterations=5000)
    assert result.accepted > 0
    _check(day, greedy, result)


def test_annealing_is_deterministic() -> None:
    day = generate_day(11, n_jobs=10)
    _, first = _run(day, "geometric", seed=3)
    _, second = _run(day, "geometric", seed=3)
    assert first.starts == second.starts
    assert first.cost == second.cost
    assert first.accepted == second.accepted


def test_annealing_never_worse_than_ilp_bound() -> None:
    """The annealed cost can never beat the exact optimum, and on average it improves on greedy."""
    improved = 0
    for seed in range(15):
        day = generate_day(seed, n_jobs=8)
        greedy, result = _run(day, "geometric", seed, iterations=2000)
        exact = ilp_schedule(day.jobs, day.fixed_load, day.solar, day.price, day.buyback, day.p_max,
                             day.budget_kwh, slot_hours=day.slot_hours, time_limit_s=30)
        optimum = exact.schedule.energy_cost + exact.schedule.comfort_cost
        assert result.cost >= optimum - 1e-6
        improved += result.cost < result.initial_cost - 1e-9
    assert improved >= 1


def test_params_from_config() -> None:
    params = AnnealParams.from_config(load_config())
    assert params.cooling in COOLINGS
    assert params.iterations > 0
    assert params.temperature(0) > params.temperature(100)


def test_unknown_cooling_is_rejected() -> None:
    day = generate_day(0, n_jobs=2)
    with pytest.raises(ValueError):
        anneal(day.jobs, {}, day.fixed_load, day.solar, day.price, day.buyback, day.p_max,
               params=AnnealParams(cooling="linear"))
