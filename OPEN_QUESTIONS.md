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
