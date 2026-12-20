"""Stage A job extraction from 1-minute appliance power (kW).

Three ways to label each minute as on or off:
  C1 threshold scan with minimum gap (selected), threshold by Otsu or config
  C2 k-means with K = 2 on the power values
  C3 PELT change points (ruptures, L2 cost), segments labelled by C2's midpoint

All three share the same run rules: runs separated by an off period shorter than
`min_gap_min` are merged and runs shorter than `min_duration_min` are dropped.
Runs become `Job` objects on the slot grid by `runs_to_jobs`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from src.common.types import Job


@dataclass
class ApplianceRules:
    """Per-appliance extraction and flexibility settings from config/appliances.yaml."""

    name: str
    theta_kw: float | str = "auto"
    theta_min_kw: float = 0.05
    theta_max_kw: float = 3.0
    noise_floor_kw: float = 0.01
    min_gap_min: int = 2
    min_duration_min: int = 3
    flex_slots_before: int = 0
    flex_slots_after: int = 0
    defer_weight: float = 0.0
    drop_penalty: float = 0.0


def otsu_threshold(values: np.ndarray, bins: int = 256) -> float:
    """Otsu threshold (kW) that maximises between-class variance of `values`."""
    v = np.asarray(values, dtype=np.float64)
    v = v[np.isfinite(v)]
    if v.size == 0:
        return 0.0
    if v.min() == v.max():
        # A single level: everything at that level counts as on.
        return 0.5 * float(v.min())
    hist, edges = np.histogram(v, bins=bins)
    centres = 0.5 * (edges[:-1] + edges[1:])
    w0 = np.cumsum(hist).astype(np.float64)
    w1 = w0[-1] - w0
    m0 = np.cumsum(hist * centres)
    mu0 = np.divide(m0, w0, out=np.zeros_like(m0), where=w0 > 0)
    mu1 = np.divide(m0[-1] - m0, w1, out=np.zeros_like(m0), where=w1 > 0)
    between = w0 * w1 * (mu0 - mu1) ** 2
    i = int(np.argmax(between[:-1]))
    return float(edges[i + 1])


def choose_threshold(x: np.ndarray, rules: ApplianceRules) -> float:
    """Threshold θ_a in kW: the configured number, or Otsu on non-zero readings, clipped."""
    if rules.theta_kw != "auto":
        return float(rules.theta_kw)
    nz = x[np.isfinite(x) & (x > rules.noise_floor_kw)]
    if nz.size < 10:
        return float(rules.theta_max_kw)
    return float(np.clip(otsu_threshold(nz), rules.theta_min_kw, rules.theta_max_kw))


def mask_runs(mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Maximal True runs in one O(N) pass. Returns starts and exclusive ends."""
    m = np.concatenate(([0], np.asarray(mask, dtype=np.int8), [0]))
    d = np.diff(m)
    return np.flatnonzero(d == 1), np.flatnonzero(d == -1)


def merge_and_filter(starts: np.ndarray, ends: np.ndarray, min_gap_min: int,
                     min_duration_min: int) -> tuple[np.ndarray, np.ndarray]:
    """Merge runs whose off gap is shorter than min_gap_min, then drop short runs."""
    if starts.size == 0:
        return starts, ends
    gaps = starts[1:] - ends[:-1]
    keep_break = gaps >= min_gap_min
    new_starts = np.concatenate(([starts[0]], starts[1:][keep_break]))
    new_ends = np.concatenate((ends[:-1][keep_break], [ends[-1]]))
    long_enough = (new_ends - new_starts) >= min_duration_min
    return new_starts[long_enough], new_ends[long_enough]


def runs_to_mask(starts: np.ndarray, ends: np.ndarray, n: int) -> np.ndarray:
    """Boolean minute mask of length n from runs."""
    d = np.zeros(n + 1, dtype=np.int32)
    np.add.at(d, starts, 1)
    np.add.at(d, ends, -1)
    return np.cumsum(d[:-1]) > 0


def threshold_runs(x: np.ndarray, theta: float, rules: ApplianceRules
                   ) -> tuple[np.ndarray, np.ndarray]:
    """C1: runs where power exceeds theta (kW), merged and filtered."""
    x = np.nan_to_num(np.asarray(x, dtype=np.float64))
    s, e = mask_runs(x > theta)
    return merge_and_filter(s, e, rules.min_gap_min, rules.min_duration_min)


def kmeans_centres(x: np.ndarray, seed: int = 0, max_fit: int = 200_000) -> tuple[float, float]:
    """K = 2 k-means centres (low, high) in kW on the 1-minute values."""
    from sklearn.cluster import KMeans

    v = np.nan_to_num(np.asarray(x, dtype=np.float64))
    if v.size > max_fit:
        v = np.random.default_rng(seed).choice(v, max_fit, replace=False)
    km = KMeans(n_clusters=2, n_init=3, random_state=seed).fit(v.reshape(-1, 1))
    c = np.sort(km.cluster_centers_.ravel())
    return float(c[0]), float(c[1])


def kmeans_runs(x: np.ndarray, rules: ApplianceRules, centres: tuple[float, float] | None = None
                ) -> tuple[np.ndarray, np.ndarray, tuple[float, float]]:
    """C2: label each minute by the nearer k-means centre, then form runs."""
    x = np.nan_to_num(np.asarray(x, dtype=np.float64))
    if centres is None:
        centres = kmeans_centres(x)
    mid = 0.5 * (centres[0] + centres[1])
    s, e = mask_runs(x > mid)
    s, e = merge_and_filter(s, e, rules.min_gap_min, rules.min_duration_min)
    return s, e, centres


def active_windows(x: np.ndarray, level: float, pad: int = 5, max_len: int = 720
                   ) -> list[tuple[int, int]]:
    """Windows around minutes with power above `level` (kW), padded by `pad` minutes.

    Windows closer than 2 * pad are joined and long windows are split at max_len.
    """
    s, e = mask_runs(x > level)
    if s.size == 0:
        return []
    s = np.maximum(0, s - pad)
    e = np.minimum(x.size, e + pad)
    out: list[tuple[int, int]] = []
    cs, ce = int(s[0]), int(e[0])
    for a, b in zip(s[1:].tolist(), e[1:].tolist()):
        if a <= ce:
            ce = max(ce, b)
        else:
            out.append((cs, ce))
            cs, ce = a, b
    out.append((cs, ce))
    split: list[tuple[int, int]] = []
    for a, b in out:
        for c in range(a, b, max_len):
            split.append((c, min(b, c + max_len)))
    return split


def pelt_runs(x: np.ndarray, rules: ApplianceRules, penalty: float,
              centres: tuple[float, float], jump: int = 1) -> tuple[np.ndarray, np.ndarray]:
    """C3: PELT with L2 cost, then label segments by the C2 midpoint.

    A segment is on when its mean exceeds the midpoint of the two C2 centres.
    PELT runs only on active windows (power above half the midpoint, padded),
    because a stretch of near-zero readings cannot contain an on segment. This
    keeps PELT tractable on a year of 1-minute data.
    """
    import ruptures as rpt

    x = np.nan_to_num(np.asarray(x, dtype=np.float64))
    mid = 0.5 * (centres[0] + centres[1])
    mask = np.zeros(x.size, dtype=bool)
    for a, b in active_windows(x, 0.5 * mid):
        seg = x[a:b]
        if seg.size < 4:
            mask[a:b] = seg > mid
            continue
        bkps = rpt.Pelt(model="l2", min_size=2, jump=jump).fit(seg.reshape(-1, 1)).predict(pen=penalty)
        prev = 0
        for bp in bkps:
            if seg[prev:bp].mean() > mid:
                mask[a + prev:a + bp] = True
            prev = bp
    s, e = mask_runs(mask)
    return merge_and_filter(s, e, rules.min_gap_min, rules.min_duration_min)


@dataclass
class JobStats:
    """Counts from converting runs into jobs."""

    jobs: int = 0
    crossed_midnight: int = 0
    on_excluded_days: int = 0


def runs_to_jobs(x: np.ndarray, starts: np.ndarray, ends: np.ndarray, rules: ApplianceRules,
                 slot_minutes: int, day_index: dict[int, int], start_id: int = 0
                 ) -> tuple[dict[int, list[Job]], JobStats]:
    """Convert minute runs into jobs, grouped by output day index.

    x is 1-minute power in kW on a grid that starts at midnight. day_index maps the
    grid day number (minute // 1440) to the output day index for kept days; runs
    starting on other days are dropped. Runs that cross midnight are truncated at
    the end of their start day.
    """
    T = 1440 // slot_minutes
    out: dict[int, list[Job]] = {}
    stats = JobStats()
    jid = start_id
    for s, e in zip(starts.tolist(), ends.tolist()):
        g_day = s // 1440
        if g_day not in day_index:
            stats.on_excluded_days += 1
            continue
        day_end = (g_day + 1) * 1440
        if e > day_end:
            stats.crossed_midnight += 1
            e = day_end
        minutes = e - s
        pref = (s - g_day * 1440) // slot_minutes
        duration = max(1, math.ceil(minutes / slot_minutes))
        duration = min(duration, T - pref)
        power = float(np.nanmean(x[s:e]))
        win_lo = max(0, pref - rules.flex_slots_before)
        win_hi = min(T - duration, pref + rules.flex_slots_after)
        out.setdefault(day_index[g_day], []).append(Job(
            id=jid, appliance=rules.name, pref_start=int(pref), duration=int(duration),
            power_kw=power, win_lo=int(win_lo), win_hi=int(win_hi),
            defer_weight=float(rules.defer_weight), drop_penalty=float(rules.drop_penalty),
        ))
        jid += 1
        stats.jobs += 1
    return out, stats


def mask_agreement(ref: np.ndarray, other: np.ndarray) -> tuple[float, float]:
    """(fraction of ref on-minutes also on in other, intersection over union)."""
    inter = float(np.sum(ref & other))
    union = float(np.sum(ref | other))
    ref_on = float(np.sum(ref))
    frac = inter / ref_on if ref_on else math.nan
    iou = inter / union if union else math.nan
    return frac, iou
