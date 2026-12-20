"""Resampling tests, including the Lemma 1 property test and T6 on synthetic data."""

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.extra.numpy import arrays

from src.stage_a.resample import (
    pandas_slots,
    partial_slot_energy,
    prefix_slots,
    prefix_sum,
    range_energy,
    window_sum_slots,
)

finite_power = st.floats(min_value=0.0, max_value=20.0, allow_nan=False, allow_infinity=False)


@settings(max_examples=300, deadline=None)
@given(x=arrays(np.float64, st.integers(1, 500), elements=finite_power), data=st.data())
def test_lemma1_prefix_range_equals_direct_sum(x, data):
    P = prefix_sum(x)
    a = data.draw(st.integers(0, x.size))
    b = data.draw(st.integers(a, x.size))
    direct = float(np.sum(x[a:b])) / 60.0
    assert range_energy(P, a, b) == pytest.approx(direct, rel=1e-9, abs=1e-9)


def test_three_methods_agree():
    rng = np.random.default_rng(0)
    x = rng.gamma(2.0, 0.5, size=3 * 1440)
    idx = pd.date_range("2019-01-01", periods=x.size, freq="min")
    for w in (15, 60):
        c1 = window_sum_slots(x, w)
        c2 = pandas_slots(pd.Series(x, index=idx), w)
        c3 = prefix_slots(x, w)
        np.testing.assert_allclose(c1, c3, rtol=1e-12)
        np.testing.assert_allclose(c2, c3, rtol=1e-12)


def test_known_slot_values():
    x = np.full(120, 3.0)  # 3 kW for two hours
    np.testing.assert_allclose(prefix_slots(x, 60), [3.0, 3.0])
    np.testing.assert_allclose(prefix_slots(x, 15), [0.75] * 8)


def test_partial_slot_is_separate():
    x = np.ones(150)
    slots = prefix_slots(x, 60)
    assert slots.size == 2
    assert slots.sum() + partial_slot_energy(x, 60) == pytest.approx(150 / 60)


def test_t6_conservation_synthetic():
    rng = np.random.default_rng(1)
    x = rng.exponential(0.8, size=365 * 1440)
    raw = float(np.sum(x, dtype=np.float64)) / 60.0
    for w in (15, 60):
        rel = abs(prefix_slots(x, w).sum() - raw) / raw
        assert rel < 1e-6


def test_range_energy_bounds():
    P = prefix_sum(np.ones(10))
    with pytest.raises(IndexError):
        range_energy(P, 5, 11)
    with pytest.raises(IndexError):
        range_energy(P, 6, 5)
