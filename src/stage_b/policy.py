"""Policy comparison and planner comparison on Stage B tables.

The functions here are used by experiments/part1/policy_comparison.py and are
kept separate so that tests can run them on the illustrative demo tariff.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import yaml

from src.common.tariff import Tariff, subsidy_proxy
from src.stage_b.planner import PlanResult, dp_plan, fixed_rule_plan, greedy_plan

Table = dict[int, dict[int, float]]
TablesFn = Callable[[str, str], tuple[Table, Table, Table]]


@dataclass(frozen=True)
class Policy:
    """Protected slab policy: limit L in units per month and memory k in months."""

    name: str
    L: float
    k: int


def load_policies(path: str | Path = "config/policies.yaml") -> tuple[list[Policy], list[str]]:
    """All scenarios and the names of the main scenarios."""
    with Path(path).open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    pols = []
    for name, spec in raw["scenarios"].items():
        L = spec["L"]
        L = math.inf if isinstance(L, str) and L.strip().lower() in (".inf", "inf") else float(L)
        pols.append(Policy(name=name, L=L, k=int(spec["k"])))
    return pols, list(raw.get("main_scenarios", []))


def _summary(res: PlanResult, tariff: Tariff, sanctioned_kw: float) -> dict[str, float]:
    sub = sum(subsidy_proxy(imp, tariff, sanctioned_kw)
              for imp, p in zip(res.imports, res.plan.protected) if p)
    return {"annual_cost_rs": res.plan.annual_cost, "annual_bill_rs": res.total_bill,
            "comfort_cost_rs": res.comfort_cost, "months_protected": res.months_protected,
            "subsidy_proxy_rs": sub, "annual_imports_kwh": float(sum(res.imports))}


def compare_policies(homes: Mapping[str, float], tables: TablesFn, tariff: Tariff,
                     policies: list[Policy], table_label: str) -> pd.DataFrame:
    """DP plan per home, policy and initial state (s1 = k and s1 = 0).

    homes maps home id to sanctioned load in kW. tables(home_id, policy_name)
    returns (gamma, exports, imports). Policies that cannot be evaluated with the
    current tariff (for example L above the protected schedule) get a row with
    status set to the error message.
    """
    rows = []
    for h, kw in homes.items():
        for pol in policies:
            g, e, i = tables(h, pol.name)
            for s1_name, s1 in (("protected_start", pol.k), ("unprotected_start", 0)):
                if pol.k == 0 and s1_name == "unprotected_start":
                    continue
                base = {"home_id": h, "policy": pol.name, "L": pol.L, "k": pol.k,
                        "s1": s1, "start": s1_name, "tables": table_label}
                try:
                    res = dp_plan(g, e, i, tariff, pol.L, pol.k, s1, kw)
                except ValueError as exc:
                    rows.append({**base, "status": str(exc)})
                    continue
                rows.append({**base, "status": "ok", **_summary(res, tariff, kw)})
    return pd.DataFrame(rows)


def compare_planners(homes: Mapping[str, float], tables: TablesFn, tariff: Tariff,
                     policy: Policy, table_label: str) -> pd.DataFrame:
    """DP against greedy against fixed rule for one policy, from s1 = k and s1 = 0."""
    rows = []
    for h, kw in homes.items():
        g, e, i = tables(h, policy.name)
        for s1 in sorted({policy.k, 0}):
            dp = dp_plan(g, e, i, tariff, policy.L, policy.k, s1, kw)
            gr = greedy_plan(g, e, i, tariff, policy.L, policy.k, s1, kw)
            fx = fixed_rule_plan(g, e, i, tariff, policy.L, policy.k, s1, kw)
            rows.append({
                "home_id": h, "policy": policy.name, "s1": s1, "tables": table_label,
                "dp_cost_rs": dp.plan.annual_cost, "greedy_cost_rs": gr.plan.annual_cost,
                "fixed_cost_rs": fx.plan.annual_cost,
                "fixed_feasible": fx.feasible,
                "fixed_infeasible_months": ",".join(map(str, fx.infeasible_months)),
                "dp_saving_vs_greedy_rs": gr.plan.annual_cost - dp.plan.annual_cost,
                "dp_saving_vs_fixed_rs": (fx.plan.annual_cost - dp.plan.annual_cost
                                          if fx.feasible else math.nan),
                "dp_months_protected": dp.months_protected,
                "greedy_months_protected": gr.months_protected,
            })
    return pd.DataFrame(rows)
