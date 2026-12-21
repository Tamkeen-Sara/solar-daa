"""Job-dropping comparison on days with tight import budgets.

Three methods are compared on the same days:
- knapsack DP selector (C1) inside the production pipeline (greedy plus annealing),
- value-density greedy selector (C2) inside the same pipeline,
- the ILP (C3), which decides dropping and placement together.

The budget of each day is the fixed load's own imports plus a fraction of
the total job energy, for several fractions. For each method the script
reports the kept value (sum of drop penalties of kept jobs, in Rs), the
number of dropped jobs, the full daily cost, the runtime, and for the two
heuristic selectors how often the dropping step and the repair loop ran and
how many extra jobs the repair loop dropped.

Outputs (synthetic days, illustrative prices):
- results/part2/dropping_comparison_days.csv (one row per day and method)
- results/part2/dropping_comparison_summary.csv
- results/part2/dropping_comparison.png

Run from the repository root:

    python experiments/part2/dropping_comparison.py
"""

from __future__ import annotations

import _common  # noqa: F401  (puts src/ on the import path)
from _common import data_label, METHOD_STYLE, make_day, results_dir, base_parser, check_data_source, style_axes, write_csv
from _gaps import GapDay, run_method, summarise, total_cost

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from src.stage_c.synthetic import budget_from_fraction  # noqa: E402

FRACTIONS = (0.1, 0.3, 0.5)
METHODS = ("knapsack", "density", "ilp")
STYLE = {
    "knapsack": {"color": METHOD_STYLE["greedy"]["color"], "label": "Knapsack DP (C1)"},
    "density": {"color": METHOD_STYLE["greedy_sa"]["color"], "label": "Value-density greedy (C2)"},
    "ilp": {"color": METHOD_STYLE["ilp"]["color"], "label": "ILP (C3)"},
}


def main() -> None:
    parser = base_parser(__doc__.splitlines()[0])
    parser.add_argument("--days", type=int, default=200, help="Days per budget fraction.")
    parser.add_argument("--fractions", type=float, nargs="+", default=list(FRACTIONS),
                        help="Share of total job energy allowed above the fixed load's imports.")
    parser.add_argument("--min-jobs", type=int, default=4, help="Fewest jobs per day, so dropping has choices.")
    args = parser.parse_args()
    data_label = check_data_source(args)
    out_dir = results_dir(args)

    rows = []
    rng = np.random.default_rng(args.seed)
    for fraction in args.fractions:
        for i in range(args.days):
            seed = args.seed + 700_000 + i
            day = make_day(seed, n_jobs=int(rng.integers(args.min_jobs, 13)))
            gap_day = GapDay(index=i, day=day, budget_kwh=budget_from_fraction(day, fraction), group="budget")
            total_value = sum(job.drop_penalty for job in day.jobs)
            for method in METHODS:
                if method == "ilp":
                    details, runtime = run_method(gap_day, "ilp")
                else:
                    details, runtime = run_method(gap_day, "greedy_sa", selector=method)
                schedule = details.schedule
                kept_value = sum(job.drop_penalty for job in day.jobs if job.id in schedule.starts)
                drop = details.drop
                rows.append({
                    "budget_fraction": fraction,
                    "day": i,
                    "seed": seed,
                    "n_jobs": len(day.jobs),
                    "budget_kwh": gap_day.budget_kwh,
                    "method": method,
                    "ilp_status": details.ilp.status if details.ilp else "",
                    "feasible": schedule.feasible,
                    "import_kwh": schedule.import_kwh,
                    "kept_value_rs": kept_value,
                    "kept_value_share": kept_value / total_value,
                    "n_dropped": len(schedule.dropped),
                    "total_cost_rs": total_cost(schedule),
                    "runtime_s": runtime,
                    "dropping_ran": drop is not None if method != "ilp" else "",
                    "repair_rounds": drop.repair_rounds if drop else (0 if method != "ilp" else ""),
                    "data": data_label,
                })
        print(f"fraction {fraction}: {args.days} days done.", flush=True)

    summary = summarise_rows(rows, args.fractions, data_label)
    write_csv(out_dir / "dropping_comparison_days.csv", rows)
    write_csv(out_dir / "dropping_comparison_summary.csv", summary)
    plot(summary, args.fractions, out_dir / "dropping_comparison.png")
    for row in summary:
        print(f"fraction {row['budget_fraction']:.1f} {row['method']:9s} kept {row['mean_kept_value_share_pct']:6.2f}% "
              f"dropped {row['mean_dropped']:5.2f} cost {row['mean_total_cost_rs']:7.2f} Rs "
              f"runtime {row['mean_runtime_ms']:7.2f} ms repair runs {row['repair_ran_pct']}")
    print(f"Wrote the dropping comparison to {out_dir}.")


def summarise_rows(rows: list[dict], fractions: list[float], data_label: str) -> list[dict]:
    """Return one summary row per (budget fraction, method), on days where the ILP was optimal."""
    optimal_days = {(r["budget_fraction"], r["day"]) for r in rows
                    if r["method"] == "ilp" and r["ilp_status"] == "optimal"}
    summary = []
    for fraction in fractions:
        n_total = sum(1 for r in rows if r["budget_fraction"] == fraction and r["method"] == "ilp")
        for method in METHODS:
            subset = [r for r in rows if r["budget_fraction"] == fraction and r["method"] == method
                      and (r["budget_fraction"], r["day"]) in optimal_days]
            heuristic = method != "ilp"
            ran = [r for r in subset if r["dropping_ran"] is True]
            repaired = [r for r in ran if r["repair_rounds"] > 0]
            summary.append({
                "budget_fraction": fraction,
                "method": method,
                "days_used": len(subset),
                "days_excluded": n_total - len(subset),
                "mean_kept_value_rs": summarise([r["kept_value_rs"] for r in subset])["mean"],
                "mean_kept_value_share_pct": 100 * summarise([r["kept_value_share"] for r in subset])["mean"],
                "mean_dropped": summarise([r["n_dropped"] for r in subset])["mean"],
                "mean_total_cost_rs": summarise([r["total_cost_rs"] for r in subset])["mean"],
                "mean_runtime_ms": 1000 * summarise([r["runtime_s"] for r in subset])["mean"],
                "dropping_ran_pct": 100 * len(ran) / len(subset) if heuristic else "",
                "repair_ran_pct": 100 * len(repaired) / len(ran) if heuristic and ran else ("" if not heuristic else 0.0),
                "mean_repair_extra_drops": (sum(r["repair_rounds"] for r in ran) / len(ran))
                if heuristic and ran else ("" if not heuristic else 0.0),
                "max_import_over_budget_kwh": max(r["import_kwh"] - r["budget_kwh"] for r in subset),
                "data": data_label,
            })
    return summary


def plot(summary: list[dict], fractions: list[float], path) -> None:
    """Plot kept value share and runtime per method as grouped bars, one group per budget fraction."""
    fig, (ax_value, ax_time) = plt.subplots(1, 2, figsize=(11, 4.4))
    width = 0.26
    x = np.arange(len(fractions))
    for k, method in enumerate(METHODS):
        rows = [next(r for r in summary if r["budget_fraction"] == f and r["method"] == method) for f in fractions]
        offset = (k - 1) * width
        style = STYLE[method]
        ax_value.bar(x + offset, [r["mean_kept_value_share_pct"] for r in rows], width - 0.03,
                     color=style["color"], label=style["label"])
        ax_time.bar(x + offset, [r["mean_runtime_ms"] for r in rows], width - 0.03,
                    color=style["color"], label=style["label"])
    for ax in (ax_value, ax_time):
        ax.set_xticks(x)
        ax.set_xticklabels([f"{f:.0%} of job energy" for f in fractions])
        ax.set_xlabel("Import budget above the fixed load's own imports")
        style_axes(ax)
        ax.grid(False, axis="x")
    ax_value.set_ylabel("Mean kept value (% of all drop penalties)")
    ax_value.set_ylim(0, 125)
    ax_value.set_yticks(range(0, 101, 20))
    ax_time.set_ylabel("Mean time per day (ms, log scale)")
    ax_time.set_yscale("log")
    ax_value.legend(frameon=False, fontsize=9, loc="upper left", ncol=3)
    fig.suptitle(f"Job dropping on days with tight import budgets ({data_label()})",
                 fontsize=10, color="#555555", x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    main()
