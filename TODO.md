# Totals

- [x] Read residential, commercial, industrial, and agricultural load data from NREL

- [x] Industrial and agricultural load from `eudoxys/industry` (EIA-scaled,
  NAICS shapes) and public-service load from `eudoxys/public_services` in
  `Total` (`loads/industrial.py`, `loads/agricultural.py`, `loads/total.py`;
  #82)

- [ ] Find a non-electric source for `Industrial`/`Agricultural` (#87),
  then remove the deprecated `loads/industry.py` and `loads/agriculture.py`
  (#88; DESIGN decisions 4b, 4c)

- [ ] Replace the assumed industrial-billed water share (0.5, DESIGN
  decision 4d, `loads/README.md`) with state data where they exist, CA
  first (#86): compare `Industrial` + `Agricultural` + `public_services`
  water with EIA-861 industrial + commercial sales by state. The same
  correction for the `industry` catalog, which scales its facility energy
  to the full industrial sales, is eudoxys/industry#15

- [ ] Replace the model energy in `loads/wecc/county_mwh.csv` with EIA-861M
  retail sales allocated to counties, then rebuild `county_cf.csv`,
  `wecc_estimate.csv.gz` and the node estimates (#75)

- [ ] Use reported site energy for large plants, such as the Morenci and
  Safford copper mines in Arizona: subtract it from the state's EIA
  industrial sales before the inventory is scaled, and put it in the
  plant's county (#77)

- [ ] Correct the commercial floor area where the OpenEI inventory is short
  of the CBECS 2018 floorspace (Mountain division: 63%; AZ and UT commercial
  load is 23% below EIA sales), e.g., scale it to the CBECS division
  floorspace (`loads/README.md`, *Commercial coverage by state*)

- [ ] Correct the ComStock electricity intensity where it exceeds CBECS 2018
  (Pacific division: 17.7 vs 11.7 kWh/sf; CA commercial load is 39% above
  EIA sales), by building type and division, or use a later ComStock release

- [ ] Find the cause of the CA residential excess (21% above EIA residential
  sales net of DG)

- [ ] Run `loads/_validate/validate_eia_classes.py` for all WECC states

- [x] Add the `public_services` loads to `Estimator` training, so its
  `elec_total_MW` matches `Total` (DESIGN decision 3c; `loads/estimator.py`)

- [x] Add large data centers (`eudoxys/datacenters`, `loads.datacenter`, #49)

- [x] Collect county-level totals

- [x] Aggregate counties total loads to geographic nodes such as WECC240 busses

- [x] Change training from {RES,COM}stock weather to NSRDB weather

- [x] Read solar and wind DG (rooftop solar is EIA-861M small-scale PV
  allocated to counties by sector and shaped hourly by `eudoxys/dgen`, used
  through `loads.DG` and in `Residential`/`Commercial`/`Industrial`/`Agricultural`; `loads.dgen` is legacy
  and unused; wind is not done)

- [x] Calculate net loads

- [x] Calibrate net loads w.r.t. EIA energy use at state level and regional
  peaks (see `loads.calibrate`)

- [x] Produce 95th percentile samples from TSGAM (see `samples` and
  `percentile` in `loads.estimator.EstimatorConfig`)

# Clustering

- [x] Singular-value decomposition of county loads

- [x] k-means clustering of SVD U-matrix to 99% of power spectrum

- [x] Cluster review notebook (`_explore/explore_clusters_marimo.py`)

- [x] Generate `_explore/explore_clusters.csv` for all counties, all total
  fields, for k from 2 to 10

# TSGAM

- [x] Normalize dependent variable to max

- [x] Process TSGAM using `temperature_degF` and `humidity_pc` exogenous variables

- [x] Add Bennet's holdout algorithm

- [x] Find optimal models for medoid counties

- [x] Check optimal models for random counties to see if they match medoid county optimal models

# Reconciliation

- [ ] Add Bennet's reconciliation methodology to package

# Archive

- [ ] Update the archive with the data from the latest release

# Agent skill

- [x] Agent skill and `loads.skill` helpers for using `loads` in larger
  workflows (`loads/skill/`, merged from `eudoxys/loads-skill`)

- [x] Readers for the precomputed WECC county and node estimates
  (`loads.skill.wecc`)
