"""Exact integer program for one day (C1, the benchmark for the heuristics).

This is the model of Section 4, built in PuLP and solved with the bundled CBC
solver. Dropping is part of the model through the z_j variables, so the ILP
also serves as the third job-dropping method.
"""

from __future__ import annotations

import math
import os
import re
import tempfile
import time
import warnings
from dataclasses import dataclass

import numpy as np
import pulp

from src.common.types import DaySchedule, Job
from src.stage_c.model import build_day_schedule, fixed_import_kwh

DEFAULT_TIME_LIMIT_S = 60.0

# Tolerance, in kWh, when checking the fixed load against the budget.
BUDGET_TOL_KWH = 1e-9


@dataclass
class ILPResult:
    """The ILP schedule together with solver details.

    status is "optimal", "feasible" (stopped at the time limit with a
    schedule), "infeasible" or "not_solved". objective is the solver's
    objective value in Rs. mip_gap is the relative gap reported by CBC when
    the solve is not optimal, and None otherwise. runtime_s is the wall-clock
    time in seconds. import_kw and export_kw are the solver's grid flows per
    slot in kW, or None when there is no solution.
    """

    schedule: DaySchedule
    status: str
    objective: float | None
    mip_gap: float | None
    runtime_s: float
    import_kw: np.ndarray | None
    export_kw: np.ndarray | None


def ilp_schedule(
    jobs: list[Job],
    fixed_load: np.ndarray,
    solar: np.ndarray,
    price: np.ndarray,
    buyback: float,
    p_max: float,
    budget_kwh: float,
    *,
    slot_hours: float = 1.0,
    time_limit_s: float = DEFAULT_TIME_LIMIT_S,
) -> ILPResult:
    """Solve the day exactly and return the schedule with solver details.

    Inputs use the same units as schedule_day: kW per slot for loads and
    solar, Rs/kWh for prices, kW for p_max, kWh for the budget and hours for
    slot_hours. time_limit_s is the CBC time limit in seconds.

    If the fixed load alone imports more than the budget, or the model has
    no solution, the schedule has feasible=False and every job dropped.
    """
    started = time.perf_counter()
    fixed_load = np.asarray(fixed_load, dtype=float)
    solar = np.asarray(solar, dtype=float)
    price = np.asarray(price, dtype=float)
    n_slots = len(fixed_load)

    def infeasible_result(status: str) -> ILPResult:
        schedule = build_day_schedule(
            jobs, {}, fixed_load, solar, price, buyback, slot_hours, feasible=False, method="ilp"
        )
        return ILPResult(schedule, status, None, None, time.perf_counter() - started, None, None)

    if fixed_import_kwh(fixed_load, solar, slot_hours) > budget_kwh + BUDGET_TOL_KWH:
        return infeasible_result("infeasible")

    prob = pulp.LpProblem("stage_c_day", pulp.LpMinimize)

    # x[j, t] = 1 if job j starts at slot t; z[j] = 1 if job j is dropped.
    x = {
        (job.id, t): _new_var(prob, f"x_{job.id}_{t}", cat=pulp.LpBinary)
        for job in jobs
        for t in range(job.win_lo, job.win_hi + 1)
    }
    z = {job.id: _new_var(prob, f"z_{job.id}", cat=pulp.LpBinary) for job in jobs}
    g = [_new_var(prob, f"g_{tau}", lowBound=0) for tau in range(n_slots)]
    e = [_new_var(prob, f"e_{tau}", lowBound=0) for tau in range(n_slots)]

    # Deferral |t_j - s*_j| is linear in x, because exactly one start (or the
    # drop) is chosen. Each x[j, t] carries its own deferral cost directly,
    # which is exact and needs no extra variables.
    energy_cost = pulp.lpSum(slot_hours * (price[tau] * g[tau] - buyback * e[tau]) for tau in range(n_slots))
    deferral_cost = pulp.lpSum(
        job.defer_weight * slot_hours * abs(t - job.pref_start) * x[job.id, t]
        for job in jobs
        for t in range(job.win_lo, job.win_hi + 1)
    )
    drop_cost = pulp.lpSum(job.drop_penalty * z[job.id] for job in jobs)
    prob += energy_cost + deferral_cost + drop_cost

    for job in jobs:
        prob += (
            pulp.lpSum(x[job.id, t] for t in range(job.win_lo, job.win_hi + 1)) + z[job.id] == 1,
            f"assign_{job.id}",
        )

    # Load in slot tau: fixed load plus every job whose run covers tau.
    big_m = p_max + float(np.max(solar, initial=0.0))
    for tau in range(n_slots):
        job_load = pulp.lpSum(
            job.power_kw * x[job.id, t]
            for job in jobs
            for t in range(max(job.win_lo, tau - job.duration + 1), min(job.win_hi, tau) + 1)
        )
        load = float(fixed_load[tau]) + job_load
        # The cap limits the jobs only. If the fixed load alone is above the
        # cap in some slot, no job may run there, which matches the greedy step.
        if any(job.win_lo <= tau and tau - job.duration + 1 <= job.win_hi for job in jobs):
            prob += job_load <= max(0.0, p_max - float(fixed_load[tau])), f"cap_{tau}"
        prob += g[tau] - e[tau] == load - float(solar[tau]), f"balance_{tau}"
        # Where importing is cheaper than the buyback rate, the solver could
        # profit from buying and selling in the same slot. A binary y stops it.
        if price[tau] < buyback:
            y = _new_var(prob, f"y_{tau}", cat=pulp.LpBinary)
            prob += g[tau] <= big_m * y, f"import_only_{tau}"
            prob += e[tau] <= big_m * (1 - y), f"export_only_{tau}"

    if math.isfinite(budget_kwh):
        prob += pulp.lpSum(slot_hours * g[tau] for tau in range(n_slots)) <= budget_kwh, "budget"

    status, mip_gap = _solve(prob, time_limit_s)
    runtime_s = time.perf_counter() - started
    if status in ("infeasible", "not_solved"):
        result = infeasible_result(status)
        result.runtime_s = runtime_s
        return result

    starts = {
        job.id: t
        for job in jobs
        for t in range(job.win_lo, job.win_hi + 1)
        if (x[job.id, t].value() or 0.0) > 0.5
    }
    schedule = build_day_schedule(
        jobs, starts, fixed_load, solar, price, buyback, slot_hours, feasible=True, method="ilp"
    )
    return ILPResult(
        schedule=schedule,
        status=status,
        objective=float(pulp.value(prob.objective)),
        mip_gap=mip_gap,
        runtime_s=runtime_s,
        import_kw=np.array([v.value() or 0.0 for v in g]),
        export_kw=np.array([v.value() or 0.0 for v in e]),
    )


def _new_var(
    prob: pulp.LpProblem,
    name: str,
    lowBound: float | None = None,
    cat: str = pulp.LpContinuous,
) -> pulp.LpVariable:
    """Create a variable attached to the problem, using the newer PuLP API when it exists."""
    if hasattr(prob, "add_variable"):
        return prob.add_variable(name, lowBound=lowBound, cat=cat)
    return pulp.LpVariable(name, lowBound=lowBound, cat=cat)


def _solve(prob: pulp.LpProblem, time_limit_s: float) -> tuple[str, float | None]:
    """Run CBC and return the status and, if the solve is not optimal, the MIP gap.

    CBC writes a log file, which is read for the final gap when the time
    limit stops the search early.
    """
    handle, log_path = tempfile.mkstemp(suffix=".log", prefix="stage_c_cbc_")
    os.close(handle)
    try:
        # PuLP 3.3 marks the bundled CBC interface as deprecated, but the
        # bundled solver is the one the project relies on, so the notice is hidden.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            solver = pulp.PULP_CBC_CMD(msg=False, timeLimit=time_limit_s, gapRel=0.0, logPath=log_path)
        prob.solve(solver)
        if prob.sol_status == pulp.LpSolutionOptimal:
            return "optimal", None
        if prob.sol_status == pulp.LpSolutionIntegerFeasible:
            return "feasible", _read_gap(log_path)
        if prob.sol_status == pulp.LpSolutionInfeasible:
            return "infeasible", None
        return "not_solved", None
    finally:
        try:
            os.remove(log_path)
        except OSError:
            pass


def _read_gap(log_path: str) -> float | None:
    """Return the last relative gap reported in a CBC log, or None if there is none."""
    try:
        with open(log_path, "r", encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    except OSError:
        return None
    matches = re.findall(r"Gap:\s*([0-9.eE+-]+)", text)
    return float(matches[-1]) if matches else None
