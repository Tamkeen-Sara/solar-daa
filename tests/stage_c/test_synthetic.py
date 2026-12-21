"""Tests for the M0 setup: package imports, configuration and the synthetic day generator.

All days here are synthetic and use illustrative prices.
"""

import math

import numpy as np
import pytest

from src.common.types import DaySchedule, Job
from src.stage_c.config import load_config
from src.stage_c.synthetic import (
    PRICE_CASES,
    fixed_only_import_kwh,
    generate_day,
    validate_day,
)


def test_shared_types_import() -> None:
    assert "starts" in DaySchedule.__dataclass_fields__
    assert "drop_penalty" in Job.__dataclass_fields__


def test_config_loads() -> None:
    config = load_config()
    assert config["ilp"]["time_limit_s"] == 60
    assert config["dropping"]["knapsack_unit_kwh"] == pytest.approx(0.01)
    assert config["annealing"]["cooling"] in ("geometric", "log")


@pytest.mark.parametrize("slot_hours", [1.0, 0.25])
@pytest.mark.parametrize("price_case", sorted(PRICE_CASES))
def test_generated_days_are_valid(slot_hours: float, price_case: str) -> None:
    for seed in range(200):
        day = generate_day(seed, slot_hours=slot_hours, price_case=price_case)
        assert validate_day(day) == [], f"seed {seed}"
        assert day.T == round(24 / slot_hours)
        assert 1 <= len(day.jobs) <= 12


def test_profiles_have_expected_shape() -> None:
    day = generate_day(0, n_jobs=3)
    assert np.all((day.fixed_load >= 0.3) & (day.fixed_load <= 0.8))
    # Solar is zero before 07:00 and after 17:00, and peaks near noon.
    assert np.all(day.solar[:7] == 0.0)
    assert np.all(day.solar[17:] == 0.0)
    assert int(np.argmax(day.solar)) in (11, 12)
    assert float(np.max(day.solar)) == pytest.approx(3.0, rel=0.02)


def test_job_count_and_prices() -> None:
    day = generate_day(5, n_jobs=7, price_case="c_below_r")
    assert len(day.jobs) == 7
    assert np.all(day.price == 9.0)
    assert day.buyback == 11.0
    assert math.isinf(day.budget_kwh)


def test_generator_is_deterministic() -> None:
    first = generate_day(42)
    second = generate_day(42)
    assert first.jobs == second.jobs
    assert np.array_equal(first.fixed_load, second.fixed_load)
    assert np.array_equal(first.solar, second.solar)


def test_fixed_only_imports_are_positive() -> None:
    # The fixed load at night has no solar, so it must import something.
    day = generate_day(1)
    assert fixed_only_import_kwh(day) > 0.0


def test_validate_day_reports_bad_window() -> None:
    day = generate_day(3, n_jobs=1)
    job = day.jobs[0]
    job.win_hi = day.T
    assert validate_day(day)
