import math
from pathlib import Path

import numpy as np
import pytest

from src.common.tariff import load_tariff
from src.common.types import HomeData, Job
from src.pipeline.stage_c_tables import home_tables
from src.stage_b.policy import Policy
from src.stage_d.battery import BatterySpec
from src.stage_d.evaluate import evaluate, evaluate_tables

ROOT = Path(__file__).resolve().parents[2]


def tiny_home():
    days = 2
    t = np.arange(24) + 0.5
    solar = np.clip(np.sin((t - 6) / 12 * np.pi), 0, None)
    jobs = [[Job(0, "washer", 18, 2, 1.0, 6, 20, 5.0, 100.0)] for _ in range(days)]
    return HomeData("tiny", np.full((days, 24), 0.4), jobs,
                    np.tile(solar, (days, 1)), np.array([1, 1]),
                    np.array([np.datetime64("2018-01-01"), np.datetime64("2018-01-02")]),
                    3.0, 1.0)


@pytest.fixture
def tariff():
    return load_tariff(str(ROOT / "config" / "tariffs.yaml"))


def test_zero_capacity_matches_stage_c_tables(tariff):
    home = tiny_home()
    zero = BatterySpec(0, 1.0, 0.0, 0.95, 0.95, 0.0)
    policy = Policy("current", 200, 6)
    got = evaluate_tables(home, 0.0, zero, tariff, policy, n_caps=4)
    expected = home_tables(home, tariff, 0.0, n_caps=4)
    for actual_table, expected_table in zip(got, expected):
        assert actual_table.keys() == expected_table.keys()
        for month in actual_table:
            assert actual_table[month].keys() == expected_table[month].keys()
            for cap in actual_table[month]:
                assert actual_table[month][cap] == pytest.approx(expected_table[month][cap])


def test_battery_tables_are_finite_and_respect_monthly_caps(tariff):
    home = tiny_home()
    battery = BatterySpec(2, 1.0, 2.0, 0.95, 0.95, 1.0)
    g, e, i = evaluate_tables(home, 2.0, battery, tariff, Policy("current", 200, 6), n_caps=4)
    for month in g:
        for cap in g[month]:
            assert math.isfinite(g[month][cap])
            assert math.isfinite(e[month][cap]) and e[month][cap] >= 0
            assert math.isfinite(i[month][cap]) and i[month][cap] <= cap + 1e-7


def test_evaluate_returns_stage_b_plan(tariff):
    result = evaluate(tiny_home(), 0.0, BatterySpec(0, 1.0, 0.0, 1.0, 1.0, 0.0),
                      tariff, Policy("current", 200, 6), n_caps=3)
    assert len(result.plan.plan.caps) == 1
    assert result.plan.plan.annual_cost >= 0
