"""The deque sliding-window maximum must equal a naive maximum on random arrays."""

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from src.stage_c.greedy import sliding_window_max


@st.composite
def array_and_width(draw: st.DrawFn) -> tuple[np.ndarray, int]:
    values = draw(
        st.lists(
            st.floats(min_value=-100, max_value=100, allow_nan=False),
            min_size=1,
            max_size=100,
        )
    )
    width = draw(st.integers(min_value=1, max_value=len(values)))
    return np.array(values), width


@given(array_and_width())
def test_sliding_window_max_matches_naive(case: tuple[np.ndarray, int]) -> None:
    values, width = case
    naive = np.array([values[t : t + width].max() for t in range(len(values) - width + 1)])
    assert np.array_equal(sliding_window_max(values, width), naive)


def test_sliding_window_max_with_repeated_values() -> None:
    values = np.array([2.0, 2.0, 1.0, 2.0, 2.0, 0.0])
    assert sliding_window_max(values, 3).tolist() == [2.0, 2.0, 2.0, 2.0]


@pytest.mark.parametrize("width", [0, 4])
def test_sliding_window_max_rejects_bad_width(width: int) -> None:
    with pytest.raises(ValueError):
        sliding_window_max(np.array([1.0, 2.0, 3.0]), width)
