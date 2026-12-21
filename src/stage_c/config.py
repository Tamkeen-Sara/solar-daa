"""Loader for config/stage_c.yaml."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

# The repository root is three levels above this file: src/stage_c/config.py.
DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "stage_c.yaml"


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    """Read the Stage C configuration and return it as a nested dictionary.

    If no path is given, config/stage_c.yaml at the repository root is used.
    Units are stated next to each key in the YAML file.
    """
    config_path = Path(path) if path is not None else DEFAULT_CONFIG_PATH
    with config_path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle)
