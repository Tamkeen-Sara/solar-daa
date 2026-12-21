"""Policy comparison logic on the illustrative demo tariff (not NEPRA rates)."""

import math
import sys
import time
from pathlib import Path

import pytest

from src.stage_b.planner import plan_year
from src.common.tariff import bill, load_tariff
from src.stage_b.policy import (
    Policy,
    ProtectedBand,
    compare_planners,
    compare_policies,
    load_policies,
    tariff_for,
)
from src.stage_b.synthetic import synthetic_tables

REPO = Path(__file__).resolve().parents[2]


def homes_and_tables():
    demand = {
        "low": {m: 150.0 for m in range(1, 13)},
        "summer": {1: 140, 2: 130, 3: 160, 4: 250, 5: 400, 6: 420, 7: 430, 8: 410,
                   9: 380, 10: 220, 11: 150, 12: 140},
    }
    cache = {h: synthetic_tables(d, 3000.0) for h, d in demand.items()}
    return {"low": 2.0, "summer": 3.0}, (lambda h, _p: cache[h])


def test_load_policies():
    pols, main = load_policies(REPO / "config" / "policies.yaml")
    by = {p.name: p for p in pols}
    assert by["current"] == Policy("current", 200.0, 6)
    assert math.isinf(by["targeted_eligible"].L) and by["targeted_ineligible"].L == 0
    assert main == ["current", "one_month", "raised_250_low", "raised_250_high"]
    assert by["current"].band is None
    assert by["raised_250_low"].band == ProtectedBand(250.0, 13.01, 300.0)
    assert by["raised_250_high"].band == ProtectedBand(250.0, 33.10, 350.0)


def test_repo_tariff_stops_at_200_and_bands_bill_201_to_250():
    t = load_tariff(str(REPO / "config" / "tariffs.yaml"))
    assert t.protected.max_units == 200
    by = {p.name: p for p in load_policies(REPO / "config" / "policies.yaml")[0]}
    low = tariff_for(by["raised_250_low"], t)
    high = tariff_for(by["raised_250_high"], t)
    base = 100 * 10.54 + 100 * 13.01
    assert bill(230, True, 0, 1, low) == pytest.approx(base + 30 * 13.01 + 300)
    assert bill(230, True, 0, 1, high) == pytest.approx(base + 30 * 33.10 + 350)
    # The band does not change bills at or below 200 units, nor the shared tariff.
    assert bill(150, True, 0, 1, high) == pytest.approx(bill(150, True, 0, 1, t))
    assert t.protected.max_units == 200
    assert tariff_for(by["current"], t) is t


def test_band_must_extend_schedule(demo_tariff):
    with pytest.raises(ValueError, match="not above"):
        tariff_for(Policy("bad", 200, 6, ProtectedBand(150, 1.0, 1.0)), demo_tariff)


def test_compare_policies(demo_tariff):
    homes, tables = homes_and_tables()
    pols = [Policy("current", 200, 6), Policy("one_month", 200, 1), Policy("raised_250", 250, 6),
            Policy("targeted_eligible", math.inf, 0), Policy("targeted_ineligible", 0, 0)]
    df = compare_policies(homes, tables, demo_tariff, pols, "synthetic")
    assert set(df.tables) == {"synthetic"}
    # Without a band the demo protected schedule stops at 200 units, so L = 250 cannot be billed.
    assert (df[df.policy == "raised_250"].status.str.contains("protected slab")).all()
    banded = Policy("raised_250_band", 250, 6, ProtectedBand(250, 14.0, 500.0))
    dfb = compare_policies(homes, tables, demo_tariff, [banded], "synthetic")
    assert (dfb.status == "ok").all()
    ok = df[df.status == "ok"]
    low = ok[(ok.home_id == "low") & (ok.start == "protected_start")].set_index("policy")
    assert low.loc["current", "months_protected"] == 12
    assert low.loc["targeted_ineligible", "months_protected"] == 0
    assert low.loc["targeted_ineligible", "subsidy_proxy_rs"] == 0
    assert low.loc["current", "subsidy_proxy_rs"] > 0
    # Starting unprotected under k = 6 loses the first six months.
    cur0 = ok[(ok.home_id == "low") & (ok.policy == "current") & (ok.start == "unprotected_start")]
    assert cur0.months_protected.iloc[0] == 6


def test_compare_planners(demo_tariff):
    homes, tables = homes_and_tables()
    pc = compare_planners(homes, tables, demo_tariff, Policy("current", 200, 6), "synthetic")
    assert (pc.dp_saving_vs_greedy_rs >= -1e-6).all()
    assert set(pc.s1) == {0, 6}


def test_plan_year_speed_demo(demo_tariff):
    """Indicative only; the reported timing comes from experiments/part1/time_stage_b.py."""
    sys.path.insert(0, str(REPO / "experiments" / "part1"))
    from time_stage_b import random_tables

    g, e, i = random_tables(300, 1)
    t0 = time.perf_counter()
    plan_year(g, e, i, demo_tariff, 200, 6, 6, 5.0)
    assert time.perf_counter() - t0 < 1.0


def test_scripts_refuse_fixture_and_incomplete_tariff(tmp_path):
    import yaml

    sys.path.insert(0, str(REPO / "experiments" / "part1"))
    from policy_comparison import require_real_tariff

    with pytest.raises(SystemExit, match="fixture"):
        require_real_tariff(str(REPO / "tests" / "fixtures" / "tariff_demo.yaml"))
    assert require_real_tariff(str(REPO / "config" / "tariffs.yaml")).is_complete()
    d = yaml.safe_load((REPO / "config" / "tariffs.yaml").read_text(encoding="utf-8"))
    d["buyback_rs_per_kwh"] = None
    p = tmp_path / "incomplete.yaml"
    p.write_text(yaml.safe_dump(d), encoding="utf-8")
    with pytest.raises(SystemExit, match="buyback_rs_per_kwh"):
        require_real_tariff(str(p))
