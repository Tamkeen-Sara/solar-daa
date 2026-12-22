import math
from pathlib import Path

import numpy as np
import pytest

from src.common.tariff import load_tariff
from src.common.types import HomeData
from src.stage_b.policy import Policy
from src.stage_d.battery import BatterySpec
from src.stage_d.sizing import SystemCandidate, size_system


@pytest.fixture
def tariff():
    root = Path(__file__).resolve().parents[2]
    return load_tariff(str(root / "config" / "tariffs.yaml"))


def tiny_home():
    t = np.arange(24) + 0.5
    solar = np.clip(np.sin((t - 6) / 12 * np.pi), 0, None)
    return HomeData(
        "tiny", np.full((2, 24), 0.4), [[], []],
        np.tile(solar, (2, 1)), np.array([1, 1]),
        np.array([np.datetime64("2018-01-01"), np.datetime64("2018-01-02")]),
        3.0, 1.0,
    )


def test_size_system_chooses_lowest_annualised_total(tariff):
    zero = BatterySpec(0, 1.0, 0.0, 1.0, 1.0, 0.0)
    candidates = [
        SystemCandidate(0.0, zero, 24_000.0, "higher-capex"),
        SystemCandidate(0.0, zero, 12_000.0, "lower-capex"),
    ]
    result = size_system(
        tiny_home(), candidates, tariff, Policy("current", 200, 6),
        lifetime_years=10, n_caps=3,
    )
    assert result.candidate.name == "lower-capex"
    assert result.annualised_capex_rs == pytest.approx(1_200.0)
    assert result.annual_total_cost_rs == pytest.approx(
        result.annualised_capex_rs + result.evaluation.plan.plan.annual_cost
    )


def test_size_system_rejects_missing_candidates(tariff):
    with pytest.raises(ValueError, match="at least one"):
        size_system(tiny_home(), [], tariff, Policy("current", 200, 6), lifetime_years=10)


def test_size_system_rejects_invalid_lifetime(tariff):
    zero = BatterySpec(0, 1.0, 0.0, 1.0, 1.0, 0.0)
    candidate = SystemCandidate(0.0, zero, 0.0)
    with pytest.raises(ValueError, match="lifetime_years"):
        size_system(tiny_home(), [candidate], tariff, Policy("current", 200, 6),
                    lifetime_years=math.inf)
