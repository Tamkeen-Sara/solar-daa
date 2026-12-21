"""Stage A days through Stage C into Stage B tables, on a small hand-made home."""

import math
from pathlib import Path

import numpy as np
import pytest

from src.common.tariff import load_tariff
from src.common.types import HomeData, Job
from src.pipeline.stage_c_tables import cap_grid, daily_budgets, home_tables, month_days
from src.stage_b.planner import dp_plan

REPO = Path(__file__).resolve().parents[2]


def small_home(days_per_month: int = 3, months: tuple[int, ...] = (1, 2)) -> HomeData:
    """A home with a flat 0.5 kW fixed load and one 2 kW, 2 hour job per day at 18:00."""
    T = 24
    dates, month_of_day, jobs = [], [], []
    for m in months:
        for d in range(days_per_month):
            dates.append(np.datetime64(f"2018-{m:02d}-{d + 1:02d}"))
            month_of_day.append(m)
            jobs.append([Job(id=0, appliance="washing_machine", pref_start=18, duration=2,
                             power_kw=2.0, win_lo=6, win_hi=20, defer_weight=10.0,
                             drop_penalty=300.0)])
    n = len(dates)
    hours = np.arange(T) + 0.5
    sun = np.clip(np.sin((hours - 6) / 12 * np.pi), 0, None)
    return HomeData(home_id="small", fixed_load=np.full((n, T), 0.5), jobs=jobs,
                    solar_per_kw=np.tile(0.8 * sun, (n, 1)), month_of_day=np.array(month_of_day),
                    dates=np.array(dates), sanctioned_kw=4.0, slot_hours=1.0)


@pytest.fixture
def tariff():
    return load_tariff(str(REPO / "config" / "tariffs.yaml"))


def test_daily_budgets_keep_fixed_imports_and_sum_to_month():
    fixed = np.array([1.0, 2.0, 3.0])
    free = np.array([2.0, 2.0, 6.0])
    b = daily_budgets(fixed, free, 8.0)
    assert np.all(b >= fixed) and b.sum() == pytest.approx(8.0)
    # The day whose jobs add nothing gets no share of the slack.
    assert b[1] == pytest.approx(2.0)
    assert np.allclose(daily_budgets(fixed, free, 5.0), fixed)


def test_cap_grid():
    assert cap_grid(10.2, 50.0, 5) == [11, 21, 30, 40, 50]
    assert cap_grid(7.0, 7.0, 5) == [7]


def test_month_days_scales_partial_months():
    md = month_days(small_home(days_per_month=3))
    assert [x.month for x in md] == [1, 2]
    assert md[0].scale == pytest.approx(31 / 3) and md[1].scale == pytest.approx(28 / 3)


@pytest.mark.parametrize("pv_kw", [0.0, 3.0])
def test_tables_respect_caps_and_feed_stage_b(tariff, pv_kw):
    home = small_home()
    gamma, exports, imports = home_tables(home, tariff, pv_kw, n_caps=6)
    assert set(gamma) == {1, 2}
    for m in gamma:
        caps = sorted(gamma[m])
        assert len(caps) >= 2
        for u in caps:
            assert math.isfinite(gamma[m][u])
            assert imports[m][u] <= u + 1e-9
            assert exports[m][u] >= 0
        # The tightest cap drops or moves jobs, so it costs at least as much comfort.
        assert gamma[m][caps[0]] >= gamma[m][caps[-1]]
    res = dp_plan(gamma, exports, imports, tariff, 200, 6, 6, home.sanctioned_kw)
    assert len(res.plan.caps) == 2


def test_solar_moves_job_into_daylight(tariff):
    home = small_home()
    g0, e0, i0 = home_tables(home, tariff, 0.0, n_caps=3)
    g3, e3, i3 = home_tables(home, tariff, 3.0, n_caps=3)
    top0, top3 = max(i0[1]), max(i3[1])
    assert i3[1][top3] < i0[1][top0]
    assert e3[1][top3] > 0 and e0[1][top0] == 0
