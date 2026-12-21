"""Shared hypothesis strategies for Stage C tests.

The random days built here are synthetic and use arbitrary illustrative prices.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from hypothesis import strategies as st

from src.common.types import Job


@dataclass
class RandomDay:
    """A random Stage C input. Units match schedule_day: kW, Rs/kWh and hours."""

    jobs: list[Job]
    fixed_load: np.ndarray
    solar: np.ndarray
    price: np.ndarray
    buyback: float
    p_max: float
    slot_hours: float


def _floats(lo: float, hi: float) -> st.SearchStrategy[float]:
    return st.floats(min_value=lo, max_value=hi, allow_nan=False, allow_infinity=False)


@st.composite
def random_jobs(draw: st.DrawFn, n_slots: int, max_jobs: int = 10) -> list[Job]:
    """Draw up to max_jobs jobs whose windows fit inside n_slots slots."""
    n_jobs = draw(st.integers(min_value=0, max_value=max_jobs))
    jobs = []
    for job_id in range(n_jobs):
        duration = draw(st.integers(min_value=1, max_value=min(4, n_slots)))
        win_lo = draw(st.integers(min_value=0, max_value=n_slots - duration))
        win_hi = draw(st.integers(min_value=win_lo, max_value=n_slots - duration))
        jobs.append(
            Job(
                id=job_id,
                appliance="test",
                pref_start=draw(st.integers(min_value=win_lo, max_value=win_hi)),
                duration=duration,
                power_kw=draw(_floats(0.1, 3.0)),
                win_lo=win_lo,
                win_hi=win_hi,
                defer_weight=draw(_floats(0.0, 20.0)),
                drop_penalty=draw(_floats(0.0, 1000.0)),
            )
        )
    return jobs


@st.composite
def random_days(draw: st.DrawFn, max_jobs: int = 10) -> RandomDay:
    """Draw a random day where the fixed load alone never exceeds the power cap.

    Prices may be above or below the buyback rate, so both branches of the
    slot cost are exercised.
    """
    n_slots = draw(st.integers(min_value=1, max_value=24))
    p_max = draw(_floats(0.5, 6.0))
    load_fraction = draw(st.lists(_floats(0.0, 1.0), min_size=n_slots, max_size=n_slots))
    return RandomDay(
        jobs=draw(random_jobs(n_slots, max_jobs)),
        fixed_load=np.array(load_fraction) * p_max,
        solar=np.array(draw(st.lists(_floats(0.0, 5.0), min_size=n_slots, max_size=n_slots))),
        price=np.array(draw(st.lists(_floats(0.0, 40.0), min_size=n_slots, max_size=n_slots))),
        buyback=draw(_floats(0.0, 15.0)),
        p_max=p_max,
        slot_hours=draw(st.sampled_from([1.0, 0.5, 0.25])),
    )
