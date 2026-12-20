"""Helpers shared by the Part 1 experiment scripts.

Scripts run from the repository root, either as `python experiments/part1/<name>.py`
or as `python -m experiments.part1.<name>`.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

RESULTS = REPO / "results" / "part1"


def setup() -> None:
    """Run from the repository root with plain logging."""
    import os

    os.chdir(REPO)
    RESULTS.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("matplotlib").setLevel(logging.WARNING)


def resolve_homes(arg: list[str] | None) -> list[str]:
    """Home ids from the command line, or every PRECON home present."""
    from src.stage_a.pipeline import list_homes

    homes = list_homes("precon")
    if not arg or arg == ["all"]:
        if not homes:
            raise SystemExit("No PRECON files in data/raw/precon. See README_part1.md.")
        return homes
    return arg
