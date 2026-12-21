"""Annealing iteration budget tuning: gap to the ILP and runtime for several budgets I.

For I in {100, 300, 1000, 3000, 10000}, greedy plus annealing is run on the
same synthetic days, with the other annealing settings taken from
config/stage_c.yaml. The recommended I is the smallest one whose mean gap on
the unconstrained days meets the T2 target of 3 percent. The value must then
be copied into config/stage_c.yaml by hand; the script does not edit the
configuration.

Days where the ILP was not proven optimal are excluded.

Outputs (synthetic days, illustrative prices):
- results/part2/sa_budget_tuning.csv
- results/part2/sa_budget_tuning.png

Run from the repository root:

    python experiments/part2/sa_budget_tuning.py
"""

from __future__ import annotations

from dataclasses import replace

import _common  # noqa: F401  (puts src/ on the import path)
from _common import data_label, METHOD_STYLE, results_dir, base_parser, check_data_source, style_axes, write_csv
from _gaps import make_day_set, relative_gap, run_method, summarise, total_cost

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import NullFormatter  # noqa: E402

from src.stage_c.annealing import AnnealParams  # noqa: E402
from src.stage_c.config import load_config  # noqa: E402

BUDGETS = (100, 300, 1000, 3000, 10000)
T2_TARGET = 0.03
GROUP_STYLE = {
    "unconstrained": {"color": METHOD_STYLE["greedy"]["color"], "marker": "o", "label": "No import budget"},
    "budget": {"color": METHOD_STYLE["greedy_sa"]["color"], "marker": "s", "label": "Binding import budget"},
}


def main() -> None:
    parser = base_parser(__doc__.splitlines()[0])
    parser.add_argument("--days", type=int, default=300, help="Unconstrained days.")
    parser.add_argument("--budget-days", type=int, default=150, help="Days with a binding budget.")
    parser.add_argument("--budgets", type=int, nargs="+", default=list(BUDGETS), help="Iteration budgets I.")
    args = parser.parse_args()
    data_label = check_data_source(args)
    out_dir = results_dir(args)

    base = AnnealParams.from_config(load_config())
    day_sets = {
        "unconstrained": make_day_set(args.days, args.seed, "unconstrained"),
        "budget": make_day_set(args.budget_days, args.seed, "budget"),
    }
    rows = []
    for group, days in day_sets.items():
        reference = []
        for gap_day in days:
            ilp, _ = run_method(gap_day, "ilp")
            greedy, _ = run_method(gap_day, "greedy")
            reference.append((ilp.ilp.status, total_cost(ilp.schedule), total_cost(greedy.schedule)))
        used = [(d, ref) for d, ref in zip(days, reference) if ref[0] == "optimal"]
        greedy_gap = summarise([relative_gap(ref[2], ref[1]) for _, ref in used])

        for iterations in args.budgets:
            params = replace(base, iterations=iterations)
            gaps, abs_gaps, times = [], [], []
            for gap_day, (_, ilp_cost, _) in used:
                details, runtime = run_method(gap_day, "greedy_sa", anneal_params=params)
                cost = total_cost(details.schedule)
                gaps.append(relative_gap(cost, ilp_cost))
                abs_gaps.append(cost - ilp_cost)
                times.append(runtime)
            gap_stats, time_stats = summarise(gaps), summarise(times)
            rows.append({
                "group": group,
                "iterations": iterations,
                "cooling": params.cooling,
                "days_used": len(used),
                "days_excluded": len(days) - len(used),
                "mean_gap_pct": 100 * gap_stats["mean"],
                "median_gap_pct": 100 * gap_stats["median"],
                "p95_gap_pct": 100 * gap_stats["p95"],
                "mean_abs_gap_rs": summarise(abs_gaps)["mean"],
                "greedy_mean_gap_pct": 100 * greedy_gap["mean"],
                "mean_runtime_ms": 1000 * time_stats["mean"],
                "p95_runtime_ms": 1000 * time_stats["p95"],
                "meets_t2": gap_stats["mean"] <= T2_TARGET,
                "data": data_label,
            })
            print(f"{group:13s} I={iterations:6d} mean gap {100 * gap_stats['mean']:6.3f}% "
                  f"runtime {1000 * time_stats['mean']:7.2f} ms", flush=True)

    passing = [r["iterations"] for r in rows if r["group"] == "unconstrained" and r["meets_t2"]]
    chosen = min(passing) if passing else None
    for row in rows:
        row["recommended"] = row["iterations"] == chosen
    write_csv(out_dir / "sa_budget_tuning.csv", rows)
    plot(rows, chosen, out_dir / "sa_budget_tuning.png")
    if chosen is None:
        print("No tested budget meets the T2 target on unconstrained days.")
    else:
        print(f"Smallest I that meets T2 on unconstrained days: {chosen}. "
              "Record it under annealing.iterations in config/stage_c.yaml.")


def plot(rows: list[dict], chosen: int | None, path) -> None:
    """Plot the mean gap and the mean runtime against I, in two panels that share the x axis."""
    fig, (ax_gap, ax_time) = plt.subplots(1, 2, figsize=(11, 4.4), sharex=True)
    for group, style in GROUP_STYLE.items():
        group_rows = sorted((r for r in rows if r["group"] == group), key=lambda r: r["iterations"])
        if not group_rows:
            continue
        xs = [r["iterations"] for r in group_rows]
        kwargs = dict(color=style["color"], marker=style["marker"], markersize=7, linewidth=2, label=style["label"])
        ax_gap.plot(xs, [r["mean_gap_pct"] for r in group_rows], **kwargs)
        ax_time.plot(xs, [r["mean_runtime_ms"] for r in group_rows], **kwargs)
    ax_gap.axhline(100 * T2_TARGET, color="#555555", linewidth=1, linestyle=":")
    ax_gap.text(rows[0]["iterations"], 100 * T2_TARGET * 1.08, "T2 target: 3%", fontsize=9, color="#555555")
    if chosen is not None:
        for ax in (ax_gap, ax_time):
            ax.axvline(chosen, color="#9c9c9c", linewidth=1, linestyle="--")
        ax_time.text(chosen * 1.08, ax_time.get_ylim()[1] * 0.5, f"chosen I = {chosen}", fontsize=9, color="#555555")
    ax_gap.set_ylabel("Mean gap to the ILP (%)")
    ax_time.set_ylabel("Mean time per day, greedy + annealing (ms)")
    for ax in (ax_gap, ax_time):
        ax.set_xscale("log")
        ticks = sorted({r["iterations"] for r in rows})
        ax.set_xticks(ticks)
        ax.set_xticklabels([str(t) for t in ticks])
        ax.xaxis.set_minor_formatter(NullFormatter())
        ax.set_xlabel("Iteration budget I (log scale)")
        style_axes(ax)
    ax_time.set_yscale("log")
    ax_time.yaxis.set_major_formatter(lambda value, _: f"{value:g}")
    ax_gap.legend(frameon=False, fontsize=9)
    fig.suptitle(f"Annealing iteration budget ({data_label()})",
                 fontsize=10, color="#555555", x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    main()
