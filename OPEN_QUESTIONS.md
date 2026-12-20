# Open questions for Part 1

Each item names the file and field it goes into. Items marked **blocking** stop
an experiment from producing results until they are answered.

## 1. Tariff values (blocking for all Stage B experiments)

Fill these in `config/tariffs.yaml` from the current NEPRA domestic tariff
notification. Until they are filled, `policy_comparison.py` and `time_stage_b.py`
stop and print the list of null fields. No rate has been guessed.

| Field in `config/tariffs.yaml` | What is needed |
|---|---|
| `slab_mode` | `incremental` (each slab's units at its own rate) or `whole_bill` (all units at the rate of the slab of the total) |
| `protected.slabs[0..1]` rate | Protected energy rates in Rs per kWh for 1 to 100 and 101 to 200 units |
| `protected.fixed_charge_rs_per_kw` | Already Rs200 and Rs300 per kW in the template; please confirm |
| `standard.slabs[0..7]` rate | Standard energy rates in Rs per kWh for each slab up to above 700 units |
| `standard.fixed_charge_rs_per_kw[0..5]` | Fixed charge in Rs per kW per month for each slab (reported range Rs275 to Rs675) |
| `buyback_rs_per_kwh` | Net-billing export price (reported about Rs10 to 11) |
| `taxes_and_surcharges` | Optional. If it stays null, all bills exclude taxes and the report must say so. If you want taxes, tell me their structure (for example GST as a percent of energy plus fixed charge, plus fixed duties); the code currently refuses a non-null value rather than guess its meaning. |

## 2. Policy scenarios that the protected schedule does not cover (blocking for two scenarios)

- **`raised_250` (L = 250).** The protected schedule in the template ends at 200
  units, so a protected bill for 201 to 250 units is undefined. Stage B raises a
  clear error for this scenario and the policy table records it as not evaluated.
  Decide how the protected schedule extends to 250 units (for example, a third
  protected slab `[250, rate]` and a matching fixed charge row) and add it to
  `protected.slabs` and `protected.fixed_charge_rs_per_kw`.
- **`targeted_eligible` (L = inf, k = 0).** I bill a month as protected only when
  its imports also fit inside the protected schedule (at most 200 units).
  Months above that are billed on the standard schedule. Confirm that this is
  the intended meaning of the income-targeted subsidy, or give the rule.

## 3. Missing PRECON home and partial years

- **House35 is not in the public archives.** The opendata.com.pk mirror
  (`precon-house-31-42.rar`) contains House31 to House34 and House36 to House42.
  41 of 42 homes are processed. To get House35, request the full dataset through
  the form linked at https://web.lums.edu.pk/~eig/precon.html (or email
  ahmad.nadeem@lums.edu.pk), then save it as `data/raw/precon/House35.csv` and
  rerun `python experiments/part1/time_stage_a.py`.
- **Homes with fewer than 12 months:** House1 (11 months, no June), House6
  (7 months, from November 2018) and House38 (9 months, to February 2019).
  House30 has 17 months (January 2018 to May 2019); its monthly demand is the
  mean over both years for each calendar month. The synthetic policy experiment
  skips homes with fewer than 12 months. Decide whether to impute their missing
  months (and how) or keep them out of Stage B.
- **The public files are already cleaned.** Every home is on a complete 1-minute
  grid with no missing, duplicate, out-of-order or negative readings, so the
  cleaning report shows zeros. Gap handling is still implemented and tested.

## 4. Appliance roles and movable loads (please confirm)

PRECON meters sub-circuits, not single appliances. Real column names are in
`config/appliances.yaml` under `columns.precon`.

- **Few movable jobs.** Only 7 of 41 homes have a movable column: water pump
  `WP_kW` (House9, 21, 32, 36, 37) and laundry `Laundary_kW` (House16, 29).
  Irons are not metered separately in any home. The other 34 homes have no
  extracted jobs, so Stage C has nothing to shift there unless AC pre-cooling is
  enabled. Confirm this is acceptable for the report.
- **`WD_kW` (House31, House38)** is not defined in the PRECON paper. Both homes
  report one washing machine and one water dispenser in `metadata.csv`. It is set
  to `wd_unknown` with role fixed. If it is a washer, change its entry in
  `columns.precon` to `washing_machine`.
- **`Laundary_kW` thresholds.** Otsu gave 1.95 kW in House16 (the heater level)
  and 0.23 kW in House29. Please check the sample plots in
  `results/part1/job_extraction_samples/` and say whether to fix `theta_kw` for
  `washing_machine` instead of `auto`.

## 5. AC pre-cooling (decision needed)

`appliances.ac.enabled` is `false`, so all AC load is fixed. Treating whole AC
runs as movable jobs would overstate flexibility. Options: keep it fixed; or
model pre-cooling as a short movable block (for example, up to one slot earlier,
`flex_slots_before: 1`, `flex_slots_after: 0`) of a fraction of each run. Tell
me which, and the fraction if any. AC sample days are plotted for inspection.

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
- Jobs that cross midnight are truncated at the end of their start day (89 such
  jobs in total, mostly in one home; see `cleaning_report.csv`).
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
call instead.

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
