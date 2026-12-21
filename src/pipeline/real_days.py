"""Real Stage A days in the form Stage C's experiments use (SyntheticDay).

Stage C's experiment scripts draw days from a generator called with a seed. RealDays
gives the same call on a real home: each seed picks one day of the home that has at
least one movable job, in a fixed shuffled order, so a run is reproducible and
consecutive seeds give different days until the home's days run out.

Day settings, the same as in src/pipeline/stage_c_tables.py:
- solar is the home's PVGIS profile times pv_kw (no battery);
- the import price is flat over the day, the marginal price of the slab that the
  month's demand falls in (Assumption A2), and the buyback is the tariff's;
- p_max is the sanctioned load and the budget is unlimited (scripts set their own).
"""

from __future__ import annotations

import math

import numpy as np

from src.common.tariff import Tariff
from src.pipeline.stage_c_tables import import_price, month_days
from src.stage_a.pipeline import load_home
from src.stage_c.synthetic import SyntheticDay

PRICE_CASE = "real"


class RealDays:
    """Days of one real home, picked by seed. Call it like Stage C's generate_day."""

    def __init__(self, home_id: str, pv_kw: float, tariff: Tariff, *, slot_hours: float = 1.0,
                 shuffle_seed: int = 0) -> None:
        home = load_home(home_id, slot_hours)
        self.home_id = home_id
        self.pv_kw = pv_kw
        self.slot_hours = slot_hours
        dt = home.slot_hours
        price_of_day = np.zeros(len(home.dates))
        for md in month_days(home):
            d = md.days
            demand = md.scale * float(home.fixed_load[d].sum() * dt + sum(
                j.power_kw * j.duration * dt for i in d for j in home.jobs[i]))
            price_of_day[d] = import_price(demand, tariff)
        with_jobs = [i for i, jobs in enumerate(home.jobs) if jobs]
        if not with_jobs:
            raise ValueError(f"{home_id} has no movable jobs, so Stage C has nothing to schedule. "
                             "Pick a home with water pump or washing machine data, such as House9.")
        order = np.random.default_rng(shuffle_seed).permutation(len(with_jobs))
        T = home.fixed_load.shape[1]
        self.days = [
            SyntheticDay(
                jobs=list(home.jobs[i]),
                fixed_load=np.asarray(home.fixed_load[i], dtype=float),
                solar=np.asarray(home.solar_per_kw[i] * pv_kw, dtype=float),
                price=np.full(T, price_of_day[i]),
                buyback=tariff.buyback_rs_per_kwh,
                p_max=home.sanctioned_kw,
                budget_kwh=math.inf,
                slot_hours=dt,
                price_case=PRICE_CASE,
                seed=int(i),
            )
            for i in (with_jobs[k] for k in order)
        ]
        self.dates = [str(home.dates[d.seed]) for d in self.days]

    def __len__(self) -> int:
        return len(self.days)

    def __call__(self, seed: int, n_jobs: int | None = None, *, slot_hours: float | None = None,
                 price_case: str | None = None, **_ignored) -> SyntheticDay:
        """The day for this seed. n_jobs and price_case are ignored: a real day has its own."""
        if slot_hours is not None and not math.isclose(slot_hours, self.slot_hours):
            raise ValueError(f"These days are at {self.slot_hours} h slots, not {slot_hours} h.")
        return self.days[seed % len(self.days)]

    @property
    def label(self) -> str:
        return (f"real days, {self.home_id}, PV {self.pv_kw:g} kW, no battery, "
                "S.R.O. 279(I)/2026 prices")
