"""Comparison of the three job extraction methods (C1 threshold, C2 k-means, C3 PELT).

For every home and every movable appliance column (water pump, washing machine):
jobs per day, mean run duration, runtime per day, and agreement with C1 (fraction
of C1 on-minutes also on, and intersection over union of the on-minutes).

ruptures PELT costs about 1 ms per minute of active data, so the method
comparison runs on a fixed random sample of kept days per column (--days,
default 20); all three methods are scored on the same days and runtime is
reported per day processed. The C1 sensitivity uses the full year. C3 is run at
the configured penalty and at the report penalties. C1 is rerun at θ × 0.8, 1.0
and 1.2 for sensitivity. Six sample days (two per appliance type: water pump,
washing machine and AC for inspection) are plotted with all three methods.

Usage: python experiments/part1/compare_job_extraction.py [--homes ...]
Output: results/part1/job_extraction_comparison.csv, job_extraction_sensitivity.csv,
        job_extraction_samples/*.png
"""

from __future__ import annotations

import argparse
import time

import _common  # noqa: F401
from _common import RESULTS, resolve_homes, setup

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.stage_a.config import load_stage_a_config
from src.stage_a.jobs import (
    ApplianceRules,
    choose_threshold,
    kmeans_centres,
    kmeans_runs,
    mask_agreement,
    pelt_runs,
    runs_to_mask,
    threshold_runs,
)
from src.stage_a.pipeline import clean_home

SAMPLE_TYPES = ("water_pump", "washing_machine", "ac")


def _kept_runs(s, e, kept_mask):
    keep = kept_mask[s // 1440]
    return s[keep], e[keep]


def extract_all(x, rules: ApplianceRules, kept_mask, cfg):
    """Runs from every method on the days in kept_mask. Returns {method: (starts, ends, seconds)}.

    x is zeroed outside kept_mask so that every method sees the same minutes.
    """
    x = np.where(np.repeat(kept_mask, 1440), x, 0.0)
    xk = x[np.repeat(kept_mask, 1440)]
    out = {}
    t0 = time.perf_counter()
    theta = choose_threshold(xk, rules)
    s, e = threshold_runs(x, theta, rules)
    out["C1 threshold"] = (*_kept_runs(s, e, kept_mask), time.perf_counter() - t0)
    t0 = time.perf_counter()
    s, e, centres = kmeans_runs(x, rules, kmeans_centres(xk))
    out["C2 k-means"] = (*_kept_runs(s, e, kept_mask), time.perf_counter() - t0)
    k_time = out["C2 k-means"][2]
    pens = [cfg.pelt_penalty] + [p for p in cfg.pelt_penalties_report if p != cfg.pelt_penalty]
    for p in pens:
        t0 = time.perf_counter()
        s, e = pelt_runs(x, rules, p, centres)
        label = f"C3 PELT pen={p:g}"
        out[label] = (*_kept_runs(s, e, kept_mask), time.perf_counter() - t0 + k_time)
    return out, theta, centres


def plot_day(x, runs, day, title, path):
    sl = slice(day * 1440, (day + 1) * 1440)
    hours = np.arange(1440) / 60
    methods = list(runs)[:3]
    fig, axes = plt.subplots(len(methods) + 1, 1, figsize=(10, 6), sharex=True,
                             gridspec_kw={"height_ratios": [3] + [0.6] * len(methods)})
    axes[0].plot(hours, x[sl], lw=0.8, color="black")
    axes[0].set_ylabel("kW")
    axes[0].set_title(title)
    for ax, m in zip(axes[1:], methods):
        s, e, _ = runs[m]
        mask = runs_to_mask(s, e, x.size)[sl]
        ax.fill_between(hours, 0, mask.astype(float), step="post")
        ax.set_yticks([])
        ax.set_ylabel(m.split()[0], rotation=0, ha="right", va="center")
    axes[-1].set_xlabel("hour of day")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--homes", nargs="*")
    ap.add_argument("--days", type=int, default=20, help="sampled days per column")
    args = ap.parse_args()
    setup()
    cfg = load_stage_a_config()
    sample_dir = RESULTS / "job_extraction_samples"
    sample_dir.mkdir(exist_ok=True)
    rng = np.random.default_rng(42)
    rows, sens_rows = [], []
    samples_left = {t: 2 for t in SAMPLE_TYPES}

    for h in resolve_homes(args.homes):
        ch = clean_home(h, cfg)
        n_kept = int(ch.kept_mask.sum())
        for col in ch.metered:
            t = ch.types[col]
            is_source = t.role == "movable" and t.enabled
            want_sample = samples_left.get(t.name, 0) > 0
            if not is_source and not (t.name in SAMPLE_TYPES and want_sample):
                continue
            rules = cfg.rules_for_slots(t.name, 60)
            x = ch.column(col)
            # Sample days on which the appliance draws power, so the sample is informative.
            day_max = x.reshape(-1, 1440).max(axis=1)
            active = np.flatnonzero(ch.kept_mask & (day_max > rules.noise_floor_kw))
            n_days = min(args.days if is_source else 2 * args.days, active.size)
            if n_days == 0:
                continue
            sample = np.zeros_like(ch.kept_mask)
            sample[rng.choice(active, n_days, replace=False)] = True
            runs, theta, centres = extract_all(x, rules, sample, cfg)
            ref = runs_to_mask(*runs["C1 threshold"][:2], x.size)
            if is_source:
                for m, (s, e, sec) in runs.items():
                    frac, iou = mask_agreement(ref, runs_to_mask(s, e, x.size))
                    rows.append({"home_id": h, "column": col, "appliance": t.name, "method": m,
                                 "days_sampled": n_days, "jobs": len(s),
                                 "jobs_per_day": len(s) / n_days,
                                 "mean_duration_min": float(np.mean(e - s)) if len(s) else np.nan,
                                 "runtime_s_per_day": sec / n_days,
                                 "c1_on_minutes_also_on": frac,
                                 "iou_with_c1": iou, "theta_kw": theta,
                                 "kmeans_low_kw": centres[0], "kmeans_high_kw": centres[1]})
                theta_full = choose_threshold(x[np.repeat(ch.kept_mask, 1440)], rules)
                for f in (0.8, 1.0, 1.2):
                    s, e = threshold_runs(x, theta_full * f, rules)
                    s, _ = (s[ch.kept_mask[s // 1440]], None)
                    sens_rows.append({"home_id": h, "column": col, "appliance": t.name,
                                      "theta_factor": f, "theta_kw": theta_full * f, "jobs": len(s),
                                      "jobs_per_day": len(s) / n_kept})
            if want_sample:
                s1 = runs["C1 threshold"][0]
                if len(s1):
                    days = np.unique(s1 // 1440)
                    for d in rng.choice(days, min(samples_left[t.name], len(days)), replace=False):
                        date = ch.grid_days[int(d)].date()
                        plot_day(x, runs, int(d), f"{h} {col} ({t.name}) {date}",
                                 sample_dir / f"{t.name}_{h}_{col}_{date}.png")
                        samples_left[t.name] -= 1

    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "job_extraction_comparison.csv", index=False)
    sens = pd.DataFrame(sens_rows)
    base = sens[sens.theta_factor == 1.0].set_index(["home_id", "column"])["jobs"]
    sens["jobs_change_vs_base"] = [
        r.jobs / base.loc[(r.home_id, r.column)] - 1 if base.loc[(r.home_id, r.column)] else np.nan
        for r in sens.itertuples()]
    sens.to_csv(RESULTS / "job_extraction_sensitivity.csv", index=False)
    summary = df.groupby(["appliance", "method"])[
        ["jobs_per_day", "mean_duration_min", "runtime_s_per_day", "c1_on_minutes_also_on",
         "iou_with_c1"]
    ].mean()
    print(summary.round(3).to_string())
    print(sens.groupby(["appliance", "theta_factor"])["jobs_per_day"].mean().round(3).to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
