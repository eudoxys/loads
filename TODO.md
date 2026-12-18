# Totals

- [x] Read residential, commercial, industrial, and agricultural load data from NREL

- [x] Collect county-level totals

- [x] Aggregate counties total loads to geographic nodes such as WECC240 busses

- [x] Change training from {RES,COM}stock weather to NSRDB weather

- [x] Read solar and wind DG (rooftop solar is EIA-861M small-scale PV
  allocated to counties by sector and shaped hourly by `eudoxys/dgen`, used
  through `loads.DG` and in `Residential`/`Commercial`; `loads.dgen` is legacy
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
