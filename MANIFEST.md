# MANIFEST

Map of the `eudoxys/loads` repository. Every tracked file is covered by
one row or glob below; check with `python .github/check_manifest.py`.
Update this file in the same PR that adds, moves, or deletes a file.

## Start here

1. `CLAUDE.md` — conventions, known rough edges, working rules
2. `DESIGN.md` — design, numbered decisions, planned work for version 1
3. `loads/__init__.py` — package docs (spec, "What is not promised", columns, data-flow diagram)
4. `loads/total.py` — `Total`, the 2018 sector sum (nothing more)
5. `loads/estimator.py` — `Estimator`, the prediction API (TSGAM), also used by the WECC estimate

## Task index

- Add a sector or data source: copy `loads/industrial.py` (sibling-package source, year argument, sector DG) or `loads/residential.py` (stock + scaling); wire it into `loads/total.py`; export in `loads/__init__.py`; add a test in `loads/_test/`; add rows here
- Change an output column: module docstring example, `loads/__init__.py` "Load data" section, `README.md`, `DESIGN.md` contracts table
- Add a CLI option or dataset: `loads/cli.py` (`_getdata`, parser), the class's annotated `__init__` argument (see `makeargs` in `CLAUDE.md`), `loads/__init__.py` Syntax section
- Change calibration: `loads/calibrate.py` (`Calibrate`, `CalibrateConfig`) and one module per method (`loads/_calibrate_energy.py`, `_calibrate_energypeak.py`, `_calibrate_peaks.py`, `_calibrate_hourly.py`); fast tests `loads/_test/test_calibrate_config.py`, `test_calibrate_panel.py`, `test_calibrate_energy.py`, `test_calibrate_synthetic.py`, `test_calibrate_peaks.py`, `test_calibrate_hourly.py`; August 2020 test `loads/_test/test_calibrate.py`; re-run `loads/_validate/validate_calibrate*.py` (method comparison: `validate_calibrate_methods.py`) and update `loads/_validate/README.md`; review EIA-930 calibration with `loads/_review/review_calibrated_{nodes,counties}_marimo.py`; update the skill (`loads/skill/SKILL.md`, `reference/api.md`, `reference/footguns.md`) and `loads/_test/test_skill_loads_api.py`
- Change estimator defaults (harmonics, holdout): `loads/estimator.py`; sweep with `loads/_explore/explore_estimator.py`; results in `loads/_explore/explore_estimator_clusters.csv`; review holdout folds for one county with `loads/_review/review_estimator_folds_marimo.py`
- Re-cluster counties: `loads/_explore/explore_clusters_marimo.py` writes `loads/clusters.csv`
- Regenerate WECC outputs: `loads/wecc/wecc_estimate.py` → `node_estimate.py`; DG scaling `loads/wecc/county_dg_scale.py`; monthly county energy `python3 -m loads.energy` (writes `loads/wecc/county_mwh.csv`, `county_cf.csv`). Hours of work: only when asked
- Review WECC calibration to EIA-930 BA load: `loads/_review/review_wecc_calibrate_eia930_marimo.py`; county BA factors `loads/wecc/county_ba.py` (+ `county_ba_overrides.csv`); BA targets `loads/_test/data/ba_minmax_target.csv`
- Fix a test: tests and the module they cover are paired in the tables below; `loads/_test/README.md` says what each downloads
- Change a behavior the agent skill documents: update `loads/skill/SKILL.md` and `loads/skill/reference/` (usually `api.md`, `footguns.md`) and `loads/_test/test_skill_loads_api.py` in the same PR
- Update docs: docstrings, then `make docs` (output `docs/` is not committed)
- Release: `pyproject.toml` version and keywords; `DESIGN.md` "Release (version 1)"; the eudoxys-package skill checklist

## Package

| Path | Purpose | Notes |
|---|---|---|
| `loads/__init__.py` | package docs, module list | pdoc landing page; no re-exports yet (see `DESIGN.md`) |
| `loads/cli.py` | `loads` command, `main()` | entry point `loads`; `viewer`/`test`/`help`/`info` not functional |
| `loads/resstock.py` | `RESstock`: raw NREL ResStock 2018 end uses by building type | downloads OEDI S3; archive use tested by `_test/test_archive.py` |
| `loads/comstock.py` | `COMstock`: raw NREL ComStock 2018 end uses by building type | downloads OEDI S3; archive use tested by `_test/test_archive.py` |
| `loads/units.py` | `Units`: Census housing units (a `float`) | scales residential; tested by `_test/test_units.py` |
| `loads/floorarea.py` | `Floorarea`: OpenEI commercial floor area | scales commercial; tested by `_test/test_floorarea.py` |
| `loads/residential.py` | `Residential`: ResStock → `elec_*_MW`/`nonelec_*_MW`; `elec_dg_MW` from `eudoxys/dgen` unless `dgen=False` (#76) | cache `R.csv.gz` v1 (stock PV); archive use tested by `_test/test_archive.py`; sector DG by `_test/test_sector_dg.py` |
| `loads/commercial.py` | `Commercial`: ComStock → `elec_*_MW`/`nonelec_*_MW`, plus buildings outside ComStock (CBECS, #79) | cache `C.csv.gz` v2 (ComStock only, stock PV); archive use tested by `_test/test_archive.py`; unmatched load by `_test/test_commercial_unmatched.py`; `elec_dg_MW` from `eudoxys/dgen` unless `dgen=False` (#76), tested by `_test/test_sector_dg.py` |
| `loads/industrial.py` | `Industrial`: hourly county industrial load (without NAICS 11) of a year from `eudoxys/industry`, NAICS shapes; `elec_dg_MW` its share of the `dgen` industrial DG (#82); `Industrial.table()` state-wide county averages (CLI without `-C`) | cache `I_{year}.csv.gz` v3 (no DG); `WATER_SHARE` deduction of industrial-billed water (decision 4d) and `DATACENTERS` deduction of industrial-billed data centers (decision 4e); tested by `_test/test_industrial_sectors.py` |
| `loads/agricultural.py` | `Agricultural` (subclass of `Industrial`): the NAICS 11 load | cache `A_{year}.csv.gz` v3; tested by `_test/test_industrial_sectors.py` |
| `loads/README.md` | modeling notes with their numbers: data flow diagram, EIA data and customer classes, commercial coverage by state and the CBECS division scaling (decision 3e), site loads (decision 22), water and wastewater double count and its correction (decision 4d), data centers, industrial and agricultural loads, industrial DG, public services in `Total`, `Total` vs `Estimator`, deprecated modules | read before changing the industrial, agricultural or public-service loads |
| `loads/_industry_load.py` | `county_load()`, `county_table()`, `industrial_sales()` (private): `industry.Inventory` (EIA sales less industrial-billed water and, from `datacenters.Datacenters.industrial_MWh`, data centers) × `industry.LoadShape` by NAICS code; non-electric from the deprecated modules | imports the `industry` package, not `loads.industry`; tested by `_test/test_industrial_sectors.py` |
| `loads/industry.py` | deprecated `Industry`: NREL county industrial energy, flat shape, without NAICS 11 | 2014 data; `DeprecationWarning`; still read for `Industrial` non-electric columns; NAICS 11 is in `Agriculture` (tested by `_test/test_sector_overlap.py`) |
| `loads/agriculture.py` | deprecated `Agriculture`: NREL county agricultural energy (NAICS 11), flat shape | 2014 data; `DeprecationWarning`; end-use rows only, subtotal rows left out |
| `loads/transportation.py` | `Transportation`: stub | raises `NotImplementedError`; `Total` uses the `public_services` transit |
| `loads/datacenter.py` | `Datacenter`: hourly load of a county's listed data centers by year from `eudoxys/datacenters`; `Datacenter.table()` county averages (CLI without `-C`) (#49) | no cache of its own; DESIGN decision 21; tested by `_test/test_datacenter.py` |
| `loads/dgen.py` | legacy `DG` hourly county DG from EIA-861M small-scale PV by load share, `DG.merge`, `SmallScaleSolar`, `compile()`; docstring says how to replace its results with `eudoxys/dgen` | not used by `loads` (DESIGN decision 10c; `loads.DG`, CLI `-G` and the skill use `eudoxys/dgen`); reads `wecc/county_mwh.csv` and, for `profile="dgen"`, `wecc/county_dg.csv.gz`; pinned by the legacy tests in `_test/test_skill_loads_api.py` |
| `loads/_sector_dg.py` | `replace_dg()` (private): `Residential`/`Commercial`/`Industrial`/`Agricultural` `elec_dg_MW` from the `eudoxys/dgen` sector DG (#76, #82) | imports the `dgen` package, not `loads.dgen`; tested by `_test/test_sector_dg.py` |
| `loads/_solar_estimator.py` | `SolarEstimator` (private) | not used by `DG` default path |
| `loads/_commercial_cbecs.py` | `factor()`, `calculate()`, `calculate_states()`: CBECS 2018 factor of the commercial buildings by state and by census division (private) | DESIGN decisions 3e, 3f; `python3 -m loads._commercial_cbecs` makes `commercial_cbecs.csv` and `commercial_cbecs_states.csv` again (downloads the 83 MB ComStock metadata and EIA-861 2018); tested by `_test/test_commercial_cbecs.py` |
| `loads/_sites.py` | `apply()`, `profile()`, `check()`, `default_sites()`: site loads in `Total` (private) | DESIGN decision 22, issue #77 |
| `loads/commercial_cbecs_states.csv` | the state factors and their inputs (GWh): sales, listed data centers in the sales, CBECS part, public buildings, computing, modeled buildings | curated; made by `loads/_commercial_cbecs.py`; packaged; decision 3f |
| `loads/commercial_cbecs.csv` | the division factors and their inputs (GWh) | curated; made by `loads/_commercial_cbecs.py`; packaged |
| `loads/_datacenter_remainder.py` | `county_load()`, `county_table()`, `remainder_energy()`, `county_share()`: data centers that are not listed, in the commercial sector of `Total` and `Estimator` (private, #92) | settings `Datacenter.UNLISTED` and `FLOORAREA_SHARE`; DESIGN decision 3d; `python3 -m loads._datacenter_remainder` calculates `OFFICE_AREA` again; tested by `_test/test_datacenter_remainder.py` |
| `loads/datacenter_atlas_matches.csv` | IM3 atlas rows (`atlas_id`, `type`) that are listed in `datacenters`, matched by operator, name and distance | used when `FLOORAREA_SHARE` < 1; described in `loads/README.md` |
| `loads/total.py` | `Total`: 2018 sector loads (with `public_services` in commercial and transportation) and their sum, nothing more; `Total.add_site()`, the site registry and the `industry` site data (decision 22) | cache `T_{fuel}_1h_sectors.csv.gz` v9, without the data center column and the unlisted data centers, which is added after it is read |
| `loads/estimator.py` | `Estimator`, `EstimatorConfig`: TSGAM by `"County ST"`, plus the data centers of each year | tested by `_test/test_estimator.py`, `_test/test_datacenter.py` |
| `loads/energy.py` | `Energy`: periodic county energy (MWh); `__main__` writes `wecc/county_mwh.csv`, `county_cf.csv` | sums `Estimator` estimates; tested by `_test/test_energy.py` (stubbed `Estimator`) |
| `loads/calibrate.py` | `Calibrate`: calibrates a standard `loads` frame (e.g., `Total`, `Estimator`) with the method its `CalibrateConfig` data chooses, same columns out; `CalibrateTotal`/`CalibrateNet`: the same for panels of county (`County ST`) or geohash total or net loads, DG from the config; re-exports the classes below and `CalibrationError` | tested by `_test/test_calibrate_config.py`, `_test/test_calibrate_panel.py` |
| `loads/_calibrate_error.py` | `CalibrationError` | private |
| `loads/_calibrate_fixed.py` | `fixed_load()`: checks and aligns a load that calibration leaves unchanged (data centers) | private; tested by `_test/test_datacenter.py` |
| `loads/_calibrate_energy.py` | `CalibrateEnergy`: proportional scale of each unit to period or monthly net energy, DG fixed (from the skill's `scale_to_energy`/`scale_monthly`) | private; tested by `_test/test_calibrate_energy.py` |
| `loads/_calibrate_energypeak.py` | `CalibrateEnergyPeak`: convex net-load shaping to state energy + regional peaks (cvxpy) | private; tested by `_test/test_calibrate_synthetic.py`, `_test/test_calibrate.py` |
| `loads/_calibrate_peaks.py` | `CalibratePeaks`: per-interval affine map of load percentiles to observed peaks/troughs (no solver) | private; tested by `_test/test_calibrate_peaks.py` |
| `loads/_calibrate_hourly.py` | `CalibrateHourly`: proportional disaggregation of hourly (EIA-930) BA demand to counties, `.allocate` to nodes | private; tested by `_test/test_calibrate_hourly.py`; validated by `_validate/validate_calibrate_hourly.py` |
| `loads/cluster.py` | `Cluster`: SVD + k-means of county loads → medoids | used by `_explore/explore_clusters*.py` |
| `loads/normalize.py` | `Normalize`: imported (e.g. AMI) data → hourly `elec_*_MW` with optional groups and weather | tested by `_test/test_normalize.py` |
| `loads/aggregate.py` | `Aggregator`, `aggregate()`: counties → WECC240 nodes | reads `eudoxys/wecc240` over the network; see issue #15 |
| `loads/clusters.csv` | county → medoid map (`county_st,medoid`), k=6 on `elec_total_MW` | curated; written by `_explore/explore_clusters_marimo.py` |
| `loads/.gitignore` | ignores cache and scratch output | |

## Agent skill (`loads/skill/`)

The `loads.skill` subpackage: an agent skill for users of `loads` plus its
helpers. Conventions in `CLAUDE.md` ("Agent skill").

| Path | Purpose | Notes |
|---|---|---|
| `loads/skill/SKILL.md` | skill entry point: setup, the loop, modes, contract, footguns | read first for skill work |
| `loads/skill/reference/*.md` | data model, verified API, methodology, workflows, footguns, operations | must match the code; guarded by `_test/test_skill_loads_api.py` |
| `loads/skill/__init__.py` | `loads.skill` docs and re-exports | |
| `loads/skill/__main__.py`, `loads/skill/cli.py` | `python3 -m loads.skill` (JSON on stdout) | tested by `_test/test_skill_locations_export.py`, `test_skill_wecc.py` |
| `loads/skill/fetch.py` | `training` (`Total`), `series` (`Estimator`), `county_loads`, `batch`, `configure` | tested by `_test/test_skill_fetch_offline.py` (stubbed `Total` and `Estimator`) |
| `loads/skill/calibrate.py` | proportional scaling, `fit_energy_peak`, `shape_to_targets` (`CalibrateEnergyPeak` front end) | tested by `_test/test_skill_summarize_calibrate_aggregate.py` |
| `loads/skill/wecc.py` | readers for `loads/wecc/` estimates and DG | tested by `_test/test_skill_wecc.py` |
| `loads/skill/validate.py` | contract checks | tested by `_test/test_skill_validate.py` |
| `loads/skill/aggregate.py` | county → node allocation (`nearest_nodes`, `allocate`) | offline |
| `loads/skill/export.py` | CSV / GridLAB-D player export with `.meta.json` provenance | offline |
| `loads/skill/locations.py` | place names → `County` (`resolve`, `counties`) | offline (`fips`) |
| `loads/skill/schema.py` | column vocabulary and constants copied from `loads` | checked by `_test/test_skill_loads_api.py` |
| `loads/skill/summarize.py` | energy, peaks, load factor, profiles | offline |
| `loads/skill/timeaxis.py` | hourly UTC ranges, local-time conversion | offline |
| `loads/skill/examples/*.py` | worked examples; `offline_demo.py` runs without network | `offline_demo.py` run by `_test/test_skill_examples.py` |

## WECC estimate (`loads/wecc/`)

Maintenance scripts and their curated or generated data. Run from the folder
(`python3 loads/wecc/<script>.py`); they are not importable modules.
`loads/wecc/README.md` gives the provenance and data flow of every file, and
the rule to keep `county_dg*.csv.gz` until its users approve an update.

| Path | Purpose | Notes |
|---|---|---|
| `loads/wecc/README.md` | provenance and data flow of every file in `loads/wecc/`; how node-level dGen DG became `county_dg*.csv*`; keep `county_dg*.csv.gz` until its users approve an update | read before changing or regenerating any file here |
| `loads/wecc/wecc_estimate.py` | hourly 2018–2022 calibrated load of every WECC county | hours; writes `wecc_estimate.csv.gz` |
| `loads/wecc/wecc_estimate.csv.gz` | output of `wecc_estimate.py` (MW, `County ST` columns) | generated; 65 MB, don't read |
| `loads/wecc/wecc_total_estimate.py` | hourly 2018–2022 uncalibrated Estimator load of every WECC county (no energy scaling) | hours; PES GM 2027 medoid harmonics, own county cache; writes `wecc_total_estimate.csv.gz` |
| `loads/wecc/wecc_total_estimate.csv.gz` | output of `wecc_total_estimate.py` (MW, `County ST` columns, uncalibrated, with the CBECS scaling of decision 3e) | generated; 65 MB, don't read |
| `loads/wecc/wecc_total_estimate_marimo.py` | view `wecc_total_estimate.csv.gz` by state/county and year/month | marimo |
| `loads/wecc/node_estimate.py` | WECC240 node loads from the county estimate cache, or from a county load file (`--input`) | writes `node_estimate*.csv*` |
| `loads/wecc/node_estimate.csv.gz` | node hourly load (uncalibrated) | generated; 21 MB, don't read |
| `loads/wecc/node_estimate_cf.csv` | county → node contribution factors | generated by `node_estimate.py` |
| `loads/wecc/node_total.csv.gz` | WECC240 node calibrated total (gross) load 2018–2022 (MW), US counties only | saved from `_review/review_wecc_calibrate_eia930_marimo.py` (peak 1.0, trough 0.0); read by `_review/review_node_total_marimo.py` and `_validate/validate_calibrate_peaks_marimo.py`; 21 MB, don't read |
| `loads/wecc/ba_net.csv.gz` | calibrated net load of each of the 28 US WECC BAs 2018–2022 (MW) | saved from `_review/review_wecc_calibrate_eia930_marimo.py` (peak 1.0, trough 0.0); read by `_validate/validate_calibrate_peaks_marimo.py`; tested by `_test/test_county_ba.py`; 6 MB |
| `loads/wecc/node_calibrated_ba_hourly_net.csv.gz` | WECC240 node net load 2018–2022 (MW, hour-beginning UTC, 113 nodes) calibrated hourly to EIA-930 BA demand with `CalibrateHourly` (unscaled PV fixed, not clipped); first 8 hours of 2018 are `NaN` (incomplete BA demand) | the `form930_node_net.csv.gz` output of `_validate/validate_calibrate_hourly.py` (no options); 21 MB, don't read |
| `loads/wecc/node_estimate_total.csv.gz` | node hourly load from the uncalibrated `wecc_total_estimate.csv.gz` (PES GM 2027 harmonics, CBECS scaling of decision 3e) | generated by `node_estimate.py -i`; 21 MB, don't read |
| `loads/wecc/node_estimate_total_marimo.py` | view `node_estimate_total.csv.gz` by state/node and year/month | marimo; reads `wecc240` busses (sibling clone or GitHub) |
| `loads/wecc/county_dg_scale.py` | scales county PV to EIA small-scale solar | writes `county_dg_scaled.csv.gz`, `county_dg_scaling.csv` |
| `loads/wecc/county_dg_scaled.csv.gz` | county PV scaled by state/year (MW, positive) | generated; 22 MB, use `head`; not used by tests, validation or review (they use `county_dg.csv.gz`); read by `loads.skill` (`scaled=True`) |
| `loads/wecc/county_dg_scaling.csv` | state × year PV scale factors | generated by `county_dg_scale.py` |
| `loads/wecc/eia_smallscale_pv.csv` | EIA EPA Table 3.21 small-scale PV GWh by state, 2018–2022 | curated input to `county_dg_scale.py` |
| `loads/wecc/county_dg.csv` | county DG (MW, positive, 368 counties) from the nodal `dgen.csv.gz`, rebuilt in commit `fbdb767` | generated from `dgen.csv.gz` by the former nodal `dgen.compile()` (removed in PR #43); read by `county_dg_scale.py`; 82 MB, don't read |
| `loads/wecc/county_dg.csv.gz` | county DG (MW, positive, 369 counties) split from the nodal `dgen.csv.gz` by county model energy; not a copy of `county_dg.csv` (368 counties, values differ by up to 2.1 MW) | keep until its users approve an update (`loads/wecc/README.md`); read by `wecc_estimate.py`, the calibration test, validation, review and exploration notebooks, `loads.skill.wecc_dg` and the legacy `loads.dgen` (`profile="dgen"`); 18 MB, don't read |
| `loads/wecc/dgen.csv.gz` | NREL dGen distributed solar of 108 WECC240 nodes (kW), from `eudoxys/wecc240` `data/dgen.csv.gz` (commit `e803559`) | source of `county_dg.csv*`; no longer read by package code; 13 MB, don't read |
| `loads/wecc/county_mwh.csv` | monthly county model energy (MWh) from `Energy`/`Total` (TSGAM, before decision 20), all counties of the 13 states with WECC counties; not EIA retail sales (see `loads/wecc/README.md`) | generated by `python3 -m loads.energy` (PR #45) |
| `loads/wecc/county_cf.csv` | county share of state monthly energy | generated by `python3 -m loads.energy` |
| `loads/wecc/county_ba.py` | county → EIA-930 balancing authority factors from EIA-861 2018 utility sales and service territories, plus overrides | writes `county_ba.csv`; `--source DIR` reads local EIA-861 workbooks, else downloads from EIA |
| `loads/wecc/county_ba.csv` | WECC county BA participation factors (`county_st`, `ba`, `factor`, `method`) | generated by `county_ba.py`; tested by `_test/test_county_ba.py` |
| `loads/wecc/county_ba_overrides.csv` | curated county BA factors, with basis, replacing the fit where it is wrong | curated input to `county_ba.py` |

## Reference data

| Path | Purpose | Notes |
|---|---|---|
| `loads/caiso/*.csv` | CAISO reported hourly load 2019–2022 (PT, hour ending) | curated; validation reference; 0.5–0.9 MB each; no README yet |
| `loads/isone/*.xlsx` | ISO-NE SMD hourly 2020–2022 | curated; 8 MB each, don't read; not referenced by code |

## Tests, validation, exploration, review

| Path | Purpose | Notes |
|---|---|---|
| `loads/_test/README.md` | how to run tests, what they download | |
| `loads/_test/conftest.py` | cache location from `LOADS_CACHEDIR` | |
| `loads/_test/test_county_ba.py` | `wecc/county_ba.csv` factors, overrides, `ba_minmax_target.csv`, and the `county_ba.py` fit | fast, offline |
| `loads/_test/test_calibrate_config.py` | `CalibrateConfig` method selection and options; `Calibrate` on a synthetic `Total`-like frame with each method | fast, offline |
| `loads/_test/test_calibrate_panel.py` | `CalibrateTotal`/`CalibrateNet` on synthetic county and geohash panels with each method, DG of either sign and scale | fast, offline |
| `loads/_test/test_calibrate_energy.py` | `CalibrateEnergy` on synthetic counties, period and monthly targets, DG | fast, offline |
| `loads/_test/test_calibrate_peaks.py` | `CalibratePeaks` on synthetic hourly load and daily peaks/troughs, `basis`/`columns` options | fast, offline |
| `loads/_test/test_calibrate_synthetic.py` | `CalibrateEnergyPeak` on a small synthetic system | fast, offline |
| `loads/_test/test_calibrate_hourly.py` | `CalibrateHourly` on a small synthetic system | fast, offline (EIA-930 download stubbed) |
| `loads/_test/test_validate_calibrate_hourly.py` | the checks of `_validate/validate_calibrate_hourly.py` pass on a synthetic system and fail when it is perturbed | fast, offline |
| `loads/_test/test_calibrate.py` | `CalibrateEnergyPeak` on all WECC counties, August 2020 | network; skipped unless the cache holds the inputs |
| `loads/_test/test_archive.py` | classes download cache files from the cache archive instead of rebuilding | `Residential`/`Commercial` tests fast, offline (`file://` archive); others `network` (real archive, Alameda CA, about 25 MB) |
| `loads/_test/test_energy.py` | `Energy` with a stubbed `Estimator` | fast, offline |
| `loads/_test/test_commercial_unmatched.py` | `Commercial` unmatched load: CBECS allocation by `no_match` floor area, shape and totals (#79) | fast, offline (synthetic cache file) |
| `loads/_test/test_sector_dg.py` | `Residential`/`Commercial` replace the stock PV with the `dgen` sector DG (sign, net load, cache unchanged, `dgen=False`); `Estimator` asks for it only for DG/net `enduse` (#76) | fast, offline (synthetic cache files, stubbed `dgen.DG`) |
| `loads/_test/test_datacenter.py` | `Datacenter`; the data center sector of `Total` and `Estimator`; calibration with a fixed load, each method, frame and panel (#49) | fast, offline (package inventory, synthetic weather and training data) |
| `loads/_test/test_sites.py` | site loads: state total kept, replaced energy and share, `industry` site data and overrides, shapes, errors, registry and CSV, `Total` after the cache | fast, offline (synthetic data) |
| `loads/_test/test_commercial_cbecs.py` | CBECS division scaling: factor file, lookup, scaling, calculation, `Total` after the cache | fast, offline (synthetic data) |
| `loads/_test/test_datacenter_remainder.py` | unlisted data centers: energy balance, county spread, atlas, `Total` and `Estimator` (#92) | fast, offline (synthetic inventory, floor area and weather) |
| `loads/_test/test_units.py` | `Units` county selection: whole-name match, independent cities, Connecticut, no match (#89) | offline (synthetic cache files), except `test_every_county`, which is `network` (Census, 51 small files) |
| `loads/_test/test_floorarea.py` | `Floorarea` county selection, including one-row counties (#72) | fast, offline (synthetic cache file) |
| `loads/_test/test_sector_overlap.py` | deprecated `Industry` + `Agriculture` count NAICS 11 energy once | fast, offline (synthetic source files) |
| `loads/_test/test_industrial_sectors.py` | `Industrial`/`Agricultural`: NAICS split, shapes, non-electric, industrial DG split, `other` DG in neither, cache, deprecation warnings (#82) | fast, offline (synthetic `industry` sources, stubbed `dgen.DG`) |
| `loads/_test/test_estimator.py` | `Estimator` holdout, year handling and sampling | sampling and fold tests offline; the rest network (weather, stock data) |
| `loads/_test/test_skill_*.py` | `loads.skill` tests; `test_skill_loads_api.py` pins documented `loads` behavior | offline except `test_skill_network.py` (`LOADS_TEST_SKILL=1`) |
| `loads/_test/skill_synthetic.py` | synthetic county frames for the skill tests | |
| `loads/_test/test_normalize.py` | `Normalize` sources, groupings, hourly sums, weather merge | `test_nogroups` is `network` (NSRDB weather) |
| `loads/_test/ami.csv.gz` | anonymized hourly AMI meter data for `test_normalize.py` | curated; 44 MB gzip, don't open |
| `loads/_test/make_data.py` | builds `ami.csv.gz` from a raw AMI export (anonymizes ids) | needs the raw file; not a test |
| `loads/_test/data/README.md` | provenance of test data | |
| `loads/_test/data/*_target.csv` | monthly state energy, CAISO/WECC peak and EIA-930 BA min/max (`ba_minmax_target.csv`) targets | curated |
| `loads/_test/data/state_groups.csv` | county CAISO/WECC membership (0–1) | curated |
| `loads/_test/data/WECC_CAISO_hourly_load_2018-2022.csv` | cleaned EIA-930 WECC and CAISO hourly load (source of `peak_target.csv`) | curated; 2.6 MB, use `head` |
| `loads/_test/data/WECC_BA_hourly_load_2018-2022.csv` | cleaned EIA-930 hourly load of the 28 US WECC BAs (source of `ba_minmax_target.csv`; reference of `_validate/validate_calibrate_peaks_marimo.py`) | curated; 7.3 MB, use `head` |
| `loads/_validate/README.md` | validation question, inputs, procedure, results | update numbers when the model changes |
| `loads/_validate/validate_calibrate.py` | builds 2020 inputs and calibration in the cache | hours on an empty cache |
| `loads/_validate/validate_eia_classes.py` | 2018 model sectors vs EIA-861 retail sales by customer class, billing reclassification and CBECS floor area and intensity checks, by state (`--states`) | about 1 hour for AZ, CA, NV, OR, UT on an empty cache; results in `loads/README.md`, *Commercial coverage by state* |
| `loads/_validate/validate_calibrate_marimo.py` | calibrated 2020 CAISO load vs reported | `marimo run` |
| `loads/_validate/validate_calibrate_peaks_marimo.py` | calibrated net load vs EIA-930 demand for WECC (`wecc/node_total.csv.gz` − node DG) or a BA (`wecc/ba_net.csv.gz` vs `_test/data/WECC_BA_hourly_load_2018-2022.csv`): MAPE, MAE, RMSE, R², energy error | `marimo run` |
| `loads/_validate/validate_calibrate_methods.py` | the four `CalibrateConfig` methods on the 2018–2022 WECC county and WECC240 node panels (`CalibrateTotal`, unscaled PV fixed) vs the estimate and the state energy and CAISO/WECC peak targets: MAPE, MAE, RMSE, R² | about an hour; writes to the gitignored `loads/tests/calibrate_methods` |
| `loads/_validate/validate_calibrate_hourly.py` | `CalibrateHourly` on the 2018–2022 WECC estimate vs EIA-930 and `wecc240` node loads | about a minute |
| `loads/_validate/validate_estimator_marimo.py` | estimator holdout/harmonics by county | `marimo run` |
| `loads/_explore/README.md` | what each exploration produced | |
| `loads/_explore/explore_clusters.py` | medoids for k=2–10 on every `Total` column | writes `explore_clusters.csv` |
| `loads/_explore/explore_clusters.csv` | output of `explore_clusters.py` | generated; 1.7 MB, use `head` |
| `loads/_explore/explore_clusters_marimo.py` | choose clustering; saves `loads/clusters.csv` | `marimo run` |
| `loads/_explore/explore_estimator.py` | harmonic/holdout sweep on medoids | resumable; writes `explore_estimator*.csv` |
| `loads/_explore/explore_estimator.csv` | sweep results | generated |
| `loads/_explore/explore_estimator_clusters.csv` | best parsimonious harmonics per medoid and metric | generated; read by `wecc/wecc_estimate.py` |
| `loads/_explore/explore_estimator_marimo.py` | review the sweep | `marimo run` |
| `loads/_explore/explore_calibrate_marimo.py` | calibration weight sensitivity, August 2020 | `marimo run` |
| `loads/_review/review_loads.py` | review one county's `Total` or `Estimator` result | marimo |
| `loads/_review/review_commercial_marimo.py` | review `Commercial` | marimo |
| `loads/_review/review_wecc_estimate_marimo.py` | view `wecc/wecc_estimate.csv.gz` | marimo |
| `loads/_review/review_node_estimate_marimo.py` | view `wecc/node_estimate.csv.gz` | marimo |
| `loads/_review/review_node_total_marimo.py` | view `wecc/node_total.csv.gz` by year, month, node | marimo |
| `loads/_review/review_wecc_calibrate_eia930_marimo.py` | WECC county net load calibrated per BA to EIA-930 monthly min/max with `CalibratePeaks`; combined county table by year, month, state/BA, county; download buttons for 2018–2022 `county_total.csv.gz`, `county_net.csv.gz`, WECC240 node `node_total.csv.gz` (via `wecc/node_estimate_cf.csv`) and `ba_net.csv.gz` | `marimo run`; reads `wecc/wecc_estimate.csv.gz`, `wecc/county_dg.csv.gz` (unscaled DG), `wecc/county_ba.csv`, `_test/data/ba_minmax_target.csv` |
| `loads/_review/review_calibrated_nodes_marimo.py` | WECC240 node loads from `CalibrateHourly` (EIA-930 BA demand), optional year/month window | `marimo run`; inputs from `_validate/validate_calibrate_hourly.py` |
| `loads/_review/review_calibrated_counties_marimo.py` | `CalibrateHourly` county loads by state vs the estimate: scale/offset, energy/peak, MAPE/MAE/RMSE/R², optional year/month | `marimo run`; inputs from `_validate/validate_calibrate_hourly.py` |
| `loads/_review/review_estimator_folds_marimo.py` | `Estimator` holdout fold results (`fold=True`) for any state and county | `marimo run`; fits `N` models, needs NSRDB credentials |

## Examples

| Path | Purpose | Notes |
|---|---|---|
| `examples/county_total.py` | marimo notebook: calibrated WECC county totals | |
| `examples/county_total.csv.gz` | its output | generated; 54 MB, don't read |
| `examples/county_cf.csv` | input copy | identical to `loads/wecc/county_cf.csv` |
| `examples/county_dg.csv.gz` | input copy | identical to `loads/wecc/county_dg.csv.gz`; 18 MB |
| `examples/__marimo__/session/notebook.py.json` | marimo session state | don't read |

## Repository

| Path | Purpose | Notes |
|---|---|---|
| `README.md` | user overview, install, maintenance | |
| `CLAUDE.md` | assistant guidance | |
| `DESIGN.md` | package design | |
| `MANIFEST.md` | this file | |
| `TODO.md` | roadmap | |
| `CONTRIBUTING.md` | contributor guide: issues, approved-issue rule, pull requests | comment text must match `approved-issue.yaml` |
| `pyproject.toml` | packaging | version here; `package-data` is `*.py`, the skill's markdown, and the `loads/wecc` files the code reads (`county_mwh.csv`, `county_dg*.csv.gz`, `wecc_estimate.csv.gz`, `node_estimate.csv.gz`; about 126 MB) |
| `requirements.txt` | dependencies (dynamic) | sibling packages via `git+` |
| `Makefile` | `make docs` | `test` target is broken (no `./test/`) |
| `LICENSE` | MIT | |
| `COPYRIGHT.md` | copyright and DOE Office of Electricity acknowledgment | |
| `.gitignore` | Python ignores | |
| `.gitattributes` | line endings | |
| `.github/workflows/validate.yaml` | CI: pip install, pylint, pytest with coverage | non-editable install; uploads the `coverage-report` artifact; coverage settings in `pyproject.toml` |
| `.github/workflows/deploy-pages.yaml` | CI: `make docs` and the coverage report → GitHub Pages | runs after Validation passes on `main`; `/coverage/badge.json` feeds the README badge |
| `.github/workflows/assign-issues.yaml` | assigns new and unassigned issues to the owner | |
| `.github/workflows/approved-issue.yaml` | closes new contributors' PRs without an approved issue | `workflow_run` after the trigger below; runs from the default branch; never checks out PR code |
| `.github/workflows/approved-issue-trigger.yaml` | starts the approved-issue check for each opened, reopened, or edited PR | `pull_request`, read-only, runs no PR code |
| `.github/check_manifest.py` | checks this file against `git ls-files` | |

## Don't read

`docs/` (generated, not committed), `.venv/`, `.cache*`, `tests/`, `tsgam_test/`,
`**/__marimo__/` session files, and the data files marked "don't read" above
(use `head` or `pandas.read_csv(..., nrows=5)`).
