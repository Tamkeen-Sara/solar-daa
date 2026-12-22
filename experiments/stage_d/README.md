# Stage D real-data runner

This patch adds `experiments/stage_d/run_real.py`.

Run from the repository root after Stage A raw files or hourly caches exist:

```powershell
# One-home smoke test first
python experiments/stage_d/run_real.py --homes House9 --pv-kw 5 --n-caps 5

# Full PRECON set, using the same explicit PV design
python experiments/stage_d/run_real.py --pv-kw 5 --n-caps 15
```

The default is a zero-capacity battery. This is an integration/baseline run, not a
battery-sizing result. To run a battery design, provide all battery parameters
from the team's agreed catalogue, for example:

```powershell
python experiments/stage_d/run_real.py --homes House9 --pv-kw 5 `
  --battery-levels <N> --level-kwh <KWH_PER_LEVEL> --power-kw <KW> `
  --eta-charge <EFFICIENCY> --eta-discharge <EFFICIENCY> `
  --wear-rs-per-kwh <RS_PER_KWH> --n-caps 5
```

No battery parameters, battery prices, or capital costs are assumed by this
runner. It writes Stage B-compatible pickle tables for every configured policy
and CSV summaries under `data/processed/stage_b_tables_stage_d/` and
`results/stage_d/`. Partial-year homes are skipped using Stage A metadata.

For a full run, use the same PV/battery design and `--n-caps` consistently when
comparing policies. Run the one-home smoke test before launching all homes.
