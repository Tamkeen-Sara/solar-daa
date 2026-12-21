"""Runtime against the number of jobs for every Stage C method (Section 6).

For n = 2, 4, ..., 16 jobs, the script times greedy, greedy plus annealing,
the ILP and brute force (brute force only up to n = 6) on synthetic days and
on PARTITION-derived days. It writes results/part2/runtime_vs_n.csv and
results/part2/runtime_vs_n.png. All days are synthetic and all prices are
illustrative.

Run from the repository root:

    python experiments/part2/runtime_vs_n.py
"""

from __future__ import annotations

import statistics
import time

import _common  # noqa: F401  (puts src/ on the import path)
from _common import METHOD_STYLE, RESULTS_DIR, base_parser, check_data_source, style_axes, write_csv

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from src.stage_c.hard_instances import build_hard_instance, partition_exists, random_partition_values  # noqa: E402
from src.stage_c.schedule import schedule_day_detailed  # noqa: E402
from src.stage_c.synthetic import generate_day  # noqa: E402

METHODS = ("greedy", "greedy_sa", "ilp", "brute_force")
DAY_TYPES = ("synthetic", "partition")


def main() -> None:
    parser = base_parser(__doc__.splitlines()[0])
    parser.add_argument("--n-max", type=int, default=16, help="Largest number of jobs (even).")
    parser.add_argument("--reps", type=int, default=3, help="Days per (day type, n).")
    parser.add_argument("--brute-max-n", type=int, default=6, help="Largest n for brute force.")
    parser.add_argument("--partition-max-value", type=int, default=6,
                        help="Largest PARTITION integer, which sets the job durations in slots.")
    args = parser.parse_args()
    if args.data != "synthetic":
        raise SystemExit("This experiment needs days with an exact number of jobs n; "
                         "--data real does not apply.")
    data_label = check_data_source(args)

    rows = []
    rng = np.random.default_rng(args.seed)
    for n in range(2, args.n_max + 1, 2):
        for rep in range(args.reps):
            seed = args.seed + 1000 * n + rep
            days = {
                "synthetic": generate_day(seed, n_jobs=n),
            }
            values = random_partition_values(rng, n, args.partition_max_value)
            hard = build_hard_instance(values)
            days["partition"] = hard
            for day_type in DAY_TYPES:
                day = days[day_type]
                for method in METHODS:
                    if method == "brute_force" and n > args.brute_max_n:
                        continue
                    started = time.perf_counter()
                    details = schedule_day_detailed(
                        day.jobs, day.fixed_load, day.solar, day.price, day.buyback, day.p_max,
                        day.budget_kwh, slot_hours=day.slot_hours, method=method, seed=seed,
                    )
                    runtime = time.perf_counter() - started
                    schedule = details.schedule
                    rows.append({
                        "day_type": day_type,
                        "n_jobs": n,
                        "rep": rep,
                        "seed": seed,
                        "method": method,
                        "runtime_s": runtime,
                        "total_cost_rs": schedule.energy_cost + schedule.comfort_cost,
                        "n_dropped": len(schedule.dropped),
                        "ilp_status": details.ilp.status if details.ilp else "",
                        "partition_yes": partition_exists(values) if day_type == "partition" else "",
                        "data": data_label,
                    })
                    print(f"{day_type:9s} n={n:2d} rep={rep} {method:11s} {runtime * 1000:10.2f} ms", flush=True)

    csv_path = RESULTS_DIR / "runtime_vs_n.csv"
    write_csv(csv_path, rows)
    png_path = RESULTS_DIR / "runtime_vs_n.png"
    plot(rows, png_path, args.reps)
    print(f"Wrote {csv_path} and {png_path}.")


def plot(rows: list[dict], path, reps: int) -> None:
    """Plot the median runtime against n on a log scale, one panel per day type."""
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4), sharey=True)
    titles = {"synthetic": "Synthetic days", "partition": "PARTITION-derived days"}
    for ax, day_type in zip(axes, DAY_TYPES):
        for method in METHODS:
            points = {}
            for row in rows:
                if row["day_type"] == day_type and row["method"] == method:
                    points.setdefault(row["n_jobs"], []).append(row["runtime_s"])
            if not points:
                continue
            ns = sorted(points)
            medians = [statistics.median(points[n]) * 1000 for n in ns]
            style = METHOD_STYLE[method]
            ax.plot(ns, medians, color=style["color"], marker=style["marker"], markersize=7,
                    linewidth=2, label=style["label"])
        ax.set_yscale("log")
        ax.set_title(titles[day_type], fontsize=11, color="#222222", loc="left")
        ax.set_xlabel("Number of jobs n")
        ax.set_xticks(sorted({row["n_jobs"] for row in rows}))
        style_axes(ax)
    axes[0].set_ylabel("Median runtime per day (ms, log scale)")
    axes[0].legend(frameon=False, fontsize=9, loc="upper left")
    fig.suptitle(
        f"Stage C runtime against number of jobs (median of {reps} days each; "
        "synthetic days, illustrative prices)",
        fontsize=10, color="#555555", x=0.01, ha="left",
    )
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    main()
