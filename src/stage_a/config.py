"""Loading of config/appliances.yaml for Stage A."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from src.stage_a.cleaning import CleaningConfig
from src.stage_a.jobs import ApplianceRules

DUP_SUFFIX = re.compile(r"\.\d+$")


@dataclass
class ApplianceType:
    """One appliance type, with its role and extraction rules."""

    name: str
    role: str             # "aggregate", "fixed" or "movable"
    enabled: bool
    rules: ApplianceRules

    @property
    def is_job_source(self) -> bool:
        """True when this appliance's runs become movable jobs."""
        return self.role == "movable" and self.enabled


@dataclass
class StageAConfig:
    """Everything Stage A reads from config/appliances.yaml."""

    columns: dict[str, dict[str, str]]          # dataset -> raw column name -> type name
    types: dict[str, ApplianceType]
    cleaning: CleaningConfig
    flex_base_slot_minutes: int
    pelt_penalty: float
    pelt_penalties_report: list[float]
    site: str
    raw: dict[str, Any] = field(default_factory=dict)

    def type_of(self, dataset: str, column: str) -> ApplianceType:
        """Appliance type of a raw column; a trailing duplicate suffix such as .1 is ignored."""
        cmap = self.columns.get(dataset, {})
        key = column if column in cmap else DUP_SUFFIX.sub("", column)
        if key not in cmap:
            raise KeyError(
                f"Column '{column}' of dataset '{dataset}' is not listed in config/appliances.yaml. "
                "Inspect the file and add it; column roles are never guessed."
            )
        return self.types[cmap[key]]

    def rules_for_slots(self, type_name: str, slot_minutes: int) -> ApplianceRules:
        """Rules with flexibility windows converted from base slots to `slot_minutes` slots."""
        r = self.types[type_name].rules
        scale = self.flex_base_slot_minutes / slot_minutes
        return ApplianceRules(**{**r.__dict__,
                                 "flex_slots_before": int(round(r.flex_slots_before * scale)),
                                 "flex_slots_after": int(round(r.flex_slots_after * scale))})


def load_stage_a_config(path: str | Path = "config/appliances.yaml") -> StageAConfig:
    """Parse config/appliances.yaml."""
    with Path(path).open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    types: dict[str, ApplianceType] = {}
    for name, spec in raw["appliances"].items():
        role = spec["role"]
        if role not in ("aggregate", "fixed", "movable"):
            raise ValueError(f"appliances.{name}.role must be aggregate, fixed or movable.")
        rule_keys = ApplianceRules.__dataclass_fields__.keys()
        rules = ApplianceRules(name=name, **{k: v for k, v in spec.items() if k in rule_keys})
        types[name] = ApplianceType(name=name, role=role, enabled=bool(spec.get("enabled", True)),
                                    rules=rules)
    columns: dict[str, dict[str, str]] = {}
    for dataset, cmap in (raw.get("columns") or {}).items():
        cmap = cmap or {}
        for col, t in cmap.items():
            if t not in types:
                raise ValueError(f"columns.{dataset}.{col} refers to unknown appliance '{t}'.")
        columns[dataset] = dict(cmap)
    c = raw.get("cleaning", {})
    j = raw.get("job_extraction", {})
    return StageAConfig(
        columns=columns,
        types=types,
        cleaning=CleaningConfig(
            max_interp_gap_min=int(c.get("max_interp_gap_min", 15)),
            max_day_gap_min=int(c.get("max_day_gap_min", 60)),
            metered_tolerance_kw=float(c.get("metered_tolerance_kw", 0.01)),
        ),
        flex_base_slot_minutes=int(j.get("flex_base_slot_minutes", 60)),
        pelt_penalty=float(j.get("pelt_penalty", 1.0)),
        pelt_penalties_report=[float(x) for x in j.get("pelt_penalties_report", [0.3, 1.0, 3.0])],
        site=str(raw.get("solar_site", "lahore")),
        raw=raw,
    )
