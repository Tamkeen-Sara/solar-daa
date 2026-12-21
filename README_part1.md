# Part 1: data pipeline, tariff and monthly planning

This part covers Stage A (data pipeline), the tariff module and Stage B (the
protected-status monthly planner). Stages C and D and `evaluate()` belong to
teammates. Open decisions and manual steps are listed in `OPEN_QUESTIONS.md`.

All commands run from the repository root.

## Setup

Python 3.11 or newer.

```
python -m venv .venv
.venv/Scripts/activate        # Windows; on Linux or macOS: source .venv/bin/activate
pip install -e ".[test]"
```

## Data

### PRECON (main load data)

The public mirror on opendata.com.pk has direct downloads (CC0). Download the
four archives and the metadata file into `data/raw/precon/archives/`:

```
mkdir -p data/raw/precon/archives && cd data/raw/precon/archives
B=https://opendata.com.pk/dataset/87ff73c8-4dd8-4247-9031-b3f1a4ee5cbc/resource
curl -LO $B/19f7fa4d-bcfd-428b-8644-e181cd2927bf/download/precon-house-1-10.rar
curl -LO $B/8a1d7e4d-f585-4741-8e9a-488e58d95dab/download/precon-house-11-20.rar
curl -LO $B/d778a997-6aa5-4f9b-af2f-1fa4d2ea4b14/download/precon-house-21-31.rar
curl -LO $B/54367ef0-2113-479a-b446-b82053963863/download/precon-house-31-42.rar
curl -LO $B/5bf71f89-6e38-4325-b021-d9121400c355/download/metadata.csv
```

Extract every archive into `data/raw/precon/` so that the files sit at
`data/raw/precon/House1.csv` and so on (`bsdtar -xf <archive>`, 7-Zip or WinRAR
all work). House35 is not in the public archives and is left out; see `OPEN_QUESTIONS.md`.

### PVGIS (solar)

Fetched automatically on the first build and cached in `data/raw/pvgis/`. PVGIS
SARAH3 does not cover Lahore, so PVGIS-ERA5 is used.

### REWDP and World Bank stations

Manual downloads, not needed yet. Steps are in `OPEN_QUESTIONS.md`.

## Building the caches

```
python experiments/part1/time_stage_a.py               # all homes, hourly slots
python experiments/part1/time_stage_a.py --slot-hours 0.25   # 15-minute slots
```

This builds `data/processed/{home_id}_{slot_minutes}.pkl` (a pickled `HomeData`)
and a `.meta.json` side file per home, and writes `results/part1/cleaning_report.csv`,
`homes_summary.csv` and `stage_a_timing.csv`.

From code:

```python
from src.stage_a.pipeline import build_home, load_home
home = load_home("House9")          # reads the cache, builds it if missing
home = build_home("House9", 0.25)   # rebuild at 15-minute slots
```

To share a cached home with teammates, send `data/processed/House9_60.pkl`; it
unpickles with `src.common.types` on the path.

## Tests

```
pytest                       # all tests
pytest tests/tariff tests/stage_a tests/stage_b
pytest -m "not data"         # skip the two tests that need the real PRECON files
```

The tariff and Stage B tests use `tests/fixtures/tariff_demo.yaml`, whose values
are illustrative and are not NEPRA rates.

## Experiments

Every script writes to `results/part1/`.

| Command | Output |
|---|---|
| `python experiments/part1/check_t6_conservation.py` | `t6_conservation.csv` (T6) |
| `python experiments/part1/time_stage_a.py` | `stage_a_timing.csv` (T5), `cleaning_report.csv`, `homes_summary.csv` |
| `python experiments/part1/bench_resampling.py` | `resampling_benchmark.csv`, `.png` |
| `python experiments/part1/compare_job_extraction.py` | `job_extraction_comparison.csv`, `job_extraction_sensitivity.csv`, `job_extraction_samples/` |
| `python experiments/part1/time_stage_b.py` | `stage_b_timing.csv` (needs a complete tariff) |
| `python experiments/part1/policy_comparison.py --tables synthetic` | `policy_comparison.csv`, `planner_comparison.csv`, plots (needs a complete tariff) |

`time_stage_b.py` and `policy_comparison.py` stop and list the null fields while
`config/tariffs.yaml` is incomplete. Once `evaluate()` exists, run
`policy_comparison.py --tables real` (file format in `OPEN_QUESTIONS.md`, item 9).

## Layout of this part

```
config/tariffs.yaml, appliances.yaml, policies.yaml
src/common/types.py       shared dataclasses (Job, HomeData, YearPlan)
src/common/tariff.py      load_tariff, bill, marginal_price, subsidy_proxy
src/stage_a/              cleaning, resample, jobs, solar, config, pipeline
src/stage_b/              planner (DP, greedy, fixed rule, enumeration), synthetic, policy
experiments/part1/        experiment scripts
results/part1/            tables, figures and RESULTS_NOTES.md
```
