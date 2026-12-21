"""A budget below the fixed load's own imports returns feasible=False with every job dropped.

Days are synthetic with illustrative prices.
"""

import pytest

from src.stage_c.schedule import METHODS, schedule_day
from src.stage_c.synthetic import budget_from_fraction, fixed_only_import_kwh, generate_day


@pytest.mark.parametrize("method", METHODS)
def test_infeasible_day(method: str) -> None:
    for seed in range(5):
        day = generate_day(seed, n_jobs=4)
        budget = fixed_only_import_kwh(day) - 0.05
        schedule = schedule_day(day.jobs, day.fixed_load, day.solar, day.price, day.buyback, day.p_max,
                                budget, method=method, seed=seed)
        assert schedule.feasible is False
        assert schedule.starts == {}
        assert schedule.dropped == sorted(job.id for job in day.jobs)
        assert schedule.comfort_cost == pytest.approx(sum(job.drop_penalty for job in day.jobs))
        assert schedule.method == method


@pytest.mark.parametrize("method", METHODS)
def test_budget_equal_to_fixed_imports_is_feasible(method: str) -> None:
    day = generate_day(9, n_jobs=4)
    budget = budget_from_fraction(day, 0.0)
    schedule = schedule_day(day.jobs, day.fixed_load, day.solar, day.price, day.buyback, day.p_max,
                            budget, method=method)
    assert schedule.feasible is True
    assert schedule.import_kwh <= budget + 1e-9
