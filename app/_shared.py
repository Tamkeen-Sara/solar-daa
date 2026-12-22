"""Paths, cached loaders and chart styling shared by every page of the app."""

from __future__ import annotations

import json
import os
import pickle
import subprocess
import sys
from collections import deque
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
TABLES_D = PROCESSED / "stage_b_tables_stage_d"
RESD = REPO / "results" / "stage_d"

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


CSS = """
<style>
html, body, [class*="css"] { font-family: "Segoe UI", system-ui, -apple-system, sans-serif; }
.block-container { max-width: 1280px; padding-top: 2.2rem; padding-bottom: 4rem; }
.stAppDeployButton { display: none; }
[data-testid="stSidebar"] { background: #f6f8fb; border-right: 1px solid #e6eaf0; }
.hero { background: linear-gradient(135deg, #eaf3fe 0%, #f7fbff 55%, #ffffff 100%);
        border: 1px solid #dde8f6; border-radius: 18px; padding: 26px 30px 22px;
        margin-bottom: 1.4rem; }
.hero .eyebrow { color: #1b64be; font-size: 0.78rem; font-weight: 700;
                 letter-spacing: 0.08em; text-transform: uppercase; margin-bottom: 6px; }
.hero h1 { font-size: 2.1rem; line-height: 1.2; margin: 0 0 8px; padding: 0; color: #12233d; }
.hero p { color: #45556b; font-size: 1.0rem; line-height: 1.55; margin: 0; max-width: 980px; }
[data-testid="stMetric"] { background: #ffffff; border: 1px solid #e6eaf0; border-radius: 14px;
                           padding: 14px 18px; box-shadow: 0 1px 2px rgba(16, 24, 40, 0.04); }
[data-testid="stMetricLabel"] p { color: #5b6b80; font-weight: 600; }
[data-testid="stMetricValue"] { color: #12233d; }
.stTabs [data-baseweb="tab-list"] { gap: 4px; border-bottom: 1px solid #e6eaf0; }
.stTabs [data-baseweb="tab"] { font-weight: 600; padding: 8px 14px; border-radius: 10px 10px 0 0; }
.stTabs [aria-selected="true"] { background: #eef5fe; }
[data-testid="stDataFrame"] { border-radius: 12px; overflow: hidden; }
[data-testid="stExpander"] { border-radius: 12px; }
.section-title { font-size: 1.25rem; font-weight: 700; color: #12233d; margin: 1.6rem 0 0.2rem; }
.section-note { color: #5b6b80; margin-bottom: 0.6rem; }
.step { background: #ffffff; border: 1px solid #e6eaf0; border-radius: 14px; padding: 14px 16px;
        height: 100%; box-shadow: 0 1px 2px rgba(16, 24, 40, 0.04); }
.step .tag { display: inline-block; font-size: 0.72rem; font-weight: 700; color: #ffffff;
             border-radius: 999px; padding: 2px 10px; margin-bottom: 8px; }
.step h4 { margin: 0 0 4px; font-size: 1.02rem; color: #12233d; }
.step p { margin: 0; color: #5b6b80; font-size: 0.9rem; line-height: 1.45; }
.pill { display: inline-block; border-radius: 999px; padding: 2px 10px; font-size: 0.78rem;
        font-weight: 600; background: #eef5fe; color: #1b64be; margin-right: 6px; }
</style>
"""


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def page(title: str, intro: str, eyebrow: str = "Solar DAA") -> None:
    """Header card with a small label, the title and a one paragraph introduction."""
    inject_css()
    st.markdown(f'<div class="hero"><div class="eyebrow">{eyebrow}</div><h1>{title}</h1>'
                f"<p>{intro}</p></div>", unsafe_allow_html=True)


def section(title: str, note: str = "") -> None:
    st.markdown(f'<div class="section-title">{title}</div>'
                + (f'<div class="section-note">{note}</div>' if note else ""),
                unsafe_allow_html=True)


def step_card(tag: str, color: str, title: str, body: str) -> str:
    return (f'<div class="step"><span class="tag" style="background:{color}">{tag}</span>'
            f"<h4>{title}</h4><p>{body}</p></div>")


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


def stage_d_designs() -> list[str]:
    """Stage D designs with saved results, newest first."""
    if not RESD.exists():
        return []
    return [p.name for p in sorted(RESD.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)
            if (p / "policy_comparison.csv").exists()]


def design_label(design: str) -> str:
    """pv5_batt10kWh_p3kW -> PV 5 kW, battery 10 kWh at 3 kW."""
    try:
        pv, batt, pw = design.split("_")
        kwh = batt[4:-3]
        if float(kwh) == 0:
            return f"PV {pv[2:]} kW, no battery"
        return f"PV {pv[2:]} kW, battery {kwh} kWh at {pw[1:-2]} kW"
    except ValueError:
        return design


def run_script(args: list[str], *, lines: int = 40) -> int:
    """Run `python <args>` from the repository root and stream its output into the page."""
    st.code("python " + " ".join(args), language="bash")
    box = st.empty()
    tail: deque[str] = deque(maxlen=lines)
    env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
    with st.spinner("Running..."):
        proc = subprocess.Popen([sys.executable, *args], cwd=REPO, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                errors="replace", env=env)
        assert proc.stdout is not None
        for line in proc.stdout:
            tail.append(line.rstrip())
            box.code("\n".join(tail) or "(no output yet)", language=None)
        code = proc.wait()
    if code == 0:
        st.success("Finished. Pages now read the new results.")
        st.cache_data.clear()
    else:
        st.error(f"Stopped with exit code {code}. The last lines of output are above.")
    return code


def no_data_note() -> None:
    st.info("The live parts of this page need the Stage A caches in `data/processed/`, which are "
            "not in git. Build them with `python experiments/part1/time_stage_a.py` after "
            "downloading PRECON (README_part1.md).")


def rs(x: float) -> str:
    """Rupees with thousands separators; a negative amount is a credit."""
    return f"-Rs{abs(x):,.0f}" if round(x) < 0 else f"Rs{abs(x):,.0f}"
