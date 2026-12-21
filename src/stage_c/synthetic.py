"""Synthetic test days for Stage C.

These days stand in for real data until Stage A's load_home(home_id) exists.
Every number in this module is illustrative, not measured. Results computed
from these days must be labelled as synthetic.

Times are given in hours and converted to slots, so the same generator works
for hourly slots (T = 24) and 15-minute slots (T = 96).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from src.common.types import Job

HOURS_PER_DAY = 24.0

# Illustrative prices in Rs/kWh, as (import price c, buyback rate r).
# "flat" is the normal case with c > r. "c_below_r" exercises the branch of the
# model where importing is cheaper than the buyback rate.
PRICE_CASES: dict[str, tuple[float, float]] = {
    "flat": (30.0, 11.0),
    "c_below_r": (9.0, 11.0),
}

# Illustrative defaults. They match the "synthetic" section of config/stage_c.yaml.
DEFAULT_SOLAR_PEAK_KW = 3.0
DEFAULT_P_MAX_KW = 5.0
DEFAULT_MIN_JOBS = 1
DEFAULT_MAX_JOBS = 12


@dataclass(frozen=True)
class ApplianceSpec:
    """Illustrative description of one appliance type.

    Power is in kW, durations and times of day are in hours, deferral weights
    are in Rs per hour, and drop penalties are in Rs.
    """

    name: str
    power_kw: float
    duration_hours: tuple[float, ...]
    pref_hour_range: tuple[float, float]
    defer_weight_range: tuple[float, float]
    drop_penalty_range: tuple[float, float]


# Illustrative appliance types from Section 7.1 of the handoff. Not measured.
APPLIANCES: tuple[ApplianceSpec, ...] = (
    ApplianceSpec("water_pump", 0.75, (1.0, 2.0), (6.0, 17.0), (2.0, 6.0), (300.0, 600.0)),
    ApplianceSpec("iron", 1.0, (1.0,), (7.0, 21.0), (5.0, 15.0), (100.0, 250.0)),
    ApplianceSpec("washing_machine", 0.5, (2.0,), (8.0, 16.0), (3.0, 8.0), (200.0, 400.0)),
)

# Each side of the window around the preferred start is 2 to 6 hours wide
# (2 to 6 slots at hourly resolution). Illustrative.
WINDOW_SIDE_HOURS = (2, 6)

# Relative spread applied to the typical appliance power. Illustrative.
POWER_JITTER = 0.10


@dataclass
class SyntheticDay:
    """All inputs that schedule_day needs for one day.

    Arrays have length T. Power is in kW, prices are in Rs/kWh, the budget is
    in kWh and slot_hours is the slot length in hours.
    """

    jobs: list[Job]
    fixed_load: np.ndarray
    solar: np.ndarray
    price: np.ndarray
    buyback: float
    p_max: float
    budget_kwh: float
    slot_hours: float
    price_case: str
    seed: int

    @property
    def T(self) -> int:
        """Number of slots in the day."""
        return int(self.fixed_load.shape[0])


def slot_midpoints_hours(slot_hours: float) -> np.ndarray:
    """Return the time of day, in hours, at the middle of each slot."""
    n_slots = _slots_per_day(slot_hours)
    return (np.arange(n_slots) + 0.5) * slot_hours


def fixed_load_profile(slot_hours: float, rng: np.random.Generator) -> np.ndarray:
    """Return an illustrative fixed load in kW for each slot.

    The profile has a base of about 0.3 kW, a small morning bump near 07:30
    and a larger evening bump near 20:30, with mild noise. It is clipped to
    the range 0.3 to 0.8 kW.
    """
    hours = slot_midpoints_hours(slot_hours)
    morning = 0.25 * np.exp(-0.5 * ((hours - 7.5) / 1.2) ** 2)
    evening = 0.50 * np.exp(-0.5 * ((hours - 20.5) / 1.8) ** 2)
    noise = rng.uniform(-0.03, 0.03, size=hours.shape)
    return np.clip(0.3 + morning + evening + noise, 0.3, 0.8)


def solar_profile(slot_hours: float, peak_kw: float) -> np.ndarray:
    """Return an illustrative solar output in kW for each slot.

    The output is a half-sine bell between 07:00 and 17:00 with a peak of
    peak_kw at 12:00, evaluated at the middle of each slot, and zero outside
    those hours.
    """
    hours = slot_midpoints_hours(slot_hours)
    phase = (hours - 7.0) / 10.0
    bell = np.where((phase > 0.0) & (phase < 1.0), np.sin(math.pi * phase), 0.0)
    return peak_kw * bell


def generate_jobs(n_jobs: int, slot_hours: float, rng: np.random.Generator) -> list[Job]:
    """Draw n_jobs illustrative jobs with ids 0 to n_jobs - 1.

    Durations and window widths are converted from hours to slots. Every
    window contains the preferred start and satisfies win_hi + duration <= T.
    """
    n_slots = _slots_per_day(slot_hours)
    jobs: list[Job] = []
    for job_id in range(n_jobs):
        spec = APPLIANCES[int(rng.integers(len(APPLIANCES)))]
        duration_hours = spec.duration_hours[int(rng.integers(len(spec.duration_hours)))]
        duration = max(1, round(duration_hours / slot_hours))

        pref_hour = rng.uniform(*spec.pref_hour_range)
        pref_start = min(max(0, round(pref_hour / slot_hours)), n_slots - duration)

        lo_side = int(rng.integers(WINDOW_SIDE_HOURS[0], WINDOW_SIDE_HOURS[1] + 1))
        hi_side = int(rng.integers(WINDOW_SIDE_HOURS[0], WINDOW_SIDE_HOURS[1] + 1))
        win_lo = max(0, pref_start - round(lo_side / slot_hours))
        win_hi = min(n_slots - duration, pref_start + round(hi_side / slot_hours))

        power = spec.power_kw * (1.0 + rng.uniform(-POWER_JITTER, POWER_JITTER))

        jobs.append(
            Job(
                id=job_id,
                appliance=spec.name,
                pref_start=pref_start,
                duration=duration,
                power_kw=round(float(power), 3),
                win_lo=win_lo,
                win_hi=win_hi,
                defer_weight=round(float(rng.uniform(*spec.defer_weight_range)), 2),
                drop_penalty=round(float(rng.uniform(*spec.drop_penalty_range)), 2),
            )
        )
    return jobs


def generate_day(
    seed: int,
    n_jobs: int | None = None,
    *,
    slot_hours: float = 1.0,
    solar_peak_kw: float = DEFAULT_SOLAR_PEAK_KW,
    p_max_kw: float = DEFAULT_P_MAX_KW,
    price_case: str = "flat",
    budget_kwh: float = math.inf,
) -> SyntheticDay:
    """Build one illustrative day that is deterministic for a given seed.

    If n_jobs is None, it is drawn uniformly from 1 to 12. The price is flat
    over the day at the illustrative value for price_case (Rs/kWh). The
    budget is in kWh and defaults to no limit.
    """
    if price_case not in PRICE_CASES:
        raise ValueError(f"Unknown price_case {price_case!r}. Expected one of {sorted(PRICE_CASES)}.")
    rng = np.random.default_rng(seed)
    if n_jobs is None:
        n_jobs = int(rng.integers(DEFAULT_MIN_JOBS, DEFAULT_MAX_JOBS + 1))

    n_slots = _slots_per_day(slot_hours)
    import_price, buyback = PRICE_CASES[price_case]
    return SyntheticDay(
        jobs=generate_jobs(n_jobs, slot_hours, rng),
        fixed_load=fixed_load_profile(slot_hours, rng),
        solar=solar_profile(slot_hours, solar_peak_kw),
        price=np.full(n_slots, import_price),
        buyback=buyback,
        p_max=p_max_kw,
        budget_kwh=budget_kwh,
        slot_hours=slot_hours,
        price_case=price_case,
        seed=seed,
    )


def fixed_only_import_kwh(day: SyntheticDay) -> float:
    """Return the grid energy in kWh that the fixed load alone imports in this day.

    This is the smallest budget for which the day can be feasible.
    """
    return float(np.sum(np.maximum(0.0, day.fixed_load - day.solar)) * day.slot_hours)


def budget_from_fraction(day: SyntheticDay, fraction: float) -> float:
    """Return an illustrative import budget in kWh for tight-budget tests.

    The budget is the fixed load's own imports plus `fraction` times the total
    energy of all jobs. A fraction of 0 leaves no room for job imports, and a
    negative fraction makes the day infeasible.
    """
    job_energy = sum(job.power_kw * job.duration for job in day.jobs) * day.slot_hours
    return fixed_only_import_kwh(day) + fraction * job_energy


def validate_day(day: SyntheticDay) -> list[str]:
    """Check that a day is a valid Stage C input and return a list of problems.

    An empty list means the day is valid. The checks cover array lengths,
    signs, the power cap and every job's window.
    """
    problems: list[str] = []
    n_slots = day.T
    if not math.isclose(n_slots * day.slot_hours, HOURS_PER_DAY):
        problems.append(f"T * slot_hours is {n_slots * day.slot_hours}, expected 24 hours.")
    for name in ("fixed_load", "solar", "price"):
        array = getattr(day, name)
        if array.shape != (n_slots,):
            problems.append(f"{name} has shape {array.shape}, expected ({n_slots},).")
        elif np.any(~np.isfinite(array)) or np.any(array < 0):
            problems.append(f"{name} has negative or non-finite values.")
    if day.buyback < 0:
        problems.append("buyback is negative.")
    if day.budget_kwh < 0:
        problems.append("budget_kwh is negative.")
    if np.any(day.fixed_load > day.p_max):
        problems.append("fixed_load exceeds p_max in some slot.")

    ids = [job.id for job in day.jobs]
    if len(set(ids)) != len(ids):
        problems.append("job ids are not unique.")
    for job in day.jobs:
        prefix = f"job {job.id} ({job.appliance})"
        if job.duration < 1:
            problems.append(f"{prefix}: duration is below one slot.")
        if job.power_kw <= 0:
            problems.append(f"{prefix}: power is not positive.")
        if not 0 <= job.win_lo <= job.pref_start <= job.win_hi:
            problems.append(f"{prefix}: preferred start is not inside the window.")
        if job.win_hi + job.duration > n_slots:
            problems.append(f"{prefix}: window ends after the last slot.")
        if job.defer_weight < 0 or job.drop_penalty < 0:
            problems.append(f"{prefix}: weights are negative.")
        if float(np.max(day.fixed_load)) + job.power_kw > day.p_max:
            problems.append(f"{prefix}: job alone can exceed p_max on top of the fixed load.")
    return problems


def _slots_per_day(slot_hours: float) -> int:
    """Return the number of slots in a day, and fail if slot_hours does not divide 24 hours."""
    n_slots = round(HOURS_PER_DAY / slot_hours)
    if n_slots < 1 or not math.isclose(n_slots * slot_hours, HOURS_PER_DAY):
        raise ValueError(f"slot_hours={slot_hours} does not divide a 24 hour day.")
    return n_slots
