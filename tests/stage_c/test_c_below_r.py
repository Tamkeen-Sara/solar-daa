"""With c < r, the ILP must never import and export in the same slot.

Days are synthetic with illustrative prices (c below the buyback rate r).
"""

import numpy as np

from src.stage_c.ilp import ilp_schedule
from src.stage_c.synthetic import generate_day

from .random_small_days import random_small_day

TOL_KW = 1e-7


def _assert_no_simultaneous_flows(result) -> None:
    assert result.import_kw is not None and result.export_kw is not None
    both = (result.import_kw > TOL_KW) & (result.export_kw > TOL_KW)
    assert not np.any(both), f"import and export in slots {np.flatnonzero(both).tolist()}"


def test_c_below_r_small_random_days() -> None:
    checked = 0
    for seed in range(60):
        day, budget = random_small_day(seed, price_mode="below")
        result = ilp_schedule(day.jobs, day.fixed_load, day.solar, day.price, day.buyback, day.p_max,
                              budget, slot_hours=day.slot_hours, time_limit_s=30)
        if not result.schedule.feasible:
            continue
        checked += 1
        _assert_no_simultaneous_flows(result)
    assert checked >= 30


def test_c_below_r_synthetic_days() -> None:
    for seed in range(20):
        day = generate_day(seed, price_case="c_below_r")
        result = ilp_schedule(day.jobs, day.fixed_load, day.solar, day.price, day.buyback, day.p_max,
                              day.budget_kwh, slot_hours=day.slot_hours, time_limit_s=30)
        assert result.status == "optimal"
        _assert_no_simultaneous_flows(result)
        # The solver's flows must match the net load of the chosen schedule.
        net = result.schedule.load_kw - day.solar
        assert np.allclose(result.import_kw - result.export_kw, net, atol=1e-6)
