"""Stage A pipeline: raw 1-minute readings to a cached HomeData per home.

Home ids are the PRECON file stems, for example "House1". REWDP homes use the
prefix "rewdp:", for example "rewdp:<file stem>", and need a column map for the
"rewdp" dataset in config/appliances.yaml once the files are available.
"""

from __future__ import annotations

import json
import logging
import math
import pickle
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.common.types import HomeData, Job
from src.stage_a.cleaning import clean_frame, metered_exceeds_fraction
from src.stage_a.config import StageAConfig, load_stage_a_config
from src.stage_a.jobs import choose_threshold, runs_to_jobs, runs_to_mask, threshold_runs
from src.stage_a.resample import prefix_slots, prefix_sum
from src.stage_a.solar import align_solar, fetch_pvgis

log = logging.getLogger(__name__)

RAW_DIR = Path("data/raw")
PROCESSED_DIR = Path("data/processed")
CONFIG_PATH = Path("config/appliances.yaml")
TIME_COL = {"precon": "Date_Time"}


@dataclass
class HomeMeta:
    """Side information written next to each cache for the summary tables."""

    home_id: str
    dataset: str
    slot_minutes: int
    cleaning: dict[str, float]
    metered_exceeds_aggregate_frac: float
    columns: dict[str, str]
    thetas_kw: dict[str, float]
    jobs_per_appliance: dict[str, int]
    jobs_crossed_midnight: int
    days_kept: int
    first_day: str
    last_day: str
    annual_kwh_kept_days: float
    monthly_kwh: dict[int, float]          # D_m scaled to the full calendar month
    monthly_days_kept: dict[int, int]
    sanctioned_kw: float
    pvgis_database: str
    pvgis_year_used: dict[int, int]
    extra: dict[str, Any] = field(default_factory=dict)


def _split_id(home_id: str) -> tuple[str, str]:
    if ":" in home_id:
        ds, stem = home_id.split(":", 1)
        return ds, stem
    return "precon", home_id


def raw_path(home_id: str) -> Path:
    """Location of the raw file of a home."""
    ds, stem = _split_id(home_id)
    return RAW_DIR / ds / f"{stem}.csv"


def list_homes(dataset: str = "precon") -> list[str]:
    """Home ids with raw files present, in natural order."""
    files = sorted((RAW_DIR / dataset).glob("*.csv"),
                   key=lambda p: (len(p.stem), p.stem))
    files = [p for p in files if p.stem.lower() != "metadata"]
    return [p.stem if dataset == "precon" else f"{dataset}:{p.stem}" for p in files]


def cache_path(home_id: str, slot_minutes: int) -> Path:
    """data/processed/{home_id}_{slot_minutes}.pkl"""
    safe = home_id.replace(":", "_")
    return PROCESSED_DIR / f"{safe}_{slot_minutes}.pkl"


def _slot_minutes(slot_hours: float) -> int:
    m = slot_hours * 60
    if abs(m - round(m)) > 1e-9 or 1440 % round(m):
        raise ValueError(f"slot_hours = {slot_hours} must give a whole number of minutes dividing a day.")
    return int(round(m))


def read_raw(home_id: str) -> tuple[pd.DataFrame, str]:
    """Raw readings and the dataset name."""
    ds, _ = _split_id(home_id)
    p = raw_path(home_id)
    if not p.exists():
        raise FileNotFoundError(
            f"{p} not found. See OPEN_QUESTIONS.md and README_part1.md for download steps."
        )
    if ds not in TIME_COL:
        raise NotImplementedError(
            f"Dataset '{ds}' has no timestamp column configured yet. Add it to TIME_COL and its "
            "column map to config/appliances.yaml after inspecting the files."
        )
    return pd.read_csv(p), ds


@dataclass
class CleanHome:
    """Cleaned 1-minute data of one home with column roles."""

    home_id: str
    dataset: str
    frame: pd.DataFrame        # whole days, 1-minute grid, kW
    report: dict[str, float]
    types: dict[str, Any]      # raw column -> ApplianceType
    agg_col: str
    metered: list[str]
    grid_days: pd.DatetimeIndex
    kept_mask: np.ndarray      # per grid day

    @property
    def kept_idx(self) -> np.ndarray:
        return np.flatnonzero(self.kept_mask)

    @property
    def kept_minutes(self) -> np.ndarray:
        """Boolean minute mask of kept days."""
        return np.repeat(self.kept_mask, 1440)

    def column(self, name: str) -> np.ndarray:
        """1-minute kW of a column with NaN (excluded days only) replaced by zero."""
        return np.nan_to_num(self.frame[name].to_numpy())


def clean_home(home_id: str, cfg: StageAConfig | None = None) -> CleanHome:
    """Read and clean one home's raw file."""
    cfg = cfg or load_stage_a_config(CONFIG_PATH)
    raw, ds = read_raw(home_id)
    tcol = TIME_COL[ds]
    value_cols = [c for c in raw.columns if c != tcol]
    types = {c: cfg.type_of(ds, c) for c in value_cols}
    agg_cols = [c for c, t in types.items() if t.role == "aggregate"]
    if len(agg_cols) != 1:
        raise ValueError(f"{home_id}: expected one aggregate column, found {agg_cols}.")
    cr = clean_frame(raw, tcol, value_cols, cfg.cleaning)
    n_days_grid = len(cr.frame) // 1440
    grid_days = pd.date_range(cr.frame.index[0], periods=n_days_grid, freq="D")
    kept_mask = np.asarray(grid_days.isin(cr.kept_days))
    if not kept_mask.any():
        raise ValueError(f"{home_id}: no day survived cleaning.")
    return CleanHome(home_id=home_id, dataset=ds, frame=cr.frame, report=cr.report, types=types,
                     agg_col=agg_cols[0], metered=[c for c in value_cols if c != agg_cols[0]],
                     grid_days=grid_days, kept_mask=kept_mask)


@dataclass
class _Built:
    home: HomeData
    meta: HomeMeta


def _build(home_id: str, slot_hours: float, cfg: StageAConfig) -> _Built:
    slot_min = _slot_minutes(slot_hours)
    T = 1440 // slot_min
    ch = clean_home(home_id, cfg)
    ds, frame, types, agg_col, metered = ch.dataset, ch.frame, ch.types, ch.agg_col, ch.metered
    value_cols = [agg_col] + metered
    n_days_grid = len(ch.grid_days)
    grid_days = ch.grid_days
    kept_mask = ch.kept_mask
    kept_idx = ch.kept_idx
    day_index = {int(g): i for i, g in enumerate(kept_idx)}

    agg = np.nan_to_num(frame[agg_col].to_numpy())
    met = np.nan_to_num(frame[metered].to_numpy()) if metered else np.zeros((len(frame), 0))
    met_sum = met.sum(axis=1)
    exceeds = metered_exceeds_fraction(agg[np.repeat(kept_mask, 1440)],
                                       met_sum[np.repeat(kept_mask, 1440)],
                                       cfg.cleaning.metered_tolerance_kw)
    residual = np.maximum(0.0, agg - met_sum)

    fixed_minute = residual.copy()
    jobs_by_day: dict[int, list[Job]] = {}
    thetas: dict[str, float] = {}
    job_counts: dict[str, int] = {}
    crossed = 0
    next_id = 0
    for j, col in enumerate(metered):
        t = types[col]
        x = met[:, j]
        if not t.is_job_source:
            fixed_minute += x
            continue
        rules = cfg.rules_for_slots(t.name, slot_min)
        theta = choose_threshold(x[np.repeat(kept_mask, 1440)], rules)
        s, e = threshold_runs(x, theta, rules)
        by_day, stats = runs_to_jobs(x, s, e, rules, slot_min, day_index, start_id=next_id)
        next_id += stats.jobs
        crossed += stats.crossed_midnight
        thetas[col] = theta
        job_counts[col] = sum(len(v) for v in by_day.values())
        for d, lst in by_day.items():
            jobs_by_day.setdefault(d, []).extend(lst)
        # Energy of the appliance outside extracted runs stays in the fixed load.
        on = runs_to_mask(s, e, x.size)
        fixed_minute += np.where(on, 0.0, x)

    fixed_slots = prefix_slots(fixed_minute, slot_min).reshape(n_days_grid, T)[kept_idx]
    fixed_load = fixed_slots / slot_hours

    dates = grid_days[kept_idx].to_numpy().astype("datetime64[D]")
    month_of_day = pd.DatetimeIndex(dates).month.to_numpy().astype(int)

    years = (int(pd.Timestamp(dates[0]).year), int(pd.Timestamp(dates[-1]).year))
    solar = fetch_pvgis(cfg.site, years)
    al = align_solar(solar.kw_per_kwp, dates, slot_hours)

    agg_kept = agg.reshape(n_days_grid, 1440)[kept_idx]
    sanctioned = float(math.ceil(agg_kept.max()))

    P = prefix_sum(agg)
    day_kwh = np.diff(P[np.arange(n_days_grid + 1) * 1440])[kept_idx] / 60.0
    ser = pd.Series(day_kwh, index=pd.DatetimeIndex(dates))
    monthly_mean = ser.groupby(ser.index.month).mean()
    monthly_days = ser.groupby(ser.index.month).size()
    days_in_month = {m: pd.Period(f"2019-{m:02d}").days_in_month for m in range(1, 13)}
    monthly_kwh = {int(m): float(v * days_in_month[int(m)]) for m, v in monthly_mean.items()}

    home = HomeData(
        home_id=home_id,
        fixed_load=fixed_load,
        jobs=[jobs_by_day.get(i, []) for i in range(kept_idx.size)],
        solar_per_kw=al.solar_per_kw,
        month_of_day=month_of_day,
        dates=dates,
        sanctioned_kw=sanctioned,
        slot_hours=slot_hours,
    )
    meta = HomeMeta(
        home_id=home_id, dataset=ds, slot_minutes=slot_min, cleaning=ch.report,
        metered_exceeds_aggregate_frac=exceeds,
        columns={c: types[c].name for c in value_cols}, thetas_kw=thetas,
        jobs_per_appliance=job_counts, jobs_crossed_midnight=crossed,
        days_kept=int(kept_idx.size), first_day=str(dates[0]), last_day=str(dates[-1]),
        annual_kwh_kept_days=float(day_kwh.sum()), monthly_kwh=monthly_kwh,
        monthly_days_kept={int(m): int(v) for m, v in monthly_days.items()},
        sanctioned_kw=sanctioned, pvgis_database=solar.database,
        pvgis_year_used={int(k): int(v) for k, v in al.year_used.items()},
    )
    return _Built(home=home, meta=meta)


def build_home(home_id: str, slot_hours: float = 1.0) -> HomeData:
    """Build HomeData for one home and cache it to data/processed/{home_id}_{slot_minutes}.pkl.

    fixed_load and solar_per_kw are [days, T] arrays in kW (solar per installed kW),
    jobs are per kept day, and sanctioned_kw is ceil of the peak 1-minute aggregate kW.
    """
    cfg = load_stage_a_config(CONFIG_PATH)
    built = _build(home_id, slot_hours, cfg)
    slot_min = built.meta.slot_minutes
    path = cache_path(home_id, slot_min)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as fh:
        pickle.dump(built.home, fh, protocol=pickle.HIGHEST_PROTOCOL)
    with path.with_suffix(".meta.json").open("w", encoding="utf-8") as fh:
        json.dump(built.meta.__dict__, fh, indent=1, default=str)
    return built.home


def load_home(home_id: str, slot_hours: float = 1.0) -> HomeData:
    """Return the cached HomeData for a home, building it first if there is no cache."""
    path = cache_path(home_id, _slot_minutes(slot_hours))
    if path.exists():
        with path.open("rb") as fh:
            return pickle.load(fh)
    return build_home(home_id, slot_hours)


def load_meta(home_id: str, slot_hours: float = 1.0) -> dict[str, Any]:
    """Side information of a cached home (cleaning counts, thetas, monthly demand)."""
    path = cache_path(home_id, _slot_minutes(slot_hours)).with_suffix(".meta.json")
    if not path.exists():
        build_home(home_id, slot_hours)
    with path.open("r", encoding="utf-8") as fh:
        meta = json.load(fh)
    for key in ("monthly_kwh", "monthly_days_kept", "pvgis_year_used"):
        meta[key] = {int(k): v for k, v in meta[key].items()}
    return meta


def write_summaries(home_ids: list[str], slot_hours: float = 1.0,
                    out_dir: str | Path = "results/part1") -> tuple[pd.DataFrame, pd.DataFrame]:
    """Write cleaning_report.csv and homes_summary.csv from the cached metadata."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    clean_rows, summ_rows = [], []
    for h in home_ids:
        m = load_meta(h, slot_hours)
        clean_rows.append({"home_id": h, **m["cleaning"],
                           "metered_exceeds_aggregate_frac": m["metered_exceeds_aggregate_frac"],
                           "jobs_crossed_midnight": m["jobs_crossed_midnight"]})
        row = {"home_id": h, "days_kept": m["days_kept"], "first_day": m["first_day"],
               "last_day": m["last_day"], "annual_kwh_kept_days": m["annual_kwh_kept_days"],
               "annual_kwh_scaled": sum(m["monthly_kwh"].values()),
               "months_with_data": len(m["monthly_kwh"]), "sanctioned_kw": m["sanctioned_kw"],
               "pvgis_database": m["pvgis_database"]}
        for mo in range(1, 13):
            row[f"D_{mo:02d}_kwh"] = m["monthly_kwh"].get(mo, np.nan)
        row["jobs_per_appliance"] = json.dumps(m["jobs_per_appliance"])
        row["theta_kw"] = json.dumps({k: round(v, 4) for k, v in m["thetas_kw"].items()})
        summ_rows.append(row)
    cdf = pd.DataFrame(clean_rows)
    sdf = pd.DataFrame(summ_rows)
    cdf.to_csv(out / "cleaning_report.csv", index=False)
    sdf.to_csv(out / "homes_summary.csv", index=False)
    return cdf, sdf
