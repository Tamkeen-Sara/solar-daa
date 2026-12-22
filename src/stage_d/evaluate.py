"""Battery-aware monthly tables and Stage B policy evaluation.

For each monthly import cap, Stage C allocates the cap across observed days and
schedules movable jobs. Stage D then dispatches the battery independently each
day. Monthly imports/exports are measured after battery dispatch, while gamma
contains scheduling comfort cost plus battery wear (not the energy bill, which
Stage B computes from the tariff).
"""
from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np

from src.common.tariff import Tariff
from src.common.types import HomeData
from src.pipeline.stage_c_tables import (
    CAP_MARGIN_KWH, Table, cap_grid, daily_budgets, import_price, month_days,
)
from src.stage_b.planner import PlanResult, dp_plan
from src.stage_b.policy import Policy, tariff_for
from src.stage_c.model import fixed_import_kwh
from src.stage_c.schedule import schedule_day
from src.stage_d.battery import BatterySpec, dispatch_day


@dataclass
class EvaluationResult:
    """Battery-aware tables and the optimal Stage B annual plan."""

    gamma: Table
    exports: Table
    imports: Table
    plan: PlanResult


def evaluate_tables(
    home: HomeData,
    pv_kw: float,
    battery: BatterySpec,
    tariff: Tariff,
    policy: Policy,
    *,
    n_caps: int = 20,
    method: str = "greedy_sa",
    seed: int = 0,
    initial_level: int = 0,
) -> tuple[Table, Table, Table]:
    """Build ``(gamma, exports, imports)`` tables for one PV/battery design.

    Monthly caps are generated using the same fixed-load and unconstrained
    Stage C bounds as the provisional no-battery tables. The battery is reset
    to ``initial_level`` at the start of each day and must finish that day at
    or above that level.
    """
    if not math.isfinite(pv_kw) or pv_kw < 0:
        raise ValueError("pv_kw must be finite and non-negative")
    if n_caps < 1:
        raise ValueError("n_caps must be at least 1")
    if not 0 <= initial_level <= battery.levels:
        raise ValueError("initial_level must be between zero and battery.levels")

    solar = np.asarray(home.solar_per_kw, dtype=float) * pv_kw
    dt = float(home.slot_hours)
    buyback = tariff.buyback_rs_per_kwh
    T = home.fixed_load.shape[1]

    def schedule(d: int, price: float, budget: float):
        return schedule_day(
            home.jobs[d], home.fixed_load[d], solar[d], np.full(T, price),
            buyback, home.sanctioned_kw, budget, slot_hours=dt,
            method=method, seed=seed + int(d),
        )

    gamma: Table = {}
    exports: Table = {}
    imports: Table = {}
    for md in month_days(home):
        days, scale = md.days, md.scale
        fixed_imp = np.array([
            fixed_import_kwh(home.fixed_load[d], solar[d], dt) for d in days
        ])
        demand = scale * float(
            home.fixed_load[days].sum() * dt
            + sum(j.power_kw * j.duration * dt for d in days for j in home.jobs[d])
        )
        free_price = import_price(demand, tariff)
        free_imp = np.array([
            schedule(int(d), free_price, math.inf).import_kwh for d in days
        ])

        gamma[md.month], exports[md.month], imports[md.month] = {}, {}, {}
        lower = scale * float(fixed_imp.sum())
        upper = scale * float(free_imp.sum())
        for cap in cap_grid(lower, upper, n_caps):
            budgets = daily_budgets(
                fixed_imp, free_imp, (cap - CAP_MARGIN_KWH) / scale
            )
            price = import_price(cap, tariff)
            day_gamma = 0.0
            month_imports = 0.0
            month_exports = 0.0
            feasible = True
            for d, budget in zip(days, budgets):
                day = schedule(int(d), price, float(budget))
                if not day.feasible:
                    feasible = False
                net = np.asarray(day.load_kw, dtype=float) - solar[int(d)]
                dispatched = dispatch_day(
                    net, np.full(T, price), buyback, battery, dt,
                    initial_level=initial_level,
                )
                day_gamma += day.comfort_cost + dispatched.wear_cost_rs
                month_imports += dispatched.imports_kwh
                month_exports += dispatched.exports_kwh

            gamma[md.month][cap] = scale * day_gamma if feasible else math.inf
            imports[md.month][cap] = scale * month_imports
            exports[md.month][cap] = scale * month_exports

            # A battery should not invalidate the Stage C cap. If numerical or
            # modelling effects do, mark this cap infeasible for Stage B.
            if imports[md.month][cap] > cap + 1e-7:
                gamma[md.month][cap] = math.inf

    return gamma, exports, imports


def evaluate(
    home: HomeData,
    pv_kw: float,
    battery: BatterySpec,
    tariff: Tariff,
    policy: Policy,
    *,
    s1: int | None = None,
    n_caps: int = 20,
    method: str = "greedy_sa",
    seed: int = 0,
    initial_level: int = 0,
) -> EvaluationResult:
    """Evaluate one PV/battery design under a protected-tariff policy."""
    gamma, exports, imports = evaluate_tables(
        home, pv_kw, battery, tariff, policy, n_caps=n_caps,
        method=method, seed=seed, initial_level=initial_level,
    )
    policy_tariff = tariff_for(policy, tariff)
    start_state = policy.k if s1 is None else s1
    plan = dp_plan(
        gamma, exports, imports, policy_tariff, policy.L, policy.k,
        start_state, home.sanctioned_kw,
    )
    return EvaluationResult(gamma, exports, imports, plan)
