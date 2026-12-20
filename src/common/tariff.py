"""Domestic electricity tariff under the 2026 NEPRA rules.

All money is in Rs, all energy in kWh (1 unit = 1 kWh) and all power in kW.
Values come from config/tariffs.yaml. Fields that are still null in the YAML
are allowed to load, but any calculation that needs one raises ValueError
naming the field, so that no tariff number is ever guessed.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

SLAB_MODES = ("incremental", "whole_bill")


@dataclass(frozen=True)
class Slab:
    """One row of a slab table: units up to `upper` are priced at `value`."""

    upper: float
    value: float | None
    name: str


@dataclass(frozen=True)
class Schedule:
    """Energy slabs and fixed charge slabs for one schedule (protected or standard)."""

    name: str
    slabs: tuple[Slab, ...]
    fixed_charge: tuple[Slab, ...]

    @property
    def max_units(self) -> float:
        """Upper bound in units of the last energy slab."""
        return self.slabs[-1].upper


@dataclass(frozen=True)
class Tariff:
    """Parsed and structurally validated tariff."""

    slab_mode_raw: str | dict[str, str | None] | None
    protected: Schedule
    standard: Schedule
    buyback_raw: float | None
    taxes_and_surcharges: Any = None
    source_note: str = ""
    source_path: str = ""
    missing_fields: tuple[str, ...] = field(default_factory=tuple)

    def slab_mode(self, protected: bool) -> str:
        """Slab mode of one schedule, either "incremental" or "whole_bill".

        slab_mode in the YAML is either one mode for both schedules or a mapping
        with keys "protected" and "standard".
        """
        raw = self.slab_mode_raw
        if isinstance(raw, dict):
            key = "protected" if protected else "standard"
            mode = raw.get(key)
            if mode is None:
                raise ValueError(_null_msg(f"slab_mode.{key}", self.source_path))
            return mode
        if raw is None:
            raise ValueError(_null_msg("slab_mode", self.source_path))
        return raw

    @property
    def buyback_rs_per_kwh(self) -> float:
        """Price paid for exported energy in Rs per kWh."""
        if self.buyback_raw is None:
            raise ValueError(_null_msg("buyback_rs_per_kwh", self.source_path))
        return self.buyback_raw

    def schedule(self, protected: bool) -> Schedule:
        """Return the protected or the standard schedule."""
        return self.protected if protected else self.standard

    def is_complete(self) -> bool:
        """True when no required field is null."""
        return not self.missing_fields


def _null_msg(name: str, path: str) -> str:
    where = f" in {path}" if path else ""
    return (
        f"Tariff field '{name}' is null{where}. Fill it from the current NEPRA "
        "notification (see OPEN_QUESTIONS.md); values are never guessed."
    )


def _to_float(x: Any) -> float | None:
    if x is None:
        return None
    if isinstance(x, str):
        s = x.strip().lower()
        if s in (".inf", "inf", "infinity"):
            return math.inf
        return float(s)
    return float(x)


def _parse_table(raw: Any, name: str) -> tuple[Slab, ...]:
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"Tariff field '{name}' must be a non-empty list of [upper, value].")
    rows: list[Slab] = []
    prev = 0.0
    for i, row in enumerate(raw):
        if not isinstance(row, (list, tuple)) or len(row) != 2:
            raise ValueError(f"Tariff field '{name}[{i}]' must be a pair [upper, value].")
        upper = _to_float(row[0])
        if upper is None:
            raise ValueError(f"Tariff field '{name}[{i}]' has a null upper bound.")
        if upper <= prev:
            raise ValueError(f"Tariff field '{name}' upper bounds must strictly increase.")
        value = _to_float(row[1])
        if value is not None and value < 0:
            raise ValueError(f"Tariff field '{name}[{i}]' is negative.")
        rows.append(Slab(upper=upper, value=value, name=f"{name}[{i}]"))
        prev = upper
    return tuple(rows)


def _parse_schedule(raw: Any, name: str) -> Schedule:
    if not isinstance(raw, dict):
        raise ValueError(f"Tariff section '{name}' is missing or not a mapping.")
    return Schedule(
        name=name,
        slabs=_parse_table(raw.get("slabs"), f"{name}.slabs"),
        fixed_charge=_parse_table(raw.get("fixed_charge_rs_per_kw"), f"{name}.fixed_charge_rs_per_kw"),
    )


def load_tariff(path: str = "config/tariffs.yaml") -> Tariff:
    """Parse and validate a tariff YAML file.

    Structure is checked at load time (slab bounds increase, slab_mode is known).
    Null values are accepted here and raise ValueError only when used.
    """
    p = Path(path)
    with p.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    if not isinstance(raw, dict):
        raise ValueError(f"{path} does not contain a mapping.")

    mode = raw.get("slab_mode")
    modes = mode.values() if isinstance(mode, dict) else [mode]
    if isinstance(mode, dict) and set(mode) - {"protected", "standard"}:
        raise ValueError("slab_mode mapping may only have the keys protected and standard.")
    for m in modes:
        if m is not None and m not in SLAB_MODES:
            raise ValueError(f"slab_mode must be one of {SLAB_MODES} or null, got {m!r}.")

    protected = _parse_schedule(raw.get("protected"), "protected")
    standard = _parse_schedule(raw.get("standard"), "standard")
    if not math.isinf(standard.slabs[-1].upper):
        raise ValueError("The last standard energy slab must have upper bound .inf.")
    if not math.isinf(standard.fixed_charge[-1].upper):
        raise ValueError("The last standard fixed charge slab must have upper bound .inf.")

    missing: list[str] = []
    if isinstance(mode, dict):
        missing.extend(f"slab_mode.{k}" for k in ("protected", "standard") if mode.get(k) is None)
    elif mode is None:
        missing.append("slab_mode")
    for sched in (protected, standard):
        for s in sched.slabs + sched.fixed_charge:
            if s.value is None:
                missing.append(s.name)
    buyback = _to_float(raw.get("buyback_rs_per_kwh"))
    if buyback is None:
        missing.append("buyback_rs_per_kwh")

    return Tariff(
        slab_mode_raw=mode,
        protected=protected,
        standard=standard,
        buyback_raw=buyback,
        taxes_and_surcharges=raw.get("taxes_and_surcharges"),
        source_note=str(raw.get("source_note", "")),
        source_path=str(p),
        missing_fields=tuple(missing),
    )


def _slab_index(table: tuple[Slab, ...], units: float, what: str) -> int:
    for i, s in enumerate(table):
        if units <= s.upper:
            return i
    raise ValueError(f"{units} units exceed the last slab of {what}.")


def _value(slab: Slab, tariff: Tariff) -> float:
    if slab.value is None:
        raise ValueError(_null_msg(slab.name, tariff.source_path))
    return slab.value


def _check_units(units: float, protected: bool, tariff: Tariff) -> Schedule:
    if units < 0 or math.isnan(units):
        raise ValueError(f"units must be non-negative, got {units}.")
    sched = tariff.schedule(protected)
    if protected and units > sched.max_units:
        raise ValueError(
            f"{units} units exceed the protected schedule limit of {sched.max_units} units."
        )
    return sched


def energy_charge(units: float, protected: bool, tariff: Tariff) -> float:
    """Energy charge in Rs for `units` kWh imported in one month."""
    sched = _check_units(units, protected, tariff)
    if tariff.slab_mode(protected) == "whole_bill":
        i = _slab_index(sched.slabs, units, f"{sched.name}.slabs")
        return units * _value(sched.slabs[i], tariff)
    total = 0.0
    lower = 0.0
    for s in sched.slabs:
        if units <= lower:
            break
        in_slab = min(units, s.upper) - lower
        total += in_slab * _value(s, tariff)
        lower = s.upper
    return total


def fixed_charge(units: float, protected: bool, sanctioned_kw: float, tariff: Tariff) -> float:
    """Monthly fixed charge in Rs: slab rate (Rs per kW) times sanctioned load (kW)."""
    sched = _check_units(units, protected, tariff)
    if sanctioned_kw < 0:
        raise ValueError(f"sanctioned_kw must be non-negative, got {sanctioned_kw}.")
    i = _slab_index(sched.fixed_charge, units, f"{sched.name}.fixed_charge_rs_per_kw")
    return _value(sched.fixed_charge[i], tariff) * sanctioned_kw


def _check_taxes(tariff: Tariff) -> None:
    if tariff.taxes_and_surcharges is not None:
        raise NotImplementedError(
            "taxes_and_surcharges is set, but its structure has not been agreed yet. "
            "See OPEN_QUESTIONS.md. Leave it null to compute bills without taxes."
        )


def bill(units: float, protected: bool, exports_kwh: float, sanctioned_kw: float,
         tariff: "Tariff") -> float:
    """Monthly bill in Rs.

    bill = fixed_charge(slab of units) * sanctioned_kw + energy_charge(units)
           - buyback * exports_kwh

    units and exports_kwh are kWh for the month, sanctioned_kw is in kW.
    Taxes are excluded while taxes_and_surcharges is null. The buyback price is
    only read when exports_kwh is positive.
    """
    _check_taxes(tariff)
    if exports_kwh < 0:
        raise ValueError(f"exports_kwh must be non-negative, got {exports_kwh}.")
    total = fixed_charge(units, protected, sanctioned_kw, tariff)
    total += energy_charge(units, protected, tariff)
    if exports_kwh > 0:
        total -= tariff.buyback_rs_per_kwh * exports_kwh
    return total


def marginal_price(cap_units: float, protected: bool, tariff: "Tariff") -> float:
    """Rate in Rs per kWh of the slab that contains `cap_units` on the given schedule."""
    sched = _check_units(cap_units, protected, tariff)
    i = _slab_index(sched.slabs, cap_units, f"{sched.name}.slabs")
    return _value(sched.slabs[i], tariff)


def subsidy_proxy(units: float, tariff: "Tariff", sanctioned_kw: float = 0.0) -> float:
    """Standard bill minus protected bill for the same units, in Rs, without export credit.

    With the default sanctioned_kw = 0 only energy charges are compared. Pass the
    home's sanctioned load (kW) to include the fixed charge difference too.
    """
    std = bill(units, False, 0.0, sanctioned_kw, tariff)
    prot = bill(units, True, 0.0, sanctioned_kw, tariff)
    return std - prot
