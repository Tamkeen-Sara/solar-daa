"""End to end run of the stages built so far: Stage A, then Stage C, then Stage B.

For every home with 12 months of data and every PV size given, Stage C schedules
each real day under a range of monthly import caps, the days are summed into
monthly tables (src/pipeline/stage_c_tables.py), and the Stage B DP plans the year
under every policy in config/policies.yaml. The DP is also compared with the
greedy and fixed rule planners under the current policy.

This stands in for Stage D's evaluate() until it exists: there is no battery and
the PV sizes are chosen on the command line, not sized. Every output row is
labelled with the PV size and "stage_c_provisional".

The tables are also saved in the format that
`experiments/part1/policy_comparison.py --tables real` reads, under
data/processed/stage_b_tables_provisional/pv<size>/.

Usage: python experiments/pipeline/run_pipeline.py [--homes House9 ...]
           [--pv-kw 0 5] [--n-caps 15] [--method greedy_sa]
Output: results/pipeline/policy_comparison.csv, planner_comparison.csv,
        tables_summary.csv, pipeline_means.png
"""

from __future__ import annotations

import argparse
import logging
import pickle
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from src.common.tariff import load_tariff  # noqa: E402
from src.pipeline.stage_c_tables import home_tables  # noqa: E402
from src.stage_a.pipeline import list_homes, load_home, load_meta  # noqa: E402
from src.stage_b.policy import compare_planners, compare_policies, load_policies  # noqa: E402

RESULTS = REPO / "results" / "pipeline"
TABLES_DIR = REPO / "data" / "processed" / "stage_b_tables_provisional"
LABEL = "stage_c_provisional"
log = logging.getLogger("pipeline")


def plot(df: pd.DataFrame, main: list[str]) -> None:
    ok = df[(df.status == "ok") & (df.start == "protected_start")]
    if ok.empty:
        return
    order = [p for p in main if p in set(ok.policy)] + sorted(set(ok.policy) - set(main))
    sizes = sorted(ok.pv_kw.unique())
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    w = 0.8 / len(sizes)
    x = np.arange(len(order))
    for ax, col, title in ((axes[0], "annual_bill_rs", "mean annual bill (Rs)"),
                           (axes[1], "months_protected", "mean months protected")):
        for i, pv in enumerate(sizes):
            means = ok[ok.pv_kw == pv].groupby("policy")[col].mean().reindex(order)
            ax.bar(x + (i - (len(sizes) - 1) / 2) * w, means, w, label=f"PV {pv:g} kW")
        ax.set_xticks(x, order, rotation=20)
        ax.set_title(title)
        ax.set_ylim(0, ax.get_ylim()[1] * 1.25)
        ax.legend(loc="upper left", ncols=len(sizes))
    fig.suptitle("Stage A to C to B on PRECON homes (no battery, s1 = k)")
    fig.tight_layout()
    fig.savefig(RESULTS / "pipeline_means.png", dpi=150)
    plt.close(fig)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--homes", nargs="*", help="home ids; default every PRECON home with 12 months")
    ap.add_argument("--pv-kw", nargs="+", type=float, default=[0.0, 5.0])
    ap.add_argument("--n-caps", type=int, default=15, help="caps per month")
    ap.add_argument("--method", default="greedy_sa", help="Stage C method")
    ap.add_argument("--tariff", default="config/tariffs.yaml")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    RESULTS.mkdir(parents=True, exist_ok=True)

    tariff = load_tariff(str(REPO / args.tariff))
    if not tariff.is_complete():
        raise SystemExit("config/tariffs.yaml has null fields: " + ", ".join(tariff.missing_fields))
    policies, main_names = load_policies(REPO / "config" / "policies.yaml")
    current = next(p for p in policies if p.name == "current")

    homes = args.homes or list_homes("precon")
    pol_rows, plan_rows, sum_rows = [], [], []
    for pv in args.pv_kw:
        out_dir = TABLES_DIR / f"pv{pv:g}"
        out_dir.mkdir(parents=True, exist_ok=True)
        cache: dict[str, tuple] = {}
        kw: dict[str, float] = {}
        for h in homes:
            if len(load_meta(h)["monthly_kwh"]) < 12:
                log.info("skip %s: fewer than 12 months of data", h)
                continue
            t0 = time.perf_counter()
            home = load_home(h)
            g, e, i = home_tables(home, tariff, pv, n_caps=args.n_caps, method=args.method)
            cache[h], kw[h] = (g, e, i), home.sanctioned_kw
            for pol in policies:
                with (out_dir / f"{h.replace(':', '_')}_{pol.name}.pkl").open("wb") as fh:
                    pickle.dump({"gamma": g, "exports": e, "imports": i, "label": LABEL,
                                 "pv_kw": pv}, fh)
            for m in g:
                caps = sorted(g[m])
                sum_rows.append({"home_id": h, "pv_kw": pv, "month": m, "n_caps": len(caps),
                                 "min_cap": caps[0], "max_cap": caps[-1],
                                 "imports_uncapped_kwh": i[m][caps[-1]],
                                 "exports_uncapped_kwh": e[m][caps[-1]],
                                 "gamma_min_cap_rs": g[m][caps[0]]})
            log.info("%s PV %g kW: tables in %.1f s", h, pv, time.perf_counter() - t0)

        tables = lambda h, _p: cache[h]  # noqa: E731
        pr = compare_policies(kw, tables, tariff, policies, LABEL)
        pr.insert(1, "pv_kw", pv)
        pol_rows.append(pr)
        pc = compare_planners(kw, tables, tariff, current, LABEL)
        pc.insert(1, "pv_kw", pv)
        plan_rows.append(pc)

    df = pd.concat(pol_rows, ignore_index=True)
    pc = pd.concat(plan_rows, ignore_index=True)
    df.to_csv(RESULTS / "policy_comparison.csv", index=False)
    pc.to_csv(RESULTS / "planner_comparison.csv", index=False)
    pd.DataFrame(sum_rows).to_csv(RESULTS / "tables_summary.csv", index=False)
    plot(df, main_names)

    ok = df[df.status == "ok"]
    print(ok.groupby(["pv_kw", "policy", "start"])[
        ["annual_bill_rs", "months_protected", "subsidy_proxy_rs", "comfort_cost_rs"]
    ].mean().round(1).to_string())
    print(pc.groupby(["pv_kw", "s1"])[["dp_saving_vs_greedy_rs"]].describe().round(1).to_string())
    bad = df[df.status != "ok"].drop_duplicates(["pv_kw", "policy"])
    for r in bad.itertuples():
        print(f"PV {r.pv_kw:g} kW, policy {r.policy} not evaluated: {r.status}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
