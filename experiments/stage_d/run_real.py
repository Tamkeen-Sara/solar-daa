"""Run Stage D on real PRECON homes and save Stage B-compatible tables.

Example (PV-only integration check):
    python experiments/stage_d/run_real.py --pv-kw 5

Example (battery design; values must come from the agreed catalogue):
    python experiments/stage_d/run_real.py --pv-kw 5 --battery-levels 10 \
        --level-kwh 1 --power-kw 3 --eta-charge 0.95 --eta-discharge 0.95 \
        --wear-rs-per-kwh 0.5

The script never invents battery parameters or capital costs. It evaluates one
explicit design across all full-year homes and all configured policies.
"""

from __future__ import annotations

import argparse
import logging
import math
import pickle
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

import pandas as pd

from src.common.tariff import load_tariff
from src.stage_a.pipeline import list_homes, load_home, load_meta
from src.stage_b.policy import compare_policies, compare_planners, load_policies
from src.stage_d.battery import BatterySpec
from src.stage_d.evaluate import evaluate_tables

log = logging.getLogger("stage_d_real")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--homes", nargs="*", help="home IDs; default all available PRECON homes")
    p.add_argument("--pv-kw", type=float, required=True, help="installed PV capacity in kW")
    p.add_argument("--battery-levels", type=int, default=0,
                   help="number of discrete SOC increments; 0 means no battery")
    p.add_argument("--level-kwh", type=float,
                   help="energy represented by one SOC increment")
    p.add_argument("--power-kw", type=float, help="battery charge/discharge power limit")
    p.add_argument("--eta-charge", type=float, help="battery charging efficiency")
    p.add_argument("--eta-discharge", type=float, help="battery discharging efficiency")
    p.add_argument("--wear-rs-per-kwh", type=float, help="battery throughput wear cost")
    p.add_argument("--n-caps", type=int, default=15)
    p.add_argument("--method", default="greedy_sa")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--initial-level", type=int, default=0)
    p.add_argument("--tariff", default="config/tariffs.yaml")
    p.add_argument("--tables-dir", default=None,
                   help="output directory (default is derived from PV and battery size)")
    p.add_argument("--results-dir", default="results/stage_d")
    return p.parse_args()


def battery_from_args(a: argparse.Namespace) -> BatterySpec:
    supplied = [a.level_kwh, a.power_kw, a.eta_charge, a.eta_discharge,
                a.wear_rs_per_kwh]
    if a.battery_levels == 0:
        if any(x is not None for x in supplied):
            raise SystemExit("Battery parameters were supplied but --battery-levels is 0.")
        return BatterySpec(0, 1.0, 0.0, 1.0, 1.0, 0.0)
    if any(x is None for x in supplied):
        raise SystemExit(
            "A non-zero battery requires --level-kwh, --power-kw, --eta-charge, "
            "--eta-discharge and --wear-rs-per-kwh. Supply agreed catalogue values."
        )
    return BatterySpec(
        a.battery_levels, a.level_kwh, a.power_kw, a.eta_charge,
        a.eta_discharge, a.wear_rs_per_kwh,
    )


def main() -> int:
    a = parse_args()
    if not math.isfinite(a.pv_kw) or a.pv_kw < 0:
        raise SystemExit("--pv-kw must be finite and non-negative.")
    if a.n_caps < 1:
        raise SystemExit("--n-caps must be at least 1.")
    battery = battery_from_args(a)
    if not 0 <= a.initial_level <= battery.levels:
        raise SystemExit("--initial-level must be within the battery SOC range.")

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    tariff = load_tariff(str(REPO / a.tariff))
    if not tariff.is_complete():
        raise SystemExit("Incomplete tariff: " + ", ".join(tariff.missing_fields))
    policies, _main_names = load_policies(REPO / "config" / "policies.yaml")

    design = (f"pv{a.pv_kw:g}_batt{battery.levels * battery.level_kwh:g}kWh"
              f"_p{battery.power_kw:g}kW")
    tables_dir = Path(a.tables_dir) if a.tables_dir else (
        REPO / "data" / "processed" / "stage_b_tables_stage_d" / design
    )
    results_dir = REPO / a.results_dir / design
    tables_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)

    home_ids = a.homes if a.homes else list_homes("precon")
    if not home_ids:
        # A user may retain Stage A caches but remove the raw CSVs after building
        # them. Discover only the standard hourly cache names in that case.
        cache_dir = REPO / "data" / "processed"
        home_ids = sorted(
            path.name[:-7] for path in cache_dir.glob("*_60.pkl")
            if path.name[:-7] and path.name[:-7] != "metadata"
        )
    if not home_ids:
        raise SystemExit(
            "No PRECON raw files or hourly Stage A caches found. Expected "
            "data/raw/precon/*.csv or data/processed/{home_id}_60.pkl."
        )
    table_cache: dict[str, tuple[dict, dict, dict]] = {}
    sanctioned: dict[str, float] = {}
    table_rows: list[dict] = []
    plan_rows: list[dict] = []
    skipped: list[str] = []

    for home_id in home_ids:
        meta = load_meta(home_id)
        n_months = len(meta["monthly_kwh"])
        if n_months < 12:
            skipped.append(f"{home_id} ({n_months} months)")
            continue

        started = time.perf_counter()
        home = load_home(home_id)
        # Physical tables are identical across policies; policy-specific billing
        # is applied by the Stage B planner after these tables are generated.
        gamma, exports, imports = evaluate_tables(
            home, a.pv_kw, battery, tariff, policies[0],
            n_caps=a.n_caps, method=a.method, seed=a.seed,
            initial_level=a.initial_level,
        )
        table_cache[home_id] = (gamma, exports, imports)
        sanctioned[home_id] = home.sanctioned_kw

        for policy in policies:
            path = tables_dir / f"{home_id.replace(':', '_')}_{policy.name}.pkl"
            with path.open("wb") as fh:
                pickle.dump({
                    "gamma": gamma, "exports": exports, "imports": imports,
                    "label": "stage_d_real", "pv_kw": a.pv_kw,
                    "battery": {
                        "levels": battery.levels, "level_kwh": battery.level_kwh,
                        "power_kw": battery.power_kw, "eta_charge": battery.eta_charge,
                        "eta_discharge": battery.eta_discharge,
                        "wear_rs_per_kwh": battery.wear_rs_per_kwh,
                    },
                }, fh, protocol=pickle.HIGHEST_PROTOCOL)

        for month in sorted(gamma):
            caps = sorted(gamma[month])
            table_rows.append({
                "home_id": home_id, "pv_kw": a.pv_kw,
                "battery_capacity_kwh": battery.levels * battery.level_kwh,
                "battery_power_kw": battery.power_kw, "month": month,
                "n_caps": len(caps), "min_cap": caps[0], "max_cap": caps[-1],
                "gamma_min_cap_rs": gamma[month][caps[0]],
                "imports_at_min_cap_kwh": imports[month][caps[0]],
                "imports_at_max_cap_kwh": imports[month][caps[-1]],
                "exports_at_max_cap_kwh": exports[month][caps[-1]],
            })
        log.info("%s: generated %d monthly tables in %.1f s",
                 home_id, len(gamma), time.perf_counter() - started)

    if not table_cache:
        raise SystemExit(
            "No full-year homes were available. Check data/raw/precon and "
            "data/processed Stage A caches."
        )
    if skipped:
        log.info("Skipped partial-year homes: %s", ", ".join(skipped))

    tables = lambda h, _policy: table_cache[h]
    policy_df = compare_policies(sanctioned, tables, tariff, policies, "stage_d_real")
    policy_df.insert(1, "design", design)
    policy_df.to_csv(results_dir / "policy_comparison.csv", index=False)

    current = next(p for p in policies if p.name == "current")
    planner_df = compare_planners(sanctioned, tables, tariff, current, "stage_d_real")
    planner_df.insert(1, "design", design)
    planner_df.to_csv(results_dir / "planner_comparison.csv", index=False)
    pd.DataFrame(table_rows).to_csv(results_dir / "tables_summary.csv", index=False)

    ok = policy_df[policy_df.status == "ok"]
    if not ok.empty:
        print("\nMean policy results (Rs, full-year homes):")
        print(ok.groupby(["policy", "start"])[
            ["annual_bill_rs", "months_protected", "subsidy_proxy_rs", "comfort_cost_rs"]
        ].mean().round(2).to_string())
    print(f"\nHomes evaluated: {len(table_cache)}")
    print(f"Policies evaluated: {len(policies)}")
    print(f"Monthly tables: {len(table_rows)}")
    print(f"Tables: {tables_dir}")
    print(f"Results: {results_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
