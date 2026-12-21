"""Annealing cooling ablation: geometric against logarithmic cooling at equal budgets I.

Both schedules start from the same greedy schedule, use the same seed and the
same iteration budget, and differ only in the temperature schedule:
geometric temp = t0 * alpha^t, logarithmic temp = c / log(1 + t), with t0,
alpha and c from config/stage_c.yaml. The script reports the final mean gap
to the ILP and the runtime per day. Days where the ILP was not proven optimal
are excluded.

Outputs (synthetic days, illustrative prices):
- results/part2/sa_cooling_ablation.csv
- results/part2/sa_cooling_ablation.png

Run from the repository root:

    python experiments/part2/sa_cooling_ablation.py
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

BUDGETS = (300, 1000, 3000)
COOLING_STYLE = {
    "geometric": {"color": METHOD_STYLE["greedy"]["color"], "marker": "o", "label": "Geometric cooling"},
    "log": {"color": METHOD_STYLE["greedy_sa"]["color"], "marker": "s", "label": "Logarithmic cooling"},
}


def main() -> None:
    parser = base_parser(__doc__.splitlines()[0])
    parser.add_argument("--days", type=int, default=300, help="Unconstrained days.")
    parser.add_argument("--budgets", type=int, nargs="+", default=list(BUDGETS), help="Iteration budgets I.")
    args = parser.parse_args()
    data_label = check_data_source(args)
    out_dir = results_dir(args)

    base = AnnealParams.from_config(load_config())
    days = make_day_set(args.days, args.seed, "unconstrained")
    reference = []
    for gap_day in days:
        ilp, _ = run_method(gap_day, "ilp")
        reference.append((ilp.ilp.status, total_cost(ilp.schedule)))
    used = [(d, cost) for d, (status, cost) in zip(days, reference) if status == "optimal"]

    rows = []
    for iterations in args.budgets:
        for cooling in COOLING_STYLE:
            params = replace(base, iterations=iterations, cooling=cooling)
            gaps, abs_gaps, times = [], [], []
            for gap_day, ilp_cost in used:
                details, runtime = run_method(gap_day, "greedy_sa", anneal_params=params)
                cost = total_cost(details.schedule)
                gaps.append(relative_gap(cost, ilp_cost))
                abs_gaps.append(cost - ilp_cost)
                times.append(runtime)
            gap_stats = summarise(gaps)
            rows.append({
                "iterations": iterations,
                "cooling": cooling,
                "t0_rs": params.t0,
                "alpha": params.alpha,
                "log_c_rs": params.log_c,
                "days_used": len(used),
                "days_excluded": len(days) - len(used),
                "mean_gap_pct": 100 * gap_stats["mean"],
                "median_gap_pct": 100 * gap_stats["median"],
                "p95_gap_pct": 100 * gap_stats["p95"],
                "share_days_optimal_pct": 100 * sum(g <= 1e-6 for g in gaps) / len(gaps),
                "mean_abs_gap_rs": summarise(abs_gaps)["mean"],
                "mean_runtime_ms": 1000 * summarise(times)["mean"],
                "data": data_label,
            })
            print(f"I={iterations:6d} {cooling:9s} mean gap {100 * gap_stats['mean']:6.3f}% "
                  f"runtime {rows[-1]['mean_runtime_ms']:7.2f} ms", flush=True)

    write_csv(out_dir / "sa_cooling_ablation.csv", rows)
    plot(rows, out_dir / "sa_cooling_ablation.png")
    print(f"Wrote the cooling ablation to {out_dir}.")


def plot(rows: list[dict], path) -> None:
    """Plot the mean gap and the mean runtime against I for each cooling schedule."""
    fig, (ax_gap, ax_time) = plt.subplots(1, 2, figsize=(11, 4.4), sharex=True)
    for cooling, style in COOLING_STYLE.items():
        cooling_rows = sorted((r for r in rows if r["cooling"] == cooling), key=lambda r: r["iterations"])
        xs = [r["iterations"] for r in cooling_rows]
        kwargs = dict(color=style["color"], marker=style["marker"], markersize=7, linewidth=2, label=style["label"])
        ax_gap.plot(xs, [r["mean_gap_pct"] for r in cooling_rows], **kwargs)
        ax_time.plot(xs, [r["mean_runtime_ms"] for r in cooling_rows], **kwargs)
    ax_gap.set_ylabel("Mean gap to the ILP (%)")
    ax_time.set_ylabel("Mean time per day, greedy + annealing (ms)")
    for ax in (ax_gap, ax_time):
        ax.set_xscale("log")
        ax.set_xticks(sorted({r["iterations"] for r in rows}))
        ax.set_xticklabels([str(x) for x in sorted({r["iterations"] for r in rows})])
        ax.xaxis.set_minor_formatter(NullFormatter())
        ax.set_xlabel("Iteration budget I (log scale)")
        style_axes(ax)
    ax_gap.set_ylim(bottom=0)
    ax_gap.legend(frameon=False, fontsize=9)
    fig.suptitle("Annealing cooling ablation, days without an import budget "
                 f"({data_label()})", fontsize=10, color="#555555", x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    main()
