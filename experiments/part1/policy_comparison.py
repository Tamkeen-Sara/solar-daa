"""Policy experiment: annual bill, months protected, subsidy proxy and comfort cost.

Runs the Stage B DP for every home and every scenario in config/policies.yaml, from
a protected start (s1 = k) and an unprotected start (s1 = 0), then compares the DP
with the greedy and fixed rule planners under the current policy.

--tables synthetic builds tables from each home's monthly demand D_m with
src/stage_b/synthetic.py; every output row is labelled "synthetic". Homes with
fewer than 12 months of data are skipped and listed.
--tables real reads tables produced by evaluate() (Stage D) from --tables-dir, one
pickle per home and policy named {home_id}_{policy}.pkl holding a dict with keys
gamma, exports and imports.

The tariff must be complete: the script stops and lists the null fields otherwise.
The illustrative test fixture is refused.

Usage: python experiments/part1/policy_comparison.py [--tables synthetic|real]
           [--homes ...] [--cost-30pct 3000] [--tariff config/tariffs.yaml]
Output: results/part1/policy_comparison.csv, planner_comparison.csv,
        policy_comparison_means.png, policy_comparison_distribution.png
"""

from __future__ import annotations

import argparse
import pickle
from pathlib import Path

import _common  # noqa: F401
from _common import RESULTS, resolve_homes, setup

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.common.tariff import Tariff, load_tariff
from src.stage_a.pipeline import load_meta
from src.stage_b.policy import compare_planners, compare_policies, load_policies
from src.stage_b.synthetic import SYNTHETIC_LABEL, synthetic_tables


def require_real_tariff(path: str) -> Tariff:
    """Load the tariff and stop if it is the demo fixture or still has null fields."""
    t = load_tariff(path)
    if "fixtures" in Path(path).parts or "not nepra" in t.source_note.lower():
        raise SystemExit(f"{path} is the illustrative test fixture and must not be used here.")
    if not t.is_complete():
        raise SystemExit(
            "config/tariffs.yaml still has null fields, so bills cannot be computed:\n  "
            + "\n  ".join(t.missing_fields)
            + "\nFill them from the current NEPRA notification (see OPEN_QUESTIONS.md).")
    return t


def plot(df: pd.DataFrame, main: list[str]) -> None:
    ok = df[(df.status == "ok") & (df.start == "protected_start")]
    if ok.empty:
        return
    order = [p for p in main if p in set(ok.policy)] + sorted(set(ok.policy) - set(main))
    means = ok.groupby("policy")[["annual_bill_rs", "subsidy_proxy_rs"]].mean().loc[order]
    fig, ax = plt.subplots(figsize=(9, 4.5))
    x = np.arange(len(order))
    ax.bar(x - 0.2, means["annual_bill_rs"], 0.4, label="mean annual bill")
    ax.bar(x + 0.2, means["subsidy_proxy_rs"], 0.4, label="mean subsidy proxy")
    ax.set_xticks(x, order, rotation=15)
    ax.set_ylabel("Rs per year")
    ax.set_title(f"Policy comparison ({ok.tables.iloc[0]} tables, s1 = k)")
    ax.set_ylim(0, means.to_numpy().max() * 1.2)
    ax.legend(loc="upper left", ncols=2)
    fig.tight_layout()
    fig.savefig(RESULTS / "policy_comparison_means.png", dpi=150)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))
    for ax, col, label in ((axes[0], "annual_bill_rs", "annual bill (Rs)"),
                           (axes[1], "subsidy_proxy_rs", "subsidy proxy (Rs)")):
        ax.boxplot([ok[ok.policy == p][col] for p in order], tick_labels=order)
        ax.set_title(label)
        ax.tick_params(axis="x", rotation=20)
    fig.suptitle(f"Distribution across homes ({ok.tables.iloc[0]} tables, s1 = k)")
    fig.tight_layout()
    fig.savefig(RESULTS / "policy_comparison_distribution.png", dpi=150)
    plt.close(fig)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tables", choices=("synthetic", "real"), default="synthetic")
    ap.add_argument("--tables-dir", default="data/processed/stage_b_tables")
    ap.add_argument("--homes", nargs="*")
    ap.add_argument("--cost-30pct", type=float, default=3000.0,
                    help="synthetic only: comfort cost in Rs of a 30 percent cut")
    ap.add_argument("--tariff", default="config/tariffs.yaml")
    args = ap.parse_args()
    setup()
    tariff = require_real_tariff(args.tariff)
    policies, main_names = load_policies()
    homes: dict[str, float] = {}
    demand: dict[str, dict[int, float]] = {}
    skipped = []
    for h in resolve_homes(args.homes):
        m = load_meta(h)
        if args.tables == "synthetic" and len(m["monthly_kwh"]) < 12:
            skipped.append(f"{h} ({len(m['monthly_kwh'])} months)")
            continue
        homes[h] = float(m["sanctioned_kw"])
        demand[h] = m["monthly_kwh"]
    if skipped:
        print("Skipped, fewer than 12 months of data: " + ", ".join(skipped))

    if args.tables == "synthetic":
        cache = {h: synthetic_tables(demand[h], args.cost_30pct) for h in homes}
        tables = lambda h, _pol: cache[h]  # noqa: E731
        label = SYNTHETIC_LABEL
    else:
        root = Path(args.tables_dir)

        def tables(h, pol):
            p = root / f"{h.replace(':', '_')}_{pol}.pkl"
            if not p.exists():
                raise SystemExit(f"{p} not found; real tables come from evaluate() (Stage D).")
            with p.open("rb") as fh:
                d = pickle.load(fh)
            return d["gamma"], d["exports"], d["imports"]
        label = "real"

    df = compare_policies(homes, tables, tariff, policies, label)
    df.to_csv(RESULTS / "policy_comparison.csv", index=False)
    current = next(p for p in policies if p.name == "current")
    pc = compare_planners(homes, tables, tariff, current, label)
    pc.to_csv(RESULTS / "planner_comparison.csv", index=False)
    plot(df, main_names)

    ok = df[df.status == "ok"]
    print(ok.groupby(["policy", "start"])[
        ["annual_bill_rs", "months_protected", "subsidy_proxy_rs", "comfort_cost_rs"]
    ].mean().round(1).to_string())
    bad = df[df.status != "ok"].drop_duplicates("policy")
    for r in bad.itertuples():
        print(f"Policy {r.policy} not evaluated: {r.status}")
    print(pc.groupby("s1")[["dp_saving_vs_greedy_rs", "dp_saving_vs_fixed_rs"]].describe().round(1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
