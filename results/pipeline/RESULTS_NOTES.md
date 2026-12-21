# Pipeline results: Stage A to Stage C to Stage B on PRECON homes

Source: `experiments/pipeline/run_pipeline.py` with the defaults (38 homes with
12 months of data, PV 0 and 5 kW, 15 caps per month, Stage C method greedy_sa).
Run on 2026-12-21, about 20 seconds per home and PV size.

Files: `policy_comparison.csv`, `planner_comparison.csv`, `tables_summary.csv`
(one row per home, PV size and month), `pipeline_means.png`.

## What this run is and is not

- Real days from Stage A, each scheduled by Stage C, summed into monthly tables
  by `src/pipeline/stage_c_tables.py`, then planned by the Stage B DP.
- It is a stand-in for Stage D's `evaluate()`: no battery, and the PV size is set
  by hand (0 and 5 kW are illustrative, not sized). Rows are labelled
  `stage_c_provisional`.
- Comfort costs come from the defer weights and drop penalties in
  `config/appliances.yaml`, which are still placeholders (OPEN_QUESTIONS.md
  section 6).

## Main finding: little to shift in PRECON

- 31 of the 38 homes have no metered movable appliance (water pump or washing
  machine column), so Stage C has no jobs to move and their monthly table has a
  single cap. In the 7 homes with jobs, movable energy is 9.8 to 15.6 percent of
  the total.
- The gap between the tightest and the loosest cap is 0 in the median month and
  1.8 percent on average (PV 0). So, with real data, cutting load to stay under
  200 units is rarely possible; protection depends almost only on whether the
  month is already under 200 units.
- This is why these bills are much higher than the synthetic Stage B results in
  `results/part1/`: the synthetic tables allowed cuts of up to 60 percent of
  demand for a few thousand rupees.

## Policy comparison (means over 38 homes, protected start)

| Scenario | PV 0: bill (Rs) | PV 0: months protected | PV 0: subsidy proxy (Rs) | PV 5: bill (Rs) | PV 5: months protected | PV 5: subsidy proxy (Rs) |
|---|---|---|---|---|---|---|
| current | 382,222 | 1.1 | 2,445 | 212,673 | 2.4 | 4,781 |
| one_month | 381,132 | 1.5 | 3,535 | 210,768 | 3.4 | 6,686 |
| raised_250_low | 378,752 | 1.8 | 5,843 | 211,233 | 2.7 | 6,220 |
| raised_250_high | 379,453 | 1.8 | 5,207 | 211,495 | 2.7 | 5,958 |
| targeted_eligible | 379,368 | 2.2 | 5,299 | 208,491 | 4.3 | 8,963 |
| targeted_ineligible | 384,667 | 0.0 | 0 | 217,454 | 0.0 | 0 |

- 5 kW of PV cuts the mean bill by about 44 percent (Rs382,222 to Rs212,673
  under the current policy) and doubles the protected months (1.1 to 2.4).
  Uncapped imports fall from 7,677 to 5,256 kWh a year and 5,508 kWh is exported.
- Months with uncapped imports of at most 200 units: 18 percent without PV,
  36 percent with 5 kW.
- From an unprotected start, the current policy again gives 0 protected months
  in every home and PV size; one_month gives 1.2 (PV 0) and 2.7 (PV 5).
- Medians are much lower than means (Rs293,907 against Rs382,222 for current,
  PV 0) because a few homes use far more than the rest.

## DP against greedy (current policy)

- The DP is strictly cheaper than greedy in 2 homes, both without PV: House9
  (Rs26,299) and House32 (Rs28,793 from an unprotected start, Rs22,009 from a
  protected start). Elsewhere the two tie, because there is no cap choice to make.
- The fixed rule (always compliant) is infeasible in every home, as with the
  synthetic tables.

## Reading the tables directly

The same tables are saved in `data/processed/stage_b_tables_provisional/pv<size>/`
and `python experiments/part1/policy_comparison.py --tables real --tables-dir
data/processed/stage_b_tables_provisional/pv5` reproduces the PV 5 numbers above.
That command writes into `results/part1/`, which holds the synthetic results, so
restore that folder afterwards (`git checkout -- results/part1`).
