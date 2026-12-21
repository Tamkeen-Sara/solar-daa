# Stage C experiments on real days: House9, PV 5 kW

Run on 2026-12-21 with `--data real --home House9` and default settings, except
`t2_optimality_gap.py --days 339` and `t5_stage_c_runtime.py --days 339` so that
no day is used twice (House9 has 339 days with movable jobs). Days come from
`src/pipeline/real_days.py`: PVGIS solar times 5 kW, no battery, tariff prices.
Budgets are set exactly as for the synthetic runs in `results/part2/`.

- **T2, days without a budget:** greedy and greedy plus annealing are within
  0.07 percent of the ILP on average and optimal on 97 percent of days. T2 is met.
- **T2, days with a binding budget:** the gap is large, as on synthetic days. The
  median gap is 18 percent and the mean absolute gap is Rs183 a day. The mean
  percentage (168) is inflated by days where the ILP cost is close to zero. Greedy
  drops 3.1 jobs a day against 2.1 for the ILP, so this is the same effect as
  Stage C item 15 in OPEN_QUESTIONS.md: the ILP moves jobs into solar hours
  instead of dropping them.
- **Dropping:** the knapsack DP and value-density greedy keep the same value. The
  ILP keeps far more (63 against 46 percent of drop penalties at fraction 0.3).
- **Annealing budget I:** I = 100 already meets T2 on days without a budget, as on
  synthetic days. A larger I does not help on budget days.
- **Cooling:** geometric reaches the optimum on every day at I = 3000; logarithmic
  does not improve on greedy.
- **Comfort weight and windows:** greedy plus annealing matches the ILP within
  Rs0.2 a day without a budget. With a budget, wider windows help the ILP a lot
  (it drops 1.05 jobs a day at +2 slots against 3.0 at -2) and greedy hardly at
  all, again because greedy drops at the current placement.
- **T5 runtime:** the full `schedule_day` with annealing takes 2.1 ms a day on
  average and 13.9 ms at most at hourly resolution, well within budget.

These are results for one home. Six other PRECON homes have movable jobs
(README_part2.md section 4).
