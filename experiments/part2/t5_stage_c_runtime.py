"""T5 (Stage C): runtime per day of the greedy step and of annealing.

The target is greedy under 10 ms per day at hourly resolution (T = 24). The
script also reports the annealing time per day at the iteration budget I in
config/stage_c.yaml, and the full schedule_day call for "greedy" and
"greedy_sa" (which includes building the DaySchedule and, on budget days,
the dropping step). The 15-minute resolution (T = 96) is reported for
information only.

Each day is timed several times and the median of those runs is kept, which
removes one-off pauses from the operating system. The first days are run
once before timing starts so that imports and caches are warm.

Outputs (synthetic days, illustrative prices):
- results/part2/t5_stage_c_runtime_days.csv (one row per day and timed step)
- results/part2/t5_stage_c_runtime_summary.csv
- results/part2/t5_stage_c_runtime.png

Run from the repository root:

    python experiments/part2/t5_stage_c_runtime.py
"""

from __future__ import annotations

import math
import platform
import statistics
import time

import _common  # noqa: F401  (puts src/ on the import path)
from _common import METHOD_STYLE, RESULTS_DIR, base_parser, check_data_source, style_axes, write_csv
from _gaps import DEFAULT_BUDGET_FRACTION, summarise

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from src.stage_c.annealing import AnnealParams, anneal  # noqa: E402
from src.stage_c.config import load_config  # noqa: E402
from src.stage_c.greedy import greedy_place  # noqa: E402
from src.stage_c.schedule import schedule_day  # noqa: E402
from src.stage_c.synthetic import budget_from_fraction, generate_day  # noqa: E402

GREEDY_TARGET_S = 0.010

# The timed steps. "greedy_place" and "anneal" are the bare algorithms;
# the schedule_day steps are the full public call.
STEPS = ("greedy_place", "anneal", "schedule_day_greedy", "schedule_day_greedy_sa")
STEP_STYLE = {
    "greedy_place": {**METHOD_STYLE["greedy"], "label": "Greedy step"},
    "anneal": {**METHOD_STYLE["greedy_sa"], "label": "Annealing step"},
}


def time_call(func, repeats: int) -> float:
    """Return the median wall time in seconds of `repeats` calls to func."""
    times = []
    for _ in range(repeats):
        started = time.perf_counter()
        func()
        times.append(time.perf_counter() - started)
    return statistics.median(times)


def main() -> None:
    parser = base_parser(__doc__.splitlines()[0])
    parser.add_argument("--days", type=int, default=1000, help="Days per resolution.")
    parser.add_argument("--repeats", type=int, default=5, help="Timed runs per day; the median is kept.")
    parser.add_argument("--budget-share", type=float, default=0.3,
                        help="Share of days that get a binding budget (to include the dropping step).")
    args = parser.parse_args()
    data_label = check_data_source(args)

    config = load_config()
    params = AnnealParams.from_config(config)
    rows = []
    for slot_hours, resolution in ((1.0, "hourly"), (0.25, "15min")):
        n_days = args.days if resolution == "hourly" else max(1, args.days // 5)
        # Warm-up runs, not timed.
        for i in range(5):
            day = generate_day(args.seed + i, slot_hours=slot_hours)
            schedule_day(day.jobs, day.fixed_load, day.solar, day.price, day.buyback, day.p_max,
                         math.inf, slot_hours=slot_hours, method="greedy_sa")
        for i in range(n_days):
            day = generate_day(args.seed + i, slot_hours=slot_hours)
            budget_day = (i % 10) < round(10 * args.budget_share)
            budget = budget_from_fraction(day, DEFAULT_BUDGET_FRACTION) if budget_day else math.inf
            common = (day.fixed_load, day.solar, day.price, day.buyback, day.p_max)

            greedy = greedy_place(day.jobs, *common, slot_hours=slot_hours)
            timings = {
                "greedy_place": time_call(
                    lambda: greedy_place(day.jobs, *common, slot_hours=slot_hours), args.repeats),
                "anneal": time_call(
                    lambda: anneal(day.jobs, greedy.starts, *common, slot_hours=slot_hours,
                                   params=params, seed=day.seed), args.repeats),
                "schedule_day_greedy": time_call(
                    lambda: schedule_day(day.jobs, *common, budget, slot_hours=slot_hours,
                                         method="greedy", seed=day.seed), args.repeats),
                "schedule_day_greedy_sa": time_call(
                    lambda: schedule_day(day.jobs, *common, budget, slot_hours=slot_hours,
                                         method="greedy_sa", seed=day.seed), args.repeats),
            }
            for step, seconds in timings.items():
                rows.append({
                    "resolution": resolution,
                    "slots": day.T,
                    "day": i,
                    "seed": day.seed,
                    "n_jobs": len(day.jobs),
                    "budget_binding": budget_day,
                    "step": step,
                    "anneal_iterations": params.iterations if "anneal" in step or step.endswith("_sa") else "",
                    "runtime_ms": 1000 * seconds,
                    "data": data_label,
                })
        print(f"Timed {n_days} {resolution} days.", flush=True)

    summary = []
    for resolution in ("hourly", "15min"):
        for step in STEPS:
            for subset in ("all", "n_jobs_12"):
                values = [r["runtime_ms"] for r in rows if r["resolution"] == resolution and r["step"] == step
                          and (subset == "all" or r["n_jobs"] == 12)]
                stats = summarise(values)
                is_greedy = step in ("greedy_place", "schedule_day_greedy")
                summary.append({
                    "resolution": resolution,
                    "step": step,
                    "days": subset,
                    "n": stats["n"],
                    "mean_ms": stats["mean"],
                    "median_ms": stats["median"],
                    "p95_ms": stats["p95"],
                    "max_ms": stats["max"],
                    "anneal_iterations": params.iterations if "anneal" in step or step.endswith("_sa") else "",
                    "target_ms": 1000 * GREEDY_TARGET_S if is_greedy and resolution == "hourly" else "",
                    "target_met_max": (stats["max"] < 1000 * GREEDY_TARGET_S)
                    if is_greedy and resolution == "hourly" else "",
                    "machine": f"{platform.processor() or platform.machine()}; Python {platform.python_version()}",
                    "data": data_label,
                })
    write_csv(RESULTS_DIR / "t5_stage_c_runtime_days.csv", rows)
    write_csv(RESULTS_DIR / "t5_stage_c_runtime_summary.csv", summary)
    plot(rows, params.iterations, RESULTS_DIR / "t5_stage_c_runtime.png")

    for row in summary:
        print(f"{row['resolution']:6s} {row['step']:24s} {row['days']:9s} n={row['n']:4d} "
              f"mean={row['mean_ms']:8.3f} ms median={row['median_ms']:8.3f} ms "
              f"p95={row['p95_ms']:8.3f} ms max={row['max_ms']:8.3f} ms {row['target_met_max']}")
    print(f"Wrote T5 results to {RESULTS_DIR}.")


def plot(rows: list[dict], iterations: int, path) -> None:
    """Plot the median hourly runtime of the greedy and annealing steps against the number of jobs."""
    fig, ax = plt.subplots(figsize=(7.5, 5.2))
    hourly = [r for r in rows if r["resolution"] == "hourly"]
    for step in ("greedy_place", "anneal"):
        by_n: dict[int, list[float]] = {}
        for r in hourly:
            if r["step"] == step:
                by_n.setdefault(r["n_jobs"], []).append(r["runtime_ms"])
        ns = sorted(by_n)
        medians = [statistics.median(by_n[n]) for n in ns]
        p95 = [float(np.percentile(by_n[n], 95)) for n in ns]
        style = STEP_STYLE[step]
        label = style["label"] if step == "greedy_place" else f"{style['label']} (I = {iterations})"
        ax.plot(ns, medians, color=style["color"], marker=style["marker"], markersize=7, linewidth=2,
                label=f"{label}, median")
        ax.plot(ns, p95, color=style["color"], linewidth=1, linestyle="--", label=f"{label}, 95th percentile")
    ax.axhline(1000 * GREEDY_TARGET_S, color="#555555", linewidth=1, linestyle=":")
    ax.text(1, 1000 * GREEDY_TARGET_S * 1.1, "T5 target for greedy: 10 ms", fontsize=9, color="#555555")
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(lambda value, _: f"{value:g}")
    ax.set_xlabel("Number of jobs n")
    ax.set_ylabel("Runtime per day (ms, log scale)")
    ax.set_xticks(range(1, 13))
    style_axes(ax)
    ax.legend(frameon=False, fontsize=9, loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=2)
    ax.set_title("T5: Stage C runtime per day at hourly resolution (synthetic days, illustrative prices)",
                 fontsize=10, color="#555555", loc="left")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    main()
