import ast

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from _shared import (
    RES1, SERIES, cached_homes, csv, home_data, meta, need, no_data_note, page, show, style,
)

page("Data and appliance runs", eyebrow="Stage A, Tamkeen", intro=
     "One year of 1 minute smart meter readings per Lahore home (PRECON), cleaned, split into "
     "load that must run when it runs (fridge, fans, AC) and appliance runs that can be moved "
     "(water pump, washing machine), plus hourly sunlight from PVGIS.")

homes = csv("results/part1/homes_summary.csv")
tab_homes, tab_one, tab_jobs, tab_checks = st.tabs(
    ["All homes", "One home", "Finding movable appliances", "Speed and accuracy checks"])

with tab_homes:
    if need(homes, "results/part1/homes_summary.csv", "python experiments/part1/time_stage_a.py"):
        c1, c2, c3 = st.columns(3)
        c1.metric("Homes", len(homes))
        c2.metric("Full year of data", int((homes.months_with_data >= 12).sum()))
        c3.metric("Median yearly use", f"{homes.annual_kwh_scaled.median():,.0f} kWh")
        h = homes.sort_values("annual_kwh_scaled")
        fig = go.Figure(go.Bar(x=h.home_id, y=h.annual_kwh_scaled, marker_color=SERIES[0],
                               hovertemplate="%{x}: %{y:,.0f} kWh a year<extra></extra>"))
        show(style(fig, y="kWh per year", legend=False))
        st.caption("Yearly use, scaled to a full year for homes with missing days. The highest "
                   "users dominate the mean bill.")
        def runs(s: str) -> str:
            d = ast.literal_eval(s) if isinstance(s, str) else {}
            names = {"WP_kW": "water pump", "Laundary_kW": "washing machine"}
            return ", ".join(f"{names.get(k, k)} {v:,}" for k, v in d.items()) or "none"

        homes = homes.assign(jobs_per_appliance=homes.jobs_per_appliance.map(runs))
        cols = ["home_id", "days_kept", "first_day", "last_day", "annual_kwh_scaled",
                "months_with_data", "sanctioned_kw", "jobs_per_appliance"]
        st.dataframe(homes[cols].rename(columns={
            "home_id": "Home", "days_kept": "Days", "first_day": "From", "last_day": "To",
            "annual_kwh_scaled": "kWh a year", "months_with_data": "Months",
            "sanctioned_kw": "Sanctioned kW", "jobs_per_appliance": "Movable runs found"}),
            hide_index=True, width="stretch",
            column_config={"kWh a year": st.column_config.NumberColumn(format="%.0f")})
        st.caption("House1, House6 and House38 have less than 12 months and are left out of the "
                   "yearly planner. House35 is not in the public data and is left out.")

with tab_one:
    avail = cached_homes()
    if not avail:
        no_data_note()
    else:
        home = st.selectbox("Home", avail, index=avail.index("House9") if "House9" in avail else 0)
        m = meta(home)
        hd = home_data(home)
        months = sorted(int(k) for k in m["monthly_kwh"])
        names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        vals = [m["monthly_kwh"][str(k)] if str(k) in m["monthly_kwh"] else m["monthly_kwh"][k]
                for k in months]
        c1, c2, c3 = st.columns(3)
        c1.metric("Yearly use", f"{sum(vals):,.0f} kWh")
        c2.metric("Months at or under 200 units", sum(v <= 200 for v in vals))
        c3.metric("Movable runs found", sum(len(j) for j in hd.jobs))
        fig = go.Figure(go.Bar(x=[names[k - 1] for k in months], y=vals, marker_color=SERIES[0],
                               hovertemplate="%{x}: %{y:,.0f} units<extra></extra>"))
        fig.add_hline(y=200, line_dash="dash", line_color=SERIES[7],
                      annotation_text="200 unit protected limit", annotation_position="top left")
        show(style(fig, y="units (kWh) per month", legend=False))

        month = st.select_slider("Month for the daily profile", options=months,
                                 format_func=lambda k: names[k - 1], value=months[min(1, len(months) - 1)])
        days = np.flatnonzero(hd.month_of_day == month)
        T = hd.fixed_load.shape[1]
        mov = np.zeros((len(days), T))
        for r, d in enumerate(days):
            for j in hd.jobs[d]:
                mov[r, j.pref_start:j.pref_start + j.duration] += j.power_kw
        hours = np.arange(T) * hd.slot_hours
        fig = go.Figure()
        fig.add_scatter(x=hours, y=hd.fixed_load[days].mean(0), name="Fixed load",
                        line=dict(color=SERIES[0], width=2))
        fig.add_scatter(x=hours, y=mov.mean(0), name="Movable appliances",
                        line=dict(color=SERIES[1], width=2))
        fig.add_scatter(x=hours, y=hd.solar_per_kw[days].mean(0), name="Solar per installed kW",
                        line=dict(color=SERIES[3], width=2))
        fig.update_layout(hovermode="x unified")
        show(style(fig, y="kW (mean over the month)", x="hour of day"))
        st.caption(f"Sanctioned load {hd.sanctioned_kw:g} kW. Solar from {m['pvgis_database']}.")

with tab_jobs:
    st.markdown("Three ways of deciding when a metered appliance is running were compared: "
                "**C1** a power threshold chosen by Otsu's method, **C2** k-means with two "
                "clusters, **C3** change point detection (PELT). C1 is used in the pipeline.")
    jc = csv("results/part1/job_extraction_comparison.csv")
    if need(jc, "results/part1/job_extraction_comparison.csv",
            "python experiments/part1/compare_job_extraction.py"):
        agg = jc.groupby(["appliance", "method"], as_index=False).agg(
            jobs_per_day=("jobs_per_day", "mean"), iou=("iou_with_c1", "mean"),
            ms_per_day=("runtime_s_per_day", lambda s: 1000 * s.mean()))
        fig = go.Figure()
        for i, meth in enumerate(sorted(agg.method.unique())):
            a = agg[agg.method == meth]
            fig.add_bar(x=a.appliance, y=a.iou, name=meth, marker_color=SERIES[i],
                        hovertemplate=f"{meth}<br>%{{x}}: overlap %{{y:.2f}}<extra></extra>")
        show(style(fig, y="overlap with C1 (1 = same minutes)", height=340))
        st.dataframe(agg.round(3).rename(columns={
            "appliance": "Appliance", "method": "Method", "jobs_per_day": "Runs per day",
            "iou": "Overlap with C1", "ms_per_day": "ms per day"}),
            hide_index=True, width="stretch")
        imgs = sorted((RES1 / "job_extraction_samples").glob("*.png"))
        if imgs:
            pick = st.selectbox("Example day", imgs, format_func=lambda p: p.stem.replace("_", " "))
            st.image(str(pick), width="stretch")

with tab_checks:
    t6 = csv("results/part1/t6_conservation.csv")
    ta = csv("results/part1/stage_a_timing.csv")
    rb = csv("results/part1/resampling_benchmark.csv")
    c1, c2, c3 = st.columns(3)
    if t6 is not None:
        c1.metric("Energy kept by resampling", f"{int(t6['pass'].sum())} of {len(t6)} checks pass",
                  help=f"Worst relative error {t6.rel_error.max():.1e}.")
    if ta is not None:
        c2.metric("Stage A time, all homes", f"{ta.seconds.sum():.0f} s",
                  help="Target was 300 s.")
        c3.metric("Slowest home", f"{ta.seconds.max():.1f} s")
    if rb is not None:
        st.markdown("**Resampling methods** (House9). C3, prefix sums, answers range "
                    "queries far faster than window sums (C1) or pandas (C2).")
        fig = go.Figure()
        for i, meth in enumerate(rb.method.unique()):
            r = rb[rb.method == meth]
            fig.add_bar(x=r.task, y=r.seconds, name=meth, marker_color=SERIES[i],
                        hovertemplate=f"{meth}<br>%{{x}}: %{{y:.4f}} s<extra></extra>")
        fig.update_yaxes(type="log")
        show(style(fig, y="seconds (log scale)", height=360))
    cr = csv("results/part1/cleaning_report.csv")
    if cr is not None:
        with st.expander("Cleaning report, per home"):
            st.caption("The public PRECON files are already on a complete 1 minute grid, so most "
                       "counts are zero. Gap handling is still implemented and tested.")
            st.dataframe(cr, hide_index=True, width="stretch")
