# Stage C Results Notes (M7)

Owner: Sana. This file collects the numbers behind the report sections for Stage C:
the daily scheduling algorithm, the job-dropping step, and the NP-hardness experiments.

Every number below comes from a CSV file in this folder, produced by a script in
`experiments/part2/`. Every number is based on the synthetic day generator in
`src/stage_c/synthetic.py` and the illustrative prices in the handoff (c = 30 Rs per
kWh, r = 11 Rs per kWh, unless a script says otherwise). None of these numbers use
real household data, because Stage A's `load_home` does not exist yet (see open
question 12). Percentages and Rs values below are rounded to two decimal places,
times to two or three decimal places as needed. The rounding does not change the
conclusions; the exact values are in the CSV files.

The annealing iteration budget stayed at I = 100 in `config/stage_c.yaml` for all
results in this file. This was a decision on open question 16: I = 100 is the value
the handoff's tuning rule picks (the smallest I that meets the T2 target of 3 percent
on days with no import budget), and the user chose to keep it rather than move to
I = 1000, since I = 1000 does not fix the budget-constrained days either (see section 3).

All 77 tests in `tests/stage_c` pass (`python -m pytest -q tests/stage_c`, 52.03
seconds on the development machine).

## 1. Optimality gap against the ILP (T2)

Source: `experiments/part2/t2_optimality_gap.py`, writing
`t2_optimality_gap_summary.csv` and `t2_optimality_gap_days.csv`. Synthetic days,
illustrative prices. 500 days with no import budget and 500 days with a binding
budget (the fixed load's own imports plus 30 percent of the total job energy). No
day was excluded for a non-optimal ILP solve, in either group.

This was the subject of open question 14. The decision was that the headline T2
result is the group of days with no import budget. The handoff's T2 targets (greedy
at most 10 percent, greedy plus annealing at most 3 percent) are judged on that
group. Days with a binding budget are reported separately below as a known gap, not
as part of the T2 pass or fail.

### Days with no import budget (the T2 result)

| Method | Mean gap | Median gap | p95 gap | Max gap | Mean abs gap (Rs) | Target | Met |
|---|---|---|---|---|---|---|---|
| greedy | 1.70% | 0.00% | 8.32% | 14.16% | 3.17 | 10% | yes |
| greedy_sa | 1.64% | 0.00% | 8.18% | 14.16% | 3.08 | 3% | yes |

The mean ILP cost on this group is 136.57 Rs. The share of days where the heuristic
matches the ILP objective exactly is 56.20 percent for greedy and 56.40 percent for
greedy plus annealing. Neither method drops any job on this group (mean dropped
0.00 for both), which is expected, since there is no import budget to force dropping.

### Days with a binding import budget (reported separately, not the T2 result)

| Method | Mean gap | Median gap | p95 gap | Max gap | Mean abs gap (Rs) | Target | Met |
|---|---|---|---|---|---|---|---|
| greedy | 14.37% | 0.04% | 100.55% | 387.95% | 20.32 | 10% | no |
| greedy_sa | 14.77% | 0.00% | 108.72% | 387.95% | 20.96 | 3% | no |

The mean ILP cost on this group is 135.62 Rs, close to the unconstrained group, so
the much larger gap is not caused by the days themselves being more expensive. The
mean number of jobs dropped is 0.16 for greedy and 0.166 for greedy plus annealing,
against 0.016 for the ILP, about ten times fewer. This matches open question 15: the
heuristic pipeline drops jobs at their current placement once the budget is
exceeded, while the ILP can choose to move a job into a cheaper or solar-covered
slot instead of dropping it, because placement and dropping are solved together in
the ILP. The heuristic pipeline does placement first and dropping second (Section
5.6 of the handoff), so it cannot recover the jobs the ILP keeps. The user's decision
on open question 15 was to leave this algorithm as is and record it here as a known
limitation, not to add a budget-aware placement step.

For reference, the combined (`all`) group across all 1000 days gives a mean gap of
8.03 percent for greedy and 8.21 percent for greedy plus annealing, which only
mixes the two findings above and is not used as the T2 result.

## 2. Runtime (T5 and the runtime against n experiment)

### T5 (Stage C)

Source: `experiments/part2/t5_stage_c_runtime.py`, writing
`t5_stage_c_runtime_summary.csv` and `t5_stage_c_runtime_days.csv`. Synthetic days,
illustrative prices. The target is greedy under 10 ms per day at hourly resolution
(T = 24); annealing time is reported for information, with no fixed target, since
the handoff target is on greedy alone.

At hourly resolution, 1000 days:

| Step | Days | Mean (ms) | Median (ms) | p95 (ms) | Max (ms) | Target met |
|---|---|---|---|---|---|---|
| greedy placement only | all 1000 | 0.30 | 0.30 | 0.54 | 0.82 | yes |
| greedy placement only | 96 days with 12 jobs | 0.54 | 0.52 | 0.73 | 0.82 | yes |
| annealing step (I = 100) | all 1000 | 0.60 | 0.59 | 0.75 | 1.58 | not targeted |
| annealing step (I = 100) | 96 days with 12 jobs | 0.64 | 0.63 | 0.77 | 0.87 | not targeted |
| full schedule_day, method greedy | all 1000 | 0.37 | 0.37 | 0.63 | 1.54 | yes |
| full schedule_day, method greedy | 96 days with 12 jobs | 0.62 | 0.59 | 0.76 | 1.41 | yes |
| full schedule_day, method greedy_sa | all 1000 | 1.00 | 0.99 | 1.43 | 2.98 | not targeted |
| full schedule_day, method greedy_sa | 96 days with 12 jobs | 1.29 | 1.23 | 1.54 | 2.74 | not targeted |

All of these are far under the 10 ms target, including the "full schedule_day"
rows, which also cover building the `DaySchedule` and, on budget days, the
dropping step.

At 15-minute resolution (T = 96, reported for information only, not a T5 target):

| Step | Days | Mean (ms) | Median (ms) | p95 (ms) | Max (ms) |
|---|---|---|---|---|---|
| greedy placement only | all 200 | 0.47 | 0.47 | 0.82 | 0.94 |
| greedy placement only | 22 days with 12 jobs | 0.81 | 0.80 | 0.91 | 0.94 |
| annealing step (I = 100) | all 200 | 1.17 | 1.16 | 1.41 | 1.65 |
| annealing step (I = 100) | 22 days with 12 jobs | 1.18 | 1.17 | 1.38 | 1.41 |
| full schedule_day, method greedy | all 200 | 0.56 | 0.56 | 0.94 | 1.80 |
| full schedule_day, method greedy | 22 days with 12 jobs | 0.88 | 0.87 | 0.98 | 1.01 |
| full schedule_day, method greedy_sa | all 200 | 1.79 | 1.75 | 2.37 | 4.22 |
| full schedule_day, method greedy_sa | 22 days with 12 jobs | 2.10 | 2.03 | 2.43 | 2.45 |

### Runtime against the number of jobs (Section 6 of the handoff)

Source: `experiments/part2/runtime_vs_n.py`, writing `runtime_vs_n.csv` and
`runtime_vs_n.png`. Synthetic days and PARTITION-derived days, illustrative prices
for the synthetic days (PARTITION days have price 0 by construction). n = 2, 4, ...,
16 movable jobs, 3 repetitions per (day type, n). Brute force runs only up to n = 6.

Representative rows (one repetition each, from the CSV):

| Day type | n | Greedy | Greedy + SA | ILP | Brute force |
|---|---|---|---|---|---|
| synthetic | 2 | 2.78 ms | 4.93 ms | 69.6 ms | 1.5 ms |
| synthetic | 6 | 0.41 ms | 4.72 ms | 80.0 ms | 18.27 s |
| synthetic | 12 | 0.73 ms | 5.62 ms | 105.5 ms | not run |
| synthetic | 16 | 0.95 ms | 5.82 ms | 95.8 ms | not run |
| partition | 2 | 0.24 ms | 0.88 ms | 28.3 ms | 0.19 ms |
| partition | 6 | 0.46 ms | 3.65 ms | 190.7 ms | 4.52 s |
| partition | 16 | 1.07 ms | 4.71 ms | 100.7 ms | not run |

Greedy and greedy plus annealing stay under 6 ms per day across the whole range
tested. The ILP stays in roughly the 30 to 190 ms range for every n from 2 to 16,
because these are small combinatorial problems that CBC solves quickly regardless
of n in this range. Brute force is the outlier: it takes about 12 to 19 seconds per
day at n = 6 on synthetic days (18.27, 19.43 and 12.95 seconds across the three
repetitions) and about 1.9 to 4.5 seconds at n = 6 on PARTITION days, against under
2 milliseconds at n = 2. This is the exponential blow-up expected from the brute
force's enumeration of every start-or-drop combination, and it is why brute force is
only used up to n = 6, as a cross-check for the ILP, not as a production method.

## 3. Annealing iteration budget tuning and cooling ablation

### Iteration budget tuning

Source: `experiments/part2/sa_budget_tuning.py`, writing `sa_budget_tuning.csv` and
`sa_budget_tuning.png`. Synthetic days, illustrative prices. 300 days with no
budget, 150 days with a binding budget, for I in {100, 300, 1000, 3000, 10000} with
geometric cooling. Days where the ILP was not proven optimal are excluded (none
were, in either group).

Days with no import budget:

| I | Mean gap | p95 gap | Mean abs gap (Rs) | Runtime (ms) | Meets 3% target |
|---|---|---|---|---|---|
| 100 | 1.80% | 8.66% | 3.39 | 1.01 | yes |
| 300 | 1.68% | 8.32% | 3.19 | 1.89 | yes |
| 1000 | 0.27% | 1.82% | 0.56 | 4.93 | yes |
| 3000 | 0.14% | 0.93% | 0.26 | 13.67 | yes |
| 10000 | 0.14% | 0.91% | 0.29 | 45.48 | yes |

Days with a binding import budget:

| I | Mean gap | p95 gap | Mean abs gap (Rs) | Runtime (ms) | Meets 3% target |
|---|---|---|---|---|---|
| 100 | 15.66% | 84.28% | 21.12 | 1.15 | no |
| 300 | 13.25% | 76.82% | 18.53 | 2.10 | no |
| 1000 | 10.22% | 68.48% | 13.10 | 5.47 | no |
| 3000 | 10.80% | 68.48% | 14.49 | 16.26 | no |
| 10000 | 9.73% | 64.53% | 11.88 | 49.60 | no |

I = 100 already meets the 3 percent target on days with no budget, which is why the
handoff's tuning rule (the smallest I that meets T2) picks it, and this is the value
the user confirmed keeping (open question 16). Larger I keeps improving the
unconstrained gap (down to 0.14 percent at I = 3000 and I = 10000), but on budget
days the gap never gets close to 3 percent even at I = 10000, and it is not
monotonic in I (it rises slightly from 10.22 percent at I = 1000 to 10.80 percent at
I = 3000 before falling to 9.73 percent at I = 10000). This supports the conclusion
in section 1: the budget-day gap comes from the dropping step choosing different
jobs than the ILP, not from too little annealing, so more annealing iterations
cannot close it on their own.

### Cooling ablation

Source: `experiments/part2/sa_cooling_ablation.py`, writing
`sa_cooling_ablation.csv` and `sa_cooling_ablation.png`. Synthetic days with no
import budget, illustrative prices, 300 days, geometric cooling against logarithmic
cooling at equal iteration budgets I, with t0 = 50 Rs, alpha = 0.995 and the log
constant c = 50 Rs from `config/stage_c.yaml`.

| I | Cooling | Mean gap | p95 gap | Share optimal | Mean abs gap (Rs) | Runtime (ms) |
|---|---|---|---|---|---|---|
| 300 | geometric | 1.68% | 8.32% | 54.67% | 3.19 | 2.01 |
| 300 | log | 1.53% | 7.31% | 56.00% | 2.96 | 1.90 |
| 1000 | geometric | 0.27% | 1.82% | 80.67% | 0.56 | 5.08 |
| 1000 | log | 1.23% | 5.72% | 60.33% | 2.45 | 5.17 |
| 3000 | geometric | 0.14% | 0.93% | 88.33% | 0.26 | 13.93 |
| 3000 | log | 0.66% | 3.44% | 69.33% | 1.35 | 14.47 |

At I = 300 the two schedules are close, with logarithmic cooling slightly ahead.
From I = 1000 upward, geometric cooling pulls well ahead of logarithmic cooling at
the same runtime cost. As open question 17 notes, the log cooling constant c = 50 Rs
was not tuned, so the logarithmic result might improve with a different c; this is
still an open item.

## 4. Job-dropping comparison

Source: `experiments/part2/dropping_comparison.py`, writing
`dropping_comparison_summary.csv` and `dropping_comparison_days.csv`. Synthetic
days, illustrative prices, 200 days per budget fraction, I = 100. Three selectors
are compared: the knapsack DP, the value-density greedy, and the ILP, which decides
placement and dropping together.

| Budget fraction | Method | Kept value (Rs) | Kept value share | Mean dropped | Total cost (Rs) | Runtime (ms) | Dropping ran | Repair ran |
|---|---|---|---|---|---|---|---|---|
| 0.1 (tightest) | knapsack | 2290.29 | 89.08% | 1.31 | 389.48 | 2.10 | 68.5% | 0.0% |
| 0.1 | density | 2287.06 | 88.98% | 1.30 | 392.69 | 1.91 | 68.5% | 0.0% |
| 0.1 | ilp | 2518.62 | 98.43% | 0.17 | 201.38 | 95.53 | not applicable | not applicable |
| 0.3 | knapsack | 2485.52 | 98.95% | 0.125 | 182.03 | 1.35 | 9.0% | 0.0% |
| 0.3 | density | 2485.31 | 98.94% | 0.125 | 182.17 | 1.24 | 9.0% | 0.0% |
| 0.3 | ilp | 2506.70 | 100.00% | 0.00 | 161.65 | 93.43 | not applicable | not applicable |
| 0.5 (loosest) | knapsack | 2462.27 | 100.00% | 0.00 | 162.02 | 1.24 | 0.0% | 0.0% |
| 0.5 | density | 2462.27 | 100.00% | 0.00 | 162.02 | 1.15 | 0.0% | 0.0% |
| 0.5 | ilp | 2462.27 | 100.00% | 0.00 | 158.75 | 88.34 | not applicable | not applicable |

The knapsack DP and the value-density greedy keep almost the same value at every
budget fraction tested, within 0.1 percentage point of each other. This matches
open question 18: with only up to 12 jobs and a budget that is rarely very tight,
the two selectors rarely disagree. The repair loop (Section 5.5 of the handoff)
never ran in this data, because it is only needed when the non-additive weights
cause the chosen kept set to still exceed the budget after rescheduling, which did
not happen here at I = 100. Open question 18 reports that with I = 1000 the repair
loop ran on about 1.5 percent of the tightest-budget days; that figure is not in a
committed CSV, because this file keeps I = 100 throughout, per the user's decision
on open question 16.

The ILP keeps noticeably more value than either heuristic selector at the tightest
budget (98.43 percent against 89 percent), for the same reason as section 1: the
ILP can move a job into a cheaper slot rather than drop it, where the heuristic
pipeline drops at the current placement. At the loosest budget (0.3), where no
method needs to drop any job, the ILP's total cost (158.75 Rs) is still slightly
lower than the two heuristics (162.02 Rs), which is a small residual placement gap
between greedy plus annealing and the ILP, not a dropping effect.

The `max_import_over_budget_kwh` column is negative for every row (for example
minus 0.0056 kWh at the tightest budget), which means every method's actual imports
stayed under the budget, consistent with `test_budget_respected`.

## 5. Sensitivity to comfort weights

Source: `experiments/part2/sensitivity_omega.py`, writing `sensitivity_omega.csv`
and `sensitivity_omega.png`. Synthetic days with no import budget, illustrative
prices, 200 days. Every job's `defer_weight` is scaled by 0.5, 1.0 and 2.0 and
greedy plus annealing is compared with the ILP.

| Scale | Method | Energy cost (Rs) | Comfort cost (Rs) | Total cost (Rs) | Mean deferral (h) | Share deferred |
|---|---|---|---|---|---|---|
| 0.5 | greedy_sa | 122.77 | 13.66 | 136.43 | 0.70 | 37.45% |
| 0.5 | ilp | 121.17 | 12.34 | 133.51 | 0.70 | 37.95% |
| 1.0 | greedy_sa | 131.13 | 14.81 | 145.94 | 0.44 | 27.00% |
| 1.0 | ilp | 129.29 | 12.92 | 142.21 | 0.43 | 25.98% |
| 2.0 | greedy_sa | 142.16 | 10.74 | 152.91 | 0.20 | 13.50% |
| 2.0 | ilp | 140.11 | 10.33 | 150.44 | 0.20 | 13.86% |

As the comfort weight scale rises from 0.5 to 2.0, both methods defer fewer jobs
(the share of deferred jobs drops from about 37 percent to about 14 percent, and the
mean deferral drops from 0.70 to 0.20 hours), and the energy cost rises, because
jobs are kept closer to their preferred time instead of moving to cheaper or
solar-covered slots. Greedy plus annealing tracks the ILP closely at every scale,
within about 1.5 percent on energy cost and within a few tenths of an hour on mean
deferral. At scale 2.0 the two methods' share of deferred jobs is almost identical
(13.50 percent against 13.86 percent), closer than at the lower scales.

## 6. Sensitivity to flexibility windows

Source: `experiments/part2/sensitivity_windows.py`, writing
`sensitivity_windows.csv` and `sensitivity_windows.png`. Synthetic days, illustrative
prices, 200 days per budget group. Every job's window is widened or narrowed by the
same number of slots on each side (clipped to the day and to keep the preferred
start inside the window).

Days with no import budget (no job is dropped in this group, at any window delta):

| Window delta | Method | Mean energy cost (Rs) | Mean total cost (Rs) |
|---|---|---|---|
| -2 slots | greedy_sa | 137.33 | 147.84 |
| -2 slots | ilp | 136.18 | 145.83 |
| 0 (baseline) | greedy_sa | 131.13 | 145.94 |
| 0 (baseline) | ilp | 129.29 | 142.21 |
| +2 slots | greedy_sa | 131.00 | 146.00 |
| +2 slots | ilp | 128.78 | 142.08 |

Narrowing the windows by 2 slots raises the energy cost for both methods (jobs have
less room to reach a cheap or solar-covered slot); widening them by 2 slots lowers
the energy cost slightly further than the baseline.

Days with a binding import budget (dropping is active here):

| Window delta | Method | Mean total cost (Rs) | Mean dropped (of 200 days) | Jobs dropped in total |
|---|---|---|---|---|
| -2 slots | greedy_sa | 168.07 | 0.225 | 45 |
| -2 slots | ilp | 147.77 | 0.065 | 13 |
| 0 (baseline) | greedy_sa | 155.31 | 0.155 | 31 |
| 0 (baseline) | ilp | 135.45 | 0.010 | 2 |
| +2 slots | greedy_sa | 152.02 | 0.130 | 26 |
| +2 slots | ilp | 133.20 | 0.000 | 0 |

Widening the windows reduces how many jobs the heuristic drops, from 45 at -2 slots
to 26 at +2 slots out of 200 days, because jobs have more room to move into a
feasible slot before dropping is needed. The ILP drops far fewer jobs than the
heuristic at every window setting (13, 2 and 0, against 45, 31 and 26), and this gap
does not close even with wider windows. This is further evidence for open question
15: the heuristic's gap on budget days comes from dropping jobs that could have been
moved instead, and giving jobs more room to move (wider windows) only partly makes
up for not trying to move them before dropping.

## 7. NP-hardness discussion

Source: `experiments/part2/reduction_check.py`, writing `reduction_summary.csv` and
`reduction_check.csv`. PARTITION-derived days (synthetic construction from
Theorem 1 of the design report, not a measured day). 300 instances, 150 where a
partition exists (yes-instances) and 150 where it does not (no-instances), integers
drawn from 1 to 20, n from 2 to 8.

- The ILP agreement rate with the PARTITION dynamic-programming ground truth is
  100 percent (ilp_agreement_rate = 1.0): the ILP finds a feasible schedule with no
  dropped jobs exactly on the 150 yes-instances, and never on the 150 no-instances.
  No ILP solve failed to reach proven optimality. This is the experimental check for
  Theorem 1 (`test_reduction` in `tests/stage_c/test_reduction.py`, which also
  passes).
- On the 150 yes-instances, greedy alone finds a feasible, fully-kept schedule
  71.33 percent of the time.
- Greedy plus annealing (I = 100) finds a feasible, fully-kept schedule exactly
  71.33 percent of the time as well, the same rate as greedy alone. At this
  iteration budget, annealing's shift and swap moves did not recover any of the
  yes-instances that greedy already failed on.

The handoff expects greedy to fail on some yes-instances, since that is the point of
the hardness argument: a polynomial-time construction method is not guaranteed to
find a feasible schedule even when one exists, because the underlying decision
problem is NP-hard (PARTITION reduces to it, Theorem 1). The 71.33 percent success
rate is the measured size of that effect on this generator; it is not itself a proof
of hardness, which rests on the reduction, not on this experiment.

Section 2 above gives a separate, timing-based illustration of the same point: the
exact brute-force method's runtime grows from under 2 milliseconds at n = 2 to
several seconds at n = 6 on PARTITION-derived days, which is the expected effect of
enumerating every start-or-drop combination on a hard combinatorial problem,
although the ILP (which uses branch and bound, not full enumeration) stays fast on
these particular small instances.

## 8. Known limitations and decisions recorded here

- Open question 14 (which T2 group is the headline result): decided as days with no
  import budget. Days with a binding budget are reported separately in section 1 as
  a known gap, not folded into the T2 pass or fail.
- Open question 15 (the heuristic drops jobs instead of moving them into solar
  hours): decided to leave the Section 5.6 algorithm unchanged. This is recorded
  here as a known limitation. Sections 1, 3, 4 and 6 above all show the same effect
  from different angles: the ILP drops far fewer jobs than greedy plus annealing on
  every budget-constrained experiment, because the ILP solves placement and dropping
  together and the heuristic pipeline solves them in sequence.
- Open question 16 (the annealing iteration budget I): decided to keep I = 100 in
  `config/stage_c.yaml`. All numbers in this file use I = 100. Section 3 shows that a
  larger I would improve the unconstrained gap further, but would not bring the
  budget-constrained gap under the T2 target, so it would not change the conclusion
  in open question 14.
- Open question 17 (the log cooling constant c = 50 Rs was not tuned) is still open.
- Open question 18's figure on how often the repair loop runs at I = 1000 is not
  reflected in any CSV in this folder, since I = 1000 was not run for this file.
- Open question 12 (Stage A's `load_home` does not exist yet) is still open. Every
  number in this file is from the synthetic day generator, not from a real home.
- Open question 4 (the knapsack weight unit of 0.01 kWh) is still open, pending real
  daily budgets.
