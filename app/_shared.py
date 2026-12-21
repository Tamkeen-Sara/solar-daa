"""Paths, cached loaders and chart styling shared by every page of the app."""

from __future__ import annotations

import json
import pickle
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

RES1 = REPO / "results" / "part1"
RES2 = REPO / "results" / "part2"
RESP = REPO / "results" / "pipeline"
PROCESSED = REPO / "data" / "processed"
TABLES = PROCESSED / "stage_b_tables_provisional"

# Categorical slots in fixed order (validated default palette, light mode).
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e4e4e4"
NEUTRAL = "#9c9c9c"

# Colour follows the entity, so every chart paints a policy, PV size or method the same way.
POLICY_ORDER = ["current", "one_month", "raised_250_low", "raised_250_high",
                "targeted_eligible", "targeted_ineligible"]
POLICY_COLOR = dict(zip(POLICY_ORDER, SERIES))
POLICY_LABEL = {
    "current": "Current (200 units, 6 months)",
    "one_month": "One month memory",
    "raised_250_low": "250 units, cheap band",
    "raised_250_high": "250 units, expensive band",
    "targeted_eligible": "Targeted, eligible",
    "targeted_ineligible": "Targeted, not eligible",
}
METHOD_COLOR = {"greedy": SERIES[0], "greedy_sa": SERIES[1], "ilp": SERIES[2],
                "brute_force": SERIES[3], "knapsack": SERIES[0], "density": SERIES[1]}
METHOD_LABEL = {"greedy": "Greedy", "greedy_sa": "Greedy + annealing", "ilp": "ILP (exact)",
                "brute_force": "Brute force", "knapsack": "Knapsack DP", "density": "Value density"}
SCHEDULE_COLOR = {"protected": SERIES[2], "standard": SERIES[1]}


def page(title: str, intro: str) -> None:
    """Page config, title and a one paragraph introduction."""
    st.set_page_config(page_title=f"{title} | Solar DAA", layout="wide")
    st.title(title)
    st.caption(intro)


def style(fig: go.Figure, *, y: str = "", x: str = "", height: int = 380,
          legend: bool = True) -> go.Figure:
    """Recessive grid and axes, legend above the plot, unified hover."""
    fig.update_layout(
        height=height, margin=dict(l=10, r=10, t=40, b=10),
        plot_bgcolor="white", paper_bgcolor="white", font=dict(color=TEXT, size=13),
        showlegend=legend,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0,
                    title=None, font=dict(color=TEXT_2)),
        hoverlabel=dict(bgcolor="white", font=dict(color=TEXT)),
        bargap=0.25, bargroupgap=0.08,
    )
    fig.update_xaxes(title=x, gridcolor=GRID, linecolor=NEUTRAL, tickfont=dict(color=TEXT_2),
                     zeroline=False)
    fig.update_yaxes(title=y, gridcolor=GRID, linecolor=NEUTRAL, tickfont=dict(color=TEXT_2),
                     zeroline=False, rangemode="tozero")
    fig.update_traces(selector=dict(type="bar"), marker_line_color="white", marker_line_width=2)
    return fig


def show(fig: go.Figure) -> None:
    st.plotly_chart(fig, width="stretch", config={"displaylogo": False})


@st.cache_data
def csv(path: str) -> pd.DataFrame | None:
    p = REPO / path
    return pd.read_csv(p) if p.exists() else None


def need(df: pd.DataFrame | None, path: str, how: str) -> bool:
    """Tell the user how to produce a missing result file. True when the file is there."""
    if df is None:
        st.info(f"`{path}` is not there yet. Produce it with `{how}`.")
        return False
    return True


@st.cache_data
def text(path: str) -> str:
    p = REPO / path
    return p.read_text(encoding="utf-8") if p.exists() else ""


def cached_homes() -> list[str]:
    """Homes whose Stage A cache exists (data/processed is not in git)."""
    homes = sorted((p.name.split("_")[0] for p in PROCESSED.glob("House*_60.pkl")),
                   key=lambda h: int(h[5:]))
    return homes


@st.cache_data
def meta(home: str) -> dict:
    return json.loads((PROCESSED / f"{home}_60.meta.json").read_text(encoding="utf-8"))


@st.cache_resource
def home_data(home: str):
    from src.stage_a.pipeline import load_home

    return load_home(home)


@st.cache_resource
def tariff():
    from src.common.tariff import load_tariff

    return load_tariff(str(REPO / "config" / "tariffs.yaml"))


@st.cache_resource
def policies():
    from src.stage_b.policy import load_policies

    return load_policies(REPO / "config" / "policies.yaml")[0]


@st.cache_data
def provisional_tables(home: str, pv: float):
    p = TABLES / f"pv{pv:g}" / f"{home}_current.pkl"
    if not p.exists():
        return None
    with p.open("rb") as fh:
        d = pickle.load(fh)
    return d["gamma"], d["exports"], d["imports"]


def no_data_note() -> None:
    st.info("The live parts of this page need the Stage A caches in `data/processed/`, which are "
            "not in git. Build them with `python experiments/part1/time_stage_a.py` after "
            "downloading PRECON (README_part1.md).")


def rs(x: float) -> str:
    """Rupees with thousands separators; a negative amount is a credit."""
    return f"-Rs{abs(x):,.0f}" if round(x) < 0 else f"Rs{abs(x):,.0f}"
