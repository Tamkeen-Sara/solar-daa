"""T6: slot-resampled energy equals raw energy within 1e-6 relative error.

For every home and every column, the energy of the 1-minute series on kept days
is compared with the sum of the C3 (prefix-sum) slot energies, for hourly and
15-minute slots. Days are whole, so there is no final partial slot; any partial
slot would be reported in its own column.

Usage: python experiments/part1/check_t6_conservation.py [--homes House1 House2 ...]
Output: results/part1/t6_conservation.csv
"""

from __future__ import annotations

import argparse
import math

import _common  # noqa: F401  (puts the repository root on sys.path)
from _common import RESULTS, resolve_homes, setup

import numpy as np
import pandas as pd

from src.stage_a.pipeline import clean_home
from src.stage_a.resample import partial_slot_energy, prefix_slots

TOL = 1e-6


def check_home(home_id: str) -> list[dict]:
    ch = clean_home(home_id)
    rows = []
    kept = ch.kept_idx
    for col in [ch.agg_col] + ch.metered:
        x = ch.column(col)
        x_days = x.reshape(-1, 1440)[kept]
        raw = math.fsum(x_days.ravel()) / 60.0
        for slot_min in (60, 15):
            slots = prefix_slots(x, slot_min).reshape(len(ch.grid_days), -1)[kept]
            partial = partial_slot_energy(x, slot_min)
            got = float(slots.sum())
            rel = abs(got - raw) / raw if raw > 0 else abs(got - raw)
            rows.append({"home_id": home_id, "column": col, "slot_minutes": slot_min,
                         "raw_kwh": raw, "slot_kwh": got, "partial_slot_kwh": partial,
                         "rel_error": rel, "pass": rel <= TOL})
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--homes", nargs="*")
    args = ap.parse_args()
    setup()
    rows = []
    for h in resolve_homes(args.homes):
        rows.extend(check_home(h))
    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "t6_conservation.csv", index=False)
    worst = df["rel_error"].max()
    print(f"T6: {df['home_id'].nunique()} homes, {len(df)} checks, worst relative error {worst:.3e}")
    print("PASS" if df["pass"].all() else "FAIL")
    return 0 if df["pass"].all() else 1


if __name__ == "__main__":
    raise SystemExit(main())
