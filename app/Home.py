"""Overview page. Run the app with: streamlit run app/Home.py"""

import streamlit as st
from _shared import csv, page, rs

page("Solar, battery and load scheduling under NEPRA 2026",
     "A household with rooftop solar wants the lowest yearly electricity bill. In Pakistan a "
     "home pays the cheap protected rates only if it used at most 200 units in each of the "
     "previous six months, so one heavy summer month can cost six months of protection. This "
     "project plans a household's year under that rule and compares the rule with alternatives.")

pol = csv("results/pipeline/policy_comparison.csv")
syn = csv("results/part1/planner_comparison.csv")
homes = csv("results/part1/homes_summary.csv")

st.subheader("Headline numbers")
c1, c2, c3, c4 = st.columns(4)
if homes is not None:
    c1.metric("PRECON homes processed", len(homes),
              help="41 public Lahore homes, one year of 1 minute readings each.")
if pol is not None:
    ok = pol[(pol.status == "ok") & (pol.policy == "current") & (pol.start == "protected_start")]
    b0 = ok[ok.pv_kw == 0].annual_bill_rs.mean()
    b5 = ok[ok.pv_kw == 5].annual_bill_rs.mean()
    c2.metric("Mean yearly bill, no solar", rs(b0), help="Current policy, real homes, Stage A to C to B.")
    c3.metric("Mean yearly bill, 5 kW solar", rs(b5), f"{(b5 - b0) / b0:.0%}", delta_color="inverse")
if syn is not None:
    c4.metric("Planner saving over greedy", rs(syn.dp_saving_vs_greedy_rs.mean()),
              help="Mean yearly saving of the DP over a month by month greedy rule, synthetic tables.")

st.subheader("How the project is split")
st.markdown("""
| Stage | Owner | What it does | Status |
|---|---|---|---|
| **A. Data** | Tamkeen | Cleans one year of smart meter data per home, finds appliance runs that can be moved (water pump, washing machine), adds hourly sunlight from PVGIS | Done |
| **Tariff** | Tamkeen | Monthly bill under S.R.O. 279(I)/2026, protected and standard schedules | Done |
| **B. Monthly planner** | Tamkeen | Dynamic programme over the year: which months are worth holding under 200 units | Done |
| **C. Daily scheduler** | Sana | Places a day's movable appliances under an import budget (greedy, annealing, exact ILP) | Done, merged |
| **D. Sizing and evaluation** | Mehreen | Sizes solar and battery, builds the monthly tables | Not merged yet |
""")

st.subheader("How the stages connect")
st.code("Stage A (real homes) -> Stage C (each day, under a budget) -> monthly tables -> Stage B (the year)",
        language=None)
st.markdown(
    "Until Stage D exists, a stand-in builds the monthly tables straight from Stage C, with a "
    "solar size chosen by hand (0 or 5 kW) and no battery. Pages on the left show each part.")

st.subheader("What to keep in mind")
st.markdown("""
- **Few movable appliances.** Only 7 of the 38 full-year homes have a metered water pump or
  washing machine. In the rest there is nothing to schedule, so savings come from solar and
  from the policy, not from moving load.
- **Placeholder comfort costs.** The rupee cost of moving or dropping an appliance is a guess
  (`config/appliances.yaml`) until the team agrees values.
- **No battery yet.** Batteries come with Stage D.
- **Two prices for units 201 to 250.** NEPRA has not set one, so the 250 unit policy is run
  with a cheap and an expensive band.
""")

st.caption("Pages: Data (Stage A), Tariff, Monthly planner (Stage B), Daily scheduler (Stage C), "
           "Full pipeline, Notes and open questions.")
