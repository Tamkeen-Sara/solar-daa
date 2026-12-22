import math

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from _shared import (
    METHOD_COLOR, METHOD_LABEL, REPO, SERIES, cached_homes, csv, home_data, need, no_data_note,
    page, rs, show, style, tariff,
)

from src.pipeline.real_days import RealDays
from src.stage_c.model import build_day_schedule
from src.stage_c.schedule import schedule_day
from src.stage_c.synthetic import budget_from_fraction

page("Daily scheduler", eyebrow="Stage C, Sana", intro=
     "Given one day's fixed load, solar and movable appliance runs, Stage C picks a start time "
     "for each run inside its allowed window, trading electricity cost against the comfort "
     "cost of waiting. If the day has an import budget, it drops the least valuable runs until "
     "the budget holds. Methods: greedy, greedy plus simulated annealing (used in the "
     "pipeline), and an exact integer programme (ILP) as the reference.")


@st.cache_resource
def real_days(home: str, pv: float) -> RealDays:
    return RealDays(home, pv, tariff())


tabs = st.tabs(["Schedule one day", "Accuracy (T2)", "Dropping runs", "Annealing settings",
                "Sensitivity", "Speed", "Hardness"])

with tabs[0]:
    homes = [h for h in cached_homes() if any(home_data(h).jobs)]
    if not homes:
        no_data_note()
    else:
        a, b, c, d = st.columns(4)
        home = a.selectbox("Home with movable appliances", homes,
                           index=homes.index("House9") if "House9" in homes else 0)
        pv = b.slider("Solar (kW installed)", 0.0, 10.0, 5.0, step=0.5)
        frac = c.select_slider("Import budget", options=["none", 0.0, 0.25, 0.5, 0.75, 1.0],
                               value="none",
                               help="Fixed-load imports plus this share of the movable energy.")
        method = d.selectbox("Method", ["greedy_sa", "greedy", "ilp"], format_func=METHOD_LABEL.get)
        src = real_days(home, pv)
        by_date = dict(sorted(zip(src.dates, src.days)))
        date = st.select_slider("Day", options=list(by_date), value=list(by_date)[len(by_date) // 2])
        day = by_date[date]
        budget = math.inf if frac == "none" else budget_from_fraction(day, float(frac))
        pref = {j.id: j.pref_start for j in day.jobs}
        before = build_day_schedule(day.jobs, pref, day.fixed_load, day.solar, day.price,
                                    day.buyback, day.slot_hours, feasible=True, method="preferred")
        after = schedule_day(day.jobs, day.fixed_load, day.solar, day.price, day.buyback,
                             day.p_max, budget, slot_hours=day.slot_hours, method=method)

        def change(x: float, unit: str) -> str | None:
            return None if abs(x) < 0.05 else f"{x:+,.1f} {unit} vs preferred times"

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Grid imports", f"{after.import_kwh:.1f} kWh",
                  change(after.import_kwh - before.import_kwh, "kWh"), delta_color="inverse")
        m2.metric("Solar exported", f"{after.export_kwh:.1f} kWh")
        m3.metric("Energy cost", rs(after.energy_cost),
                  change(after.energy_cost - before.energy_cost, "Rs"), delta_color="inverse",
                  help="Imports at the slab price minus exports at the export price. "
                       "Negative means a credit.")
        m4.metric("Comfort cost", rs(after.comfort_cost),
                  help="Waiting cost of moved runs plus penalties of dropped runs.")
        moved = sum(1 for j in day.jobs if after.starts.get(j.id, j.pref_start) != j.pref_start)
        st.caption(f"{len(day.jobs)} movable run(s) today: {moved} moved, "
                   f"{len(after.dropped)} dropped.")
        if not after.feasible:
            st.warning("The fixed load alone imports more than this budget, so no schedule meets it.")

        h = np.arange(len(day.fixed_load)) * day.slot_hours
        fig = go.Figure()
        fig.add_scatter(x=h, y=day.solar, name="Solar", fill="tozeroy", line=dict(color=SERIES[3], width=2),
                        fillcolor="rgba(242,166,0,0.15)")
        fig.add_scatter(x=h, y=day.fixed_load, name="Fixed load", line=dict(color=SERIES[0], width=2))
        fig.add_scatter(x=h, y=before.load_kw, name="Total load, preferred times",
                        line=dict(color=SERIES[1], width=2, dash="dot"))
        fig.add_scatter(x=h, y=after.load_kw, name=f"Total load, {METHOD_LABEL[method]}",
                        line=dict(color=SERIES[2], width=2))
        fig.update_layout(hovermode="x unified")
        show(style(fig, y="kW", x="hour of day", height=420))

        rows = []
        for j in day.jobs:
            s = after.starts.get(j.id)
            rows.append({"Run": j.id, "Appliance": j.appliance.replace("_", " "),
                         "kW": round(j.power_kw, 2), "Hours": j.duration * day.slot_hours,
                         "May start": f"{j.win_lo:02d}:00 to {j.win_hi:02d}:00",
                         "Preferred start": f"{j.pref_start:02d}:00",
                         "Chosen start": "dropped" if s is None else f"{s:02d}:00",
                         "Moved (h)": None if s is None else abs(s - j.pref_start) * day.slot_hours})
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        st.caption(f"Flat import price Rs{day.price[0]:.2f} per unit (the month's slab), export "
                   f"Rs{day.buyback:g}. Load is capped at the sanctioned {day.p_max:g} kW.")

# Result tabs: synthetic days, or real days if a real run exists.
real_dirs = sorted((REPO / "results" / "part2" / "real").glob("*_pv*"))
with st.sidebar:
    st.markdown("**Stage C results from**")
    choice = st.radio("data", ["Synthetic days"] + [p.name for p in real_dirs],
                      label_visibility="collapsed",
                      format_func=lambda n: n if n == "Synthetic days" else
                      f"Real days, {n.split('_pv')[0]}, PV {n.split('_pv')[1]} kW")
base = "results/part2" if choice == "Synthetic days" else f"results/part2/real/{choice}"
how = (f"python experiments/part2/<script>.py" if choice == "Synthetic days" else
       f"python experiments/part2/<script>.py --data real --home {choice.split('_pv')[0]}")


def note() -> None:
    st.caption(f"Showing {choice.lower() if choice == 'Synthetic days' else choice}. "
               "Switch in the sidebar.")


with tabs[1]:
    note()
    t2 = csv(f"{base}/t2_optimality_gap_summary.csv")
    if need(t2, f"{base}/t2_optimality_gap_summary.csv", how):
        st.markdown("Gap = how much more the heuristic's day costs than the exact ILP's. "
                    "Targets: 10 percent for greedy, 3 percent for greedy plus annealing.")
        t = t2[t2.group != "all"]
        fig = go.Figure()
        for meth in ["greedy", "greedy_sa"]:
            q = t[t.method == meth]
            fig.add_bar(x=q.group.map({"unconstrained": "no budget", "budget": "binding budget"}),
                        y=q.median_gap_pct, name=METHOD_LABEL[meth], marker_color=METHOD_COLOR[meth],
                        customdata=np.c_[q.mean_gap_pct, q.share_days_optimal_pct, q.mean_abs_gap_rs],
                        hovertemplate="median %{y:.2f}%<br>mean %{customdata[0]:.2f}%<br>"
                                      "optimal on %{customdata[1]:.0f}% of days<br>"
                                      "mean gap Rs%{customdata[2]:.0f}<extra></extra>")
        show(style(fig, y="median gap to the ILP (%)", height=360))
        st.dataframe(t[["group", "method", "days_used", "mean_gap_pct", "median_gap_pct",
                        "share_days_optimal_pct", "mean_abs_gap_rs", "mean_dropped",
                        "mean_ilp_dropped", "target_met"]].round(2),
                     hide_index=True, width="stretch")
        st.caption("With a binding budget the heuristics drop runs that the ILP keeps by moving "
                   "them into solar hours, so they miss the target there (a known limitation).")

with tabs[2]:
    note()
    dc = csv(f"{base}/dropping_comparison_summary.csv")
    if need(dc, f"{base}/dropping_comparison_summary.csv", how):
        st.markdown("When the budget is too tight for every run, which runs to drop? Compared: "
                    "a knapsack DP, a value density greedy, and the ILP.")
        c1, c2 = st.columns(2)
        for col, key, ylab, log in ((c1, "mean_kept_value_share_pct", "value of runs kept (%)", False),
                                    (c2, "mean_runtime_ms", "ms per day (log scale)", True)):
            fig = go.Figure()
            for meth in ["knapsack", "density", "ilp"]:
                q = dc[dc.method == meth]
                fig.add_scatter(x=q.budget_fraction, y=q[key], name=METHOD_LABEL[meth],
                                mode="lines+markers", line=dict(color=METHOD_COLOR[meth], width=2),
                                marker=dict(size=8))
            if log:
                fig.update_yaxes(type="log")
            fig.update_layout(hovermode="x unified")
            with col:
                show(style(fig, y=ylab, x="budget above fixed-load imports (share of run energy)",
                           height=360))

with tabs[3]:
    note()
    sb = csv(f"{base}/sa_budget_tuning.csv")
    ca = csv(f"{base}/sa_cooling_ablation.csv")
    c1, c2 = st.columns(2)
    if sb is not None:
        fig = go.Figure()
        for i, g in enumerate(["unconstrained", "budget"]):
            q = sb[sb.group == g]
            fig.add_scatter(x=q.iterations, y=q.mean_gap_pct, mode="lines+markers",
                            name="no budget" if g == "unconstrained" else "binding budget",
                            line=dict(color=SERIES[i], width=2), marker=dict(size=8))
        fig.update_xaxes(type="log")
        fig.update_layout(hovermode="x unified")
        with c1:
            st.markdown("**Iteration budget I**")
            show(style(fig, y="mean gap to the ILP (%)", x="iterations (log scale)", height=340))
    if ca is not None:
        fig = go.Figure()
        for i, cool in enumerate(["geometric", "log"]):
            q = ca[ca.cooling == cool]
            fig.add_scatter(x=q.iterations, y=q.mean_gap_pct, mode="lines+markers",
                            name=f"{cool} cooling", line=dict(color=SERIES[i], width=2),
                            marker=dict(size=8))
        fig.update_xaxes(type="log")
        fig.update_layout(hovermode="x unified")
        with c2:
            st.markdown("**Cooling schedule** (days without a budget)")
            show(style(fig, y="mean gap to the ILP (%)", x="iterations (log scale)", height=340))
    if sb is None and ca is None:
        need(None, f"{base}/sa_budget_tuning.csv", how)
    st.caption("The project uses I = 100 with geometric cooling (config/stage_c.yaml).")

with tabs[4]:
    note()
    so = csv(f"{base}/sensitivity_omega.csv")
    sw = csv(f"{base}/sensitivity_windows.csv")
    c1, c2 = st.columns(2)
    if so is not None:
        fig = go.Figure()
        for meth in ["greedy_sa", "ilp"]:
            q = so[so.method == meth]
            fig.add_bar(x=q.omega_scale.astype(str) + "x", y=q.share_jobs_deferred_pct,
                        name=METHOD_LABEL[meth], marker_color=METHOD_COLOR[meth])
        with c1:
            st.markdown("**Comfort weight** (cost per hour of waiting, scaled)")
            show(style(fig, y="runs moved from preferred time (%)", height=340))
    if sw is not None:
        q = sw[sw.group == "budget"]
        fig = go.Figure()
        for meth in ["greedy_sa", "ilp"]:
            r = q[q.method == meth]
            fig.add_bar(x=r.window_delta_slots.map(lambda d: f"{d:+d} h"), y=r.mean_dropped,
                        name=METHOD_LABEL[meth], marker_color=METHOD_COLOR[meth])
        with c2:
            st.markdown("**Window width** (each side moved, binding budget)")
            show(style(fig, y="runs dropped per day", height=340))

with tabs[5]:
    note()
    t5 = csv(f"{base}/t5_stage_c_runtime_summary.csv")
    if need(t5, f"{base}/t5_stage_c_runtime_summary.csv", how):
        q = t5[t5.days == "all"]
        fig = go.Figure()
        for i, res in enumerate(q.resolution.unique()):
            r = q[q.resolution == res]
            fig.add_bar(x=r.step.str.replace("_", " "), y=r.mean_ms, name=f"{res} slots",
                        marker_color=SERIES[i], customdata=r.max_ms,
                        hovertemplate="%{x}: mean %{y:.2f} ms, slowest %{customdata:.2f} ms<extra></extra>")
        show(style(fig, y="ms per day (mean)", height=360))
    rv = csv(f"{base}/runtime_vs_n.csv")
    if rv is not None:
        st.markdown("**Runtime against the number of runs in a day** (synthetic days)")
        g = rv[rv.day_type == "synthetic"].groupby(["method", "n_jobs"], as_index=False).runtime_s.median()
        fig = go.Figure()
        for meth in ["greedy", "greedy_sa", "ilp", "brute_force"]:
            r = g[g.method == meth]
            fig.add_scatter(x=r.n_jobs, y=1000 * r.runtime_s, name=METHOD_LABEL[meth],
                            mode="lines+markers", line=dict(color=METHOD_COLOR[meth], width=2),
                            marker=dict(size=8))
        fig.update_yaxes(type="log")
        fig.update_layout(hovermode="x unified")
        show(style(fig, y="median ms per day (log scale)", x="runs in the day", height=380))

with tabs[6]:
    rs_ = csv("results/part2/reduction_summary.csv")
    st.markdown("The daily problem with a budget is NP-hard: any PARTITION instance can be "
                "turned into a day whose runs all fit exactly when the numbers split into two "
                "equal halves. The check builds such days and confirms the ILP agrees with a "
                "direct PARTITION solver.")
    if need(rs_, "results/part2/reduction_summary.csv", "python experiments/part2/reduction_check.py"):
        r = rs_.iloc[0]
        c1, c2, c3 = st.columns(3)
        c1.metric("Instances", int(r.instances))
        c2.metric("ILP agrees with PARTITION", f"{r.ilp_agreement_rate:.0%}")
        c3.metric("Greedy finds the split", f"{r.greedy_success_rate_on_yes:.0%}",
                  help="On the instances that can be split.")
