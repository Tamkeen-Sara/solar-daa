import streamlit as st
from _shared import SERIES, csv, design_label, page, rs, section, stage_d_designs, step_card

page("Solar, battery and load scheduling under NEPRA 2026",
     "A household with rooftop solar wants the lowest yearly electricity bill. In Pakistan a "
     "home pays the cheap protected rates only if it used at most 200 units in each of the "
     "previous six months, so one heavy summer month can cost six months of protection. This "
     "project plans a household's year under that rule, with solar, a battery and appliances "
     "that can run at other times, and compares the rule with alternatives.",
     eyebrow="DAA semester project, NUST SEECS")

homes = csv("results/part1/homes_summary.csv")
designs = stage_d_designs()
pol = csv(f"results/stage_d/{designs[0]}/policy_comparison.csv") if designs else None
pipe = csv("results/pipeline/policy_comparison.csv")
syn = csv("results/part1/planner_comparison.csv")

c1, c2, c3, c4 = st.columns(4)
if homes is not None:
    c1.metric("PRECON homes", len(homes), help="41 public Lahore homes, one year of 1 minute data.")
if pipe is not None:
    ok = pipe[(pipe.status == "ok") & (pipe.policy == "current") & (pipe.start == "protected_start")]
    c2.metric("Mean yearly bill, no solar", rs(ok[ok.pv_kw == 0].annual_bill_rs.mean()),
              help="Current policy, real homes, all stages.")
if pol is not None:
    ok = pol[(pol.status == "ok") & (pol.policy == "current") & (pol.start == "protected_start")]
    c3.metric("Mean bill, Stage D", rs(ok.annual_bill_rs.mean()),
              help=f"Latest Stage D run: {design_label(designs[0])}.")
if syn is not None:
    c4.metric("Planner saving over greedy", rs(syn.dp_saving_vs_greedy_rs.mean()),
              help="Mean yearly saving of the DP over a month by month greedy rule (synthetic tables).")

section("Four stages, one pipeline",
        "Each stage feeds the next. All four are merged and run together on real homes.")
cols = st.columns(4)
cards = [
    ("Stage A, Tamkeen", SERIES[0], "Data",
     "Cleans a year of smart meter data per home, finds appliance runs that can move, adds "
     "hourly PVGIS sunlight."),
    ("Stage C, Sana", SERIES[2], "Daily scheduler",
     "Places each day's movable runs under an import budget: greedy, annealing, exact ILP."),
    ("Stage D, Mehreen", SERIES[1], "Battery and sizing",
     "Dispatches a battery each day by DP, builds monthly tables, searches PV and battery designs."),
    ("Stage B, Tamkeen", SERIES[6], "Monthly planner",
     "DP over the year with the protected slab rule: which months to hold under the limit."),
]
for col, card in zip(cols, cards):
    col.markdown(step_card(*card), unsafe_allow_html=True)
st.caption("Order of the data flow: A to C to D to B. The tariff module (Tamkeen) prices every bill.")

section("What the results say so far")
st.markdown("""
- **Solar matters most.** 5 kW of panels cuts the mean yearly bill by about 44 percent and
  doubles the protected months.
- **A one month memory helps most among the policies.** Under the six month rule a home that
  starts the year unprotected never gets protection back; with one month it does.
- **Raising the limit to 250 units** adds about one protected month, whatever the price of
  units 201 to 250.
- **The planner beats month by month greedy** when there is a real choice to make.
""")

section("Keep in mind")
st.markdown("""
- **Few movable appliances.** Only 7 of the 38 full-year homes have a metered water pump or
  washing machine, so moving load rarely changes protection in real data.
- **Battery values are not agreed yet.** Stage D runs without a battery until the team fixes
  battery size, power, efficiency, wear and price. Enter a design on the Stage D or Run anything page.
- **Comfort costs are placeholders** (`config/appliances.yaml`) until the team agrees values.
""")

section("Where to go")
a, b, c = st.columns(3)
a.page_link("pages/7_Battery_and_sizing_(Stage_D).py", label="Battery and sizing (Stage D)",
            icon=":material/battery_charging_full:")
a.page_link("pages/3_Monthly_planner_(Stage_B).py", label="Plan one home's year",
            icon=":material/calendar_month:")
b.page_link("pages/4_Daily_scheduler_(Stage_C).py", label="Schedule one day",
            icon=":material/schedule:")
b.page_link("pages/2_Tariff.py", label="Bill calculator", icon=":material/receipt_long:")
c.page_link("pages/8_Run_anything.py", label="Run any part of the project",
            icon=":material/play_circle:")
c.page_link("pages/6_Notes_and_open_questions.py", label="Notes and open questions",
            icon=":material/description:")
