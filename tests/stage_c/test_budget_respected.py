"""For every method, a feasible schedule never imports more than the budget.

Days are synthetic with illustrative prices.
"""

import math

import numpy as np
import pytest

from src.stage_c.model import fixed_import_kwh, load_from_starts
from src.stage_c.schedule import METHODS, schedule_day, schedule_day_detailed
from src.stage_c.synthetic import budget_from_fraction, generate_day

from .random_small_days import random_small_day

TOL_KWH = 1e-9


def _check_schedule(schedule, day, budget: float) -> None:
    ids = {job.id for job in day.jobs}
    assert set(schedule.starts) | set(schedule.dropped) == ids
    assert not set(schedule.starts) & set(schedule.dropped)
    assert np.allclose(schedule.load_kw, load_from_starts(day.jobs, schedule.starts, day.fixed_load))
    if schedule.feasible:
        assert schedule.import_kwh <= budget + TOL_KWH
    else:
        assert fixed_import_kwh(day.fixed_load, day.solar, day.slot_hours) > budget


@pytest.mark.parametrize("method", METHODS)
def test_budget_respected_small_random_days(method: str) -> None:
    for seed in range(60):
        day, budget = random_small_day(seed)
        schedule = schedule_day(day.jobs, day.fixed_load, day.solar, day.price, day.buyback, day.p_max,
                                budget, slot_hours=day.slot_hours, method=method, seed=seed)
        assert schedule.method == method
        _check_schedule(schedule, day, budget)


@pytest.mark.parametrize("method", ["greedy", "greedy_sa"])
@pytest.mark.parametrize("selector", ["knapsack", "density"])
def test_budget_respected_tight_synthetic_days(method: str, selector: str) -> None:
    dropping_ran = 0
    for seed in range(80):
        day = generate_day(seed, price_case="flat" if seed % 2 else "c_below_r")
        budget = budget_from_fraction(day, [0.0, 0.1, 0.3, 0.6][seed % 4])
        details = schedule_day_detailed(day.jobs, day.fixed_load, day.solar, day.price, day.buyback,
                                        day.p_max, budget, method=method, seed=seed, selector=selector)
        _check_schedule(details.schedule, day, budget)
        assert details.schedule.feasible
        if details.drop is not None:
            dropping_ran += 1
            assert details.drop.import_kwh <= budget + TOL_KWH
            # Repair only ever removes jobs that the selector had kept.
            assert set(details.drop.repair_dropped) <= set(details.drop.selected)
    # The tight budgets must actually exercise the dropping step.
    assert dropping_ran >= 20


def test_ilp_on_tight_synthetic_days() -> None:
    for seed in range(10):
        day = generate_day(seed, n_jobs=8)
        budget = budget_from_fraction(day, 0.1)
        schedule = schedule_day(day.jobs, day.fixed_load, day.solar, day.price, day.buyback, day.p_max,
                                budget, method="ilp")
        _check_schedule(schedule, day, budget)
        assert schedule.feasible


def test_ilp_drops_no_more_value_than_heuristics() -> None:
    """The ILP optimum must never cost more than any heuristic schedule."""
    for seed in range(10):
        day = generate_day(100 + seed, n_jobs=8)
        budget = budget_from_fraction(day, 0.2)
        totals = {}
        for method in ("greedy", "greedy_sa", "ilp"):
            schedule = schedule_day(day.jobs, day.fixed_load, day.solar, day.price, day.buyback, day.p_max,
                                    budget, method=method)
            totals[method] = schedule.energy_cost + schedule.comfort_cost
        assert totals["ilp"] <= totals["greedy"] + 1e-6
        assert totals["ilp"] <= totals["greedy_sa"] + 1e-6


def test_unlimited_budget_drops_nothing() -> None:
    day = generate_day(4, n_jobs=6)
    details = schedule_day_detailed(day.jobs, day.fixed_load, day.solar, day.price, day.buyback,
                                    day.p_max, math.inf)
    assert details.drop is None
    assert details.schedule.dropped == []


def test_unknown_method_is_rejected() -> None:
    day = generate_day(0, n_jobs=1)
    with pytest.raises(ValueError):
        schedule_day(day.jobs, day.fixed_load, day.solar, day.price, day.buyback, day.p_max, 10.0,
                     method="tabu")
