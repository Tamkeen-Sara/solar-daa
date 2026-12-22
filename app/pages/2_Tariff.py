import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from _shared import SCHEDULE_COLOR, SERIES, page, policies, rs, show, style, tariff

from src.common.tariff import bill, energy_charge, fixed_charge
from src.stage_b.policy import tariff_for

page("Tariff and bill calculator", eyebrow="Tariff, Tamkeen", intro=
     "Domestic bills under S.R.O. 279(I)/2026 (12 February 2026). Protected homes pay each slab "
     "at its own rate. Everyone else pays every unit at the rate of the slab the month lands "
     "in, so crossing a slab boundary raises the price of all units. Taxes and fuel "
     "adjustments are left out.")

t = tariff()
pols = {p.name: p for p in policies()}

c1, c2 = st.columns(2)


def slab_table(sched) -> pd.DataFrame:
    rows, lo = [], 0
    for s in sched.slabs:
        hi = "and above" if np.isinf(s.upper) else f"{s.upper:g}"
        rows.append({"Units": f"{lo + 1:g} to {hi}" if not np.isinf(s.upper) else f"{lo + 1:g} and above",
                     "Rs per unit": s.value})
        lo = s.upper
    return pd.DataFrame(rows)


def fixed_table(sched) -> pd.DataFrame:
    rows, lo = [], 0
    for s in sched.fixed_charge:
        rows.append({"Units": f"{lo + 1:g} to {s.upper:g}" if not np.isinf(s.upper) else f"{lo + 1:g} and above",
                     "Rs per kW per month": s.value})
        lo = s.upper
    return pd.DataFrame(rows)


with c1:
    st.subheader("Protected (each slab at its own rate)")
    st.dataframe(slab_table(t.protected), hide_index=True, width="stretch")
    st.dataframe(fixed_table(t.protected), hide_index=True, width="stretch")
with c2:
    st.subheader("Standard (all units at the landing slab's rate)")
    st.dataframe(slab_table(t.standard), hide_index=True, width="stretch")
    st.dataframe(fixed_table(t.standard), hide_index=True, width="stretch")
st.caption(f"Solar export price: Rs{t.buyback_rs_per_kwh:g} per unit (net billing, February 2026).")

st.subheader("Bill calculator")
a, b, c, d = st.columns(4)
units = a.number_input("Units imported this month", 0, 2000, 180, step=10)
kw = b.number_input("Sanctioned load (kW)", 1.0, 20.0, 5.0, step=1.0)
exports = c.number_input("Units exported (solar)", 0, 2000, 0, step=10)
band = d.selectbox("Units 201 to 250", ["Not protected (today)", "Cheap band (Rs13.01)",
                                        "Expensive band (Rs33.10)"])
tt = {"Not protected (today)": t,
      "Cheap band (Rs13.01)": tariff_for(pols["raised_250_low"], t),
      "Expensive band (Rs33.10)": tariff_for(pols["raised_250_high"], t)}[band]

cols = st.columns(2)
for col, prot in zip(cols, (True, False)):
    name = "Protected" if prot else "Standard"
    with col:
        if prot and units > tt.protected.max_units:
            st.metric(f"{name} bill", "not allowed",
                      help=f"The protected schedule stops at {tt.protected.max_units:g} units.")
            continue
        e = energy_charge(units, prot, tt)
        f = fixed_charge(units, prot, kw, tt)
        cr = exports * tt.buyback_rs_per_kwh
        st.metric(f"{name} bill", rs(bill(units, prot, exports, kw, tt)))
        st.caption(f"Energy {rs(e)} + fixed {rs(f)} - export credit {rs(cr)}")

u = np.arange(0, 401, 1)
fig = go.Figure()
pu = u[u <= tt.protected.max_units]
fig.add_scatter(x=pu, y=[bill(x, True, 0, kw, tt) for x in pu], name="Protected",
                line=dict(color=SCHEDULE_COLOR["protected"], width=2),
                hovertemplate="%{x} units: Rs%{y:,.0f}<extra>Protected</extra>")
fig.add_scatter(x=u, y=[bill(x, False, 0, kw, tt) for x in u], name="Standard",
                line=dict(color=SCHEDULE_COLOR["standard"], width=2, shape="linear"),
                hovertemplate="%{x} units: Rs%{y:,.0f}<extra>Standard</extra>")
fig.add_vline(x=200, line_dash="dash", line_color=SERIES[7])
fig.update_layout(hovermode="x unified")
show(style(fig, y="monthly bill (Rs)", x="units imported in the month", height=420))
st.caption(f"Bills for a {kw:g} kW home without exports. At 200 units the protected bill is "
           f"{rs(bill(200, True, 0, kw, t))}; the same 200 units cost "
           f"{rs(bill(200, False, 0, kw, t))} on the standard schedule, and 201 units cost "
           f"{rs(bill(201, False, 0, kw, t))}.")
