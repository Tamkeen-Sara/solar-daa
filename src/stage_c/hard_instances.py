"""PARTITION-derived days for the NP-hardness experiments (Theorem 1).

Given positive integers a_1..a_n with even sum 2B and every a_i <= B, the
construction has n jobs with duration a_i slots and power 1 kW, each allowed
to start in slots 0 to B - a_i, so it must finish by slot B. The day has
T = B slots, no fixed load, no solar, zero prices and P_max = 2 kW, so at
most two jobs run at once. The jobs fill exactly 2B kW-slots of room, so a
schedule that keeps every job exists if and only if the integers split into
two halves of sum B each. Drop penalties are very large, so dropping is never
preferred, and the budget is unlimited.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from src.common.types import Job

# Drop penalty in Rs. It only needs to dominate every other cost, which is zero here.
HARD_DROP_PENALTY = 1e6
HARD_P_MAX_KW = 2.0


@dataclass
class HardInstance:
    """One PARTITION-derived day, with inputs in the units of schedule_day.

    values are the PARTITION integers and half is B, half of their sum.
    """

    values: list[int]
    half: int
    jobs: list[Job]
    fixed_load: np.ndarray
    solar: np.ndarray
    price: np.ndarray
    buyback: float
    p_max: float
    budget_kwh: float
    slot_hours: float = 1.0

    def args(self) -> tuple:
        """Return the seven positional arguments of schedule_day."""
        return (self.jobs, self.fixed_load, self.solar, self.price, self.buyback, self.p_max, self.budget_kwh)


def is_valid_partition_input(values: list[int]) -> bool:
    """Return True if the values are positive, have an even sum and none exceeds half the sum."""
    if not values or any(v <= 0 for v in values):
        return False
    total = sum(values)
    return total % 2 == 0 and max(values) <= total // 2


def build_hard_instance(values: list[int]) -> HardInstance:
    """Build the Theorem 1 day for a list of PARTITION integers.

    Raises ValueError unless the values are positive, have an even sum 2B and
    each is at most B.
    """
    if not is_valid_partition_input(values):
        raise ValueError("values must be positive integers with an even sum and none above half the sum.")
    half = sum(values) // 2
    jobs = [
        Job(
            id=i,
            appliance="partition_item",
            pref_start=0,
            duration=a,
            power_kw=1.0,
            win_lo=0,
            win_hi=half - a,
            defer_weight=0.0,
            drop_penalty=HARD_DROP_PENALTY,
        )
        for i, a in enumerate(values)
    ]
    return HardInstance(
        values=list(values),
        half=half,
        jobs=jobs,
        fixed_load=np.zeros(half),
        solar=np.zeros(half),
        price=np.zeros(half),
        buyback=0.0,
        p_max=HARD_P_MAX_KW,
        budget_kwh=math.inf,
    )


def partition_exists(values: list[int]) -> bool:
    """Decide PARTITION with the standard subset-sum DP in O(n * B) time.

    reach[s] is True when some subset of the values seen so far sums to s.
    """
    total = sum(values)
    if total % 2:
        return False
    half = total // 2
    reach = np.zeros(half + 1, dtype=bool)
    reach[0] = True
    for a in values:
        if a <= half:
            previous = reach.copy()
            reach[a:] |= previous[: half + 1 - a]
    return bool(reach[half])


def partition_split(values: list[int]) -> list[int] | None:
    """Return the indices of one subset that sums to half the total, or None if none exists.

    This is the same DP as partition_exists with a table kept for recovery.
    """
    total = sum(values)
    if total % 2:
        return None
    half = total // 2
    n = len(values)
    reach = np.zeros((n + 1, half + 1), dtype=bool)
    reach[0, 0] = True
    for i, a in enumerate(values):
        reach[i + 1] = reach[i]
        if a <= half:
            reach[i + 1, a:] |= reach[i, : half + 1 - a]
    if not reach[n, half]:
        return None
    chosen: list[int] = []
    s = half
    for i in range(n, 0, -1):
        if not reach[i - 1, s]:
            chosen.append(i - 1)
            s -= values[i - 1]
    chosen.reverse()
    return chosen


def schedule_from_split(instance: HardInstance, subset: list[int]) -> dict[int, int]:
    """Turn a PARTITION split into start slots: each half runs back to back from slot 0."""
    starts: dict[int, int] = {}
    in_subset = set(subset)
    for group in (sorted(in_subset), [i for i in range(len(instance.values)) if i not in in_subset]):
        clock = 0
        for i in group:
            starts[i] = clock
            clock += instance.values[i]
    return starts


def random_partition_values(rng: np.random.Generator, n: int, max_value: int) -> list[int]:
    """Draw n integers from 1 to max_value that form a valid PARTITION input.

    Draws are repeated until the sum is even and no value exceeds half the sum.
    """
    if n < 2:
        raise ValueError("PARTITION needs at least two values.")
    while True:
        values = [int(v) for v in rng.integers(1, max_value + 1, size=n)]
        if is_valid_partition_input(values):
            return values


def random_balanced_instances(
    count: int, seed: int, *, n_range: tuple[int, int] = (2, 8), max_value: int = 20
) -> list[list[int]]:
    """Return `count` PARTITION inputs, half of them yes-instances and half no-instances.

    Values are drawn at random and sorted into yes and no by the DP until
    both groups are full, so the result is deterministic for a given seed.
    """
    rng = np.random.default_rng(seed)
    want_yes = count // 2
    want_no = count - want_yes
    yes: list[list[int]] = []
    no: list[list[int]] = []
    while len(yes) < want_yes or len(no) < want_no:
        n = int(rng.integers(n_range[0], n_range[1] + 1))
        values = random_partition_values(rng, n, max_value)
        if partition_exists(values):
            if len(yes) < want_yes:
                yes.append(values)
        elif len(no) < want_no:
            no.append(values)
    # Interleave so any prefix of the list mixes yes and no instances.
    mixed: list[list[int]] = []
    for i in range(max(want_yes, want_no)):
        if i < len(yes):
            mixed.append(yes[i])
        if i < len(no):
            mixed.append(no[i])
    return mixed
