"""The ILP objective must equal the brute-force objective on 200 random small days.

Days are synthetic with illustrative prices.
"""

import numpy as np
import pytest

from src.common.types import Job
from src.stage_c.brute_force import brute_force_schedule
from src.stage_c.ilp import ilp_schedule

from .random_small_days import random_small_day

N_DAYS = 200
TOL_RS = 1e-6


def _total(schedule) -> float:
    return schedule.energy_cost + schedule.comfort_cost


def test_ilp_vs_brute_force() -> None:
    feasible_days = 0
    for seed in range(N_DAYS):
        day, budget = random_small_day(seed)
        args = (day.jobs, day.fixed_load, day.solar, day.price, day.buyback, day.p_max, budget)
        exact = ilp_schedule(*args, slot_hours=day.slot_hours, time_limit_s=30)
        brute = brute_force_schedule(*args, slot_hours=day.slot_hours)

        assert exact.schedule.feasible == brute.feasible, f"seed {seed}"
        if not brute.feasible:
            assert exact.schedule.dropped == sorted(job.id for job in day.jobs)
            continue
        feasible_days += 1
        assert exact.status == "optimal", f"seed {seed}"
        assert abs(_total(exact.schedule) - _total(brute)) <= TOL_RS, f"seed {seed}"
        # The solver's own objective must agree with the recomputed cost.
        assert exact.objective == pytest.approx(_total(exact.schedule), abs=1e-5), f"seed {seed}"
        assert exact.schedule.import_kwh <= budget + 1e-9
    # Make sure the sample is not dominated by infeasible days.
    assert feasible_days >= N_DAYS // 2


def test_ilp_drops_job_when_budget_is_tight() -> None:
    """With no solar and a budget equal to the fixed load's imports, every job must be dropped."""
    n_slots = 4
    fixed = np.full(n_slots, 0.5)
    job = Job(0, "iron", 1, 1, 1.0, 0, 3, 1.0, 50.0)
    result = ilp_schedule([job], fixed, np.zeros(n_slots), np.full(n_slots, 30.0), 11.0, 5.0, 2.0)
    assert result.schedule.feasible
    assert result.schedule.dropped == [0]
    assert result.schedule.comfort_cost == pytest.approx(50.0)


def test_ilp_infeasible_when_fixed_load_exceeds_budget() -> None:
    n_slots = 4
    job = Job(0, "iron", 1, 1, 1.0, 0, 3, 1.0, 50.0)
    result = ilp_schedule([job], np.full(n_slots, 0.5), np.zeros(n_slots), np.full(n_slots, 30.0),
                          11.0, 5.0, 1.0)
    assert not result.schedule.feasible
    assert result.schedule.dropped == [0]
