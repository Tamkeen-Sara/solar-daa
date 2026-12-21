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
| D | Mehreen | Sizes PV and battery and builds the monthly tables (`evaluate()`) | not merged yet | |

Shared data types are in `src/common/types.py`. Open questions and every
decision taken so far are in `OPEN_QUESTIONS.md`.

## How the stages connect

```
Stage A (real homes) -> Stage C (each day, under a budget) -> monthly tables -> Stage B (the year)
```

Until Stage D exists, `src/pipeline/stage_c_tables.py` builds the monthly tables
directly from Stage C, with a PV size given by hand and no battery.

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
8. The frontend, showing every result and letting you run each stage live:
   `pip install -e ".[app]"`, then `streamlit run app/Home.py` and open
   http://localhost:8501. Pages: overview, data (Stage A), tariff and bill
   calculator, monthly planner (Stage B), daily scheduler (Stage C), full
   pipeline, and the notes and open questions. Result files that are missing are
   named on the page with the command that makes them.
