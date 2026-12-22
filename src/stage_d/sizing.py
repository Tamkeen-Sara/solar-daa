"""Exact grid search over explicitly supplied PV/battery system candidates.

No battery catalogue or capital-cost assumptions are embedded in Stage D. The
caller supplies candidate designs and their total installed capital costs; this
module evaluates every candidate and minimises annualised capex plus the
Stage B annual operating cost.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from collections.abc import Iterable

from src.common.tariff import Tariff
from src.common.types import HomeData
from src.stage_b.policy import Policy
from src.stage_d.battery import BatterySpec
from src.stage_d.evaluate import EvaluationResult, evaluate


@dataclass(frozen=True)
class SystemCandidate:
    """One PV/battery design and its total installed capital cost in Rs."""

    pv_kw: float
    battery: BatterySpec
    capex_rs: float
    name: str = ""

    def __post_init__(self) -> None:
        if not math.isfinite(self.pv_kw) or self.pv_kw < 0:
            raise ValueError("candidate pv_kw must be finite and non-negative")
        if not math.isfinite(self.capex_rs) or self.capex_rs < 0:
            raise ValueError("candidate capex_rs must be finite and non-negative")


@dataclass(frozen=True)
class SizingResult:
    """Lowest-cost candidate and the evaluation that supports the choice."""

    candidate: SystemCandidate
    evaluation: EvaluationResult
    annualised_capex_rs: float
    annual_total_cost_rs: float


def size_system(
    home: HomeData,
    candidates: Iterable[SystemCandidate],
    tariff: Tariff,
    policy: Policy,
    *,
    lifetime_years: float,
    s1: int | None = None,
    n_caps: int = 20,
    method: str = "greedy_sa",
    seed: int = 0,
    initial_level: int = 0,
) -> SizingResult:
    """Evaluate every supplied design and return the exact minimum-cost design.

    The objective is capex_rs / lifetime_years + annual Stage B plan cost.
    Candidates are evaluated independently; ties retain the first candidate.
    Battery/PV costs and technical parameters must be supplied by the caller.
    """
    if not math.isfinite(lifetime_years) or lifetime_years <= 0:
        raise ValueError("lifetime_years must be finite and positive")
    options = list(candidates)
    if not options:
        raise ValueError("at least one system candidate is required")

    best: SizingResult | None = None
    for candidate in options:
        result = evaluate(
            home, candidate.pv_kw, candidate.battery, tariff, policy,
            s1=s1, n_caps=n_caps, method=method, seed=seed,
            initial_level=initial_level,
        )
        annualised = candidate.capex_rs / lifetime_years
        total = annualised + result.plan.plan.annual_cost
        current = SizingResult(candidate, result, annualised, total)
        if best is None or total < best.annual_total_cost_rs:
            best = current

    assert best is not None
    return best
