"""Stage B: monthly import caps under the protected slab with memory.

The household is billed on the protected schedule in month m only if it imported
at most L units in each of the previous k months and is compliant in month m.
The state s_m in {0, ..., k} counts consecutive compliant months before month m,
capped at k. Month m is protected when s_m = k and imports_m <= L.

Inputs are tables keyed by [month][cap] (cap in integer units, kWh):
  gamma[m][u]    comfort cost plus battery wear in Rs, inf if cap u is infeasible
  exports[m][u]  exported energy in kWh
  imports[m][u]  realised imports in kWh, at most u

Four planners are provided:
  C1 plan_year / dp_plan     exact backward dynamic programme, O(M * (k + 1) * |U|)
  C2 greedy_plan             myopic, keeps each month compliant at lowest gamma
  C3 fixed_rule_plan         lowest-cost compliant cap every month
  C4 enumerate_plan          brute force over all cap sequences, small instances only
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field

import numpy as np

from src.common.tariff import Tariff, bill
from src.common.types import YearPlan

Table = dict[int, dict[int, float]]


@dataclass
class PlanResult:
    """A plan with the per-month quantities needed for reporting."""

    plan: YearPlan
    months: list[int]
    imports: list[float]
    exports: list[float]
    gamma: list[float]
    bills: list[float]
    infeasible_months: list[int] = field(default_factory=list)

    @property
    def feasible(self) -> bool:
        """False when a rule could not satisfy its constraint in some month."""
        return not self.infeasible_months

    @property
    def months_protected(self) -> int:
        return int(sum(self.plan.protected))

    @property
    def comfort_cost(self) -> float:
        return float(sum(self.gamma))

    @property
    def total_bill(self) -> float:
        return float(sum(self.bills))


@dataclass
class _MonthTable:
    month: int
    caps: np.ndarray        # int caps with finite gamma, ascending
    imports: np.ndarray
    exports: np.ndarray
    gamma: np.ndarray
    compliant: np.ndarray   # imports <= L
    can_protect: np.ndarray  # compliant and inside the protected schedule
    cost_std: np.ndarray    # bill on standard schedule plus gamma
    cost_prot: np.ndarray   # bill on protected schedule plus gamma, inf where not allowed
    bill_std: np.ndarray
    bill_prot: np.ndarray


def _check_policy(L: float, k: int, s1: int, tariff: Tariff) -> None:
    if k < 0:
        raise ValueError(f"k must be non-negative, got {k}.")
    if not 0 <= s1 <= k:
        raise ValueError(f"s1 must be in 0..k = 0..{k}, got {s1}.")
    if L < 0:
        raise ValueError(f"L must be non-negative, got {L}.")
    pmax = tariff.protected.max_units
    if math.isfinite(L) and L > pmax:
        raise ValueError(
            f"L = {L} units is above the last protected slab ({pmax} units), so protected "
            "bills for imports between them are undefined. Extend protected.slabs and "
            "protected.fixed_charge_rs_per_kw in config/tariffs.yaml (see OPEN_QUESTIONS.md)."
        )


def _build_tables(gamma: Table, exports: Table, imports: Table, tariff: Tariff,
                  L: float, sanctioned_kw: float) -> list[_MonthTable]:
    months = sorted(gamma)
    if not months:
        raise ValueError("gamma has no months.")
    pmax = tariff.protected.max_units
    out: list[_MonthTable] = []
    for m in months:
        g_m = gamma[m]
        caps = sorted(u for u, g in g_m.items() if math.isfinite(g))
        if not caps:
            raise ValueError(f"Month {m} has no feasible cap (every gamma is inf).")
        missing = [u for u in caps if u not in imports.get(m, {}) or u not in exports.get(m, {})]
        if missing:
            raise ValueError(f"Month {m}: caps {missing[:5]} lack imports or exports entries.")
        imp = np.array([float(imports[m][u]) for u in caps])
        exp = np.array([float(exports[m][u]) for u in caps])
        gam = np.array([float(g_m[u]) for u in caps])
        if np.any(imp > np.array(caps) + 1e-9):
            raise ValueError(f"Month {m}: realised imports exceed the cap.")
        compliant = imp <= L
        # L = 0 means the household is not eligible, so even a month with zero
        # imports is not protected.
        can_protect = compliant & (imp <= pmax) & (L > 0)
        b_std = np.array([bill(i, False, e, sanctioned_kw, tariff) for i, e in zip(imp, exp)])
        b_prot = np.full(len(caps), math.inf)
        for j in np.flatnonzero(can_protect):
            b_prot[j] = bill(imp[j], True, exp[j], sanctioned_kw, tariff)
        out.append(_MonthTable(
            month=m, caps=np.array(caps, dtype=int), imports=imp, exports=exp, gamma=gam,
            compliant=compliant, can_protect=can_protect,
            cost_std=b_std + gam, cost_prot=b_prot + gam, bill_std=b_std, bill_prot=b_prot,
        ))
    return out


def _month_cost(t: _MonthTable, s: int, k: int) -> tuple[np.ndarray, np.ndarray]:
    """Cost per cap from state s, and whether each cap is billed as protected."""
    protected = t.can_protect if s == k else np.zeros(len(t.caps), dtype=bool)
    return np.where(protected, t.cost_prot, t.cost_std), protected


def _next_state(s: int, compliant: bool, k: int) -> int:
    return min(k, s + 1) if compliant else 0


def _simulate(tables: list[_MonthTable], choice_idx: list[int], k: int, s1: int,
              infeasible: list[int] | None = None) -> PlanResult:
    s = s1
    caps, status, prot, cost, imps, exps, gams, bills = [], [], [], [], [], [], [], []
    for t, j in zip(tables, choice_idx):
        c, p = _month_cost(t, s, k)
        caps.append(int(t.caps[j]))
        status.append(s)
        prot.append(bool(p[j]))
        cost.append(float(c[j]))
        imps.append(float(t.imports[j]))
        exps.append(float(t.exports[j]))
        gams.append(float(t.gamma[j]))
        bills.append(float(t.bill_prot[j] if p[j] else t.bill_std[j]))
        s = _next_state(s, bool(t.compliant[j]), k)
    plan = YearPlan(caps=caps, status=status, protected=prot, monthly_cost=cost,
                    annual_cost=float(sum(cost)))
    return PlanResult(plan=plan, months=[t.month for t in tables], imports=imps, exports=exps,
                      gamma=gams, bills=bills, infeasible_months=list(infeasible or []))


def dp_plan(gamma: Table, exports: Table, imports: Table, tariff: Tariff, L: float, k: int,
            s1: int, sanctioned_kw: float) -> PlanResult:
    """C1: exact backward dynamic programme over (month, status state)."""
    _check_policy(L, k, s1, tariff)
    tables = _build_tables(gamma, exports, imports, tariff, L, sanctioned_kw)
    n_states = k + 1
    V = np.zeros(n_states)
    choice: list[np.ndarray] = [np.zeros(n_states, dtype=int) for _ in tables]
    for i in range(len(tables) - 1, -1, -1):
        t = tables[i]
        V_new = np.empty(n_states)
        for s in range(n_states):
            c, _ = _month_cost(t, s, k)
            cont = np.where(t.compliant, V[min(k, s + 1)], V[0])
            total = c + cont
            j = int(np.argmin(total))
            choice[i][s] = j
            V_new[s] = total[j]
        V = V_new
    s = s1
    idx: list[int] = []
    for i, t in enumerate(tables):
        j = int(choice[i][s])
        idx.append(j)
        s = _next_state(s, bool(t.compliant[j]), k)
    return _simulate(tables, idx, k, s1)


def plan_year(gamma: dict[int, dict[int, float]],
              exports: dict[int, dict[int, float]],
              imports: dict[int, dict[int, float]],
              tariff: "Tariff", L: float, k: int, s1: int,
              sanctioned_kw: float) -> YearPlan:
    """Optimal monthly caps for one year by dynamic programming (C1).

    gamma is in Rs, exports and imports in kWh, L in units (kWh), k in months,
    s1 is the initial status state in 0..k and sanctioned_kw is in kW.
    Returns the YearPlan with costs in Rs.
    """
    return dp_plan(gamma, exports, imports, tariff, L, k, s1, sanctioned_kw).plan


def greedy_plan(gamma: Table, exports: Table, imports: Table, tariff: Tariff, L: float, k: int,
                s1: int, sanctioned_kw: float) -> PlanResult:
    """C2: each month in order, the compliant cap with the lowest gamma.

    If no compliant cap exists, the cap with the lowest bill plus gamma is taken.
    Future months are ignored. Ties on gamma are broken by the month's cost.
    """
    _check_policy(L, k, s1, tariff)
    tables = _build_tables(gamma, exports, imports, tariff, L, sanctioned_kw)
    s = s1
    idx: list[int] = []
    for t in tables:
        c, _ = _month_cost(t, s, k)
        if t.compliant.any():
            cand = np.flatnonzero(t.compliant)
            j = int(cand[np.lexsort((c[cand], t.gamma[cand]))[0]])
        else:
            j = int(np.argmin(c))
        idx.append(j)
        s = _next_state(s, bool(t.compliant[j]), k)
    return _simulate(tables, idx, k, s1)


def fixed_rule_plan(gamma: Table, exports: Table, imports: Table, tariff: Tariff, L: float,
                    k: int, s1: int, sanctioned_kw: float) -> PlanResult:
    """C3: always the lowest-cost compliant cap.

    Months with no compliant cap are reported in `infeasible_months`. For those
    months the lowest-cost cap is used so that the rest of the year can still be
    evaluated, but the plan as a whole is marked infeasible.
    """
    _check_policy(L, k, s1, tariff)
    tables = _build_tables(gamma, exports, imports, tariff, L, sanctioned_kw)
    s = s1
    idx: list[int] = []
    bad: list[int] = []
    for t in tables:
        c, _ = _month_cost(t, s, k)
        if t.compliant.any():
            cc = np.where(t.compliant, c, math.inf)
            j = int(np.argmin(cc))
        else:
            bad.append(t.month)
            j = int(np.argmin(c))
        idx.append(j)
        s = _next_state(s, bool(t.compliant[j]), k)
    return _simulate(tables, idx, k, s1, infeasible=bad)


def enumerate_plan(gamma: Table, exports: Table, imports: Table, tariff: Tariff, L: float,
                   k: int, s1: int, sanctioned_kw: float,
                   max_plans: int = 2_000_000) -> PlanResult:
    """C4: exhaustive search over every cap sequence. For correctness checks only."""
    _check_policy(L, k, s1, tariff)
    tables = _build_tables(gamma, exports, imports, tariff, L, sanctioned_kw)
    n_plans = math.prod(len(t.caps) for t in tables)
    if n_plans > max_plans:
        raise ValueError(f"{n_plans} plans exceed max_plans = {max_plans}; use a smaller instance.")
    best_cost = math.inf
    best: tuple[int, ...] | None = None
    for combo in itertools.product(*(range(len(t.caps)) for t in tables)):
        s = s1
        total = 0.0
        for t, j in zip(tables, combo):
            prot = s == k and t.can_protect[j]
            total += t.cost_prot[j] if prot else t.cost_std[j]
            if total >= best_cost:
                break
            s = _next_state(s, bool(t.compliant[j]), k)
        else:
            if total < best_cost:
                best_cost, best = total, combo
    assert best is not None
    return _simulate(tables, list(best), k, s1)
