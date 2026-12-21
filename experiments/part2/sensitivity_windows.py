"""Sensitivity to the flexibility windows: move each window side by -2, 0 and +2 slots.

Every window is shrunk or widened by the same number of slots on each side,
clipped so it stays inside the day and still contains the preferred start.
The production method (greedy plus annealing) and the ILP are run on days
without an import budget and on days with a binding budget, because jobs are
only dropped for budget reasons when a budget binds. The script reports the
mean energy cost, the mean full daily cost and the mean number of dropped
jobs.

Outputs (synthetic days, illustrative prices):
- results/part2/sensitivity_windows.csv
- results/part2/sensitivity_windows.png

Run from the repository root:

    python experiments/part2/sensitivity_windows.py
"""

from __future__ import annotations

import _common  # noqa: F401  (puts src/ on the import path)
from _common import data_label, METHOD_STYLE, results_dir, base_parser, check_data_source, style_axes, write_csv
from _gaps import BUDGET_GROUPS, change_windows, make_day_set, run_method, summarise, total_cost

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

DELTAS = (-2, 0, 2)
METHODS = ("greedy_sa", "ilp")
GROUP_TITLES = {"unconstrained": "no import budget", "budget": "binding import budget"}


def main() -> None:
    parser = base_parser(__doc__.splitlines()[0])
    parser.add_argument("--days", type=int, default=200, help="Days per budget group.")
    parser.add_argument("--deltas", type=int, nargs="+", default=list(DELTAS))
    args = parser.parse_args()
    data_label = check_data_source(args)
    out_dir = results_dir(args)

    rows = []
    for group in BUDGET_GROUPS:
        days = make_day_set(args.days, args.seed, group)
        for delta in args.deltas:
            for method in METHODS:
                energy, total, dropped, widths, excluded = [], [], [], [], 0
                for gap_day in days:
                    jobs = change_windows(gap_day.day.jobs, delta, gap_day.day.T)
                    details, _ = run_method(gap_day, method, jobs=jobs)
                    if details.ilp is not None and details.ilp.status != "optimal":
                        excluded += 1
                        continue
                    schedule = details.schedule
                    energy.append(schedule.energy_cost)
                    total.append(total_cost(schedule))
                    dropped.append(len(schedule.dropped))
                    widths.extend(job.win_hi - job.win_lo for job in jobs)
                rows.append({
                    "group": group,
                    "window_delta_slots": delta,
                    "method": method,
                    "days_used": len(energy),
                    "days_excluded": excluded,
                    "mean_window_slack_slots": summarise(widths)["mean"],
                    "mean_energy_cost_rs": summarise(energy)["mean"],
                    "mean_total_cost_rs": summarise(total)["mean"],
                    "mean_dropped": summarise(dropped)["mean"],
                    "total_dropped": sum(dropped),
                    "data": data_label,
                })
                print(f"{group:13s} delta {delta:+d} {method:9s} energy {rows[-1]['mean_energy_cost_rs']:7.2f} Rs "
                      f"total {rows[-1]['mean_total_cost_rs']:7.2f} Rs dropped {rows[-1]['mean_dropped']:5.2f}",
                      flush=True)

    write_csv(out_dir / "sensitivity_windows.csv", rows)
    plot(rows, out_dir / "sensitivity_windows.png")
    print(f"Wrote the window sensitivity to {out_dir}.")


def plot(rows: list[dict], path) -> None:
    """Plot energy cost and dropped jobs against the window change, one row of panels per budget group."""
    panels = (("mean_energy_cost_rs", "Mean energy cost per day (Rs)"),
              ("mean_dropped", "Mean dropped jobs per day"))
    fig, axes = plt.subplots(len(BUDGET_GROUPS), 2, figsize=(11, 7.6))
    deltas = sorted({r["window_delta_slots"] for r in rows})
    for i, group in enumerate(BUDGET_GROUPS):
        for j, (key, label) in enumerate(panels):
            ax = axes[i][j]
            for method in METHODS:
                method_rows = sorted((r for r in rows if r["group"] == group and r["method"] == method),
                                     key=lambda r: r["window_delta_slots"])
                style = METHOD_STYLE[method]
                ax.plot([r["window_delta_slots"] for r in method_rows], [r[key] for r in method_rows],
                        color=style["color"], marker=style["marker"], markersize=7, linewidth=2,
                        label=style["label"])
            ax.set_xticks(deltas)
            ax.set_xticklabels([f"{d:+d}" for d in deltas])
            ax.set_xlabel("Change to each window side (slots)")
            ax.set_title(f"{label}, {GROUP_TITLES[group]}", fontsize=10, color="#222222", loc="left")
            ax.set_ylim(bottom=0)
            style_axes(ax)
    axes[0][0].legend(frameon=False, fontsize=9, loc="lower left")
    fig.suptitle(f"Sensitivity to flexibility windows ({data_label()})",
                 fontsize=10, color="#555555", x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    main()
