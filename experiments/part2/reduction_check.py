"""Theorem 1 check on PARTITION-derived days, with the greedy success rate.

On a balanced mix of yes and no PARTITION instances, the script checks that
the ILP keeps every job exactly on the yes-instances, and records how often
the greedy step (and greedy plus annealing) keeps every job on the
yes-instances. It writes results/part2/reduction_check.csv (one row per
instance) and results/part2/reduction_summary.csv.

Run from the repository root:

    python experiments/part2/reduction_check.py
"""

from __future__ import annotations

import _common  # noqa: F401  (puts src/ on the import path)
from _common import RESULTS_DIR, base_parser, write_csv

from src.stage_c.hard_instances import build_hard_instance, partition_exists, random_balanced_instances
from src.stage_c.schedule import schedule_day_detailed


def main() -> None:
    parser = base_parser(__doc__.splitlines()[0])
    parser.add_argument("--count", type=int, default=300, help="Number of instances (half yes, half no).")
    parser.add_argument("--n-min", type=int, default=2)
    parser.add_argument("--n-max", type=int, default=8)
    parser.add_argument("--max-value", type=int, default=20)
    args = parser.parse_args()
    if args.data != "synthetic":
        raise SystemExit("This experiment uses PARTITION-derived days only; --data real does not apply.")

    rows = []
    instances = random_balanced_instances(args.count, args.seed + 2026,
                                          n_range=(args.n_min, args.n_max), max_value=args.max_value)
    for index, values in enumerate(instances):
        instance = build_hard_instance(values)
        answer = partition_exists(values)
        row = {"instance": index, "n_jobs": len(values), "half_B": instance.half,
               "values": " ".join(map(str, values)), "partition_yes": answer}
        for method in ("ilp", "greedy", "greedy_sa"):
            details = schedule_day_detailed(*instance.args(), method=method, seed=args.seed)
            row[f"{method}_keeps_all"] = not details.schedule.dropped
            if details.ilp is not None:
                row["ilp_status"] = details.ilp.status
                row["ilp_runtime_s"] = details.ilp.runtime_s
        row["ilp_agrees"] = row["ilp_keeps_all"] == answer
        rows.append(row)

    yes_rows = [row for row in rows if row["partition_yes"]]
    summary = [{
        "instances": len(rows),
        "yes_instances": len(yes_rows),
        "no_instances": len(rows) - len(yes_rows),
        "ilp_agreement_rate": sum(row["ilp_agrees"] for row in rows) / len(rows),
        "ilp_not_optimal": sum(row["ilp_status"] != "optimal" for row in rows),
        "greedy_success_rate_on_yes": sum(row["greedy_keeps_all"] for row in yes_rows) / len(yes_rows),
        "greedy_sa_success_rate_on_yes": sum(row["greedy_sa_keeps_all"] for row in yes_rows) / len(yes_rows),
        "data": "PARTITION-derived days (synthetic)",
    }]
    write_csv(RESULTS_DIR / "reduction_check.csv", rows)
    write_csv(RESULTS_DIR / "reduction_summary.csv", summary)
    for key, value in summary[0].items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
