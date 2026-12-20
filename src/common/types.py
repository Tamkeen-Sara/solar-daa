from dataclasses import dataclass
import numpy as np

@dataclass
class Job:
    id: int
    appliance: str
    pref_start: int        # preferred start slot index within the day
    duration: int          # slots
    power_kw: float        # mean power while running
    win_lo: int            # earliest allowed start slot
    win_hi: int            # latest allowed start slot
    defer_weight: float    # Rs per hour of deferral
    drop_penalty: float    # Rs if the job is dropped

@dataclass
class HomeData:
    home_id: str
    fixed_load: np.ndarray     # [days, T] kW, fixed appliances plus unmetered residual
    jobs: list[list[Job]]      # jobs per day
    solar_per_kw: np.ndarray   # [days, T] kW per installed kW of PV
    month_of_day: np.ndarray   # [days] int in 1..12
    dates: np.ndarray          # [days] numpy datetime64[D]
    sanctioned_kw: float
    slot_hours: float          # Δ

@dataclass
class YearPlan:
    caps: list[int]            # chosen cap u_m for m = 1..12
    status: list[int]          # state s_m for m = 1..12
    protected: list[bool]      # billed on protected schedule in month m
    monthly_cost: list[float]  # Bill_m + Gamma_m in Rs
    annual_cost: float
