"""The knapsack DP must match the brute-force optimum on small random instances.

The value-density greedy is also checked: it must be feasible and never beat
the DP.
"""

import itertools

import numpy as np
import pytest

from src.stage_c.dropping import density_greedy, knapsack_dp, to_units


def _brute_force(weights: list[int], values: list[float], capacity: int) -> float:
    best = 0.0
    for mask in itertools.product((0, 1), repeat=len(weights)):
        weight = sum(w for w, m in zip(weights, mask) if m)
        if weight <= capacity:
            best = max(best, sum(v for v, m in zip(values, mask) if m))
    return best


def _random_instance(rng: np.random.Generator) -> tuple[list[int], list[float], int]:
    n = int(rng.integers(0, 11))
    weights = [int(w) for w in rng.integers(0, 60, size=n)]
    values = [round(float(v), 2) for v in rng.uniform(0.0, 500.0, size=n)]
    capacity = int(rng.integers(0, 200))
    return weights, values, capacity


def test_knapsack_vs_brute_force() -> None:
    rng = np.random.default_rng(2026)
    for trial in range(500):
        weights, values, capacity = _random_instance(rng)
        result = knapsack_dp(weights, values, capacity)
        optimum = _brute_force(weights, values, capacity)
        assert result.value == pytest.approx(optimum, abs=1e-9), f"trial {trial}"
        # The recovered set must be feasible and carry the reported value.
        assert len(set(result.chosen)) == len(result.chosen)
        assert sum(weights[i] for i in result.chosen) <= capacity
        assert sum(values[i] for i in result.chosen) == pytest.approx(result.value, abs=1e-9)


def test_density_greedy_is_feasible_and_not_better_than_dp() -> None:
    rng = np.random.default_rng(7)
    for _ in range(500):
        weights, values, capacity = _random_instance(rng)
        greedy = density_greedy(weights, values, capacity)
        assert sum(weights[i] for i in greedy.chosen) <= capacity
        assert greedy.value <= knapsack_dp(weights, values, capacity).value + 1e-9


def test_density_greedy_can_be_suboptimal() -> None:
    # Density favours item 0, which then blocks the better pair.
    weights, values = [6, 5, 5], [7.0, 5.0, 5.0]
    assert density_greedy(weights, values, 10).value == 7.0
    assert knapsack_dp(weights, values, 10).value == 10.0


def test_zero_weight_items_are_kept() -> None:
    result = knapsack_dp([0, 0, 3], [0.0, 5.0, 4.0], 0)
    assert result.chosen == [0, 1]


def test_to_units_rounds_up() -> None:
    assert to_units(0.0, 0.01) == 0
    assert to_units(0.011, 0.01) == 2
    assert to_units(0.03, 0.01) == 3
