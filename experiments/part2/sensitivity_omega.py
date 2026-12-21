"""Sensitivity to the comfort weights: scale every defer_weight by 0.5, 1 and 2.

The production method (greedy plus annealing) and the ILP are run on the same
days without an import budget. For each scale the script reports the mean
energy cost, the mean comfort cost (deferral cost plus drop penalties, in Rs)
and the mean deferral of kept jobs (hours between the chosen and the
preferred start).

Outputs (synthetic days, illustrative prices):
- results/part2/sensitivity_omega.csv
- results/part2/sensitivity_omega.png

Run from the repository root:

    python experiments/part2/sensitivity_omega.py
"""

from __future__ import annotations

import _common  # noqa: F401  (puts src/ on the import path)
from _common import data_label, METHOD_STYLE, results_dir, base_parser, check_data_source, style_axes, write_csv
from _gaps import make_day_set, run_method, scale_defer_weights, summarise

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

SCALES = (0.5, 1.0, 2.0)
METHODS = ("greedy_sa", "ilp")


def main() -> None:
    parser = base_parser(__doc__.splitlines()[0])
    parser.add_argument("--days", type=int, default=200, help="Days without an import budget.")
    parser.add_argument("--scales", type=float, nargs="+", default=list(SCALES))
    args = parser.parse_args()
    data_label = check_data_source(args)
    out_dir = results_dir(args)

    days = make_day_set(args.days, args.seed, "unconstrained")
    rows = []
    for scale in args.scales:
        for method in METHODS:
            energy, comfort, deferral, excluded = [], [], [], 0
            for gap_day in days:
                jobs = scale_defer_weights(gap_day.day.jobs, scale)
                details, _ = run_method(gap_day, method, jobs=jobs)
                if details.ilp is not None and details.ilp.status != "optimal":
                    excluded += 1
                    continue
                schedule = details.schedule
                energy.append(schedule.energy_cost)
                comfort.append(schedule.comfort_cost)
                for job in jobs:
                    if job.id in schedule.starts:
                        deferral.append(abs(schedule.starts[job.id] - job.pref_start) * gap_day.day.slot_hours)
            rows.append({
                "omega_scale": scale,
                "method": method,
                "days_used": len(energy),
                "days_excluded": excluded,
                "mean_energy_cost_rs": summarise(energy)["mean"],
                "mean_comfort_cost_rs": summarise(comfort)["mean"],
                "mean_total_cost_rs": summarise([e + c for e, c in zip(energy, comfort)])["mean"],
                "mean_deferral_h": summarise(deferral)["mean"],
                "share_jobs_deferred_pct": 100 * sum(d > 0 for d in deferral) / len(deferral),
                "data": data_label,
            })
            print(f"scale {scale:3.1f} {method:9s} energy {rows[-1]['mean_energy_cost_rs']:7.2f} Rs "
                  f"comfort {rows[-1]['mean_comfort_cost_rs']:6.2f} Rs "
                  f"deferral {rows[-1]['mean_deferral_h']:5.2f} h", flush=True)

    write_csv(out_dir / "sensitivity_omega.csv", rows)
    plot(rows, out_dir / "sensitivity_omega.png")
    print(f"Wrote the comfort weight sensitivity to {out_dir}.")


def plot(rows: list[dict], path) -> None:
    """Plot energy cost, comfort cost and mean deferral against the weight scale, one panel each."""
    panels = (
        ("mean_energy_cost_rs", "Mean energy cost per day (Rs)"),
        ("mean_comfort_cost_rs", "Mean comfort cost per day (Rs)"),
        ("mean_deferral_h", "Mean deferral of kept jobs (h)"),
    )
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2))
    scales = sorted({r["omega_scale"] for r in rows})
    for ax, (key, label) in zip(axes, panels):
        for method in METHODS:
            method_rows = sorted((r for r in rows if r["method"] == method), key=lambda r: r["omega_scale"])
            style = METHOD_STYLE[method]
            ax.plot([r["omega_scale"] for r in method_rows], [r[key] for r in method_rows],
                    color=style["color"], marker=style["marker"], markersize=7, linewidth=2, label=style["label"])
        ax.set_xscale("log", base=2)
        ax.set_xticks(scales)
        ax.set_xticklabels([f"x{s:g}" for s in scales])
        ax.set_xlabel("Scale on every defer_weight")
        ax.set_title(label, fontsize=10, color="#222222", loc="left")
        ax.set_ylim(bottom=0)
        style_axes(ax)
    axes[0].legend(frameon=False, fontsize=9, loc="lower left")
    fig.suptitle("Sensitivity to comfort weights, days without an import budget "
                 f"({data_label()})", fontsize=10, color="#555555", x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    main()
