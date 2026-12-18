# `examples`: calibrated WECC county total loads

This folder holds one worked example of the `loads` package: a
[marimo](https://marimo.io) notebook that estimates the hourly electric
load of every WECC county for 2018–2022 and scales it each month to EIA
state energy, together with the inputs it reads and the output it wrote.

It shows how `loads.Estimator`, the `eia` and `fips` packages and the
`cache` package fit together on a full-WECC run. It is not a test, it is
not package data, and nothing in `loads` reads these files.

## Files

| File | Contents | Made by | Last changed |
|---|---|---|---|
| `county_total.py` | marimo notebook that writes the county totals (see [Method](#method)) | by hand; renamed from `notebook.py` in commit `28308e3` | `8ee5d5c` 2026-11-13 |
| `county_total.csv.gz` | hourly calibrated total (gross) electric load of 406 WECC counties (MW), columns `"County ST"`, index `timestamp`, 2018-01-01 00:00 to 2022-12-31 23:00 UTC (43,824 rows); 54 MB | `county_total.py` (saved as `county_totals.csv.gz`, renamed by hand in `28308e3`) | `28308e3` 2026-07-14 |
| `county_cf.csv` | each county's share of its state's monthly energy, January 2018 to December 2022, 734 counties of the 13 states that have WECC counties | copy of `loads/wecc/county_cf.csv` (`python3 -m loads.energy`) | `608b9c4` 2026-10-21 |
| `county_dg.csv.gz` | hourly county DG (MW, **positive**), 369 counties, 2018-01-01 07:00 to 2023-01-01 07:00 UTC; 18 MB | copy of `loads/wecc/county_dg.csv.gz` (former `loads.dgen` `compile()`) | `d25248b` 2026-05-19 |
| `__marimo__/session/notebook.py.json` | marimo's saved session (cell outputs) from the run that wrote `county_total.csv.gz` | marimo, automatically | `aac8516` 2026-07-14 |

`county_cf.csv` and `county_dg.csv.gz` are byte-for-byte copies of the
files in `loads/wecc/`. Their full provenance (sources, scripts, known
limits) is in [`loads/wecc/README.md`](../loads/wecc/README.md). In short:

- `county_cf.csv` is **model** energy, not EIA sales: each county's share
  of the summed `Total` TSGAM prediction of its state, as `Total` stood
  before DESIGN decision 20.
- `county_dg.csv.gz` is NREL dGen **node-level** distributed solar split
  among counties by model energy. It is not the `eudoxys/dgen` DG that
  `loads` now uses (DESIGN decisions 10b, 10c), it has no DG for 38 WECC
  counties, and its first 7 hours of 2018 are missing.

## Method

```mermaid
flowchart LR
    CF[county_cf.csv] --> MUL((×))
    EIA[("eia.HS861m<br/>state monthly tot_energy_mwh")] --> MUL
    DG[county_dg.csv.gz] -->|"monthly MWh"| MUL
    EST["loads.Estimator<br/>(county, 2018–2022)"] -->|"hourly elec_total_MW"| MUL
    EST -->|"monthly MWh (1/x)"| MUL
    MUL --> OUT[county_total.csv.gz]
```

For each WECC county $c$ in state $s$ (from `fips.Counties`, region
`WECC`), each month $m$ and each hour $t$ in $m$, the notebook computes

$$
P_c(t) = L_c(t)\,\frac{E_{s,m}\,f_{c,m} + D_{c,m}}{\sum_{t' \in m} L_c(t')}
$$

where

- $L_c$ is `elec_total_MW` of `Estimator("County ST",[2018,...,2022])`
  with the default `EstimatorConfig`, reindexed to the hourly UTC range and
  rounded to 0.001 MW;
- $E_{s,m}$ is `tot_energy_mwh` of `eia.HS861m(year,month)` for the state,
  that is, EIA-861M retail sales (all sectors, whole state);
- $f_{c,m}$ is the county's column in `county_cf.csv`;
- $D_{c,m}$ is the county's monthly sum of `county_dg.csv.gz` (0 when the
  county has no column).

Because $D$ is positive and is added to the energy target, $P$ is a
**gross** load (served load plus behind-the-meter solar), not a net load.
Monthly values are spread over the hours of the month by forward fill.

A county without a `county_cf.csv` column is left out of the output; a
county without DG is kept with zero DG. Both are reported as `ERROR:` lines
in the notebook output.

This differs from `loads/wecc/wecc_estimate.csv.gz`, which scales the same
kind of estimate to the **model** energy in `county_mwh.csv` plus DG. The
totals in this folder are scaled to **EIA state sales**.

## Running the notebook

Install `loads` and its sibling packages (see the top-level `README.md`)
and `marimo`, put NSRDB credentials in `~/.nsrdb/credentials.json`, then
run from this folder, since the notebook opens its inputs by relative path:

```bash
cd examples
marimo edit county_total.py     # interactive
marimo run county_total.py      # read-only app
```

With an empty cache this fits about 400 TSGAM models and downloads five
years of NSRDB weather per county: expect many hours. Each county's
estimate is cached by the `cache` package as
`loads/1/<ST>/<County>/Estimate_2018-2022.csv` (cache version 1); set
`refresh = True` in the setup cell to rebuild it.

The notebook writes `county_totals.csv.gz` (plural) in this folder. To
replace the checked-in output, rename it to `county_total.csv.gz`.

## Maintenance

**Regenerate only when asked.** The output is a curated 54 MB file, and a
rerun takes hours (see `CLAUDE.md`, "Working rules"). When it is
regenerated:

1. Copy `loads/wecc/county_cf.csv` and `loads/wecc/county_dg.csv.gz` into
   this folder first and check that they are identical
   (`cmp ../loads/wecc/county_cf.csv county_cf.csv`). Do not edit the
   copies here.
2. Run the notebook, rename its output, and commit the notebook, output and
   inputs together, with the reason in the commit message.
3. Update the "Last changed" column above and the `examples/` rows of
   `MANIFEST.md`.

**`county_dg.csv.gz` is frozen.** Do not replace it (here or in
`loads/wecc/`) until the people who use it have approved the update; see
the note at the top of `loads/wecc/README.md`.

**Adding or removing a file** here needs a row in this README and in
`MANIFEST.md` (`python .github/check_manifest.py` checks the latter).

Whether these large files stay in the repository, move to release assets,
or are regenerated on demand is DESIGN open question 3.

## Known discrepancies

Recorded here so they are not fixed silently (see `CLAUDE.md`):

- **`county_total.csv.gz` is older than its `county_cf.csv`.** The output
  was written on 2026-07-14 with the `county_cf.csv` of that date (723
  columns, with a duplicated `Pinal AZ.1` and no `Santa Cruz AZ`). PR #45
  (2026-10-21) replaced `county_cf.csv`: it adds `Santa Cruz AZ` and 11
  non-WECC counties, and changes some shares by up to 0.17 (Bernalillo NM).
  So `Santa Cruz AZ` is missing from the output (406 of the 407 WECC
  counties), and a rerun with the current inputs would change other
  counties too.
- **Missing hours.** Every column is `NaN` for 2018-01-01 00:00–02:00 UTC
  and for 2022-12-01 01:00 to 2022-12-31 23:00 UTC (746 hours). The
  December 2022 gap comes from forward-filling the monthly series: the
  `resample("1h").ffill()` of a series whose last label is 2022-12-01 00:00
  stops there. The cause of the first three `NaN` hours of 2018 has not
  been traced.
- **Output name.** The notebook writes `county_totals.csv.gz`; the
  checked-in file is `county_total.csv.gz`.
- **Session file name.** `__marimo__/session/notebook.py.json` is named for
  the notebook's old name; marimo writes `county_total.py.json` on the next
  run, and the old file can then be removed.
- **Cache pattern.** The notebook reads its cache after `cache.exists()`,
  not `cache.download()`. `exists()` is also true for a file that is only in
  the `cache` archive, so the read can fail (see `CLAUDE.md`, "Cache-first
  loading"). It also caches uncompressed `.csv`, unlike the package's
  `.csv.gz` files.
- **Uncaught estimate failure.** If `Estimator` raises for a county, the
  error is recorded but `load` still holds the previous county's frame, so
  that frame is scaled and saved under the failing county's name.
