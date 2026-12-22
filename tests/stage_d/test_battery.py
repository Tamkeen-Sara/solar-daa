import numpy as np
import pytest

from src.stage_d.battery import BatterySpec, dispatch_day


def battery(**changes):
    values = dict(levels=2, level_kwh=1.0, power_kw=1.0,
                  eta_charge=1.0, eta_discharge=1.0, wear_rs_per_kwh=0.0)
    values.update(changes)
    return BatterySpec(**values)


def test_zero_battery_matches_direct_grid_flows():
    result = dispatch_day(np.array([2.0, -1.0]), np.array([10.0, 10.0]), 5.0,
                          battery(levels=0), 1.0)
    assert result.imports_kwh == pytest.approx(2.0)
    assert result.exports_kwh == pytest.approx(1.0)
    assert result.energy_cost_rs == pytest.approx(15.0)
    assert result.soc_levels.tolist() == [0, 0, 0]


def test_battery_shifts_solar_surplus_to_later_load():
    result = dispatch_day(np.array([-1.0, 1.0]), np.array([10.0, 20.0]), 5.0,
                          battery(), 1.0)
    assert result.soc_levels.tolist() == [0, 1, 0]
    assert result.imports_kwh == pytest.approx(0.0)
    assert result.exports_kwh == pytest.approx(0.0)
    assert result.energy_cost_rs == pytest.approx(0.0)


def test_terminal_soc_cannot_be_below_initial():
    result = dispatch_day(np.array([2.0]), np.array([10.0]), 5.0,
                          battery(), 1.0, initial_level=1)
    assert result.soc_levels[-1] >= 1
    assert result.soc_levels.tolist() == [1, 1]


def test_discharge_never_creates_export():
    result = dispatch_day(np.array([0.5, -1.0]), np.array([20.0, 1.0]), 5.0,
                          battery(), 1.0)
    assert np.all(result.discharge_kw <= np.maximum(np.array([0.5, -1.0]), 0.0) + 1e-9)


def test_efficiency_and_power_limits_are_respected():
    spec = battery(eta_charge=0.8, eta_discharge=0.9, power_kw=0.5)
    result = dispatch_day(np.array([-2.0, 2.0]), np.array([1.0, 30.0]), 5.0,
                          spec, 1.0)
    assert np.all(result.charge_kw <= spec.power_kw + 1e-9)
    assert np.all(result.discharge_kw <= spec.power_kw + 1e-9)
    assert np.all(np.diff(result.soc_levels) <= 0.4 + 1e-9)
