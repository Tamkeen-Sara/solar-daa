import shlex

import streamlit as st
from _shared import cached_homes, page, run_script, section

page("Run any part of the project", eyebrow="Tools", intro=
     "Every script in the repository can be started from here. Pick a task, set its options "
     "and press Run; the output streams below and the result pages read the new files as soon "
     "as it finishes. Long runs keep going while this page is open.")

homes = cached_homes()
HOME_HELP = "Leave empty for every home."

GROUPS = {
    "Stage A: data": {
        "Build the Stage A caches (all homes)": ("experiments/part1/time_stage_a.py", "about 1 minute", ["homes"]),
        "Check energy is kept by resampling (T6)": ("experiments/part1/check_t6_conservation.py", "under a minute", ["homes"]),
        "Benchmark the resampling methods": ("experiments/part1/bench_resampling.py", "under a minute", []),
        "Compare appliance detection methods": ("experiments/part1/compare_job_extraction.py", "about 2 minutes", ["homes"]),
    },
    "Stage B: planner and policies": {
        "Time the planner": ("experiments/part1/time_stage_b.py", "under a minute", []),
        "Policy comparison on synthetic tables": ("experiments/part1/policy_comparison.py", "under a minute", ["homes"]),
    },
    "Stage C: daily scheduling": {
        "Optimality gap against the ILP (T2)": ("experiments/part2/t2_optimality_gap.py", "1 to 2 minutes", ["data"]),
        "Runtime per day (T5)": ("experiments/part2/t5_stage_c_runtime.py", "under a minute", ["data"]),
        "Dropping methods compared": ("experiments/part2/dropping_comparison.py", "about 1 minute", ["data"]),
        "Annealing iteration budget": ("experiments/part2/sa_budget_tuning.py", "1 to 2 minutes", ["data"]),
        "Annealing cooling schedules": ("experiments/part2/sa_cooling_ablation.py", "under a minute", ["data"]),
        "Comfort weight sensitivity": ("experiments/part2/sensitivity_omega.py", "about 1 minute", ["data"]),
        "Window width sensitivity": ("experiments/part2/sensitivity_windows.py", "1 to 2 minutes", ["data"]),
        "Runtime against number of runs": ("experiments/part2/runtime_vs_n.py", "about 1 minute", []),
        "NP-hardness reduction check": ("experiments/part2/reduction_check.py", "about 30 seconds", []),
    },
    "Stage D: battery and sizing": {
        "Stage D on real homes (one design)": ("experiments/stage_d/run_real.py", "about 1 minute without a battery", ["homes", "stage_d"]),
    },
    "Whole project": {
        "Full pipeline without a battery (PV 0 and 5 kW)": ("experiments/pipeline/run_pipeline.py", "about 15 minutes", ["homes", "pipeline"]),
        "Run the tests": ("-m pytest", "about 1 minute", ["tests"]),
    },
}

a, b = st.columns([1, 2])
group = a.selectbox("Area", list(GROUPS))
task = b.selectbox("Task", list(GROUPS[group]))
script, eta, opts = GROUPS[group][task]
st.caption(f"Expected time: {eta}.")

args: list[str] = shlex.split(script)
with st.container(border=True):
    if "homes" in opts:
        pick = st.multiselect("Homes", homes, help=HOME_HELP)
        if pick:
            args += ["--homes", *pick]
    if "data" in opts:
        c1, c2, c3 = st.columns(3)
        data = c1.radio("Days", ["synthetic", "real"], horizontal=True)
        if data == "real":
            home = c2.selectbox("Real home", ["House9", "House16", "House21", "House29",
                                              "House32", "House36", "House37"])
            pv = c3.number_input("Solar (kW)", 0.0, 20.0, 5.0, step=0.5)
            args += ["--data", "real", "--home", home, "--pv-kw", f"{pv:g}"]
            st.caption("Real-day results go to results/part2/real/, synthetic ones are kept.")
    if "pipeline" in opts:
        c1, c2 = st.columns(2)
        pvs = c1.multiselect("Solar sizes (kW)", [0, 2, 3, 5, 8, 10], default=[0, 5])
        caps = c2.slider("Caps per month", 3, 25, 15)
        args += ["--pv-kw", *[str(x) for x in pvs], "--n-caps", str(caps)]
    if "stage_d" in opts:
        c1, c2 = st.columns(2)
        pv = c1.number_input("Solar (kW)", 0.0, 20.0, 5.0, step=0.5, key="d_pv")
        caps = c2.slider("Caps per month", 3, 25, 15, key="d_caps")
        args += ["--pv-kw", f"{pv:g}", "--n-caps", str(caps)]
        if st.toggle("Add a battery (enter the agreed values)"):
            c = st.columns(6)
            vals = {
                "--battery-levels": c[0].number_input("Levels", 1, 200, value=None, step=1),
                "--level-kwh": c[1].number_input("kWh per level", 0.01, 50.0, value=None),
                "--power-kw": c[2].number_input("Power kW", 0.0, 50.0, value=None),
                "--eta-charge": c[3].number_input("Charge eff.", 0.01, 1.0, value=None),
                "--eta-discharge": c[4].number_input("Discharge eff.", 0.01, 1.0, value=None),
                "--wear-rs-per-kwh": c[5].number_input("Wear Rs/kWh", 0.0, 1000.0, value=None),
            }
            if any(v is None for v in vals.values()):
                st.info("Fill in all six battery values, or switch the battery off.")
                args = []
            else:
                for k, v in vals.items():
                    args += [k, f"{v:g}"]
    if "tests" in opts:
        which = st.radio("Which tests", ["all", "tests/stage_a", "tests/stage_b", "tests/tariff",
                                         "tests/stage_c", "tests/stage_d", "tests/pipeline",
                                         "tests/app"], horizontal=True)
        args += ["-q"] + ([] if which == "all" else [which])
    extra = st.text_input("Extra arguments (optional)",
                          help="Passed to the script as typed, for example --days 50.")
    if extra.strip() and args:
        args += shlex.split(extra)

if st.button("Run", type="primary", disabled=not args):
    section("Output")
    run_script(args)
