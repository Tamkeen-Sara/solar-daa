"""Stage B timing: one plan_year call for |U| up to a few hundred caps (target 100 ms).

Random tables with |U| caps per month are timed for k = 6 and k = 1. Runtime does
not depend on the tariff values, but bills are still computed with the configured
tariff, so the tariff must be complete. The illustrative fixture is refused.

Usage: python experiments/part1/time_stage_b.py [--tariff config/tariffs.yaml]
Output: results/part1/stage_b_timing.csv
"""

from __future__ import annotations

import argparse
import statistics
import time

import _common  # noqa: F401
from _common import RESULTS, setup
from policy_comparison import require_real_tariff

import numpy as np
import pandas as pd

from src.stage_b.planner import plan_year

SIZES = (10, 50, 100, 200, 300, 500)


def random_tables(n_caps: int, seed: int):
    rng = np.random.default_rng(seed)
    g, e, i = {}, {}, {}
    for m in range(1, 13):
        caps = np.unique(rng.integers(50, 50 + 5 * n_caps * 2, n_caps * 3))[:n_caps]
        g[m] = {int(u): float(rng.uniform(0, 5000)) for u in caps}
        e[m] = {int(u): float(rng.uniform(0, 30)) for u in caps}
        i[m] = {int(u): float(u) for u in caps}
    return g, e, i


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tariff", default="config/tariffs.yaml")
    ap.add_argument("--repeats", type=int, default=7)
    args = ap.parse_args()
    setup()
    tariff = require_real_tariff(args.tariff)
    rows = []
    for n in SIZES:
        g, e, i = random_tables(n, n)
        for k in (6, 1):
            times = []
            for _ in range(args.repeats):
                t0 = time.perf_counter()
                plan_year(g, e, i, tariff, 200, k, k, 5.0)
                times.append(time.perf_counter() - t0)
            rows.append({"caps_per_month": n, "k": k, "median_ms": 1000 * statistics.median(times),
                         "max_ms": 1000 * max(times), "under_100ms": statistics.median(times) < 0.1})
    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "stage_b_timing.csv", index=False)
    print(df.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
