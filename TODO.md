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
  first (#86); the same correction for the `industry` catalog is
  eudoxys/industry#15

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
