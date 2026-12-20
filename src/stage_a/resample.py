"""Resampling 1-minute power (kW) to slot energy (kWh).

The energy of series x in slot tau of length w minutes is
    y_tau = (1/60) * sum_{i = tau*w}^{(tau+1)*w - 1} x_i      (kWh)

Three methods are provided and benchmarked:
  C1 window_sum_slots     repeated window summation on the raw array
  C2 pandas_slots         pandas resample(...).sum() / 60, rebuilt on each query
  C3 prefix_slots         prefix sums, every range sum in O(1) (selected)

A trailing partial slot (fewer than w minutes) is dropped by all three slot
builders; its energy is reported separately by `partial_slot_energy`.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def prefix_sum(x: np.ndarray) -> np.ndarray:
    """Prefix array P with P[0] = 0 and P[i] = P[i-1] + x[i-1].

    x is 1-minute power in kW, so P is in kW-minutes. Accumulates in float64.
    """
    x = np.asarray(x, dtype=np.float64)
    P = np.empty(x.size + 1, dtype=np.float64)
    P[0] = 0.0
    np.cumsum(x, out=P[1:])
    return P


def range_energy(P: np.ndarray, a: int, b: int) -> float:
    """Energy in kWh of minutes a..b-1, from a prefix array P of 1-minute kW."""
    if not 0 <= a <= b < P.size:
        raise IndexError(f"range [{a}, {b}) outside 0..{P.size - 1}.")
    return float(P[b] - P[a]) / 60.0


def prefix_slots(x: np.ndarray, slot_minutes: int, P: np.ndarray | None = None) -> np.ndarray:
    """C3: slot energies in kWh from prefix sums."""
    if P is None:
        P = prefix_sum(x)
    n = (P.size - 1) // slot_minutes
    idx = np.arange(n + 1) * slot_minutes
    return np.diff(P[idx]) / 60.0


def window_sum_slots(x: np.ndarray, slot_minutes: int) -> np.ndarray:
    """C1: slot energies in kWh by summing each window of the raw array."""
    x = np.asarray(x, dtype=np.float64)
    n = x.size // slot_minutes
    out = np.empty(n)
    for t in range(n):
        out[t] = x[t * slot_minutes:(t + 1) * slot_minutes].sum() / 60.0
    return out


def pandas_slots(series: pd.Series, slot_minutes: int) -> np.ndarray:
    """C2: slot energies in kWh with pandas resample, rebuilt on every call.

    `series` must be indexed by a complete 1-minute DatetimeIndex aligned to a
    slot boundary.
    """
    n = len(series) // slot_minutes
    s = series.iloc[: n * slot_minutes]
    origin = s.index[0] if len(s) else "start_day"
    return (s.resample(f"{slot_minutes}min", origin=origin).sum() / 60.0).to_numpy()


def partial_slot_energy(x: np.ndarray, slot_minutes: int) -> float:
    """Energy in kWh of the trailing minutes that do not fill a whole slot."""
    x = np.asarray(x, dtype=np.float64)
    rem = x.size % slot_minutes
    return float(x[x.size - rem:].sum()) / 60.0 if rem else 0.0


def window_sum_query(x: np.ndarray, a: int, b: int) -> float:
    """C1 range query: direct summation, O(b - a)."""
    return float(np.asarray(x[a:b], dtype=np.float64).sum()) / 60.0


def pandas_query(series: pd.Series, a: int, b: int) -> float:
    """C2 range query: slice and sum with pandas."""
    return float(series.iloc[a:b].sum()) / 60.0
