"""Theorem 1: the ILP keeps every job on a PARTITION-derived day exactly when PARTITION says yes.

The greedy success rate on yes-instances is also measured. The greedy step is
expected to fail on some of them, which is the point of the hardness result.
"""

import numpy as np
import pytest

from src.stage_c.hard_instances import (
    build_hard_instance,
    partition_exists,
    partition_split,
    random_balanced_instances,
    schedule_from_split,
)
from src.stage_c.model import load_from_starts
from src.stage_c.schedule import schedule_day

N_INSTANCES = 300


def test_reduction() -> None:
    instances = random_balanced_instances(N_INSTANCES, seed=2026)
    yes_count = 0
    greedy_success = 0
    for values in instances:
        instance = build_hard_instance(values)
        answer = partition_exists(values)
        exact = schedule_day(*instance.args(), method="ilp")
        assert exact.feasible
        keeps_all = not exact.dropped
        assert keeps_all == answer, f"values {values}: PARTITION says {answer}, ILP kept all {keeps_all}"
        if keeps_all:
            assert np.all(exact.load_kw <= instance.p_max + 1e-9)

        if answer:
            yes_count += 1
            greedy = schedule_day(*instance.args(), method="greedy")
            greedy_success += not greedy.dropped

    assert yes_count == N_INSTANCES // 2
    rate = greedy_success / yes_count
    print(f"\nGreedy keeps every job on {greedy_success} of {yes_count} yes-instances ({rate:.1%}).")
    assert 0.0 < rate <= 1.0


def test_split_gives_a_valid_schedule() -> None:
    """The 'if' direction: a PARTITION split gives a schedule that keeps every job."""
    for values in random_balanced_instances(60, seed=7):
        subset = partition_split(values)
        assert (subset is not None) == partition_exists(values)
        if subset is None:
            continue
        assert sum(values[i] for i in subset) * 2 == sum(values)
        instance = build_hard_instance(values)
        starts = schedule_from_split(instance, subset)
        load = load_from_starts(instance.jobs, starts, instance.fixed_load)
        assert np.all(load <= instance.p_max)
        for job in instance.jobs:
            assert job.win_lo <= starts[job.id] <= job.win_hi


def test_partition_dp_on_known_cases() -> None:
    assert partition_exists([1, 1])
    assert partition_exists([3, 1, 1, 2, 2, 1])
    assert not partition_exists([1, 5, 5, 5])
    assert not partition_exists([1, 2])


def test_invalid_partition_input_is_rejected() -> None:
    with pytest.raises(ValueError):
        build_hard_instance([1, 5])
    with pytest.raises(ValueError):
        build_hard_instance([1, 2])
