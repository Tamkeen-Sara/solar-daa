"""Stage A cleaning of 1-minute household power data (kW).

Steps: parse and sort timestamps, reindex to a complete 1-minute grid of whole
days, fill short gaps, exclude days with long gaps, and clip negative readings.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass
class CleaningConfig:
    """Gap handling thresholds in minutes."""

    max_interp_gap_min: int = 15
    max_day_gap_min: int = 60
    metered_tolerance_kw: float = 0.01


@dataclass
class CleanResult:
    """Cleaned 1-minute frame and the counts for the cleaning report.

    `frame` covers whole days on a complete 1-minute grid. Minutes on excluded
    days may still be NaN and must not be used downstream; `kept_days` lists the
    days that are valid.
    """

    frame: pd.DataFrame
    kept_days: pd.DatetimeIndex
    excluded_days: pd.DatetimeIndex
    report: dict[str, float] = field(default_factory=dict)


def _nan_runs(mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Start and end (exclusive) indices of maximal True runs."""
    if mask.size == 0:
        return np.empty(0, int), np.empty(0, int)
    m = np.concatenate(([False], mask, [False])).astype(np.int8)
    d = np.diff(m)
    return np.flatnonzero(d == 1), np.flatnonzero(d == -1)


def clean_frame(raw: pd.DataFrame, time_col: str, value_cols: list[str],
                cfg: CleaningConfig | None = None) -> CleanResult:
    """Clean one home's raw readings.

    raw has a timestamp column `time_col` and power columns `value_cols` in kW.
    """
    cfg = cfg or CleaningConfig()
    rows = len(raw)
    t = pd.to_datetime(raw[time_col])
    out_of_order = int((t.diff().dt.total_seconds() < 0).sum())
    df = raw[value_cols].astype(np.float64)
    df.index = pd.DatetimeIndex(t, name="time")
    if out_of_order:
        df = df.sort_index(kind="stable")
    dup = df.index.duplicated(keep="first")
    duplicates = int(dup.sum())
    df = df[~dup]
    df.index = df.index.floor("min")
    df = df[~df.index.duplicated(keep="first")]

    start = df.index.min().normalize()
    end = df.index.max().normalize() + pd.Timedelta(days=1)
    grid = pd.date_range(start, end, freq="min", inclusive="left", name="time")
    df = df.reindex(grid)

    missing = df.isna().any(axis=1).to_numpy()
    missing_minutes = int(missing.sum())
    s_idx, e_idx = _nan_runs(missing)
    lengths = e_idx - s_idx

    long_runs = lengths > cfg.max_day_gap_min
    day_of_minute = (np.arange(len(grid)) // 1440)
    bad_day = np.zeros(len(grid) // 1440, dtype=bool)
    for s, e in zip(s_idx[long_runs], e_idx[long_runs]):
        bad_day[day_of_minute[s]:day_of_minute[e - 1] + 1] = True

    short = (lengths <= cfg.max_interp_gap_min)
    medium = (~short) & (~long_runs)
    interpolated = int(lengths[short].sum())
    medium_minutes = int(lengths[medium].sum())

    # Interpolate every gap that is not long; long gaps stay NaN on excluded days.
    fill_mask = np.zeros(len(grid), dtype=bool)
    for s, e in zip(s_idx[~long_runs], e_idx[~long_runs]):
        fill_mask[s:e] = True
    filled = df.interpolate(method="linear", limit_area="inside").ffill().bfill()
    fm = np.broadcast_to(fill_mask[:, None], df.shape)
    df = df.mask(fm & df.isna().to_numpy(), filled)

    vals = df.to_numpy(copy=True)
    neg = vals < 0
    negatives = int(np.nansum(neg))
    vals[neg] = 0.0
    df = pd.DataFrame(vals, index=grid, columns=value_cols)

    days = pd.date_range(start, end, freq="D", inclusive="left")
    kept = days[~bad_day]
    excluded = days[bad_day]
    report = {
        "rows": rows,
        "out_of_order_rows": out_of_order,
        "duplicate_rows": duplicates,
        "missing_minutes": missing_minutes,
        "interpolated_minutes": interpolated,
        "medium_gap_minutes_interpolated": medium_minutes,
        "excluded_days": int(bad_day.sum()),
        "kept_days": int((~bad_day).sum()),
        "negative_readings_clipped": negatives,
    }
    return CleanResult(frame=df, kept_days=kept, excluded_days=excluded, report=report)


def metered_exceeds_fraction(aggregate: np.ndarray, metered_sum: np.ndarray,
                             tol_kw: float) -> float:
    """Fraction of minutes where the metered sum exceeds the aggregate by more than tol_kw."""
    ok = ~(np.isnan(aggregate) | np.isnan(metered_sum))
    if not ok.any():
        return 0.0
    return float(np.mean(metered_sum[ok] > aggregate[ok] + tol_kw))
