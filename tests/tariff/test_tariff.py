"""Tariff tests. All numbers are hand computed from the illustrative demo fixture."""

import dataclasses
import math
from pathlib import Path

import pytest
import yaml

from src.common.tariff import bill, load_tariff, marginal_price, subsidy_proxy

REPO = Path(__file__).resolve().parents[2]


def whole_bill(t):
    return dataclasses.replace(t, slab_mode_raw="whole_bill")


class TestIncremental:
    def test_protected_bill(self, demo_tariff):
        # 100*10 + 50*14 = 1700 energy, fixed 300 Rs/kW * 2 kW = 600.
        assert bill(150, True, 0, 2, demo_tariff) == pytest.approx(2300)

    def test_standard_bill(self, demo_tariff):
        # 100*20 + 100*25 + 50*30 = 6000 energy, fixed 500 * 2 = 1000.
        assert bill(250, False, 0, 2, demo_tariff) == pytest.approx(7000)

    def test_export_credit(self, demo_tariff):
        assert bill(150, True, 20, 2, demo_tariff) == pytest.approx(2300 - 200)

    def test_slab_boundary_is_inclusive(self, demo_tariff):
        # Exactly 100 units stays in the first slab for energy and fixed charge.
        assert bill(100, False, 0, 1, demo_tariff) == pytest.approx(2000 + 300)

    def test_zero_units(self, demo_tariff):
        assert bill(0, True, 0, 3, demo_tariff) == pytest.approx(600)

    def test_top_open_slab(self, demo_tariff):
        energy = 100 * (20 + 25 + 30 + 35 + 40 + 45 + 50) + 100 * 60
        assert bill(800, False, 0, 1, demo_tariff) == pytest.approx(energy + 800)


class TestWholeBill:
    def test_protected_bill(self, demo_tariff):
        assert bill(150, True, 0, 2, whole_bill(demo_tariff)) == pytest.approx(150 * 14 + 600)

    def test_standard_bill(self, demo_tariff):
        assert bill(250, False, 0, 2, whole_bill(demo_tariff)) == pytest.approx(250 * 30 + 1000)


def test_mixed_slab_modes(demo_tariff):
    # Protected incremental, standard whole bill, as in SRO 279(I)/2026.
    t = dataclasses.replace(demo_tariff,
                            slab_mode_raw={"protected": "incremental", "standard": "whole_bill"})
    assert bill(150, True, 0, 2, t) == pytest.approx(2300)
    assert bill(250, False, 0, 2, t) == pytest.approx(250 * 30 + 1000)


def test_null_mode_in_mapping_raises(tmp_path):
    d = _demo_dict()
    d["slab_mode"] = {"protected": "incremental", "standard": None}
    t = load_tariff(_write(tmp_path, d))
    assert "slab_mode.standard" in t.missing_fields
    assert bill(150, True, 0, 1, t) > 0
    with pytest.raises(ValueError, match=r"slab_mode\.standard"):
        bill(150, False, 0, 1, t)


def test_jump_at_limit(demo_tariff):
    L = 200
    for t in (demo_tariff, whole_bill(demo_tariff)):
        assert bill(L + 1, False, 0, 2, t) - bill(L, True, 0, 2, t) > 0


def test_protected_above_limit_raises(demo_tariff):
    with pytest.raises(ValueError, match="protected"):
        bill(201, True, 0, 1, demo_tariff)
    with pytest.raises(ValueError):
        marginal_price(250, True, demo_tariff)


def test_marginal_price(demo_tariff):
    assert marginal_price(50, True, demo_tariff) == 10
    assert marginal_price(150, True, demo_tariff) == 14
    assert marginal_price(200, False, demo_tariff) == 25
    assert marginal_price(201, False, demo_tariff) == 30
    assert marginal_price(10_000, False, demo_tariff) == 60


def test_subsidy_proxy(demo_tariff):
    # Energy only: standard 2000 + 2500 = 4500 versus protected 1000 + 1400 = 2400.
    assert subsidy_proxy(200, demo_tariff) == pytest.approx(2100)
    # With 2 kW, fixed charges 400*2 versus 300*2 add 200.
    assert subsidy_proxy(200, demo_tariff, sanctioned_kw=2) == pytest.approx(2300)


def _write(tmp_path, data):
    p = tmp_path / "t.yaml"
    p.write_text(yaml.safe_dump(data), encoding="utf-8")
    return str(p)


def _demo_dict():
    return yaml.safe_load((REPO / "tests/fixtures/tariff_demo.yaml").read_text())


def test_null_rate_raises_when_used(tmp_path):
    d = _demo_dict()
    d["standard"]["slabs"][2][1] = None
    t = load_tariff(_write(tmp_path, d))
    assert "standard.slabs[2]" in t.missing_fields
    # Not used below 200 units, so this works.
    assert bill(150, False, 0, 1, t) > 0
    with pytest.raises(ValueError, match=r"standard\.slabs\[2\]"):
        bill(250, False, 0, 1, t)


def test_null_buyback_raises_only_with_exports(tmp_path):
    d = _demo_dict()
    d["buyback_rs_per_kwh"] = None
    t = load_tariff(_write(tmp_path, d))
    assert bill(50, True, 0, 1, t) > 0
    with pytest.raises(ValueError, match="buyback_rs_per_kwh"):
        bill(50, True, 5, 1, t)


def test_null_slab_mode_raises(tmp_path):
    d = _demo_dict()
    d["slab_mode"] = None
    t = load_tariff(_write(tmp_path, d))
    with pytest.raises(ValueError, match="slab_mode"):
        bill(50, True, 0, 1, t)


def test_null_fixed_charge_raises(tmp_path):
    d = _demo_dict()
    d["standard"]["fixed_charge_rs_per_kw"][0][1] = None
    t = load_tariff(_write(tmp_path, d))
    with pytest.raises(ValueError, match=r"standard\.fixed_charge_rs_per_kw\[0\]"):
        bill(50, False, 0, 1, t)


def test_bad_structure_rejected(tmp_path):
    d = _demo_dict()
    d["standard"]["slabs"][1][0] = 50
    with pytest.raises(ValueError, match="increase"):
        load_tariff(_write(tmp_path, d))
    d = _demo_dict()
    d["slab_mode"] = "progressive"
    with pytest.raises(ValueError, match="slab_mode"):
        load_tariff(_write(tmp_path, d))


def test_repo_config_loads_complete():
    t = load_tariff(str(REPO / "config/tariffs.yaml"))
    assert t.is_complete(), t.missing_fields
    assert t.slab_mode(True) == "incremental" and t.slab_mode(False) == "whole_bill"
    assert math.isinf(t.standard.max_units)
    # Landing-slab example from the published schedule: 200 units protected and unprotected.
    assert bill(200, True, 0, 0, t) == pytest.approx(100 * 10.54 + 100 * 13.01)
    assert bill(200, False, 0, 0, t) == pytest.approx(200 * 28.91)
