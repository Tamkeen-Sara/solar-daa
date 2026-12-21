# Open questions for Part 1

On 2026-12-20 the user asked me to decide the open items myself. Sections 1 to 5
record those decisions and their reasons, so each one can be checked or reversed.
Each item names the file and field it affects. Sections 6 onward are defaults
that still need confirming and the remaining manual steps.

## 1. Tariff values (decided, please check against the SRO)

`config/tariffs.yaml` is filled from the domestic A-1 schedule of
S.R.O. 279(I)/2026 (12 February 2026), as published by two secondary sources
that agree on every number: bijlibills.com ("NEPRA Tariff 2026 Explained") and
billasaan.pk (the "GoP variable" column). The SRO PDF itself was not read.

| Field | Value | Note |
|---|---|---|
| `slab_mode` | protected `incremental`, standard `whole_bill` | Both sources say unprotected bills charge every unit at the slab the total lands in; protected bills are telescopic. The tariff module now accepts one mode per schedule. |
| `protected.slabs` | 10.54, 13.01 Rs/kWh | |
| `protected.fixed_charge_rs_per_kw` | 200, 300 | |
| `standard.slabs` | 22.44, 28.91, 33.10, 36.46, 38.95, 40.22, 41.85, 47.20 Rs/kWh | |
| `standard.fixed_charge_rs_per_kw` | 275, 300, 350, 400, 500, then 675 above 500 units | |
| `buyback_rs_per_kwh` | 8.13 | Reported by Profit (Pakistan Today, 10 February 2026) for new prosumers. Other reports give about Rs11. Only matters once real tables have exports; synthetic tables have none. |
| `taxes_and_surcharges` | null | Bills exclude taxes, fuel and quarterly adjustments and the minimum charge. The report must say so. |

Rejected source: lescobillcheck.pk gives different rates and fixed charges and
cites no SRO. Sources also disagree on the six-month rule; k = 6 comes from the
handoff. A review petition against the per-kW fixed charges is reported as
pending, and the next rebasing is due by 15 January 2027, so the values may
need updating.

## 2. Scenario rules (decided)

- **`raised_250` (L = 250), run at two bounds.** A 250 unit limit was proposed
  by the Power Minister in the Senate on 27 October 2026; as of December 2026
  there is no decision and no announced rate for units 201 to 250 (reported by
  primeupdates.pk). The band is therefore not in `config/tariffs.yaml`, which
  now holds only the SRO schedule (protected up to 200 units). Each scenario adds
  it in `config/policies.yaml`:
  - `raised_250_low`: 201 to 250 at the 101 to 200 protected rate (13.01) and
    Rs300 per kW fixed charge, the most generous reading.
  - `raised_250_high`: 201 to 250 at the standard 201 to 300 rate (33.10) and
    Rs350 per kW fixed charge, so the higher limit only keeps protected rates on
    the first 200 units.
  A real rate, once notified, will most likely lie between the two. Replace both
  with one `raised_250` scenario at that rate.
- **`targeted_eligible` (L = inf, k = 0).** A month is protected when its imports
  fit the SRO protected schedule (up to 200 units); larger months are billed on
  the standard schedule. Before this change it silently used the 250 unit band,
  which inflated its subsidy (Rs33,156 against Rs18,992 now).
- **`targeted_ineligible` (L = 0).** No month is ever protected, including months
  with zero imports (House3 has two). Implemented in `src/stage_b/planner.py`.

## 3. Missing PRECON home and partial years

- **Partial years (decided): left out of Stage B.** House1 (11 months), House6
  (7 months) and House38 (9 months) are skipped by the policy experiment rather
  than imputed, because imputing a missing summer month would decide its
  compliance. They remain in all Stage A outputs. House30 has 17 months; its
  monthly demand is the mean over both years for each calendar month.
- **House35 is not in the public archives (manual step).** The opendata.com.pk
  mirror (`precon-house-31-42.rar`) contains House31 to House34 and House36 to
  House42. To get House35, request the full dataset through the form linked at
  https://web.lums.edu.pk/~eig/precon.html, save it as
  `data/raw/precon/House35.csv` and rerun `python experiments/part1/time_stage_a.py`.
- **The public files are already cleaned.** Every home is on a complete 1-minute
  grid with no missing, duplicate, out-of-order or negative readings, so the
  cleaning report shows zeros. Gap handling is still implemented and tested.
- **House3 has zero demand in January and December**, probably a vacancy or a
  metering outage. Kept as recorded.

## 4. Appliance roles (decided)

PRECON meters sub-circuits, not single appliances. Real column names are in
`config/appliances.yaml` under `columns.precon`.

- **`WD_kW` (House31, House38) is a water dispenser, so it stays fixed.** It is on
  in every hour of the day (in 50 to 75 percent of days for each hour) with many
  short runs (House38: 40 runs a day, median 9 minutes). That is a thermostat
  cycle, not a washing machine, which runs a few long cycles a week. The type is
  now `water_dispenser`.
- **Few movable jobs.** Only 7 of 41 homes have a movable column: water pump
  `WP_kW` (House9, 21, 32, 36, 37) and laundry `Laundary_kW` (House16, 29). Irons
  are not metered separately. This is a property of the dataset and is stated in
  the results notes.
- **`Laundary_kW` thresholds stay `auto`.** Otsu gives 1.95 kW in House16 (the
  heater level) and 0.23 kW in House29. The C1 sensitivity changes House16's job
  count by under 2 percent, so a fixed threshold would not change the result.

## 5. AC pre-cooling (decided: kept as fixed load)

`appliances.ac.enabled` stays `false`. Turning whole AC runs into movable jobs
would overstate flexibility, as the handoff warns, and a partial pre-cooling
model would need a thermal model of each room that the data cannot support.
This is conservative: it understates how much load Stage C can move. It can be
revisited in Stage C if Sana adds a pre-cooling model.

## 6. Modelling defaults to confirm (`config/appliances.yaml`)

| Field | Water pump | Washing machine | Iron | AC (disabled) |
|---|---|---|---|---|
| `flex_slots_before` (hourly slots) | 2 | 3 | 2 | 1 |
| `flex_slots_after` (hourly slots) | 4 | 6 | 3 | 0 |
| `defer_weight` (Rs per hour) | 5 | 10 | 10 | 30 |
| `drop_penalty` (Rs) | 200 | 300 | 150 | 500 |
| `theta_kw` | auto | auto | auto | auto |
| `theta_min_kw` to `theta_max_kw` (Otsu clip) | 0.15 to 2.0 | 0.05 to 2.5 | 0.3 to 2.0 | 0.3 to 3.0 |
| `min_gap_min` | 2 | 10 | 3 | 5 |
| `min_duration_min` | 3 | 15 | 5 | 15 |

Flexibility windows are given in hourly slots and multiplied by 4 for 15-minute
slots (`job_extraction.flex_base_slot_minutes`). The PELT penalty is
`job_extraction.pelt_penalty` (1.0 kW squared) with report values 0.3, 1.0 and 3.0.

Other choices to confirm:

- Gaps of 16 to 60 minutes are also linearly interpolated (counted separately as
  `medium_gap_minutes_interpolated`); only gaps above 60 minutes exclude a day.
- Energy of a movable appliance outside its extracted runs (standby and runs
  shorter than `min_duration_min`) is added to the fixed load, so no energy is lost.
- Jobs that cross midnight are truncated at the end of their start day (113 such
  jobs, 89 of them in House9; see `cleaning_report.csv`).
- `subsidy_proxy` includes the fixed charge difference when a sanctioned load is
  passed; the policy experiment passes each home's sanctioned kW.

## 7. Solar

- PVGIS SARAH3 does not cover Lahore, so PVGIS-ERA5 is used (as the handoff
  allows). Requested years are 2018 and 2019, matching PRECON, so no year
  substitution was needed.
- The array uses PVGIS optimal tilt and azimuth (`optimalangles=True`). The
  handoff did not fix a tilt; confirm or give one (`fetch_pvgis` in
  `src/stage_a/solar.py`).

## 8. Synthetic Stage B tables

- `--cost-30pct` (default Rs3000) is the comfort cost of cutting a month's
  imports by 30 percent in `src/stage_b/synthetic.py`. It is a placeholder until
  Mehreen's `evaluate()` provides real Gamma tables. Confirm a value or a range.
- Synthetic tables use grid demand without solar, so with mean demand of about
  500 kWh per month most homes cannot reach 200 units without a large cut.
  Results become meaningful once real tables include PV.

## 9. Interface with Stage D (`evaluate()`)

`policy_comparison.py --tables real` reads one pickle per home and policy from
`data/processed/stage_b_tables/{home_id}_{policy}.pkl`, holding a dict with keys
`gamma`, `exports` and `imports` (each `[month][cap]`, as in Section 3 of the
handoff). Please agree this file format with Mehreen, or tell me the function to
call instead. The policy names are now those in `config/policies.yaml`, so the
handoff's `raised_250` is split into `raised_250_low` and `raised_250_high`.
Both have L = 250 and k = 6, and only the price of units 201 to 250 differs, so
their tables are the same: the same pickle can be saved under both names.

## 10. Manual downloads

- **REWDP** (https://lei.lums.edu.pk/datasets/residential-energy-and-weather-data-pakistan.html):
  needs a request form, so it was not downloaded. After receiving it, put the
  CSV files in `data/raw/rewdp/`, send me one file header, and I will add the
  timestamp column to `TIME_COL` in `src/stage_a/pipeline.py` and the column map
  under `columns.rewdp` in `config/appliances.yaml`. Home ids will be
  `rewdp:<file stem>`. Non-Lahore homes also need `solar_site` per city.
- **World Bank solar stations** (optional bias check of PVGIS):
  https://datacatalog.worldbank.org/search/dataset/0038550/pakistan-solar-radiation-measurement-data
  Download the Lahore and Islamabad station files into `data/raw/worldbank/`.
  Not used yet.

## 11. Stage A to Stage C to Stage B pipeline (decided, provisional)

Sana's Stage C was merged on 2026-12-21. `src/pipeline/stage_c_tables.py` runs it
on real Stage A days and builds the monthly tables Stage B needs, so the chain
runs end to end before Stage D exists (`experiments/pipeline/run_pipeline.py`,
results in `results/pipeline/`). This answers Stage C item 12 below: Stage A's
`load_home` is `src.stage_a.pipeline.load_home`, and the conversion from
`HomeData` to Stage C days is in that module. Sana's experiment scripts now
run on real days with `--data real --home <id>` (`src/pipeline/real_days.py`,
README_part2.md section 4), writing to `results/part2/real/`.

Choices made there, to be replaced by Mehreen's `evaluate()`:
- No battery. The PV size is a command line input (0 and 5 kW were run).
- The monthly cap is split into daily budgets: each day keeps its fixed-load
  imports, and the rest is shared in proportion to the imports its jobs add
  when unconstrained. The month cannot move budget between days afterwards.
- The import price within a month is the marginal price of the cap's slab
  (Assumption A2), on the protected schedule when the cap is at most 200 units.
  So both `raised_250` scenarios use the same tables.
- The household power limit `p_max` is the sanctioned load.
- Months with days removed by cleaning are scaled up to the calendar month.
- `pulp` is pinned below version 4 in `pyproject.toml`, because version 4 no
  longer includes the CBC solver Stage C calls.

Finding: 31 of the 38 full-year homes have no metered movable appliance, so
Stage C has nothing to schedule in them (see `results/pipeline/RESULTS_NOTES.md`).

## Stage C

1. `src/common/types.py` did not exist locally when Stage C work started, and was created with `Job` copied exactly from the agreed interface, plus the new `DaySchedule`. Resolved (2026-12-21): merged with the team's real copy of this file (Tamkeen's), which already had `Job`, `HomeData` and `YearPlan`. `DaySchedule` has been appended to that file; `Job`, `HomeData` and `YearPlan` are unchanged.
2. `pyproject.toml` did not exist locally and was created with the dependencies listed in the handoff (numpy, pulp, pyyaml, matplotlib, plus pytest and hypothesis for tests). Resolved (2026-12-21): the team's real `pyproject.toml` (Tamkeen's) already covers Stage C. `pulp` is under the optional `team` extra and `pytest` plus `hypothesis` are under `test`, so Stage C installs with `pip install -e ".[team,test]"`. No changes were made to the file; the Stage C import style was changed instead, to `from src.stage_c...` and `from src.common...`, to match the team's existing `src.*` package convention (see item 19).
3. The annealing defaults in `config/stage_c.yaml` (T0 = 50 Rs, alpha = 0.995, log constant 50 Rs) are provisional. I is now set by `experiments/part2/sa_budget_tuning.py` (see item 16).
4. The knapsack weight unit is 0.01 kWh. This should be confirmed once real daily budgets are known.
5. The synthetic generator's appliance powers, preferred times, deferral weights (2 to 15 Rs per hour), drop penalties (100 to 600 Rs), solar peak (3 kW) and inverter cap (5 kW) are illustrative. Real values should replace them when Stage A data is ready.
6. In the greedy step (Algorithm 3), the marginal slot cost f(tau, l + p) - f(tau, l) is multiplied by the slot length Delta before it is added to the deferral cost omega Delta |t - s*|. This keeps both terms in Rs and matches the daily objective. At hourly resolution (Delta = 1) it makes no difference. Please confirm this reading of the algorithm.
7. In the ILP, the deferral cost is put directly on each start variable x_{j,t} as omega_j Delta |t - s*_j|, instead of using two extra non-negative variables per job (Section 4). Because each job takes exactly one start or the drop, this is exact, and it handles dropped jobs without a special case. Please confirm this is acceptable for the report.
8. If the fixed load alone is above P_max in some slot, all methods now just keep jobs out of that slot. The day is not marked infeasible, because `feasible=False` is reserved for the budget (Section 3.3). Please confirm this is the behaviour `evaluate()` expects.
9. In the dropping step, each job's grid energy is rounded up to whole knapsack units, and the capacity is rounded down. This keeps the selection on the safe side of the budget. The repair loop still handles the effect of shared solar.
10. The knapsack DP updates its 1D value array with numpy slices instead of an explicit loop over capacities in descending order. The two give identical results, because the slices read the values from before the current item.
11. `schedule_day` keeps the agreed signature. Extra options for experiments (dropping selector, annealing settings, ILP time limit) are only on `schedule_day_detailed`, which also returns the repair-loop counts and the ILP solver details.
12. Experiment scripts accept `--data real --home <id>`, but they stop with a clear message for now. Stage A's `load_home` and the `HomeData` format do not exist yet in a usable form for Stage C, so the conversion from `HomeData` to Stage C days (fixed load, solar, jobs, prices per day) still needs to be written once that function is ready.
13. For the runtime experiment, PARTITION integers are drawn from 1 to 6, so the brute force at n = 6 finishes in seconds. The reduction test uses integers from 1 to 20 and n from 2 to 8.
14. T2 is reported for two groups of synthetic days: days without an import budget, and days with a binding budget (fixed-load imports plus 30 percent of the total job energy). The handoff does not say which days T2 should use. Both heuristics meet T2 on days without a budget. On binding-budget days they do not (see `results/part2/t2_optimality_gap_summary.csv`).
    Decision (2026-12-20): the headline T2 result is days without an import budget. Both heuristics meet the T2 targets there. Days with a binding budget are reported separately in `results/part2/RESULTS_NOTES.md` as a known gap, not folded into the T2 pass or fail. See `RESULTS_NOTES.md` section 1.
15. The gap on binding-budget days almost all comes from dropping. In 50 of the 53 budget days where greedy plus annealing is more than 3 percent above the ILP, the heuristic drops more jobs than the ILP. The ILP keeps those jobs by moving them into solar hours so the budget holds. The pipeline in Section 5.6 drops jobs at their current placement and never tries to move them first. A possible fix is a budget-aware placement step before dropping, for example adding a shadow price on imports to the slot cost and raising it until the budget holds. This changes the algorithm in Section 5.6, so it has not been done.
    Decision (2026-12-20): leave the Section 5.6 algorithm unchanged. This is recorded as a known limitation in `results/part2/RESULTS_NOTES.md` section 8. The dropping comparison and the window sensitivity experiment (sections 4 and 6 of `RESULTS_NOTES.md`) both show the same pattern from different angles: the ILP drops far fewer jobs than greedy plus annealing whenever the budget binds.
16. The tuning rule in the handoff (Section 10) is "pick the smallest I that meets T2". Greedy alone already meets the 3 percent target on synthetic days without a budget (1.70 percent), so the rule picks I = 100, and `config/stage_c.yaml` now says I = 100. With I = 100, annealing adds little: the mean gap goes from 1.70 to 1.64 percent. With I = 1000 it falls to 0.27 percent, and greedy plus annealing takes about 5 ms per day instead of 1 ms. All T2, T5, dropping and sensitivity results in `results/part2/` use I = 100.
    Decision (2026-12-20): keep I = 100. `config/stage_c.yaml` is unchanged, and no script was re-run. The reason is that I = 1000 does not fix the real problem: on days with a binding budget, raising I from 100 to 1000 only takes the mean gap from about 15.66 percent to about 10.22 percent, still far above the 3 percent target, and the gap does not shrink monotonically with larger I (see `results/part2/sa_budget_tuning.csv` and `RESULTS_NOTES.md` section 3). Since the budget-day gap is a dropping effect (item 15), not an annealing effect, a larger I would only add runtime without changing the item 14 decision.
17. In the cooling ablation, geometric cooling beats logarithmic cooling at I = 1000 and I = 3000 (0.27 against 1.23 percent, and 0.14 against 0.66 percent). At I = 300 the two are close. The log constant c = 50 Rs was not tuned, so the logarithmic result may improve with a smaller c.
18. In the dropping comparison, the knapsack DP and the value-density greedy keep almost the same value on these synthetic days (89.1 against 89.0 percent of all drop penalties at the tightest budget). This is because days have at most 12 jobs and only a few must be dropped. The ILP keeps 98.4 percent, for the same reason as item 15. With I = 100 the repair loop never ran. With I = 1000 it ran on about 1.5 percent of the days where dropping was needed at the tightest budget.
19. Stage C's own copy of this repository used bare imports (`from common.types import ...`, `from stage_c.schedule import ...`) with `src/` added to `sys.path` by hand. Tamkeen's pushed repository uses `from src.stage_a...` style imports, an `src/__init__.py`, and a pytest `pythonpath` of the repository root. Resolved (2026-12-21): every import in `src/stage_c/`, `tests/stage_c/` and `experiments/part2/` was changed to the `from src.stage_c...` and `from src.common...` style to match, and `experiments/part2/_common.py` now puts the repository root (not `src/`) on `sys.path`. This was needed so that `Job` and the other shared dataclasses are the same Python class everywhere; two different import paths to the same file would otherwise create two distinct classes, which would break equality checks and `isinstance` checks between Stage C and the rest of the pipeline.
