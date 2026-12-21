"""Real days for Stage C's experiments, on a small hand-made home."""

import math
from pathlib import Path

import numpy as np
import pytest

from src.common.tariff import load_tariff, marginal_price
from src.pipeline import real_days
from src.pipeline.real_days import RealDays
from src.stage_c.schedule import schedule_day
from src.stage_c.synthetic import budget_from_fraction, validate_day
from tests.pipeline.test_stage_c_tables import small_home

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def tariff():
    return load_tariff(str(REPO / "config" / "tariffs.yaml"))


@pytest.fixture
def fake_home(monkeypatch):
    home = small_home(days_per_month=4)
    home.jobs[2] = []  # a day without jobs is never picked
    monkeypatch.setattr(real_days, "load_home", lambda _h, _s=1.0: home)
    return home


def test_days_are_valid_stage_c_inputs(fake_home, tariff):
    src = RealDays("small", 3.0, tariff)
    assert len(src) == len(fake_home.dates) - 1
    for k in range(len(src)):
        day = src(k)
        assert day.jobs and validate_day(day) == []
        assert day.p_max == fake_home.sanctioned_kw and math.isinf(day.budget_kwh)
        np.testing.assert_allclose(day.solar, fake_home.solar_per_kw[day.seed] * 3.0)
        assert day.buyback == tariff.buyback_rs_per_kwh


def test_seed_picks_each_day_once_then_repeats(fake_home, tariff):
    src = RealDays("small", 0.0, tariff)
    picked = [src(s).seed for s in range(len(src))]
    assert sorted(picked) == sorted(set(picked)) and 2 not in picked
    assert src(len(src)).seed == picked[0]
    assert [RealDays("small", 0.0, tariff)(s).seed for s in range(3)] == picked[:3]


def test_price_is_marginal_price_of_month_demand(fake_home, tariff):
    day = RealDays("small", 0.0, tariff)(0)
    # 0.5 kW all day plus a 4 kWh job is 16 kWh a day, about 500 units a month.
    assert np.all(day.price == marginal_price(16 * 31, False, tariff))


def test_scheduler_runs_on_real_days_with_a_budget(fake_home, tariff):
    day = RealDays("small", 3.0, tariff)(1)
    budget = budget_from_fraction(day, 0.0)
    r = schedule_day(day.jobs, day.fixed_load, day.solar, day.price, day.buyback, day.p_max,
                     budget, slot_hours=day.slot_hours)
    assert r.feasible and r.import_kwh <= budget + 1e-9


def test_home_without_jobs_is_refused(monkeypatch, tariff):
    home = small_home()
    home.jobs = [[] for _ in home.jobs]
    monkeypatch.setattr(real_days, "load_home", lambda _h, _s=1.0: home)
    with pytest.raises(ValueError, match="no movable jobs"):
        RealDays("small", 0.0, tariff)


def test_wrong_slot_length_is_refused(fake_home, tariff):
    with pytest.raises(ValueError, match="slots"):
        RealDays("small", 0.0, tariff)(0, slot_hours=0.25)
