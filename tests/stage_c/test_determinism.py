"""The same inputs and seed must give an identical DaySchedule.

Days are synthetic with illustrative prices.
"""

import numpy as np
import pytest

from src.common.types import DaySchedule
from src.stage_c.schedule import METHODS, schedule_day
from src.stage_c.synthetic import budget_from_fraction, generate_day


def _assert_identical(first: DaySchedule, second: DaySchedule) -> None:
    assert first.starts == second.starts
    assert first.dropped == second.dropped
    assert np.array_equal(first.load_kw, second.load_kw)
    assert first.import_kwh == second.import_kwh
    assert first.export_kwh == second.export_kwh
    assert first.energy_cost == second.energy_cost
    assert first.comfort_cost == second.comfort_cost
    assert first.feasible == second.feasible
    assert first.method == second.method


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize("fraction", [None, 0.2])
def test_determinism(method: str, fraction: float | None) -> None:
    n_jobs = 3 if method == "brute_force" else 10
    for seed in range(5):
        day = generate_day(seed, n_jobs=n_jobs)
        budget = day.budget_kwh if fraction is None else budget_from_fraction(day, fraction)
        args = (day.jobs, day.fixed_load, day.solar, day.price, day.buyback, day.p_max, budget)
        first = schedule_day(*args, method=method, seed=seed)
        second = schedule_day(*args, method=method, seed=seed)
        _assert_identical(first, second)


def test_positional_call_matches_agreed_signature() -> None:
    """Teammates call schedule_day positionally with the seven agreed arguments."""
    day = generate_day(1, n_jobs=3)
    schedule = schedule_day(day.jobs, day.fixed_load, day.solar, day.price, day.buyback, day.p_max,
                            day.budget_kwh)
    assert isinstance(schedule, DaySchedule)
    assert schedule.method == "greedy_sa"
