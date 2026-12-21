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

# Set by check_data_source for --data real: the home, PV size and tariff, plus the
# real day sources already loaded, one per slot length.
_REAL: dict = {}


def base_parser(description: str) -> argparse.ArgumentParser:
    """Return an argument parser with the data-source options every script accepts."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--data", choices=("synthetic", "real"), default="synthetic",
                        help="Use synthetic days (default) or real days from Stage A.")
    parser.add_argument("--home", type=str, default=None,
                        help="Home id for --data real.")
    parser.add_argument("--seed", type=int, default=0, help="Base random seed.")
    parser.add_argument("--pv-kw", type=float, default=5.0,
                        help="Installed PV in kW for --data real (illustrative, not sized).")
    return parser


def check_data_source(args: argparse.Namespace) -> str:
    """Return a label for the data source and, for --data real, load the home's days.

    Real days come from Stage A through src/pipeline/real_days.py: days of the home
    that have at least one movable job, with PVGIS solar times --pv-kw and the
    tariff in config/tariffs.yaml.
    """
    _REAL.clear()
    if args.data == "synthetic":
        return SYNTHETIC_LABEL
    if args.home is None:
        raise SystemExit("--data real needs --home <id>, for example --home House9.")
    from src.common.tariff import load_tariff

    tariff = load_tariff(str(REPO_ROOT / "config" / "tariffs.yaml"))
    _REAL.update(home=args.home, pv_kw=args.pv_kw, tariff=tariff, sources={})
    try:
        source = _real_source(1.0)
    except (FileNotFoundError, ValueError) as error:
        _REAL.clear()
        raise SystemExit(str(error)) from error
    print(f"Real days: {args.home}, {len(source)} days with movable jobs, PV {args.pv_kw:g} kW.")
    return source.label


def _real_source(slot_hours: float):
    from src.pipeline.real_days import RealDays

    sources = _REAL["sources"]
    if slot_hours not in sources:
        sources[slot_hours] = RealDays(_REAL["home"], _REAL["pv_kw"], _REAL["tariff"],
                                       slot_hours=slot_hours)
    return sources[slot_hours]


def make_day(seed: int, n_jobs: int | None = None, **kwargs):
    """A day for this seed: synthetic by default, or a real day after --data real.

    Takes the same arguments as src.stage_c.synthetic.generate_day. For real days
    n_jobs and price_case are ignored, because a real day has its own jobs and prices.
    """
    if not _REAL:
        from src.stage_c.synthetic import generate_day

        return generate_day(seed, n_jobs, **kwargs)
    return _real_source(kwargs.get("slot_hours", 1.0))(seed, n_jobs, **kwargs)


def data_label() -> str:
    """The label of the data source in use, for plot titles."""
    if not _REAL:
        return SYNTHETIC_LABEL
    return _real_source(1.0).label


def results_dir(args: argparse.Namespace) -> Path:
    """results/part2 for synthetic days, results/part2/real/<home>_pv<kW> for real days."""
    if args.data == "synthetic":
        return RESULTS_DIR
    out = RESULTS_DIR / "real" / f"{args.home.replace(':', '_')}_pv{args.pv_kw:g}"
    out.mkdir(parents=True, exist_ok=True)
    return out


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
