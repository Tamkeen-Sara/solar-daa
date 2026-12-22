# Solar, battery and load scheduling under the 2026 NEPRA rules

A household with solar panels, possibly a battery and some appliances it can run
at other times wants the lowest yearly electricity cost. In Pakistan a home is
billed on the cheap protected schedule only if it used at most 200 units in each
of the previous six months. The project plans such a household's year and
compares this rule with alternatives.

| Stage | Owner | What it does | Code | Notes |
|---|---|---|---|---|
| A | Tamkeen | Cleans PRECON smart meter data, finds movable appliance jobs, adds PVGIS solar | `src/stage_a/` | `README_part1.md` |
| Tariff | Tamkeen | Monthly bill under S.R.O. 279(I)/2026 | `src/common/tariff.py` | `config/tariffs.yaml` |
| B | Tamkeen | DP over the year: which months to hold under the protected limit | `src/stage_b/` | `README_part1.md` |
| C | Sana | Schedules one day's movable jobs under an import budget | `src/stage_c/` | `README_part2.md` |
| D | Mehreen | Battery dispatch by DP, monthly tables (`evaluate()`), PV and battery sizing | `src/stage_d/` | `experiments/stage_d/README.md` |

Shared data types are in `src/common/types.py`. Open questions and every
decision taken so far are in `OPEN_QUESTIONS.md`. What is done, what is left and
who takes it over: `PROJECT_STATUS.md`.

## How the stages connect

```
Stage A (real homes) -> Stage C (each day, under a budget) -> Stage D (battery, monthly tables) -> Stage B (the year)
```

`src/pipeline/stage_c_tables.py` builds the same monthly tables without a battery;
Stage D with no battery reproduces its results exactly, which serves as a check.

## Running everything

From the repository root, with Python 3.11 or newer:

1. Install: `pip install -e ".[team,test,app]"`. `pulp` is kept below version 4,
   because version 4 no longer includes the CBC solver Stage C uses.
2. Download PRECON into `data/raw/precon/` (links in `README_part1.md`).
3. Build the Stage A caches: `python experiments/part1/time_stage_a.py` (about a minute).
4. Run the tests: `python -m pytest -q` (about a minute; the tests that need
   PRECON data are marked `data`).
5. Part 1 experiments: see the table in `README_part1.md` (`results/part1/`).
6. Part 2 experiments: see the table in `README_part2.md` (`results/part2/`).
7. The whole chain on real homes:
   `python experiments/pipeline/run_pipeline.py` (about 15 minutes for 38 homes
   and two PV sizes; `--homes House9` for one home). Results go to
   `results/pipeline/`, notes in `results/pipeline/RESULTS_NOTES.md`.
8. Stage D on real homes: `python experiments/stage_d/run_real.py --pv-kw 5`
   (no battery unless all battery values are given; see
   `experiments/stage_d/README.md`). Results go to `results/stage_d/<design>/`.
9. The frontend: see "Running the app" below. Every step above can also be
   started from its Run anything page.

## Running the app

The app (`app/`) shows every result of the project and lets you run each stage
live: pick a home and see its data, compute a bill, plan a year, schedule a day,
add a battery, size a system, or start any script from the Run anything page.

### First time

From the repository root, with Python 3.11 or newer:

```
python -m venv .venv
.venv\Scripts\activate            # Windows; on Linux or macOS: source .venv/bin/activate
pip install -e ".[team,test,app]"
```

### Start it

```
streamlit run app/Home.py
```

Then open http://localhost:8501 in a browser (it usually opens by itself). Stop
it with Ctrl+C in the terminal. To use another port:
`streamlit run app/Home.py --server.port 8600`.

### What works without the data

- **Works straight after cloning:** every saved result (all tables and charts
  from `results/`), the tariff page and bill calculator, and the notes.
- **Needs the Stage A data:** the live parts (one home's data, planning one
  home's year, scheduling one day). `data/` is not in git. Download PRECON into
  `data/raw/precon/` (links in `README_part1.md`), then run
  `python experiments/part1/time_stage_a.py` once (about a minute). Planning a
  home with real Stage C tables also needs
  `python experiments/pipeline/run_pipeline.py` once (about 15 minutes).

A page that cannot find a file names it, with the command that makes it.

### Pages

The sidebar groups the pages into Overview, Stages, Results and Tools.

| Page | Shows | Try |
|---|---|---|
| Overview | What the project is, the four stages, headline numbers, findings | Links to every page |
| Data (Stage A) | All homes, monthly use against 200 units, appliance detection, checks | Pick a home and a month |
| Tariff | Rates and the jump in the bill at 200 units | Bill calculator |
| Monthly planner (Stage B) | Policy comparison, planner against greedy, speed | Plan one home's year live |
| Daily scheduler (Stage C) | All Stage C experiments, synthetic or real days (sidebar) | Schedule one real day live |
| Battery and sizing (Stage D) | Saved Stage D results per design, policies compared | Battery on one day, `evaluate()` for one home, sizing search over designs you enter |
| Full pipeline | Real homes through A, C and B without a battery (cross-check for Stage D) | Pick a home |
| Notes and open questions | Every notes file in the repository | |
| Run anything | Every experiment script, the pipeline, Stage D and the tests | Pick a task, set options, press Run; output streams live |

Battery values (size, power, efficiency, wear) have no defaults anywhere in the
app: enter the agreed values, or leave the battery off.

### If something goes wrong

- `ModuleNotFoundError: streamlit` or `plotly`: run `pip install -e ".[app]"` in
  the activated environment.
- `ModuleNotFoundError: src`: start the app from the repository root.
- A page shows an old number after a result file changed: press `C` in the app
  (clear cache) and then `R` (rerun), or restart it.
- Check that every page opens: `python -m pytest -q tests/app`.
