"""Small random days for the ILP and brute-force cross-checks.

The days are synthetic and the prices are illustrative. They are kept small
(at most 12 slots, short windows) so that full enumeration stays fast.
"""

from __future__ import annotations

import math

import numpy as np

from src.common.types import Job
from src.stage_c.model import fixed_import_kwh

from .strategies import RandomDay


def random_small_day(seed: int, max_jobs: int = 6, price_mode: str = "mixed") -> tuple[RandomDay, float]:
    """Return a small random day and its import budget in kWh.

    price_mode "mixed" draws each slot price from 5 to 40 Rs/kWh, so some
    slots fall below the buyback rate. "below" keeps every price below it.
    About a third of the days have no budget, and some budgets are too tight
    even for the fixed load, so infeasible days are covered too.
    """
    rng = np.random.default_rng(seed)
    n_slots = int(rng.integers(4, 13))
    p_max = float(rng.uniform(1.5, 4.0))
    buyback = float(rng.uniform(8.0, 12.0))
    if price_mode == "below":
        price = rng.uniform(1.0, buyback - 0.5, size=n_slots)
    else:
        price = rng.uniform(5.0, 40.0, size=n_slots)

    jobs = []
    for job_id in range(int(rng.integers(0, max_jobs + 1))):
        duration = int(rng.integers(1, min(3, n_slots) + 1))
        win_lo = int(rng.integers(0, n_slots - duration + 1))
        win_hi = min(n_slots - duration, win_lo + int(rng.integers(0, 4)))
        jobs.append(
            Job(
                id=job_id,
                appliance="test",
                pref_start=int(rng.integers(win_lo, win_hi + 1)),
                duration=duration,
                power_kw=round(float(rng.uniform(0.3, 1.5)), 3),
                win_lo=win_lo,
                win_hi=win_hi,
                defer_weight=round(float(rng.uniform(0.0, 15.0)), 2),
                drop_penalty=round(float(rng.uniform(5.0, 300.0)), 2),
            )
        )

    day = RandomDay(
        jobs=jobs,
        fixed_load=rng.uniform(0.0, 0.6 * p_max, size=n_slots),
        solar=np.maximum(0.0, rng.uniform(-1.0, 4.0, size=n_slots)),
        price=price,
        buyback=buyback,
        p_max=p_max,
        slot_hours=float(rng.choice([1.0, 0.5])),
    )

    if rng.random() < 1 / 3:
        budget = math.inf
    else:
        job_energy = sum(job.power_kw * job.duration for job in jobs) * day.slot_hours
        base = fixed_import_kwh(day.fixed_load, day.solar, day.slot_hours)
        budget = max(0.0, base + float(rng.uniform(-0.3, 1.0)) * max(job_energy, 0.5))
    return day, budget
