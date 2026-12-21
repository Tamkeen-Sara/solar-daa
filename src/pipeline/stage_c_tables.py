"""Monthly Stage B tables built from Stage A homes and the Stage C day scheduler.

This joins the stages that exist so far: Stage A gives a home's days (fixed load,
movable jobs, solar per installed kW), Stage C schedules each day under an import
budget, and the results are summed per month into the tables Stage B expects:
gamma[m][u] (comfort cost, Rs), imports[m][u] and exports[m][u] (kWh), for a set
of monthly caps u in units.

It is a provisional stand-in for Stage D's evaluate(), which also sizes PV and a
battery. Here the PV size is an input and there is no battery. Choices made here,
recorded in OPEN_QUESTIONS.md:
- The monthly cap is split into daily budgets. Each day gets at least what its
  fixed load imports, and the rest is shared in proportion to the imports its jobs
  add when unconstrained.
- The import price within the month is the marginal price of the cap's slab
  (Assumption A2): protected schedule when the cap fits it, standard otherwise.
- The household power limit p_max is the sanctioned load.
- A month with days removed by cleaning is scaled up to the calendar month.
"""

from __future__ import annotations

import calendar
import math
from dataclasses import dataclass

import numpy as np

from src.common.tariff import Tariff, marginal_price
from src.common.types import HomeData
from src.stage_c.model import fixed_import_kwh
from src.stage_c.schedule import schedule_day

Table = dict[int, dict[int, float]]

# Taken off each monthly cap before it is split, so that rounding inside Stage C
# cannot push the month's imports above the cap.
CAP_MARGIN_KWH = 1e-6


@dataclass
class MonthDays:
    """Days of one month in a home, and the factor that scales them to the calendar month."""

    month: int
    days: np.ndarray
    scale: float


def month_days(home: HomeData) -> list[MonthDays]:
    """Group the home's days by month. scale = calendar days / days with data."""
    out = []
    for m in sorted({int(x) for x in home.month_of_day}):
        idx = np.flatnonzero(home.month_of_day == m)
        first = home.dates[idx[0]].astype("datetime64[D]").item()
        n_cal = calendar.monthrange(first.year, first.month)[1]
        out.append(MonthDays(month=m, days=idx, scale=n_cal / len(idx)))
    return out


def import_price(cap_units: float, tariff: Tariff) -> float:
    """Rs per kWh used inside the month for a monthly cap (Assumption A2)."""
    protected = cap_units <= tariff.protected.max_units
    return marginal_price(max(cap_units, 1e-9), protected, tariff)


def daily_budgets(fixed_imp: np.ndarray, free_imp: np.ndarray, month_budget: float) -> np.ndarray:
    """Split a month's import budget (kWh, data days only) into daily budgets.

    Every day keeps its fixed-load imports. The remainder is shared in proportion
    to free_imp - fixed_imp, the imports its jobs add when unconstrained.
    """
    base = float(fixed_imp.sum())
    slack = max(month_budget - base, 0.0)
    w = np.maximum(free_imp - fixed_imp, 0.0)
    if w.sum() <= 0:
        return fixed_imp + slack / len(fixed_imp)
    return fixed_imp + slack * w / w.sum()


def cap_grid(low: float, high: float, n_caps: int) -> list[int]:
    """At most n_caps integer caps from ceil(low) to ceil(high), both included."""
    lo, hi = math.ceil(low), math.ceil(high)
    if hi <= lo:
        return [hi]
    return sorted({int(round(x)) for x in np.linspace(lo, hi, n_caps)} | {lo, hi})


def home_tables(home: HomeData, tariff: Tariff, pv_kw: float, *, n_caps: int = 20,
                method: str = "greedy_sa", seed: int = 0) -> tuple[Table, Table, Table]:
    """(gamma, exports, imports) for every month of the home.

    pv_kw is the installed PV size in kW. Caps run from the fixed-load imports of
    the month (no lower cap can be met) to the unconstrained imports.
    """
    solar = home.solar_per_kw * pv_kw
    dt = home.slot_hours
    buyback = tariff.buyback_rs_per_kwh
    T = home.fixed_load.shape[1]

    def run(d: int, price: float, budget: float):
        return schedule_day(home.jobs[d], home.fixed_load[d], solar[d], np.full(T, price),
                            buyback, home.sanctioned_kw, budget, slot_hours=dt,
                            method=method, seed=seed + d)

    gamma: Table = {}
    exports: Table = {}
    imports: Table = {}
    for md in month_days(home):
        days, f = md.days, md.scale
        fixed_imp = np.array([fixed_import_kwh(home.fixed_load[d], solar[d], dt) for d in days])
        demand = f * float(home.fixed_load[days].sum() * dt
                           + sum(j.power_kw * j.duration * dt for d in days for j in home.jobs[d]))
        p_free = import_price(demand, tariff)
        free_imp = np.array([run(d, p_free, math.inf).import_kwh for d in days])
        gamma[md.month], exports[md.month], imports[md.month] = {}, {}, {}
        for u in cap_grid(f * fixed_imp.sum(), f * free_imp.sum(), n_caps):
            budgets = daily_budgets(fixed_imp, free_imp, (u - CAP_MARGIN_KWH) / f)
            price = import_price(u, tariff)
            res = [run(d, price, float(b)) for d, b in zip(days, budgets)]
            ok = all(r.feasible for r in res)
            gamma[md.month][u] = f * sum(r.comfort_cost for r in res) if ok else math.inf
            imports[md.month][u] = f * sum(r.import_kwh for r in res)
            exports[md.month][u] = f * sum(r.export_kwh for r in res)
    return gamma, exports, imports
