# Project status and hand-over (21 December 2026)

Solar, battery and load scheduling under Pakistan's 2026 NEPRA rules. Repository:
https://github.com/Tamkeen-Sara/solar-daa (branch `main`). How to install, run
everything and open the app: `README.md`.

## In one paragraph

Stages A, B and C and the tariff are done, merged and running together on real
homes. Stage D (sizing and battery, `evaluate()`) is the only stage not built.
Until it exists, a stand-in (`src/pipeline/`) builds Stage B's monthly tables
straight from Stage C, with a hand-picked solar size and no battery, so the whole
chain already runs end to end. 173 tests pass. A Streamlit app (`app/`) shows
every result and runs each stage live. What is left is Stage D, a final run with
it, a few team decisions, and the report.

## What has been done

### Tamkeen: Stage A, tariff, Stage B, integration, app

| Piece | What it does | Where | Key result |
|---|---|---|---|
| Stage A: data | Cleans one year of 1 minute PRECON data per home, splits fixed load from movable appliance runs (water pump, washing machine), adds hourly PVGIS solar, caches a `HomeData` per home | `src/stage_a/`, `config/appliances.yaml` | 41 homes in 45 s (target 300 s); energy kept to 1e-11 when resampling |
| Appliance detection | Three methods compared: Otsu threshold (used), k-means, change points (PELT) | `src/stage_a/jobs.py` | Threshold agrees with the others and is fastest |
| Resampling | Prefix sums against window sums and pandas | `src/stage_a/resample.py` | Range queries in 12 ms against 1.3 s and 3.0 s |
| Tariff | Bills under S.R.O. 279(I)/2026: protected slabs telescopic, standard slabs whole bill, fixed charge per kW, export credit Rs8.13 | `src/common/tariff.py`, `config/tariffs.yaml` | Values from two published sources that agree |
| Stage B: planner | DP over (month, months of clean record) picks each month's import cap; also greedy, fixed rule and full enumeration for comparison | `src/stage_b/` | 25 ms per yearly plan at 500 caps a month (target 100 ms) |
| Policies | Current (200 units, 6 months), one month memory, 250 units (cheap and expensive band), targeted subsidy (eligible and not) | `config/policies.yaml`, `src/stage_b/policy.py` | See results below |
| Merge | Sana's branch merged into `main`; `pulp` pinned below 4 so the CBC solver Stage C needs is bundled | `pyproject.toml` | All tests pass together |
| Stage A to C to B link | Runs Stage C on every real day under a range of monthly caps and builds Stage B's tables (stand-in for `evaluate()`) | `src/pipeline/stage_c_tables.py`, `experiments/pipeline/run_pipeline.py` | 38 homes, PV 0 and 5 kW, about 20 s per home |
| Real days for Stage C | Sana's experiment scripts accept `--data real --home <id>` | `src/pipeline/real_days.py`, `experiments/part2/_common.py` | 7 of 9 scripts run on real days |
| App | Streamlit frontend: every result plus live runs of each stage | `app/`, `.streamlit/` | Every page tested |

### Sana: Stage C, daily scheduling

| Piece | What it does | Where |
|---|---|---|
| Daily model | Cost of a day: imports at the slab price, exports at the export price, comfort cost of waiting, drop penalties | `src/stage_c/model.py` |
| Greedy placement | Places each movable run at its cheapest start inside its window | `src/stage_c/greedy.py` |
| Simulated annealing | Improves the greedy schedule with shift and swap moves | `src/stage_c/annealing.py` |
| Exact ILP | Integer programme (PuLP with CBC), used as the reference | `src/stage_c/ilp.py` |
| Brute force | Full enumeration for days with up to 6 runs | `src/stage_c/brute_force.py` |
| Dropping | When a day's import budget cannot be met: knapsack DP (used) or value density greedy, then a repair loop | `src/stage_c/dropping.py` |
| NP-hardness | Reduction from PARTITION; instances built and checked | `src/stage_c/hard_instances.py` |
| Entry point | `schedule_day(...)` returns a `DaySchedule` | `src/stage_c/schedule.py` |
| Experiments | Optimality gap (T2), runtime (T5), dropping, annealing budget, cooling, comfort weight and window sensitivity, runtime against n, reduction check | `experiments/part2/`, `results/part2/` |

Key Stage C results: on days without an import budget, greedy plus annealing is
within 1.6 percent of the ILP on synthetic days and 0.07 percent on real House9
days (target 3 percent). On days with a binding budget the heuristic misses the
target: it drops runs that the ILP keeps by moving them into solar hours. This is
recorded as a known limitation (OPEN_QUESTIONS.md, Stage C items 14 and 15). A
day takes about 2 ms.

## Results so far

From `results/pipeline/RESULTS_NOTES.md` (real homes, no battery, current policy,
protected start, means over 38 homes):

| | No solar | 5 kW solar |
|---|---|---|
| Yearly bill | Rs382,222 | Rs212,673 (44 percent lower) |
| Months protected | 1.1 | 2.4 |

- **A one month memory instead of six:** helps most. Homes that start the year
  unprotected get protection back (1.2 and 2.7 months, against 0 today).
- **Raising the limit to 250 units:** adds about one protected month whatever the
  price of units 201 to 250.
- **Few movable appliances:** only 7 of the 38 full-year homes have a metered
  water pump or washing machine, so moving load rarely changes protection in real
  data. The report must say this, because it shapes every result.
- **Synthetic tables:** these let homes cut a lot of load cheaply and give much
  lower bills (`results/part1/RESULTS_NOTES.md`). They test the planner, not the
  policy.

## What is left

### 1. Stage D and `evaluate()` (Mehreen, the main remaining piece)

Not in the repository yet. Planned files: `src/stage_d/`, `src/sizing/`,
`src/evaluate.py`, `config/catalogue.yaml`.

**What Stage B needs from it.** Three tables per home, system and policy, keyed
`[month][cap]`, with cap an integer number of units:

- `gamma[m][u]`: comfort cost plus battery wear in Rs. It excludes export credit,
  and is `inf` if cap u cannot be met.
- `exports[m][u]`: kWh exported.
- `imports[m][u]`: kWh imported. This must be at most u.

**How to hand them over.** Two options:

- Call `src.stage_b.planner.dp_plan(gamma, exports, imports, tariff, L, k, s1,
  sanctioned_kw)` directly.
- Save one pickle per home and policy at
  `data/processed/stage_b_tables/{home_id}_{policy}.pkl`, holding a dict with keys
  `gamma`, `exports` and `imports`. Then run
  `python experiments/part1/policy_comparison.py --tables real`.

Both `raised_250_low` and `raised_250_high` can use the same tables.

**Starting point.** `src/pipeline/stage_c_tables.py` already does the Stage C part:

- It splits a monthly cap into daily budgets.
- It calls `schedule_day` for each day.
- It sums the days into the three tables.

Stage C's `DaySchedule` gives imports and exports before any battery, so the
battery dispatch goes after the `schedule_day` call. Sizing then loops over PV
and battery sizes from the catalogue.

**When it is done.** Rerun the steps listed under "What to do next", step 2.

### 2. Decisions the team still has to take

| Decision | Why it matters | Where |
|---|---|---|
| Comfort costs: Rs per hour of waiting and Rs per dropped run, per appliance | They decide how readily appliances are moved or dropped; now placeholders | `config/appliances.yaml` (`defer_weight`, `drop_penalty`) |
| Sana's items to confirm: annealing defaults, knapsack weight unit, greedy cost reading, ILP deferral form, load above `p_max` | Algorithm details the report states | OPEN_QUESTIONS.md, Stage C items 3 to 8 |
| Price of units 201 to 250 | NEPRA has not set it; both bounds are reported | Only if NEPRA announces one: `config/policies.yaml` |
| Real solar sizes | Now 0 and 5 kW by hand | Comes from Stage D sizing |

### 3. Settled, nothing to do

- **Tariff revision:** due in January 2027, after the project ends. Rates stay as
  they are.
- **House35:** left out, because it needs a request form. The project uses 41
  public homes.
- **REWDP dataset:** optional. It would add homes outside Lahore but needs a
  request form (OPEN_QUESTIONS.md section 10).

## What to do next, in order

1. **Mehreen:** build Stage D and `evaluate()` as above. Push to a branch, then
   merge into `main`.
2. **Whoever merges Stage D:**
   - Run `python -m pytest -q`.
   - Produce the real tables and run
     `python experiments/part1/policy_comparison.py --tables real`.
   - Update `results/pipeline/RESULTS_NOTES.md` with solar and battery sized by
     Stage D.
   - Add a page for Stage D to the app (`app/pages/`) and the Stage D outputs to
     the Full pipeline page.
3. **Sana:**
   - Confirm or change Stage C items 3 to 8.
   - Optionally, run the Stage C experiments on the other real homes with
     movable runs: `--data real --home House16` (also House21, House29, House32,
     House36 and House37).
4. **Everyone:**
   - Agree comfort cost values and put them in `config/appliances.yaml`.
   - Rerun `python experiments/pipeline/run_pipeline.py`, or the Stage D run.
5. **Report:** draw on these files:
   - `results/part1/RESULTS_NOTES.md`
   - `results/part2/RESULTS_NOTES.md`
   - `results/part2/real/House9_pv5/RESULTS_NOTES.md`
   - `results/pipeline/RESULTS_NOTES.md`
   - `OPEN_QUESTIONS.md`, for the decisions and their reasons

   The figures are in `results/` and in the app.

## Working rules for the repository

- **Branches:** work on a branch and merge into `main` when the tests pass. `main`
  should always run.
- **Ownership:** each person edits their own stage. Shared files:
  - `src/common/types.py`: add, do not change existing fields.
  - `pyproject.toml`
  - `OPEN_QUESTIONS.md`: each stage has its own section.
- **Data:** `data/` is not in git. Download PRECON and build the caches as in
  `README.md`.
- **Labels:** every result based on synthetic data, or on the stand-in for Stage
  D, is labelled as such. Keep doing that.
