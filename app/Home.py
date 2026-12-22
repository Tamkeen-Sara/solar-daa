"""Entry point of the app. Run it with: streamlit run app/Home.py"""

import streamlit as st

st.set_page_config(page_title="Solar DAA", page_icon=":material/solar_power:", layout="wide")

from _shared import inject_css  # noqa: E402

inject_css()

pages = {
    "Overview": [
        st.Page("pages/0_Overview.py", title="Overview", icon=":material/home:", default=True),
    ],
    "Stages": [
        st.Page("pages/1_Data_(Stage_A).py", title="Data (Stage A)", icon=":material/database:"),
        st.Page("pages/2_Tariff.py", title="Tariff", icon=":material/receipt_long:"),
        st.Page("pages/3_Monthly_planner_(Stage_B).py", title="Monthly planner (Stage B)",
                icon=":material/calendar_month:"),
        st.Page("pages/4_Daily_scheduler_(Stage_C).py", title="Daily scheduler (Stage C)",
                icon=":material/schedule:"),
        st.Page("pages/7_Battery_and_sizing_(Stage_D).py", title="Battery and sizing (Stage D)",
                icon=":material/battery_charging_full:"),
    ],
    "Results": [
        st.Page("pages/5_Full_pipeline.py", title="Full pipeline", icon=":material/account_tree:"),
        st.Page("pages/6_Notes_and_open_questions.py", title="Notes and open questions",
                icon=":material/description:"),
    ],
    "Tools": [
        st.Page("pages/8_Run_anything.py", title="Run anything", icon=":material/play_circle:"),
    ],
}

with st.sidebar:
    st.markdown("### Solar DAA")
    st.caption("Solar, battery and load scheduling under Pakistan's 2026 NEPRA rules. "
               "DAA semester project, NUST SEECS.")

st.navigation(pages, position="sidebar").run()
