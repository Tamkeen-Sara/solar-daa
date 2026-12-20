"""T5 (Stage A): all homes processed by Stage A in under 5 minutes, excluding downloads.

PVGIS data is fetched (or read from cache) before the clock starts, so only
Stage A processing is timed. Every home is built from the raw files (caches are
rebuilt), then cleaning_report.csv and homes_summary.csv are written.

Usage: python experiments/part1/time_stage_a.py [--homes ...] [--slot-hours 1.0]
Output: results/part1/stage_a_timing.csv, cleaning_report.csv, homes_summary.csv
"""

from __future__ import annotations

import argparse
import time

import _common  # noqa: F401
from _common import RESULTS, resolve_homes, setup

import pandas as pd

from src.stage_a.config import load_stage_a_config
from src.stage_a.pipeline import build_home, write_summaries
from src.stage_a.solar import fetch_pvgis

TARGET_S = 300.0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--homes", nargs="*")
    ap.add_argument("--slot-hours", type=float, default=1.0)
    args = ap.parse_args()
    setup()
    homes = resolve_homes(args.homes)
    cfg = load_stage_a_config()
    fetch_pvgis(cfg.site, (2018, 2019))  # download or cache read, not timed

    rows = []
    t_all = time.perf_counter()
    for h in homes:
        t0 = time.perf_counter()
        build_home(h, args.slot_hours)
        rows.append({"home_id": h, "seconds": time.perf_counter() - t0})
        print(f"{h}: {rows[-1]['seconds']:.2f} s")
    total = time.perf_counter() - t_all
    df = pd.DataFrame(rows)
    df.loc[len(df)] = {"home_id": "TOTAL", "seconds": total}
    df.to_csv(RESULTS / "stage_a_timing.csv", index=False)
    write_summaries(homes, args.slot_hours)
    ok = total < TARGET_S
    print(f"T5 (Stage A): {len(homes)} homes in {total:.1f} s, target {TARGET_S:.0f} s: "
          f"{'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
