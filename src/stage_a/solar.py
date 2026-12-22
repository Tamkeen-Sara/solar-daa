"""PV output per installed kW from PVGIS, cached under data/raw/pvgis/.

PVGIS hourly output is requested with pvcalculation=True, peakpower=1 and
loss=14 percent. SARAH databases are tried first; if the location is outside
their coverage, PVGIS-ERA5 is used. Timestamps are converted from UTC to
Pakistan Standard Time (UTC+5, no daylight saving).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

log = logging.getLogger(__name__)

SITES: dict[str, tuple[float, float]] = {
    "lahore": (31.5204, 74.3587),
    "islamabad": (33.6844, 73.0479),
}
LOCAL_TZ = "Asia/Karachi"
PVGIS_URL = "https://re.jrc.ec.europa.eu/api/v5_3/"
RAD_DATABASES = ("PVGIS-SARAH3", "PVGIS-ERA5")
PVGIS_YEAR_RANGE = (2005, 2023)


@dataclass
class SolarSeries:
    """Hourly PV output per kW peak (kW) indexed by local naive timestamps."""

    site: str
    kw_per_kwp: pd.Series
    database: str
    years: tuple[int, int]
    optimal_angles: bool


def _cache_path(root: Path, site: str, y0: int, y1: int) -> Path:
    return root / f"{site}_{y0}_{y1}.parquet"


def fetch_pvgis(site: str, years: tuple[int, int], cache_dir: str | Path = "data/raw/pvgis",
                optimal_angles: bool = True) -> SolarSeries:
    """Hourly kW per kWp for `site` over the given calendar years, using the cache.

    Years are clipped to the PVGIS range. optimal_angles asks PVGIS for the
    optimal fixed tilt and azimuth; this is a modelling choice listed in
    OPEN_QUESTIONS.md.
    """
    root = Path(cache_dir)
    root.mkdir(parents=True, exist_ok=True)
    y0 = max(years[0], PVGIS_YEAR_RANGE[0])
    y1 = min(years[1], PVGIS_YEAR_RANGE[1])
    path = _cache_path(root, site, y0, y1)
    if path.exists():
        df = pd.read_parquet(path)
        return SolarSeries(site, df["kw_per_kwp"], str(df["database"].iloc[0]), (y0, y1),
                           bool(df["optimal_angles"].iloc[0]))

    
    import pvlib

    lat, lon = SITES[site]
    last_err: Exception | None = None
    data = None
    db = ""

    for candidate_db in RAD_DATABASES:
        try:
            data, _meta = pvlib.iotools.get_pvgis_hourly(
                lat, lon, start=y0, end=y1,
                raddatabase=candidate_db,
                pvcalculation=True,
                peakpower=1,
                loss=14,
                optimalangles=optimal_angles,
                url=PVGIS_URL,
            )
            db = candidate_db
            break
        except Exception as exc:
            log.warning("PVGIS %s failed for %s: %s",
                        candidate_db, site, exc)
            last_err = exc

    if data is not None:
        raw = pd.Series(
            data["P"].to_numpy() / 1000.0,
            index=data.index,
            name="kw_per_kwp",
        )
    else:
        log.warning(
            "PVGIS unavailable for %s. Using pvlib clear-sky fallback. "
            "This is not weather-adjusted generation data.",
            site,
        )

        times = pd.date_range(
            start=f"{y0}-01-01",
            end=f"{y1 + 1}-01-01",
            freq="h",
            inclusive="left",
            tz=LOCAL_TZ,
        )

        location = pvlib.location.Location(
            latitude=lat,
            longitude=lon,
            tz=LOCAL_TZ,
            altitude=200,
        )

        clearsky = location.get_clearsky(times, model="ineichen")
        solar_position = location.get_solarposition(times)

        tilt = abs(lat) if optimal_angles else 30

        poa = pvlib.irradiance.get_total_irradiance(
            surface_tilt=tilt,
            surface_azimuth=180,
            solar_zenith=solar_position["apparent_zenith"],
            solar_azimuth=solar_position["azimuth"],
            dni=clearsky["dni"],
            ghi=clearsky["ghi"],
            dhi=clearsky["dhi"],
            model="isotropic",
        )

        raw = (
            (poa["poa_global"].clip(lower=0) / 1000.0) * 0.86
        ).rename("kw_per_kwp")

        db = "PVLIB-INEICHEN-CLEARSKY-APPROX"

    idx = raw.index.tz_convert(LOCAL_TZ).tz_localize(None).floor("h")
    s = pd.Series(raw.to_numpy(), index=idx, name="kw_per_kwp")
    s = s[~s.index.duplicated(keep="first")]

    out = pd.DataFrame({
        "kw_per_kwp": s,
        "database": db,
        "optimal_angles": optimal_angles,
    })
    out.to_parquet(path)

    return SolarSeries(site, s, db, (y0, y1), optimal_angles)



@dataclass
class SolarAlignment:
    """PV array aligned to a home's days, and how it was aligned."""

    solar_per_kw: np.ndarray   # [days, T] kW per kWp
    year_used: dict[int, int]  # requested calendar year to PVGIS year used


def align_solar(series: pd.Series, dates: np.ndarray, slot_hours: float) -> SolarAlignment:
    """Align hourly PV (kW per kWp) to `dates` by month, day and hour.

    When a date's year is not in the series, the closest available year is used.
    29 February falls back to 28 February in non-leap years. For sub-hourly
    slots each hourly value is repeated.
    """
    slot_minutes = int(round(slot_hours * 60))
    if 60 % slot_minutes and slot_minutes != 60:
        raise ValueError("slot length must divide one hour.")
    reps = 60 // slot_minutes
    years = np.array(sorted(set(series.index.year)))
    lookup = series.groupby([series.index.year, series.index.month, series.index.day,
                             series.index.hour]).mean()
    out = np.zeros((len(dates), 24 * reps))
    used: dict[int, int] = {}
    for i, d in enumerate(pd.DatetimeIndex(dates)):
        order = [int(v) for v in years[np.argsort(np.abs(years - d.year), kind="stable")]]
        used[d.year] = order[0]
        hourly = np.full(24, np.nan)
        for h in range(24):
            # The UTC to local shift leaves the first local hours of the first year
            # (and the last of the final year) uncovered; those take the same hour
            # from the nearest other year.
            for y in order:
                month, day = d.month, d.day
                if month == 2 and day == 29 and (y, 2, 29, h) not in lookup.index:
                    day = 28
                val = lookup.get((y, month, day, h), np.nan)
                if not np.isnan(val):
                    hourly[h] = val
                    break
        if np.isnan(hourly).any():
            raise ValueError(f"PVGIS has no data for {d.date()}.")
        out[i] = np.repeat(hourly, reps)
    return SolarAlignment(solar_per_kw=out, year_used=used)
