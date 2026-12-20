"""Stage B tests on the illustrative demo tariff (not NEPRA rates)."""

import math
import random

import pytest

from src.stage_b.planner import (
    dp_plan,
    enumerate_plan,
    fixed_rule_plan,
    greedy_plan,
    plan_year,
)
from src.stage_b.synthetic import cap_grid, synthetic_tables


def tables_from_imports(seq, gamma_val=0.0):
    """One cap per month whose realised imports are seq[m - 1]."""
    gamma, exports, imports = {}, {}, {}
    for m, x in enumerate(seq, start=1):
        u = int(x)
        gamma[m] = {u: gamma_val}
        exports[m] = {u: 0.0}
        imports[m] = {u: float(x)}
    return gamma, exports, imports


def random_instance(rng, months, n_caps):
    gamma, exports, imports = {}, {}, {}
    for m in range(1, months + 1):
        caps = sorted(rng.sample(range(50, 400, 5), n_caps))
        gamma[m], exports[m], imports[m] = {}, {}, {}
        for u in caps:
            gamma[m][u] = math.inf if rng.random() < 0.1 else rng.uniform(0, 3000)
            exports[m][u] = rng.choice([0.0, rng.uniform(0, 50)])
            imports[m][u] = float(u) - rng.choice([0.0, rng.uniform(0, 10)])
        if all(math.isinf(g) for g in gamma[m].values()):
            gamma[m][caps[0]] = 0.0
    return gamma, exports, imports


class TestDPOptimality:
    def test_matches_enumeration_on_200_random_instances(self, demo_tariff):
        rng = random.Random(12345)
        for _ in range(200):
            months = rng.randint(2, 6)
            n_caps = rng.randint(2, 3)
            k = rng.randint(0, 4)
            L = rng.choice([150.0, 200.0])
            s1 = rng.randint(0, k)
            g, e, i = random_instance(rng, months, n_caps)
            dp = dp_plan(g, e, i, demo_tariff, L, k, s1, 2.0)
            ex = enumerate_plan(g, e, i, demo_tariff, L, k, s1, 2.0)
            assert dp.plan.annual_cost == pytest.approx(ex.plan.annual_cost, rel=1e-9, abs=1e-6)

    def test_matches_enumeration_full_year(self, demo_tariff):
        rng = random.Random(7)
        for _ in range(3):
            g, e, i = random_instance(rng, 12, 2)
            for k, s1 in ((6, 6), (6, 0), (1, 1)):
                dp = dp_plan(g, e, i, demo_tariff, 200, k, s1, 2.0)
                ex = enumerate_plan(g, e, i, demo_tariff, 200, k, s1, 2.0)
                assert dp.plan.annual_cost == pytest.approx(ex.plan.annual_cost)

    def test_dp_never_worse_than_heuristics(self, demo_tariff):
        rng = random.Random(99)
        for _ in range(50):
            g, e, i = random_instance(rng, 12, 6)
            dp = dp_plan(g, e, i, demo_tariff, 200, 6, 6, 2.0).plan.annual_cost
            assert dp <= greedy_plan(g, e, i, demo_tariff, 200, 6, 6, 2.0).plan.annual_cost + 1e-6
            assert dp <= fixed_rule_plan(g, e, i, demo_tariff, 200, 6, 6, 2.0).plan.annual_cost + 1e-6

    def test_plan_year_returns_dp_plan(self, demo_tariff):
        g, e, i = synthetic_tables({m: 250.0 for m in range(1, 13)})
        p = plan_year(g, e, i, demo_tariff, 200, 6, 6, 2.0)
        assert len(p.caps) == 12
        assert p.annual_cost == pytest.approx(sum(p.monthly_cost))


class TestStateLogic:
    def test_k6_reset_and_rebuild(self, demo_tariff):
        seq = [150, 150, 250, 150, 150, 150, 150, 150, 150, 150, 150, 150]
        r = dp_plan(*tables_from_imports(seq), demo_tariff, 200, 6, 6, 1.0)
        assert r.plan.status == [6, 6, 6, 0, 1, 2, 3, 4, 5, 6, 6, 6]
        assert r.plan.protected == [True, True, False, False, False, False, False, False,
                                    False, True, True, True]

    def test_k6_start_unprotected(self, demo_tariff):
        seq = [100] * 12
        r = dp_plan(*tables_from_imports(seq), demo_tariff, 200, 6, 0, 1.0)
        assert r.plan.status == [0, 1, 2, 3, 4, 5, 6, 6, 6, 6, 6, 6]
        assert r.plan.protected == [False] * 6 + [True] * 6

    def test_boundary_at_L_is_compliant(self, demo_tariff):
        seq = [200, 201, 200, 200]
        r = dp_plan(*tables_from_imports(seq), demo_tariff, 200, 1, 1, 1.0)
        assert r.plan.status == [1, 1, 0, 1]
        assert r.plan.protected == [True, False, False, True]

    def test_k1(self, demo_tariff):
        seq = [150, 250, 150, 150, 250, 250, 150, 150, 150, 150, 150, 150]
        r = dp_plan(*tables_from_imports(seq), demo_tariff, 200, 1, 1, 1.0)
        assert r.plan.status == [1, 1, 0, 1, 1, 0, 0, 1, 1, 1, 1, 1]
        assert r.plan.protected == [True, False, False, True, False, False, False, True,
                                    True, True, True, True]

    def test_k0_depends_only_on_compliance(self, demo_tariff):
        seq = [150, 250, 150, 250, 150, 150, 250, 150, 150, 150, 150, 150]
        r = dp_plan(*tables_from_imports(seq), demo_tariff, 200, 0, 0, 1.0)
        assert r.plan.status == [0] * 12
        assert r.plan.protected == [x <= 200 for x in seq]

    def test_monthly_cost_matches_bill(self, demo_tariff):
        from src.common.tariff import bill

        seq = [150, 250, 150]
        r = dp_plan(*tables_from_imports(seq, gamma_val=10.0), demo_tariff, 200, 0, 0, 2.0)
        assert r.plan.monthly_cost[0] == pytest.approx(bill(150, True, 0, 2.0, demo_tariff) + 10)
        assert r.plan.monthly_cost[1] == pytest.approx(bill(250, False, 0, 2.0, demo_tariff) + 10)


class TestK0SpecialCases:
    def test_L_inf_every_month_protected(self, demo_tariff):
        g, e, i = synthetic_tables({m: 180.0 for m in range(1, 13)})
        r = dp_plan(g, e, i, demo_tariff, math.inf, 0, 0, 1.0)
        assert all(r.plan.protected)

    def test_L_zero_no_month_protected(self, demo_tariff):
        g, e, i = synthetic_tables({m: 180.0 for m in range(1, 13)})
        r = dp_plan(g, e, i, demo_tariff, 0, 0, 0, 1.0)
        assert not any(r.plan.protected)

    def test_L_zero_with_zero_import_month(self, demo_tariff):
        g, e, i = synthetic_tables({m: (0.0 if m in (1, 12) else 180.0) for m in range(1, 13)})
        r = dp_plan(g, e, i, demo_tariff, 0, 0, 0, 1.0)
        assert not any(r.plan.protected)

    def test_L_above_protected_schedule_raises(self, demo_tariff):
        g, e, i = synthetic_tables({m: 180.0 for m in range(1, 13)})
        with pytest.raises(ValueError, match="protected slab"):
            plan_year(g, e, i, demo_tariff, 250, 6, 6, 1.0)


def myopic_instance():
    """Hot summer (about 400 units) and mild winter, starting unprotected.

    Staying under L = 200 in summer means a 50 percent cut, which is very costly in
    comfort. Starting from s1 = 0 with k = 6, the household cannot reach protection
    before July anyway, so the greedy rule pays for the cuts in May and June for
    nothing, and keeps cutting through the summer. The DP accepts the standard
    schedule in summer and regains protection later only where it pays.
    """
    demand = {1: 140, 2: 130, 3: 160, 4: 250, 5: 400, 6: 420, 7: 430, 8: 410,
              9: 380, 10: 220, 11: 150, 12: 140}
    return synthetic_tables(demand, cost_30pct_rs=30000.0)


class TestMyopicCounterexample:
    def test_dp_strictly_beats_greedy(self, demo_tariff):
        g, e, i = myopic_instance()
        dp = dp_plan(g, e, i, demo_tariff, 200, 6, 0, 2.0)
        gr = greedy_plan(g, e, i, demo_tariff, 200, 6, 0, 2.0)
        assert dp.plan.annual_cost < gr.plan.annual_cost - 1.0
        # Greedy keeps every month compliant, the DP does not.
        assert all(x <= 200 for x in gr.imports)
        assert any(x > 200 for x in dp.imports)

    def test_regression_values(self, demo_tariff):
        g, e, i = myopic_instance()
        dp = dp_plan(g, e, i, demo_tariff, 200, 6, 0, 2.0)
        gr = greedy_plan(g, e, i, demo_tariff, 200, 6, 0, 2.0)
        assert dp.plan.annual_cost == pytest.approx(MYOPIC_DP_COST, rel=1e-9)
        assert gr.plan.annual_cost == pytest.approx(MYOPIC_GREEDY_COST, rel=1e-9)


# Pinned values for the myopic instance on the demo tariff. Recompute only if the
# instance or the demo fixture is changed on purpose.
MYOPIC_DP_COST = 94746.68805463047
MYOPIC_GREEDY_COST = 500423.0352957181


class TestInfeasibleCaps:
    def test_inf_caps_never_chosen(self, demo_tariff):
        rng = random.Random(3)
        for _ in range(50):
            g, e, i = random_instance(rng, 12, 5)
            for fn in (dp_plan, greedy_plan, fixed_rule_plan):
                r = fn(g, e, i, demo_tariff, 200, 6, 6, 2.0)
                for m, u in zip(r.months, r.plan.caps):
                    assert math.isfinite(g[m][u])

    def test_cheap_cap_marked_inf_is_skipped(self, demo_tariff):
        g = {1: {100: math.inf, 150: 500.0}}
        e = {1: {100: 0.0, 150: 0.0}}
        i = {1: {100: 100.0, 150: 150.0}}
        assert plan_year(g, e, i, demo_tariff, 200, 0, 0, 1.0).caps == [150]

    def test_all_inf_month_raises(self, demo_tariff):
        g = {1: {100: math.inf}}
        with pytest.raises(ValueError, match="no feasible cap"):
            plan_year(g, {1: {100: 0.0}}, {1: {100: 100.0}}, demo_tariff, 200, 0, 0, 1.0)


class TestFixedRule:
    def test_reports_infeasible_months(self, demo_tariff):
        demand = {m: 150.0 for m in range(1, 13)}
        demand[7] = 600.0  # lowest cap is 240, above L
        g, e, i = synthetic_tables(demand)
        r = fixed_rule_plan(g, e, i, demo_tariff, 200, 6, 6, 1.0)
        assert r.infeasible_months == [7]
        assert not r.feasible


class TestSynthetic:
    def test_cap_grid(self):
        assert cap_grid(100) == list(range(40, 101, 5))
        assert cap_grid(103)[0] == 41 and cap_grid(103)[-1] == 103

    def test_thirty_percent_cut_cost(self):
        g, e, i = synthetic_tables({1: 200.0}, cost_30pct_rs=1234.0)
        assert g[1][140] == pytest.approx(1234.0)
        assert g[1][200] == 0.0
        assert all(i[1][u] == u for u in i[1]) and all(v == 0 for v in e[1].values())
