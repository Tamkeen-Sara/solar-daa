"""Benchmark of the three resampling methods (C1 window sums, C2 pandas, C3 prefix sums).

(a) Building every slot of one home's aggregate series, hourly and 15-minute.
(b) 10,000 random range queries [a, b) over the same series.

Usage: python experiments/part1/bench_resampling.py [--home House9] [--repeats 5]
Output: results/part1/resampling_benchmark.csv and resampling_benchmark.png
"""

from __future__ import annotations

import argparse
import statistics
import time

import _common  # noqa: F401
from _common import RESULTS, setup

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.stage_a.pipeline import clean_home
from src.stage_a.resample import (
    pandas_query,
    pandas_slots,
    prefix_slots,
    prefix_sum,
    window_sum_query,
    window_sum_slots,
)


def timed(fn, repeats: int) -> float:
    times = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        fn()
        times.append(time.perf_counter() - t0)
    return statistics.median(times)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--home", default="House9")
    ap.add_argument("--repeats", type=int, default=5)
    ap.add_argument("--queries", type=int, default=10_000)
    args = ap.parse_args()
    setup()
    ch = clean_home(args.home)
    x = ch.column(ch.agg_col)
    s = pd.Series(x, index=ch.frame.index)
    rows = []
    for w in (60, 15):
        ref = prefix_slots(x, w)
        assert np.allclose(window_sum_slots(x, w), ref) and np.allclose(pandas_slots(s, w), ref)
        for name, fn in (("C1 window sums", lambda: window_sum_slots(x, w)),
                         ("C2 pandas resample", lambda: pandas_slots(s, w)),
                         ("C3 prefix sums", lambda: prefix_slots(x, w))):
            rows.append({"task": f"build slots ({w} min)", "method": name,
                         "seconds": timed(fn, args.repeats), "n": len(ref)})

    rng = np.random.default_rng(0)
    a = rng.integers(0, x.size, args.queries)
    b = rng.integers(0, x.size, args.queries)
    a, b = np.minimum(a, b), np.maximum(a, b) + 1
    b = np.minimum(b, x.size)
    P = prefix_sum(x)
    t_build = timed(lambda: prefix_sum(x), args.repeats)

    def q1():
        return [window_sum_query(x, i, j) for i, j in zip(a, b)]

    def q2():
        return [pandas_query(s, i, j) for i, j in zip(a, b)]

    def q3():
        return [(P[j] - P[i]) / 60.0 for i, j in zip(a, b)]

    assert np.allclose(q1(), q3()) and np.allclose(q2(), q3())
    reps = max(1, args.repeats // 2)
    rows.append({"task": f"{args.queries} range queries", "method": "C1 window sums",
                 "seconds": timed(q1, reps), "n": args.queries})
    rows.append({"task": f"{args.queries} range queries", "method": "C2 pandas resample",
                 "seconds": timed(q2, reps), "n": args.queries})
    rows.append({"task": f"{args.queries} range queries", "method": "C3 prefix sums",
                 "seconds": timed(q3, reps) + t_build, "n": args.queries})
    df = pd.DataFrame(rows)
    df.insert(0, "home_id", args.home)
    df["minutes_in_series"] = x.size
    df.to_csv(RESULTS / "resampling_benchmark.csv", index=False)
    print(df.to_string(index=False))

    tasks = list(dict.fromkeys(df["task"]))
    methods = list(dict.fromkeys(df["method"]))
    fig, ax = plt.subplots(figsize=(8, 4.5))
    width = 0.8 / len(methods)
    for k, m in enumerate(methods):
        vals = [df[(df.task == t) & (df.method == m)]["seconds"].iloc[0] for t in tasks]
        ax.bar(np.arange(len(tasks)) + k * width, vals, width, label=m)
    ax.set_xticks(np.arange(len(tasks)) + width * (len(methods) - 1) / 2, tasks)
    ax.set_yscale("log")
    ax.set_ylabel("seconds (median, log scale)")
    ax.set_title(f"Resampling methods on {args.home} ({x.size} minutes)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(RESULTS / "resampling_benchmark.png", dpi=150)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
