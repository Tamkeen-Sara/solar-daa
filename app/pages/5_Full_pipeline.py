import plotly.graph_objects as go
import streamlit as st
from _shared import POLICY_LABEL, POLICY_ORDER, SERIES, csv, need, page, rs, show, style

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
HOW = "python experiments/pipeline/run_pipeline.py"

page("Full pipeline without a battery", eyebrow="Stages A, C and B on real homes", intro=
     "Every real day of each full-year home is scheduled by Stage C under a range of monthly "
     "import caps; the days are summed into monthly tables, and the Stage B planner plans the "
     "year under each policy, at 0 and 5 kW of solar and without a battery. It was built "
     "before Stage D and now serves as a cross-check: Stage D with no battery gives exactly "
     "these numbers. Battery designs are on the Stage D page.")

pc = csv("results/pipeline/policy_comparison.csv")
pl = csv("results/pipeline/planner_comparison.csv")
ts = csv("results/pipeline/tables_summary.csv")
if not need(pc, "results/pipeline/policy_comparison.csv", HOW):
    st.stop()

ok = pc[pc.status == "ok"]
pvs = sorted(ok.pv_kw.unique())
PV_COLOR = {pv: SERIES[i] for i, pv in enumerate(pvs)}

start = st.radio("Start of year", ["protected_start", "unprotected_start"], horizontal=True,
                 format_func=lambda s: s.split("_")[0].capitalize())
s = ok[ok.start == start]
order = [p for p in POLICY_ORDER if p in set(s.policy)]

c1, c2, c3 = st.columns(3)
cur = s[s.policy == "current"].groupby("pv_kw").annual_bill_rs.mean()
if len(pvs) > 1:
    c1.metric(f"Mean yearly bill, PV {pvs[0]:g} kW", rs(cur[pvs[0]]))
    c2.metric(f"Mean yearly bill, PV {pvs[-1]:g} kW", rs(cur[pvs[-1]]),
              f"{(cur[pvs[-1]] - cur[pvs[0]]) / cur[pvs[0]]:.0%}", delta_color="inverse")
c3.metric("Homes", s.home_id.nunique(), help="Full-year PRECON homes.")

for key, ylab in (("annual_bill_rs", "mean yearly bill (Rs)"),
                  ("months_protected", "mean months protected"),
                  ("subsidy_proxy_rs", "mean subsidy proxy (Rs)")):
    fig = go.Figure()
    for pv in pvs:
        a = s[s.pv_kw == pv].groupby("policy")[key].mean().reindex(order)
        fig.add_bar(x=[POLICY_LABEL[p] for p in order], y=a, name=f"PV {pv:g} kW",
                    marker_color=PV_COLOR[pv], hovertemplate="%{x}: %{y:,.1f}<extra></extra>")
    show(style(fig, y=ylab, height=340))

st.subheader("One home")
opts = sorted(s.home_id.unique(), key=lambda h: int(h[5:]))
home = st.selectbox("Home", opts, index=opts.index("House9") if "House9" in opts else 0)
c1, c2 = st.columns([1, 1])
with c1:
    if ts is not None:
        t = ts[ts.home_id == home]
        fig = go.Figure()
        for pv in pvs:
            q = t[t.pv_kw == pv].sort_values("month")
            fig.add_scatter(x=[MONTHS[m - 1] for m in q.month], y=q.imports_uncapped_kwh,
                            name=f"imports, PV {pv:g} kW", mode="lines+markers",
                            line=dict(color=PV_COLOR[pv], width=2), marker=dict(size=8))
        fig.add_hline(y=200, line_dash="dash", line_color=SERIES[7],
                      annotation_text="200 units", annotation_position="top left")
        fig.update_layout(hovermode="x unified")
        show(style(fig, y="units imported with no cap", height=360))
with c2:
    h = s[s.home_id == home].pivot_table(index="policy", columns="pv_kw",
                                         values="annual_bill_rs").reindex(order)
    h.index = [POLICY_LABEL[p] for p in h.index]
    h.columns = [f"PV {c:g} kW bill (Rs)" for c in h.columns]
    st.dataframe(h.round(0), width="stretch")
    if pl is not None:
        q = pl[(pl.home_id == home)]
        st.caption("Planner saving over greedy: " + ", ".join(
            f"PV {r.pv_kw:g}, {'protected' if r.s1 else 'unprotected'} start {rs(r.dp_saving_vs_greedy_rs)}"
            for r in q.itertuples()))

if pl is not None:
    st.subheader("Planner against greedy")
    won = pl[pl.dp_saving_vs_greedy_rs > 1e-6]
    st.markdown(f"The planner is strictly cheaper in {won.home_id.nunique()} home(s): "
                + ", ".join(f"{r.home_id} (PV {r.pv_kw:g}, {rs(r.dp_saving_vs_greedy_rs)})"
                            for r in won.drop_duplicates(["home_id", "pv_kw"]).itertuples())
                + ". Elsewhere there is no cap choice to make, because the home has no movable "
                  "appliances or cutting cannot reach the limit.")

with st.expander("Why the bills here are higher than on the Monthly planner page"):
    st.markdown("The synthetic tables on the Monthly planner page let every home cut up to 60 "
                "percent of its use for a small comfort cost. Real homes can only move or drop "
                "metered water pump and washing machine runs, and 31 of 38 homes have none, so "
                "most months cannot be brought under 200 units.")
