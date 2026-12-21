# Part 2 (Stage C): Daily Scheduling and the Hard Sub-problem

This file explains how to install the dependencies, run the tests, run each
experiment script, and switch an experiment from synthetic days to real data.
It covers the part of the repository owned by Stage C: `src/stage_c/`,
`tests/stage_c/`, `experiments/part2/`, `results/part2/` and
`config/stage_c.yaml`. For the background and the full design, see
`CLAUDE_CODE_HANDOFF_Sana_Part2.md`. For the numbers behind the report, see
`results/part2/RESULTS_NOTES.md`. For open items, see `OPEN_QUESTIONS.md` under
"Stage C".

## 1. Installing dependencies

Requires Python 3.11 or newer. From the repository root:

```
pip install -e ".[team,test]"
```

This installs the project in editable mode with its base runtime
dependencies (numpy, pyyaml, matplotlib, and the Stage A and B dependencies),
the `team` extra (`pulp`, which includes the CBC solver used for Stage C's
ILP, and `scikit-optimize`), and the `test` extra (`pytest`, `hypothesis`),
all as listed in the shared `pyproject.toml`. Stage C needs `pulp` to solve
the ILP, so do not drop the `team` extra.

If you only want to run the experiment scripts and not the tests, drop
`test`:

```
pip install -e ".[team]"
```

## 2. Running the tests

From the repository root:

```
python -m pytest -q tests/stage_c
```

This runs all 77 tests in `tests/stage_c`, listed in Section 8 of the handoff
(feasibility properties, the ILP against brute force, the knapsack DP against
brute force, budget handling, the PARTITION reduction, determinism, and more).
On the development machine this takes about 52 seconds. Most of that time is
building and solving ILP models with CBC; the heuristics themselves are fast.

## 3. Running the experiments

Every script in `experiments/part2/` runs from the repository root with one
command, for example:

```
python experiments/part2/t2_optimality_gap.py
```

Each script writes its output to `results/part2/` as one or more CSV files
and, except for `reduction_check.py`, a PNG plot. Every script accepts
`--data synthetic` (the default) or `--data real --home <id>` (see section 4
below) and `--seed <int>` to change the base random seed; several also accept
script-specific options such as `--days` or `--n-max`, shown with
`--help`.

The timings below are rough, taken on the development machine with the
default options and I = 100 (the current `config/stage_c.yaml` value). They
are meant as a guide to what to expect, not an exact promise; CBC solve times
in particular vary with the machine. Re-run with the shell's own `time`
command if you need an exact figure on your machine.

| Script | What it writes | What it does | Rough time |
|---|---|---|---|
| `t2_optimality_gap.py` | `t2_optimality_gap_days.csv`, `t2_optimality_gap_summary.csv`, `t2_optimality_gap.png` | T2: mean optimality gap of greedy and greedy plus annealing against the ILP, on 500 days with no import budget and 500 days with a binding budget | roughly 1 to 2 minutes, mostly ILP solves |
| `t5_stage_c_runtime.py` | `t5_stage_c_runtime_days.csv`, `t5_stage_c_runtime_summary.csv`, `t5_stage_c_runtime.png` | T5: per-day runtime of greedy, annealing and the full `schedule_day` call, at hourly and 15-minute resolution. No ILP calls | well under a minute |
| `dropping_comparison.py` | `dropping_comparison_days.csv`, `dropping_comparison_summary.csv`, `dropping_comparison.png` | Compares the knapsack DP, the value-density greedy and the ILP as job-dropping selectors, at three budget fractions, 200 days each | roughly 1 minute, mostly ILP solves |
| `sensitivity_omega.py` | `sensitivity_omega.csv`, `sensitivity_omega.png` | Scales every job's `defer_weight` by 0.5, 1 and 2 and compares greedy plus annealing with the ILP, on 200 days with no budget | roughly 1 minute, mostly ILP solves |
| `sensitivity_windows.py` | `sensitivity_windows.csv`, `sensitivity_windows.png` | Widens or narrows every job's window by -2, 0 and +2 slots and compares greedy plus annealing with the ILP, on 200 days per budget group | roughly 1 to 2 minutes, mostly ILP solves |
| `sa_budget_tuning.py` | `sa_budget_tuning.csv`, `sa_budget_tuning.png` | Gap to the ILP and runtime of greedy plus annealing for I in 100, 300, 1000, 3000, 10000 | roughly 1 to 2 minutes, mostly ILP ground truth |
| `sa_cooling_ablation.py` | `sa_cooling_ablation.csv`, `sa_cooling_ablation.png` | Geometric against logarithmic cooling at equal iteration budgets I, on days with no budget | under a minute |
| `reduction_check.py` | `reduction_check.csv`, `reduction_summary.csv` | Theorem 1 check: the ILP against a PARTITION dynamic-programming ground truth on 300 instances, plus the greedy and greedy-plus-annealing success rate on the yes-instances | roughly 30 seconds |
| `runtime_vs_n.py` | `runtime_vs_n.csv`, `runtime_vs_n.png` | Runtime of greedy, greedy plus annealing, the ILP and brute force against the number of jobs (2 to 16), on synthetic and PARTITION-derived days | roughly 1 minute; brute force at n = 6 is the slow part, several seconds to over ten seconds per day |

Run the scripts one at a time, not together, if you want clean timing numbers
for T5 or the runtime experiment; running them at the same time will make
every measured time look slower than it really is.

Some scripts, such as `sa_budget_tuning.py` and `sa_cooling_ablation.py`,
print a recommended setting for `config/stage_c.yaml` but do not edit the
file themselves; any change to the configuration has to be made by hand, then
the affected scripts re-run.

## 4. Switching from synthetic to real data

Every script except `reduction_check.py` and `runtime_vs_n.py` accepts
`--data real --home <id>`, for example:

```
python experiments/part2/t2_optimality_gap.py --data real --home House9 --days 339
```

Real days come from Stage A (`load_home`) through `src/pipeline/real_days.py`:

- Only days with at least one movable job are used. Each seed picks one of them
  in a fixed shuffled order, so a run is reproducible; asking for more days than
  the home has reuses days.
- Solar is the home's PVGIS profile times `--pv-kw` (default 5 kW, illustrative,
  not sized), with no battery.
- The import price is flat over the day at the marginal price of the slab the
  month's demand falls in (Assumption A2, `config/tariffs.yaml`), and the buyback
  is the tariff's. `p_max` is the home's sanctioned load.
- `n_jobs` and `price_case` are ignored, because a real day has its own jobs and
  prices. Import budgets are set by each script exactly as for synthetic days.

Output goes to `results/part2/real/<home>_pv<kW>/`, so the synthetic results in
`results/part2/` are never overwritten, and plot titles name the home.

Only 7 of the 38 full-year PRECON homes have movable jobs (House9, House16,
House21, House29, House32, House36 and House37); a home without them is refused with a
message. `reduction_check.py` (PARTITION instances) and `runtime_vs_n.py` (an exact
number of jobs per day) do not apply to real days and say so.
