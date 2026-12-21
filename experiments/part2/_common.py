"""Helpers shared by the Part 2 (Stage C) experiment scripts.

Importing this module puts the repository root on the import path, so every
script runs from the repository root with one command, for example:

    python experiments/part2/runtime_vs_n.py

Modules are then imported as src.common.* and src.stage_c.*, matching the
team's package layout (src/__init__.py), so that Job and the other shared
dataclasses are the same class everywhere, not two different classes loaded
from two different import paths.
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections.abc import Iterable
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
RESULTS_DIR = REPO_ROOT / "results" / "part2"

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

SYNTHETIC_LABEL = "synthetic days, illustrative prices"


def base_parser(description: str) -> argparse.ArgumentParser:
    """Return an argument parser with the data-source options every script accepts."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--data", choices=("synthetic", "real"), default="synthetic",
                        help="Use synthetic days (default) or real days from Stage A.")
    parser.add_argument("--home", type=str, default=None,
                        help="Home id for --data real.")
    parser.add_argument("--seed", type=int, default=0, help="Base random seed.")
    return parser


def check_data_source(args: argparse.Namespace) -> str:
    """Return a label for the data source, or stop with a clear message if it is not available yet.

    Real days need Stage A's load_home(home_id), which is owned by Tamkeen.
    Until it exists, only synthetic days can be used.
    """
    if args.data == "synthetic":
        return SYNTHETIC_LABEL
    if args.home is None:
        raise SystemExit("--data real needs --home <id>.")
    try:
        from src.stage_a import load_home  # noqa: F401
    except ImportError as error:
        raise SystemExit(
            "Real data needs Stage A's load_home(home_id), which is not available yet. "
            "Run with --data synthetic for now."
        ) from error
    raise SystemExit(
        "Stage A is present, but the conversion from HomeData to Stage C days is not written yet. "
        "See OPEN_QUESTIONS.md under Stage C."
    )


def write_csv(path: Path, rows: Iterable[dict]) -> None:
    """Write a list of dictionaries to a CSV file, creating the folder if needed."""
    rows = list(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


# Categorical colours for methods, in fixed order (validated default palette,
# light mode). The same method always gets the same colour in every figure.
METHOD_STYLE = {
    "greedy": {"color": "#257de0", "marker": "o", "label": "Greedy"},
    "greedy_sa": {"color": "#f47230", "marker": "s", "label": "Greedy + annealing"},
    "ilp": {"color": "#00b894", "marker": "^", "label": "ILP (CBC)"},
    "brute_force": {"color": "#f2a600", "marker": "D", "label": "Brute force"},
}


def style_axes(ax) -> None:
    """Make the grid and axes recessive so the data marks stand out."""
    ax.grid(True, which="major", color="#e4e4e4", linewidth=0.8)
    ax.grid(True, which="minor", color="#f1f1f1", linewidth=0.5)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#9c9c9c")
    ax.tick_params(colors="#555555")
