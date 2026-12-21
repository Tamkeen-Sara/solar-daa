# Part 1 results notes

Numbers for the report sections on data and preprocessing, Stage A, Stage B and
the policy comparison. Each number names the script that produced it. All
scripts run from the repository root and write to `results/part1/`.

Status on 2026-12-20: Stage A results are final for the 41 available PRECON
homes. Stage B and policy results use the S.R.O. 279(I)/2026 domestic tariff
(`config/tariffs.yaml`, sources in `OPEN_QUESTIONS.md`, item 1) and **synthetic**
Stage B tables, because Stage D's `evaluate()` does not exist yet. Synthetic
tables use grid demand without solar or a battery, so they describe a home with
no PV. All bills exclude taxes, fuel and quarterly adjustments and the minimum
charge.

## Data and preprocessing

Source: `experiments/part1/time_stage_a.py` (writes `cleaning_report.csv` and
`homes_summary.csv`).

- 41 of the 42 PRECON homes are available from the public mirror. House35 is not
  in the archives and is left out.
- 38 homes cover 1 June 2018 to 31 May 2019 (365 days). House1 has 321 days,
  House6 has 199 days and House38 has 253 days. House30 has 514 days, from
  1 January 2018. In total 14,792 home-days are kept.
- The public files are already on a complete 1-minute grid. No home has missing,
  duplicate, out-of-order or negative readings, so no minute was interpolated and
  no day was excluded.
- The metered sub-circuits exceed the aggregate by more than 0.01 kW in at most
  1.6 percent of minutes (House20), and in under 0.05 percent of minutes in all
  but two homes (House8 at 1.3 percent and House20).
- Annual demand, scaled to full calendar months, has a mean of 7,449 kWh and a
  median of 6,001 kWh (range 2,500 to 20,868 kWh).
- Mean monthly demand across homes ranges from 301 kWh in November to 1,145 kWh
  in August. Only 17.4 percent of the 483 home-months are at or below 200 units,
  and 26.9 percent are at or below 250 units, before any solar.
- No home with 12 months of data stays at or below 200 units in every month;
  21 of those 38 homes have at least one such month.
- Sanctioned load (ceiling of the peak 1-minute aggregate) has a mean of 7.6 kW
  and a median of 6 kW (range 4 to 20 kW).
- Solar comes from PVGIS-ERA5 (SARAH3 does not cover Lahore) for 2018 and 2019,
  with optimal tilt and 14 percent losses. Mean output is 4.34 kWh per kWp per
  day for House9's 365 days.

## Stage A

### Resampling (T6 and benchmark)

- T6 passes for all 41 homes: across 340 checks (every column, hourly and
  15-minute slots) the worst relative error between slot energy and raw energy
  is 1.9e-11, against a target of 1e-6. Source:
  `experiments/part1/check_t6_conservation.py` (`t6_conservation.csv`). The
  Lemma 1 property test (`tests/stage_a/test_resample.py`) also passes.
- Benchmark on House9 (525,600 minutes), median of repeated runs. Source:
  `experiments/part1/bench_resampling.py` (`resampling_benchmark.csv`).

| Task | C1 window sums | C2 pandas resample | C3 prefix sums |
|---|---|---|---|
| Build all hourly slots | 17.6 ms | 12.3 ms | 3.4 ms |
| Build all 15-minute slots | 66.9 ms | 13.5 ms | 3.4 ms |
| 10,000 random range queries | 1.30 s | 3.03 s | 12.4 ms (including building P) |

C3 is about 100 times faster than C1 and 250 times faster than C2 on range
queries, and its build time does not depend on slot length.

### Performance (T5)

All 41 homes go through Stage A in 45.2 s at hourly slots (mean 1.1 s per home,
maximum 1.5 s), against a target of 300 s. PVGIS download time is excluded.
Source: `experiments/part1/time_stage_a.py` (`stage_a_timing.csv`).

### Job extraction

Source: `experiments/part1/compare_job_extraction.py`
(`job_extraction_comparison.csv`, `job_extraction_sensitivity.csv`, plots in
`job_extraction_samples/`). The method comparison uses 20 random active days per
column, because ruptures PELT costs about 1 ms per minute of active data.

- Only 7 homes meter a movable appliance: a water pump in House9, 21, 32, 36 and
  37 and a laundry circuit in House16 and 29. The other 34 homes produce no jobs
  while AC pre-cooling is disabled.
- Mean over homes, on the sampled days:

| Appliance | Method | Jobs per day | Mean run (min) | C1 minutes also on | IoU with C1 | Runtime per day |
|---|---|---|---|---|---|---|
| Water pump | C1 threshold | 5.75 | 30.8 | 1.000 | 1.000 | under 1 ms |
| Water pump | C2 k-means | 5.74 | 33.6 | 1.000 | 0.913 | 1 ms |
| Water pump | C3 PELT, penalty 1 | 4.69 | 50.0 | 0.943 | 0.799 | 174 ms |
| Washing machine | C1 threshold | 0.85 | 35.8 | 1.000 | 1.000 | under 1 ms |
| Washing machine | C2 k-means | 0.85 | 35.8 | 1.000 | 1.000 | 2 ms |
| Washing machine | C3 PELT, penalty 1 | 0.85 | 40.6 | 0.992 | 0.817 | 30 ms |

- PELT penalty sensitivity for water pumps: penalties 0.3 and 1 give 4.7 jobs per
  day; penalty 3 gives 2.4 jobs per day with mean runs of 71 minutes, because it
  merges short pump cycles.
- C1 threshold sensitivity over the full year (θ times 0.8, 1.0 and 1.2): job
  counts change by under 5 percent in six of the seven columns. House9's pump
  drops from 2,129 to 1,374 jobs at θ times 1.2, because its threshold (0.15 kW)
  sits close to the pump's running level of about 0.17 kW.
- Otsu thresholds: water pumps 0.15 to 0.80 kW, laundry 0.20 kW (House29) and
  1.95 kW (House16, the heater level).
- 113 jobs cross midnight and are truncated, 89 of them in House9.

## Stage B

### Correctness

Source: `pytest tests/stage_b` (illustrative demo tariff, not NEPRA rates).

- On 200 random instances (2 to 6 months, 2 or 3 caps, k from 0 to 4) and on
  full-year instances with 2 caps, the DP cost equals exhaustive enumeration.
- Hand-built 12-month sequences confirm the status, protection flags and
  transitions for k = 6, k = 1 and k = 0. With k = 0, L = inf protects every
  month and L = 0 protects none, even in months with zero imports.
- Myopic counterexample: summer demand of 380 to 430 units, winter demand of 130
  to 160 units, an unprotected start with k = 6, and a comfort cost of Rs30,000
  for a 30 percent cut. Greedy keeps every month at or under 200 units; the DP
  lets the summer months run over the limit and is strictly cheaper.
- Caps marked infeasible (gamma inf) are never chosen by any planner.

### Timing

One `plan_year` call with the real tariff takes a median of 17 ms at 200 caps
per month, 21 ms at 300 caps and 25 ms at 500 caps (k = 6), all under the
100 ms target. Source: `experiments/part1/time_stage_b.py` (`stage_b_timing.csv`).

### DP against greedy and the fixed rule (current policy, synthetic tables)

Source: `experiments/part1/policy_comparison.py` (`planner_comparison.csv`).
38 homes with 12 months of data; comfort cost of a 30 percent cut set to Rs3,000.

- From a protected start (s1 = 6), the DP saves a mean of Rs1,983 a year against
  greedy (median Rs1,980, maximum Rs6,745, mean 1.2 percent of greedy's cost).
  It is strictly cheaper in 34 of 38 homes and ties in the other four.
- From an unprotected start (s1 = 0), the DP saves a mean of Rs3,855 a year
  (median Rs3,557, maximum Rs9,949, mean 2.1 percent). It is strictly cheaper in
  35 of 38 homes.
- Greedy always takes the compliant cap with the least comfort cost when one
  exists, whatever that does to the bill; the DP weighs the bill, the comfort cost
  and the effect on the next six months together.
- The fixed rule (always stay compliant) is infeasible in every home: no home can
  bring every summer month under 200 units within the synthetic cap range (at
  most a 60 percent cut). Most homes fail in May to September.

## Policy comparison (synthetic tables, no PV)

Source: `experiments/part1/policy_comparison.py` (`policy_comparison.csv`,
`policy_comparison_means.png`, `policy_comparison_distribution.png`). Means over
38 homes. "Annual cost" is the bill plus the synthetic comfort cost. The subsidy
proxy is the standard bill minus the protected bill, summed over protected months.

| Scenario | Start | Mean annual bill (Rs) | Median bill (Rs) | Months protected | Homes with any protected month | Mean subsidy proxy (Rs) | Mean comfort cost (Rs) |
|---|---|---|---|---|---|---|---|
| current (L 200, k 6) | protected | 164,314 | 117,967 | 3.4 | 32 | 10,081 | 74,668 |
| current | unprotected | 178,784 | 135,496 | 0.0 | 0 | 0 | 68,357 |
| one_month (L 200, k 1) | protected | 154,618 | 106,891 | 5.2 | 34 | 15,542 | 80,465 |
| one_month | unprotected | 157,065 | 110,222 | 4.4 | 33 | 13,120 | 80,363 |
| raised_250_low (L 250, k 6, band at 13.01) | protected | 158,904 | 111,966 | 4.5 | 32 | 19,445 | 71,750 |
| raised_250_low | unprotected | 174,557 | 135,496 | 0.7 | 7 | 3,111 | 70,384 |
| raised_250_high (L 250, k 6, band at 33.10) | protected | 161,510 | 114,515 | 4.5 | 32 | 15,634 | 72,209 |
| raised_250_high | unprotected | 175,379 | 135,496 | 0.7 | 6 | 2,426 | 70,080 |
| targeted_eligible (L inf, k 0) | n/a | 150,258 | 103,504 | 6.3 | 35 | 18,992 | 81,770 |
| targeted_ineligible (L 0, k 0) | n/a | 178,784 | 135,496 | 0.0 | 0 | 0 | 68,357 |

- Under the current policy, a home that starts unprotected never regains
  protection within the year: no home can string together six compliant months
  that include summer, so the DP does not pay for cuts.
- The six-month memory matters most at the start of the year. Shortening it to
  one month (one_month) lifts protected months from 0 to 4.4 for an unprotected
  start and cuts the mean bill by Rs21,719.
- NEPRA has not announced a rate for units 201 to 250 under a 250 unit limit,
  so the scenario is run at two bounds: the 101 to 200 protected rate (low) and
  the standard 201 to 300 rate (high). Either way, raising L to 250 adds about
  one protected month for a protected start (3.4 to 4.5), because the first 200
  units stay at protected rates and the bill is telescopic instead of whole
  bill. The subsidy proxy rises from Rs10,081 to between Rs15,634 (high) and
  Rs19,445 (low); the mean bill falls by Rs2,804 (high) to Rs5,409 (low).
- The income-targeted eligible case gives protected rates in every month whose
  imports fit the 200 unit protected schedule, with no memory. It gives the
  lowest bills (Rs150,258) and a subsidy proxy of Rs18,992. The ineligible case
  equals the current policy from an unprotected start.
- These figures are for homes without PV. With solar, imports fall and more
  months become compliant, so they should be rerun on real tables
  (`--tables real`) once `evaluate()` exists.
- House1, House6 and House38 are left out because they have fewer than 12
  months of data.
