"""Stage A pipeline tests.

The synthetic test builds a fake PRECON home in a temporary folder with a stub
PVGIS series, so it needs neither the real data nor the network. Tests marked
`data` use the real PRECON files and are skipped when they are absent.
"""

import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import src.stage_a.pipeline as pl
from src.common.types import HomeData
from src.stage_a.solar import SolarSeries

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def fake_home(tmp_path, monkeypatch):
    days = 3
    t = pd.date_range("2019-03-01", periods=days * 1440, freq="min")
    pump = np.zeros(t.size)
    pump[8 * 60:8 * 60 + 45] = 0.75          # day 1, 08:00 to 08:45
    pump[1440 + 23 * 60 + 30:1440 + 24 * 60 + 20] = 0.75  # day 2, crosses midnight
    fridge = np.full(t.size, 0.1)
    usage = pump + fridge + 0.4
    df = pd.DataFrame({"Date_Time": t.astype(str), "Usage_kW": usage, "WP_kW": pump,
                       "Refrigerator_kW": fridge})
    raw = tmp_path / "raw" / "precon"
    raw.mkdir(parents=True)
    df.to_csv(raw / "HouseX.csv", index=False)
    monkeypatch.setattr(pl, "RAW_DIR", tmp_path / "raw")
    monkeypatch.setattr(pl, "PROCESSED_DIR", tmp_path / "processed")
    monkeypatch.setattr(pl, "CONFIG_PATH", REPO / "config" / "appliances.yaml")

    hours = pd.date_range("2019-01-01", "2019-12-31 23:00", freq="h")
    solar = pd.Series(np.where((hours.hour >= 7) & (hours.hour < 17), 0.5, 0.0), index=hours)
    monkeypatch.setattr(pl, "fetch_pvgis",
                        lambda site, years: SolarSeries(site, solar, "stub", years, True))
    return usage


def test_build_and_cache(fake_home, tmp_path):
    h = pl.build_home("HouseX", 1.0)
    assert isinstance(h, HomeData)
    assert h.fixed_load.shape == (3, 24) and h.solar_per_kw.shape == (3, 24)
    assert h.month_of_day.tolist() == [3, 3, 3]
    assert h.dates.dtype == np.dtype("datetime64[D]")
    assert h.sanctioned_kw == math.ceil(fake_home.max())
    assert h.solar_per_kw[0, 10] == 0.5 and h.solar_per_kw[0, 3] == 0.0

    pumps = [j for day in h.jobs for j in day]
    assert len(pumps) == 2
    first = h.jobs[0][0]
    assert (first.pref_start, first.duration) == (8, 1)
    assert first.power_kw == pytest.approx(0.75)
    late = h.jobs[1][0]
    assert late.pref_start == 23 and late.win_hi + late.duration <= 24

    # Fixed load excludes the pump runs: 0.1 fridge plus 0.4 residual.
    assert np.allclose(h.fixed_load, 0.5, atol=1e-9)

    assert pl.cache_path("HouseX", 60).exists()
    again = pl.load_home("HouseX", 1.0)
    np.testing.assert_array_equal(again.fixed_load, h.fixed_load)
    meta = pl.load_meta("HouseX", 1.0)
    assert meta["jobs_crossed_midnight"] == 1
    assert meta["monthly_kwh"][3] == pytest.approx(fake_home.reshape(3, -1).sum(1).mean() / 60 * 31)


def test_quarter_hour_build(fake_home):
    h = pl.build_home("HouseX", 0.25)
    assert h.fixed_load.shape == (3, 96)
    assert h.slot_hours == 0.25
    j = h.jobs[0][0]
    assert (j.pref_start, j.duration) == (32, 3)
    # Flexibility is configured in hourly slots and scaled by 4 for 15-minute slots.
    assert j.pref_start - j.win_lo == 8


def test_unknown_column_is_refused(fake_home, tmp_path):
    p = tmp_path / "raw" / "precon" / "HouseX.csv"
    df = pd.read_csv(p).assign(Mystery_kW=0.0)
    df.to_csv(p, index=False)
    with pytest.raises(KeyError, match="Mystery_kW"):
        pl.build_home("HouseX", 1.0)


def test_missing_file_message(tmp_path, monkeypatch):
    monkeypatch.setattr(pl, "RAW_DIR", tmp_path)
    with pytest.raises(FileNotFoundError, match="OPEN_QUESTIONS"):
        pl.read_raw("House99")


REAL = REPO / "data" / "raw" / "precon" / "House9.csv"


@pytest.mark.data
@pytest.mark.skipif(not REAL.exists(), reason="PRECON files not downloaded")
def test_t6_real_home():
    import math as _m

    from src.stage_a.resample import prefix_slots

    ch = pl.clean_home("House9")
    for col in [ch.agg_col] + ch.metered:
        x = ch.column(col)
        raw = _m.fsum(x.reshape(-1, 1440)[ch.kept_idx].ravel()) / 60
        got = prefix_slots(x, 60).reshape(len(ch.grid_days), 24)[ch.kept_idx].sum()
        assert abs(got - raw) / raw < 1e-6


@pytest.mark.data
@pytest.mark.skipif(not REAL.exists(), reason="PRECON files not downloaded")
def test_load_home_real(monkeypatch):
    monkeypatch.chdir(REPO)
    h = pl.load_home("House9", 1.0)
    days = len(h.dates)
    assert h.fixed_load.shape == (days, 24) == h.solar_per_kw.shape
    assert len(h.jobs) == days and np.all(h.fixed_load >= 0)
    assert set(np.unique(h.month_of_day)) <= set(range(1, 13))
