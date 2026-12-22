import math

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from _shared import (
    POLICY_COLOR, POLICY_LABEL, POLICY_ORDER, SCHEDULE_COLOR, SERIES, cached_homes, csv,
    design_label, home_data, meta, need, no_data_note, page, policies, rs, section, show,
    stage_d_designs, style, tariff,
)

from src.pipeline.stage_c_tables import import_price, month_days
from src.stage_c.schedule import schedule_day
from src.stage_d.battery import BatterySpec, dispatch_day
from src.stage_d.evaluate import evaluate

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
NO_BATTERY = BatterySpec(0, 1.0, 0.0, 1.0, 1.0, 0.0)

page("Battery and sizing", eyebrow="Stage D, Mehreen", intro=
     "Stage D adds a battery after Stage C has scheduled the day: a dynamic programme over "
     "battery charge levels decides, hour by hour, when to store surplus solar and when to use "
     "it, so the day's grid cost plus battery wear is lowest. evaluate() turns this into the "
     "monthly tables the Stage B planner needs, and the sizing search picks the cheapest "
     "PV and battery design from a list once capital costs are given.")


def battery_inputs(key: str) -> BatterySpec | None:
    """Battery design from the user. No values are assumed: every field must be filled."""
    on = st.toggle("Add a battery", key=f"{key}_on")
    if not on:
        return NO_BATTERY
    st.caption("Enter the team's agreed values. No battery values are assumed by the project.")
    c = st.columns(6)
    levels = c[0].number_input("Charge levels", 1, 200, value=None, step=1, key=f"{key}_lv",
                               help="Number of steps between empty and full.")
    lkwh = c[1].number_input("kWh per level", 0.01, 50.0, value=None, key=f"{key}_lk")
    pkw = c[2].number_input("Power (kW)", 0.0, 50.0, value=None, key=f"{key}_pk")
    ec = c[3].number_input("Charge efficiency", 0.01, 1.0, value=None, key=f"{key}_ec")
    ed = c[4].number_input("Discharge efficiency", 0.01, 1.0, value=None, key=f"{key}_ed")
    wear = c[5].number_input("Wear (Rs per kWh)", 0.0, 1000.0, value=None, key=f"{key}_w")
    vals = [levels, lkwh, pkw, ec, ed, wear]
    if any(v is None for v in vals):
        st.info("Fill in all six battery values to include the battery.")
        return None
    try:
        return BatterySpec(int(levels), float(lkwh), float(pkw), float(ec), float(ed), float(wear))
    except ValueError as exc:
        st.error(str(exc))
        return None


def describe(b: BatterySpec) -> str:
    if b.levels == 0:
        return "no battery"
    return f"{b.levels * b.level_kwh:g} kWh battery at {b.power_kw:g} kW"


tab_res, tab_day, tab_eval, tab_size = st.tabs(
    ["Saved results", "Battery on one day", "Evaluate one home", "Size a system"])

with tab_res:
    designs = stage_d_designs()
    if not designs:
        need(None, "results/stage_d/<design>/policy_comparison.csv",
             "python experiments/stage_d/run_real.py --pv-kw 5")
    else:
        design = st.selectbox("Design", designs, format_func=design_label)
        pc = csv(f"results/stage_d/{design}/policy_comparison.csv")
        pl = csv(f"results/stage_d/{design}/planner_comparison.csv")
        ts = csv(f"results/stage_d/{design}/tables_summary.csv")
        ok = pc[pc.status == "ok"]
        start = st.radio("Start of year", ["protected_start", "unprotected_start"], horizontal=True,
                         format_func=lambda s: s.split("_")[0].capitalize(), key="d_start")
        s = ok[ok.start == start]
        cur = s[s.policy == "current"]
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Homes", s.home_id.nunique())
        c2.metric("Mean yearly bill, current policy", rs(cur.annual_bill_rs.mean()))
        c3.metric("Months protected, current policy", f"{cur.months_protected.mean():.1f}")
        c4.metric("Comfort and wear cost", rs(cur.comfort_cost_rs.mean()),
                  help="Stage C comfort cost plus battery wear, per year.")

        order = [p for p in POLICY_ORDER if p in set(s.policy)]
        agg = s.groupby("policy")[["annual_bill_rs", "months_protected", "subsidy_proxy_rs"]].mean().loc[order]
        cols = st.columns(3)
        for col, key, ylab in zip(cols, ["annual_bill_rs", "months_protected", "subsidy_proxy_rs"],
                                  ["mean yearly bill (Rs)", "mean months protected",
                                   "mean subsidy proxy (Rs)"]):
            fig = go.Figure(go.Bar(x=[POLICY_LABEL[p] for p in order], y=agg[key],
                                   marker_color=[POLICY_COLOR[p] for p in order],
                                   hovertemplate="%{x}: %{y:,.1f}<extra></extra>"))
            fig.update_xaxes(tickangle=-30)
            with col:
                show(style(fig, y=ylab, legend=False, height=360))

        if len(designs) > 1:
            section("Designs compared", "Mean yearly bill under the current policy, protected start.")
            rows = []
            for d in designs:
                q = csv(f"results/stage_d/{d}/policy_comparison.csv")
                q = q[(q.status == "ok") & (q.policy == "current") & (q.start == "protected_start")]
                rows.append({"design": design_label(d), "bill": q.annual_bill_rs.mean(),
                             "comfort": q.comfort_cost_rs.mean()})
            r = pd.DataFrame(rows)
            fig = go.Figure(go.Bar(x=r.design, y=r.bill, marker_color=SERIES[0],
                                   hovertemplate="%{x}: Rs%{y:,.0f}<extra></extra>"))
            show(style(fig, y="mean yearly bill (Rs)", legend=False, height=320))

        if ts is not None:
            with st.expander("Monthly tables per home"):
                st.dataframe(ts, hide_index=True, width="stretch")
        if pl is not None:
            won = pl[pl.dp_saving_vs_greedy_rs > 1e-6]
            st.caption(f"Planner strictly cheaper than greedy in {won.home_id.nunique()} of "
                       f"{pl.home_id.nunique()} homes under this design.")

homes = cached_homes()

with tab_day:
    if not homes:
        no_data_note()
    else:
        a, b = st.columns([1, 1])
        home = a.selectbox("Home", homes, index=homes.index("House9") if "House9" in homes else 0,
                           key="day_home")
        pv = b.slider("Solar (kW installed)", 0.0, 10.0, 5.0, step=0.5, key="day_pv")
        hd = home_data(home)
        dates = [str(d) for d in hd.dates]
        date = st.select_slider("Day", options=dates, value=dates[len(dates) // 2], key="day_date")
        battery = battery_inputs("day")
        d = dates.index(date)
        t = tariff()
        solar = hd.solar_per_kw[d] * pv
        T = hd.fixed_load.shape[1]
        md = next(m for m in month_days(hd) if d in m.days)
        demand = md.scale * float(hd.fixed_load[md.days].sum() * hd.slot_hours + sum(
            j.power_kw * j.duration * hd.slot_hours for i in md.days for j in hd.jobs[i]))
        price = np.full(T, import_price(demand, t))
        sched = schedule_day(hd.jobs[d], hd.fixed_load[d], solar, price, t.buyback_rs_per_kwh,
                             hd.sanctioned_kw, math.inf, slot_hours=hd.slot_hours)
        net = sched.load_kw - solar
        base = dispatch_day(net, price, t.buyback_rs_per_kwh, NO_BATTERY, hd.slot_hours)
        if battery is not None:
            disp = dispatch_day(net, price, t.buyback_rs_per_kwh, battery, hd.slot_hours)
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Grid imports", f"{disp.imports_kwh:.1f} kWh",
                      f"{disp.imports_kwh - base.imports_kwh:+.1f} kWh vs no battery"
                      if battery.levels else None, delta_color="inverse")
            c2.metric("Exported", f"{disp.exports_kwh:.1f} kWh")
            c3.metric("Energy cost", rs(disp.energy_cost_rs),
                      f"{disp.energy_cost_rs - base.energy_cost_rs:+,.0f} Rs" if battery.levels else None,
                      delta_color="inverse")
            c4.metric("Battery wear", rs(disp.wear_cost_rs))
            h = np.arange(T) * hd.slot_hours
            fig = go.Figure()
            fig.add_scatter(x=h, y=solar, name="Solar", fill="tozeroy",
                            line=dict(color=SERIES[3], width=2), fillcolor="rgba(242,166,0,0.15)")
            fig.add_scatter(x=h, y=sched.load_kw, name="Household load", line=dict(color=SERIES[0], width=2))
            fig.add_scatter(x=h, y=base.import_kw, name="Grid import, no battery",
                            line=dict(color=SERIES[1], width=2, dash="dot"))
            fig.add_scatter(x=h, y=disp.import_kw, name=f"Grid import, {describe(battery)}",
                            line=dict(color=SERIES[2], width=2))
            fig.update_layout(hovermode="x unified")
            show(style(fig, y="kW", x="hour of day", height=400))
            if battery.levels:
                soc = disp.soc_levels * battery.level_kwh
                fig = go.Figure(go.Scatter(x=np.arange(T + 1) * hd.slot_hours, y=soc, mode="lines",
                                           line=dict(color=SERIES[6], width=2, shape="hv"),
                                           fill="tozeroy", fillcolor="rgba(106,76,226,0.12)",
                                           name="Stored energy",
                                           hovertemplate="%{x}:00, %{y:.1f} kWh stored<extra></extra>"))
                show(style(fig, y="kWh stored", x="hour of day", height=260, legend=False))
            st.caption(f"Flat import price Rs{price[0]:.2f} (the month's slab), export "
                       f"Rs{t.buyback_rs_per_kwh:g}. The battery starts empty, ends at least as "
                       "full, and never discharges into exports.")


@st.cache_data(show_spinner=False)
def run_evaluate(home: str, pv: float, batt: tuple, pol_name: str, s1: int, n_caps: int):
    pol = {p.name: p for p in policies()}[pol_name]
    r = evaluate(home_data(home), pv, BatterySpec(*batt), tariff(), pol, s1=s1, n_caps=n_caps)
    return r.plan


def plan_chart(plan, months: list[int], L: float) -> None:
    fig = go.Figure()
    for flag, name in ((True, "protected"), (False, "standard")):
        idx = [n for n, p in enumerate(plan.plan.protected) if p == flag]
        fig.add_bar(x=[MONTHS[months[n] - 1] for n in idx], y=[plan.imports[n] for n in idx],
                    name=f"Imports, billed {name}", marker_color=SCHEDULE_COLOR[name],
                    customdata=[[plan.bills[n], plan.gamma[n]] for n in idx],
                    hovertemplate="%{x}: %{y:,.0f} units<br>bill Rs%{customdata[0]:,.0f}, "
                                  "comfort and wear Rs%{customdata[1]:,.0f}<extra></extra>")
    if math.isfinite(L) and L > 0:
        fig.add_hline(y=L, line_dash="dash", line_color=SERIES[7],
                      annotation_text=f"limit {L:g} units", annotation_position="top left")
    fig.update_xaxes(categoryorder="array", categoryarray=[MONTHS[m - 1] for m in months])
    show(style(fig, y="units imported", height=380))


with tab_eval:
    full = [h for h in homes if len(meta(h)["monthly_kwh"]) >= 12]
    if not full:
        no_data_note()
    else:
        a, b, c, d = st.columns(4)
        home = a.selectbox("Home", full, index=full.index("House9") if "House9" in full else 0,
                           key="ev_home")
        pv = b.slider("Solar (kW)", 0.0, 10.0, 5.0, step=0.5, key="ev_pv")
        pol_name = c.selectbox("Policy", POLICY_ORDER, format_func=POLICY_LABEL.get, key="ev_pol")
        start = d.radio("Start of year", ["Protected", "Unprotected"], horizontal=True, key="ev_start")
        n_caps = st.slider("Caps tried per month", 3, 20, 8,
                           help="More caps give a finer plan and take longer.")
        battery = battery_inputs("ev")
        pol = {p.name: p for p in policies()}[pol_name]
        s1 = pol.k if start == "Protected" else 0
        if battery is not None and st.button("Run evaluate()", type="primary"):
            st.session_state["ev_args"] = (home, pv, tuple(vars(battery).values()), pol_name, s1, n_caps)
        args = st.session_state.get("ev_args")
        if args:
            with st.spinner("Scheduling every day under every cap, then planning the year..."):
                plan = run_evaluate(*args)
                base = run_evaluate(args[0], args[1], tuple(vars(NO_BATTERY).values()), *args[3:])
            bdesc = describe(BatterySpec(*args[2]))
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Yearly cost", rs(plan.plan.annual_cost),
                      f"{rs(plan.plan.annual_cost - base.plan.annual_cost)} vs no battery"
                      if args[2][0] else None, delta_color="inverse")
            c2.metric("Bills", rs(plan.total_bill))
            c3.metric("Comfort and wear", rs(plan.comfort_cost))
            c4.metric("Months protected", f"{plan.months_protected} of 12")
            st.caption(f"{args[0]}, PV {args[1]:g} kW, {bdesc}, {POLICY_LABEL[args[3]]}.")
            plan_chart(plan, list(range(1, 13)), {p.name: p for p in policies()}[args[3]].L)


with tab_size:
    st.markdown("List the candidate designs with their **total installed cost**, then run the "
                "search. Each design is evaluated for the chosen home and policy, and ranked by "
                "capital cost spread over the lifetime plus the planned yearly cost. Fill in "
                "every value; none are assumed.")
    full = [h for h in homes if len(meta(h)["monthly_kwh"]) >= 12]
    if not full:
        no_data_note()
    else:
        empty = pd.DataFrame([{"name": "", "pv_kw": None, "battery_levels": 0, "level_kwh": None,
                               "power_kw": None, "eta_charge": None, "eta_discharge": None,
                               "wear_rs_per_kwh": None, "capex_rs": None}])
        cand = st.data_editor(empty, num_rows="dynamic", width="stretch", key="cands",
                              column_config={
                                  "battery_levels": st.column_config.NumberColumn("battery levels", min_value=0, step=1),
                                  "capex_rs": st.column_config.NumberColumn("installed cost (Rs)", min_value=0),
                              })
        a, b, c, d = st.columns(4)
        home = a.selectbox("Home", full, index=full.index("House9") if "House9" in full else 0,
                           key="sz_home")
        pol_name = b.selectbox("Policy", POLICY_ORDER, format_func=POLICY_LABEL.get, key="sz_pol")
        life = c.number_input("Lifetime (years)", 1.0, 40.0, value=None, key="sz_life")
        n_caps = d.slider("Caps per month", 3, 20, 6, key="sz_caps")
        if st.button("Run the sizing search", type="primary"):
            problems, specs = [], []
            for i, r in cand.iterrows():
                if r.isna().all() or (pd.isna(r.pv_kw) and pd.isna(r.capex_rs)):
                    continue
                need_cols = ["pv_kw", "capex_rs"] + (
                    ["level_kwh", "power_kw", "eta_charge", "eta_discharge", "wear_rs_per_kwh"]
                    if (r.battery_levels or 0) > 0 else [])
                miss = [c_ for c_ in need_cols if pd.isna(r[c_])]
                if miss:
                    problems.append(f"Row {i + 1}: fill {', '.join(miss)}.")
                    continue
                batt = NO_BATTERY if not r.battery_levels else BatterySpec(
                    int(r.battery_levels), float(r.level_kwh), float(r.power_kw),
                    float(r.eta_charge), float(r.eta_discharge), float(r.wear_rs_per_kwh))
                specs.append((r["name"] or f"design {i + 1}", float(r.pv_kw), batt, float(r.capex_rs)))
            if life is None:
                problems.append("Fill in the lifetime.")
            if not specs:
                problems.append("Add at least one complete design.")
            if problems:
                for p_ in problems:
                    st.warning(p_)
            else:
                pol = {p.name: p for p in policies()}[pol_name]
                rows = []
                bar = st.progress(0.0)
                for k, (name, pv, batt, capex) in enumerate(specs):
                    plan = run_evaluate(home, pv, tuple(vars(batt).values()), pol_name, pol.k, n_caps)
                    rows.append({"Design": name, "PV kW": pv, "Battery": describe(batt),
                                 "Capital per year (Rs)": capex / life,
                                 "Planned yearly cost (Rs)": plan.plan.annual_cost,
                                 "Total per year (Rs)": capex / life + plan.plan.annual_cost,
                                 "Months protected": plan.months_protected})
                    bar.progress((k + 1) / len(specs))
                res = pd.DataFrame(rows).sort_values("Total per year (Rs)")
                best = res.iloc[0]
                st.success(f"Cheapest: **{best.Design}** at {rs(best['Total per year (Rs)'])} a year.")
                fig = go.Figure()
                fig.add_bar(x=res.Design, y=res["Capital per year (Rs)"], name="capital per year",
                            marker_color=SERIES[1])
                fig.add_bar(x=res.Design, y=res["Planned yearly cost (Rs)"], name="bills, comfort and wear",
                            marker_color=SERIES[0])
                fig.update_layout(barmode="stack")
                show(style(fig, y="Rs per year", height=360))
                st.dataframe(res.round(0), hide_index=True, width="stretch")
