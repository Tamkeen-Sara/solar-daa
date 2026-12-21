"""T2: optimality gap of greedy and greedy plus annealing against the ILP.

The gap of a day is (heuristic cost - ILP cost) / |ILP cost| on the full daily
objective (energy cost plus deferral and drop costs). The targets are a mean
gap of at most 10 percent for greedy and at most 3 percent for greedy plus
annealing, on days with at most 12 movable jobs.

The script runs two groups of days and reports them separately:
- "unconstrained": no import budget.
- "budget": a binding import budget, so jobs may have to be dropped.

Days where the ILP did not reach proven optimality within its time limit are
excluded and counted. Besides the mean and median relative gap, the mean
absolute gap in Rs is reported, because the relative gap is not meaningful
when the ILP cost is close to zero.

Outputs (synthetic days, illustrative prices):
- results/part2/t2_optimality_gap_days.csv (one row per day)
- results/part2/t2_optimality_gap_summary.csv
- results/part2/t2_optimality_gap.png

Run from the repository root:

    python experiments/part2/t2_optimality_gap.py
"""

from __future__ import annotations

import _common  # noqa: F401  (puts src/ on the import path)
from _common import data_label, METHOD_STYLE, results_dir, base_parser, check_data_source, style_axes, write_csv
from _gaps import BUDGET_GROUPS, DEFAULT_BUDGET_FRACTION, make_day_set, relative_gap, run_method, summarise, total_cost

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

HEURISTICS = ("greedy", "greedy_sa")
TARGETS = {"greedy": 0.10, "greedy_sa": 0.03}


def main() -> None:
    parser = base_parser(__doc__.splitlines()[0])
    parser.add_argument("--days", type=int, default=500, help="Days per budget group.")
    parser.add_argument("--budget-fraction", type=float, default=DEFAULT_BUDGET_FRACTION,
                        help="Share of total job energy allowed above the fixed load's imports on budget days.")
    parser.add_argument("--groups", nargs="+", choices=BUDGET_GROUPS, default=list(BUDGET_GROUPS))
    args = parser.parse_args()
    data_label = check_data_source(args)
    out_dir = results_dir(args)

    day_rows = []
    for group in args.groups:
        for gap_day in make_day_set(args.days, args.seed, group, args.budget_fraction):
            ilp, ilp_time = run_method(gap_day, "ilp")
            ilp_cost = total_cost(ilp.schedule)
            row = {
                "group": group,
                "day": gap_day.index,
                "seed": gap_day.day.seed,
                "n_jobs": len(gap_day.day.jobs),
                "budget_kwh": gap_day.budget_kwh,
                "ilp_status": ilp.ilp.status,
                "ilp_cost_rs": ilp_cost,
                "ilp_runtime_s": ilp_time,
                "ilp_dropped": len(ilp.schedule.dropped),
            }
            for method in HEURISTICS:
                details, runtime = run_method(gap_day, method)
                cost = total_cost(details.schedule)
                row[f"{method}_cost_rs"] = cost
                row[f"{method}_gap"] = relative_gap(cost, ilp_cost)
                row[f"{method}_abs_gap_rs"] = cost - ilp_cost
                row[f"{method}_runtime_s"] = runtime
                row[f"{method}_dropped"] = len(details.schedule.dropped)
            row["data"] = data_label
            day_rows.append(row)
            if gap_day.index % 50 == 0:
                print(f"{group:13s} day {gap_day.index:4d}: ILP {ilp_cost:8.2f} Rs, "
                      f"greedy gap {row['greedy_gap']:.3%}, greedy_sa gap {row['greedy_sa_gap']:.3%}",
                      flush=True)

    summary_rows = summarise_rows(day_rows, args.groups, data_label)
    write_csv(out_dir / "t2_optimality_gap_days.csv", day_rows)
    write_csv(out_dir / "t2_optimality_gap_summary.csv", summary_rows)
    plot(day_rows, args.groups, out_dir / "t2_optimality_gap.png")

    for row in summary_rows:
        print(f"{row['group']:13s} {row['method']:10s} days={row['days_used']:4d} "
              f"excluded={row['days_excluded']:3d} mean={row['mean_gap_pct']:7.3f}% "
              f"median={row['median_gap_pct']:6.3f}% mean_abs={row['mean_abs_gap_rs']:7.2f} Rs "
              f"target<={row['target_pct']:.0f}% met={row['target_met']}")
    print(f"Wrote T2 results to {out_dir}.")


def summarise_rows(day_rows: list[dict], groups: list[str], data_label: str) -> list[dict]:
    """Return one summary row per (group, heuristic), plus an "all" group."""
    summary = []
    for group in [*groups, "all"]:
        rows = [r for r in day_rows if group == "all" or r["group"] == group]
        used = [r for r in rows if r["ilp_status"] == "optimal"]
        for method in HEURISTICS:
            gaps = summarise([r[f"{method}_gap"] for r in used])
            abs_gaps = summarise([r[f"{method}_abs_gap_rs"] for r in used])
            summary.append({
                "group": group,
                "method": method,
                "days_total": len(rows),
                "days_used": len(used),
                "days_excluded": len(rows) - len(used),
                "mean_gap_pct": 100 * gaps["mean"],
                "median_gap_pct": 100 * gaps["median"],
                "p95_gap_pct": 100 * gaps["p95"],
                "max_gap_pct": 100 * gaps["max"],
                "share_days_optimal_pct": 100 * float(np.mean([r[f"{method}_gap"] <= 1e-6 for r in used])),
                "mean_abs_gap_rs": abs_gaps["mean"],
                "median_abs_gap_rs": abs_gaps["median"],
                "mean_ilp_cost_rs": float(np.mean([r["ilp_cost_rs"] for r in used])),
                "mean_dropped": float(np.mean([r[f"{method}_dropped"] for r in used])),
                "mean_ilp_dropped": float(np.mean([r["ilp_dropped"] for r in used])),
                "target_pct": 100 * TARGETS[method],
                "target_met": gaps["mean"] <= TARGETS[method],
                "data": data_label,
            })
    return summary


def plot(day_rows: list[dict], groups: list[str], path) -> None:
    """Plot the cumulative share of days against the relative gap, one panel per group."""
    fig, axes = plt.subplots(1, len(groups), figsize=(5.5 * len(groups), 4.4), squeeze=False)
    titles = {"unconstrained": "No import budget", "budget": "Binding import budget"}
    for ax, group in zip(axes[0], groups):
        used = [r for r in day_rows if r["group"] == group and r["ilp_status"] == "optimal"]
        for method in HEURISTICS:
            gaps = np.sort(np.array([100 * r[f"{method}_gap"] for r in used]))
            share = np.arange(1, len(gaps) + 1) / len(gaps) * 100
            style = METHOD_STYLE[method]
            mean = float(np.mean(gaps))
            ax.step(gaps, share, where="post", color=style["color"], linewidth=2,
                    label=f"{style['label']} (mean {mean:.2f}%)")
        ax.set_xscale("symlog", linthresh=1.0)
        ax.set_xlim(left=0)
        ax.xaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:g}"))
        ax.set_ylim(0, 101)
        ax.set_title(f"{titles[group]} ({len(used)} days)", fontsize=11, color="#222222", loc="left")
        ax.set_xlabel("Gap to the ILP optimum (%, symmetric log scale)")
        style_axes(ax)
        ax.legend(frameon=False, fontsize=9, loc="lower right")
    axes[0][0].set_ylabel("Share of days with gap at most x (%)")
    fig.suptitle(f"T2: optimality gap against the ILP ({data_label()})",
                 fontsize=10, color="#555555", x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    main()
