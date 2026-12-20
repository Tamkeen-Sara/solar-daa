"""Cleaning and job extraction tests on synthetic 1-minute data."""

import numpy as np
import pandas as pd
import pytest

from src.stage_a.cleaning import CleaningConfig, clean_frame
from src.stage_a.jobs import (
    ApplianceRules,
    choose_threshold,
    kmeans_runs,
    mask_agreement,
    merge_and_filter,
    mask_runs,
    otsu_threshold,
    pelt_runs,
    runs_to_jobs,
    runs_to_mask,
    threshold_runs,
)


def raw_frame(days=3, start="2019-01-01"):
    t = pd.date_range(start, periods=days * 1440, freq="min")
    return pd.DataFrame({"Date_Time": t.astype(str), "Usage_kW": 1.0, "A_kW": 0.5})


class TestCleaning:
    def test_complete_data_untouched(self):
        r = clean_frame(raw_frame(), "Date_Time", ["Usage_kW", "A_kW"])
        assert r.report["kept_days"] == 3 and r.report["excluded_days"] == 0
        assert r.report["interpolated_minutes"] == 0
        assert np.allclose(r.frame["Usage_kW"], 1.0)

    def test_short_gap_interpolated(self):
        df = raw_frame()
        df.loc[100:109, "Usage_kW"] = np.nan  # 10 minutes
        df.loc[100:109, "A_kW"] = np.nan
        r = clean_frame(df, "Date_Time", ["Usage_kW", "A_kW"])
        assert r.report["interpolated_minutes"] == 10
        assert r.report["excluded_days"] == 0
        assert not r.frame.isna().any().any()

    def test_missing_rows_reindexed(self):
        df = raw_frame().drop(index=range(2000, 2005))
        r = clean_frame(df, "Date_Time", ["Usage_kW", "A_kW"])
        assert len(r.frame) == 3 * 1440
        assert r.report["interpolated_minutes"] == 5

    def test_long_gap_excludes_day(self):
        df = raw_frame().drop(index=range(1500, 1600))  # 100 minutes on day 2
        r = clean_frame(df, "Date_Time", ["Usage_kW", "A_kW"])
        assert r.report["excluded_days"] == 1
        assert list(r.excluded_days.day) == [2]

    def test_threshold_is_configurable(self):
        df = raw_frame().drop(index=range(1500, 1530))
        r = clean_frame(df, "Date_Time", ["Usage_kW", "A_kW"], CleaningConfig(max_day_gap_min=20))
        assert r.report["excluded_days"] == 1

    def test_out_of_order_and_negative(self):
        df = raw_frame()
        df.iloc[[10, 11]] = df.iloc[[11, 10]].to_numpy()
        df.loc[50, "A_kW"] = -0.3
        r = clean_frame(df, "Date_Time", ["Usage_kW", "A_kW"])
        assert r.report["out_of_order_rows"] == 1
        assert r.report["negative_readings_clipped"] == 1
        assert r.frame["A_kW"].min() >= 0
        assert r.frame.index.is_monotonic_increasing


def rules(**kw):
    base = dict(name="pump", min_gap_min=3, min_duration_min=5, flex_slots_before=1,
                flex_slots_after=2, defer_weight=5.0, drop_penalty=100.0)
    base.update(kw)
    return ApplianceRules(**base)


class TestRuns:
    def test_mask_runs(self):
        s, e = mask_runs(np.array([0, 1, 1, 0, 1, 0, 0, 1], bool))
        assert s.tolist() == [1, 4, 7] and e.tolist() == [3, 5, 8]

    def test_merge_and_filter(self):
        s, e = np.array([0, 12, 40]), np.array([10, 20, 42])
        # A gap of 2 minutes is kept apart when min_gap_min = 2, and the short run is dropped.
        ms, me = merge_and_filter(s, e, min_gap_min=2, min_duration_min=5)
        assert ms.tolist() == [0, 12] and me.tolist() == [10, 20]
        ms, me = merge_and_filter(s, e, min_gap_min=3, min_duration_min=5)
        assert ms.tolist() == [0] and me.tolist() == [20]

    def test_threshold_runs_and_otsu(self):
        rng = np.random.default_rng(0)
        x = np.abs(rng.normal(0.02, 0.01, 1440))
        x[300:340] = 0.8 + rng.normal(0, 0.02, 40)
        x[900:960] = 0.8 + rng.normal(0, 0.02, 60)
        theta = choose_threshold(x, rules())
        assert 0.05 < theta < 0.8
        s, e = threshold_runs(x, theta, rules())
        assert s.tolist() == [300, 900] and e.tolist() == [340, 960]

    def test_otsu_bimodal(self):
        v = np.concatenate([np.full(100, 0.1), np.full(100, 1.0)])
        assert 0.1 <= otsu_threshold(v) < 1.0

    def test_kmeans_and_pelt_find_same_runs(self):
        x = np.zeros(2 * 1440)
        x[300:340] = 1.0
        x[1440 + 600:1440 + 700] = 1.0
        s1, e1 = threshold_runs(x, 0.5, rules())
        s2, e2, centres = kmeans_runs(x, rules())
        s3, e3 = pelt_runs(x, rules(), penalty=1.0, centres=centres)
        for s, e in ((s2, e2), (s3, e3)):
            assert s.tolist() == s1.tolist() and e.tolist() == e1.tolist()
        m1 = runs_to_mask(s1, e1, x.size)
        assert mask_agreement(m1, runs_to_mask(s3, e3, x.size)) == (1.0, 1.0)


class TestRunsToJobs:
    def test_job_fields(self):
        x = np.zeros(2 * 1440)
        x[125:215] = 0.6  # 02:05 to 03:35, 90 minutes
        jobs, stats = runs_to_jobs(x, np.array([125]), np.array([215]), rules(), 60, {0: 0, 1: 1})
        j = jobs[0][0]
        assert (j.pref_start, j.duration) == (2, 2)
        assert j.power_kw == pytest.approx(0.6)
        assert (j.win_lo, j.win_hi) == (1, 4)
        assert (j.defer_weight, j.drop_penalty) == (5.0, 100.0)
        assert stats.jobs == 1 and stats.crossed_midnight == 0

    def test_window_clipped_inside_day(self):
        x = np.ones(1440)
        jobs, _ = runs_to_jobs(x, np.array([0, 1380]), np.array([30, 1435]), rules(), 60, {0: 0})
        first, last = jobs[0]
        assert first.win_lo == 0
        assert last.win_hi + last.duration <= 24
        assert last.pref_start == 23 and last.duration == 1

    def test_midnight_crossing_truncated(self):
        x = np.ones(2 * 1440)
        jobs, stats = runs_to_jobs(x, np.array([1400]), np.array([1500]), rules(), 60, {0: 0, 1: 1})
        assert stats.crossed_midnight == 1
        j = jobs[0][0]
        assert j.pref_start == 23 and j.duration == 1

    def test_excluded_day_dropped(self):
        x = np.ones(2 * 1440)
        jobs, stats = runs_to_jobs(x, np.array([1500]), np.array([1600]), rules(), 60, {0: 0})
        assert jobs == {} and stats.on_excluded_days == 1

    def test_quarter_hour_slots(self):
        x = np.ones(1440)
        jobs, _ = runs_to_jobs(x, np.array([61]), np.array([80]), rules(), 15, {0: 0})
        j = jobs[0][0]
        assert (j.pref_start, j.duration) == (4, 2)
