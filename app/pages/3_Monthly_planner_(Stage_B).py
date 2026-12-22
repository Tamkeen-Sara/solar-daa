import math

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from _shared import (
    POLICY_COLOR, POLICY_LABEL, POLICY_ORDER, SCHEDULE_COLOR, SERIES, cached_homes, csv, meta,
    need, no_data_note, page, policies, provisional_tables, rs, show, style, tariff,
)

from src.stage_b.planner import dp_plan, greedy_plan
from src.stage_b.policy import tariff_for
from src.stage_b.synthetic import synthetic_tables

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

page("Monthly planner", eyebrow="Stage B, Tamkeen", intro=
     "For each month the planner picks a cap on grid imports. Lower caps cost comfort (moved or "
     "dropped appliances); staying at or under the policy limit keeps the home protected, and "
     "under the six month rule one bad month loses protection for six months. A dynamic "
     "programme over (month, months of clean record) finds the cheapest year exactly.")

tab_plan, tab_pol, tab_cmp, tab_speed = st.tabs(
    ["Plan one home", "Policy comparison", "Planner vs greedy", "Speed"])

with tab_plan:
    homes = [h for h in cached_homes() if len(meta(h)["monthly_kwh"]) >= 12]
    if not homes:
        no_data_note()
    else:
        a, b, c, d = st.columns(4)
        home = a.selectbox("Home", homes, index=homes.index("House9") if "House9" in homes else 0)
        sources = ["Synthetic tables (no solar)"]
        for pv in (0, 5):
            if provisional_tables(home, pv) is not None:
                sources.append(f"Real days via Stage C, PV {pv} kW")
        src_name = b.selectbox("Monthly tables", sources, index=len(sources) - 1)
        pol_name = c.selectbox("Policy", POLICY_ORDER, format_func=POLICY_LABEL.get)
        start = d.radio("Start of year", ["Protected", "Unprotected"], horizontal=True)
        pol = {p.name: p for p in policies()}[pol_name]
        t = tariff_for(pol, tariff())
        if src_name.startswith("Synthetic"):
            cost30 = st.slider("Synthetic comfort cost of a 30 percent cut (Rs a month)",
                               500, 10000, 3000, step=500)
            mk = {int(k): v for k, v in meta(home)["monthly_kwh"].items()}
            g, e, i = synthetic_tables(mk, float(cost30))
        else:
            pv = int(src_name.split("PV ")[1].split(" ")[0])
            g, e, i = provisional_tables(home, pv)
        kw = float(meta(home)["sanctioned_kw"])
        s1 = pol.k if start == "Protected" else 0
        try:
            dp = dp_plan(g, e, i, t, pol.L, pol.k, s1, kw)
            gr = greedy_plan(g, e, i, t, pol.L, pol.k, s1, kw)
        except ValueError as exc:
            st.error(str(exc))
            st.stop()

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Yearly cost, planner", rs(dp.plan.annual_cost), help="Bills plus comfort cost.")
        extra = gr.plan.annual_cost - dp.plan.annual_cost
        m2.metric("Yearly cost, greedy", rs(gr.plan.annual_cost),
                  f"{rs(extra)} more than the planner" if extra >= 1 else None, delta_color="off",
                  help="Greedy picks each month's cheapest option without looking ahead.")
        m3.metric("Months protected", f"{dp.months_protected} of 12")
        m4.metric("Of which comfort cost", rs(dp.comfort_cost),
                  help=f"Electricity bills {rs(dp.total_bill)}.")

        months = sorted(g)
        top = [i[m][max(k for k in g[m] if math.isfinite(g[m][k]))] for m in months]
        prot = dp.plan.protected
        fig = go.Figure()
        for flag, name in ((True, "protected"), (False, "standard")):
            idx = [n for n, p in enumerate(prot) if p == flag]
            fig.add_bar(x=[MONTHS[months[n] - 1] for n in idx], y=[dp.imports[n] for n in idx],
                        name=f"Imports, billed {name}", marker_color=SCHEDULE_COLOR[name],
                        customdata=[[dp.plan.caps[n], dp.bills[n], dp.gamma[n]] for n in idx],
                        hovertemplate="%{x}: %{y:,.0f} units, cap %{customdata[0]}<br>"
                                      "bill Rs%{customdata[1]:,.0f}, comfort Rs%{customdata[2]:,.0f}"
                                      "<extra></extra>")
        fig.add_scatter(x=[MONTHS[m - 1] for m in months], y=top, name="Imports with no cap",
                        mode="lines+markers", line=dict(color=SERIES[0], width=2),
                        marker=dict(size=8))
        if math.isfinite(pol.L) and pol.L > 0:
            fig.add_hline(y=pol.L, line_dash="dash", line_color=SERIES[7],
                          annotation_text=f"limit {pol.L:g} units", annotation_position="top left")
        fig.update_xaxes(categoryorder="array", categoryarray=[MONTHS[m - 1] for m in months])
        show(style(fig, y="units imported", height=420))

        rows = pd.DataFrame({
            "Month": [MONTHS[m - 1] for m in months], "Cap": dp.plan.caps,
            "Imports": [round(x) for x in dp.imports], "Exports": [round(x) for x in dp.exports],
            "Clean months before": dp.plan.status, "Protected": prot,
            "Bill (Rs)": [round(x) for x in dp.bills], "Comfort (Rs)": [round(x) for x in dp.gamma],
            "Greedy protected": gr.plan.protected})
        st.dataframe(rows, hide_index=True, width="stretch")

with tab_pol:
    pc = csv("results/part1/policy_comparison.csv")
    st.markdown("Synthetic tables: each month's demand can be cut by up to 60 percent at a "
                "made-up comfort cost, no solar. For real homes with solar see **Full pipeline**.")
    if need(pc, "results/part1/policy_comparison.csv", "python experiments/part1/policy_comparison.py"):
        ok = pc[pc.status == "ok"]
        start = st.radio("Start of year", ["protected_start", "unprotected_start"], horizontal=True,
                         format_func=lambda s: s.split("_")[0].capitalize(), key="pstart")
        s = ok[ok.start == start]
        order = [p for p in POLICY_ORDER if p in set(s.policy)]
        agg = s.groupby("policy")[["annual_bill_rs", "months_protected", "subsidy_proxy_rs"]].mean().loc[order]
        c1, c2 = st.columns(2)
        for col, key, ylab in ((c1, "annual_bill_rs", "mean yearly bill (Rs)"),
                               (c2, "months_protected", "mean months protected")):
            fig = go.Figure(go.Bar(x=[POLICY_LABEL[p] for p in order], y=agg[key],
                                   marker_color=[POLICY_COLOR[p] for p in order],
                                   hovertemplate="%{x}: %{y:,.1f}<extra></extra>"))
            with col:
                show(style(fig, y=ylab, legend=False, height=360))
        st.dataframe(agg.rename(index=POLICY_LABEL).round(1).rename(columns={
            "annual_bill_rs": "Mean bill (Rs)", "months_protected": "Months protected",
            "subsidy_proxy_rs": "Subsidy proxy (Rs)"}), width="stretch")
        st.caption("Subsidy proxy: what the protected months would have cost on the standard "
                   "schedule, minus what they cost protected.")

with tab_cmp:
    pl = csv("results/part1/planner_comparison.csv")
    if need(pl, "results/part1/planner_comparison.csv", "python experiments/part1/policy_comparison.py"):
        st.markdown("The planner looks at the whole year; greedy picks the cheapest cap each "
                    "month on its own; the fixed rule always stays under the limit.")
        c1, c2, c3 = st.columns(3)
        c1.metric("Mean saving over greedy", rs(pl.dp_saving_vs_greedy_rs.mean()))
        c2.metric("Homes where the planner is cheaper",
                  f"{int((pl.dp_saving_vs_greedy_rs > 1e-6).sum())} of {len(pl)}",
                  help="Each home counted once per start state.")
        c3.metric("Fixed rule feasible", f"{int(pl.fixed_feasible.sum())} of {len(pl)}")
        p = pl.sort_values("dp_saving_vs_greedy_rs")
        fig = go.Figure()
        for i, s1 in enumerate(sorted(p.s1.unique())):
            q = p[p.s1 == s1]
            fig.add_bar(x=q.home_id, y=q.dp_saving_vs_greedy_rs, marker_color=SERIES[i],
                        name="protected start" if s1 else "unprotected start",
                        hovertemplate="%{x}: Rs%{y:,.0f}<extra></extra>")
        show(style(fig, y="yearly saving over greedy (Rs)", height=380))

with tab_speed:
    sb = csv("results/part1/stage_b_timing.csv")
    if need(sb, "results/part1/stage_b_timing.csv", "python experiments/part1/time_stage_b.py"):
        fig = go.Figure()
        for i, k in enumerate(sorted(sb.k.unique(), reverse=True)):
            q = sb[sb.k == k].sort_values("caps_per_month")
            fig.add_scatter(x=q.caps_per_month, y=q.median_ms, mode="lines+markers",
                            name=f"memory {k} month{'s' if k > 1 else ''} (median)",
                            line=dict(color=SERIES[i], width=2), marker=dict(size=8),
                            customdata=q.max_ms,
                            hovertemplate="%{x} caps: median %{y:.1f} ms, slowest %{customdata:.1f} ms")
        fig.add_hline(y=100, line_dash="dash", line_color=SERIES[7],
                      annotation_text="100 ms target", annotation_position="top left")
        fig.update_layout(hovermode="x unified")
        show(style(fig, y="ms per yearly plan", x="cap options per month"))
