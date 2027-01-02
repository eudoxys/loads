# `loads/wecc`: WECC estimate data and the scripts that make it

This folder holds the 2018–2022 WECC county and WECC240 node load estimates,
the inputs that were used to make them, and the maintenance scripts that
write them. The scripts are not importable modules. Run them from this
folder (`python3 <script>.py`). Most of them take hours on an empty cache.

The checked-in files are curated: regenerate them only when asked (see
`CLAUDE.md`). Some are package data (`pyproject.toml`): `county_mwh.csv`,
`county_dg.csv.gz`, `county_dg_scaled.csv.gz`, `wecc_estimate.csv.gz` and
`node_estimate.csv.gz`.

## Note on `county_dg*.csv.gz`: keep until an update is approved

`county_dg.csv`, `county_dg.csv.gz` and `county_dg_scaled.csv.gz` are
**not** the DG that `loads` now uses. Since DESIGN decisions 10b and 10c
(#76, PR #81), all DG in `loads` comes from `eudoxys/dgen`. These files come
from NREL dGen **node-level** distributed solar, split among counties by
model energy (see [DG provenance](#dg-provenance-node-level-dg-as-county-dg)).
They differ from `eudoxys/dgen` county by county, and they have no DG for 38
counties.

They are kept unchanged because existing results depend on them:

- `wecc_estimate.csv.gz` was rescaled with `county_dg.csv.gz`, and
  `node_estimate.csv.gz`, `node_total.csv.gz`, `ba_net.csv.gz` and
  `node_calibrated_ba_hourly_net.csv.gz` are derived from it;
- `wecc_estimate.py`, the calibration test (`_test/test_calibrate.py`),
  the validation scripts and notebooks (`_validate/validate_calibrate*.py`),
  the calibration review notebooks (`_review/review_wecc_calibrate_eia930_marimo.py`,
  `_review/review_calibrated_{counties,nodes}_marimo.py`),
  `_explore/explore_calibrate_marimo.py` and `examples/county_total.py`
  read `county_dg.csv.gz` (or its copy `examples/county_dg.csv.gz`);
- `loads.skill.wecc_dg` reads both `county_dg.csv.gz` and
  `county_dg_scaled.csv.gz`; `county_dg_scale.py` reads `county_dg.csv`.

**Do not replace or regenerate these files until the people who use them
have approved the update.** An update changes every result above. It must
come in its own pull request that says which results change and that
regenerates them or marks them stale. The legacy `loads.dgen` module
docstring explains how to build a replacement from `eudoxys/dgen` by hand.

## Data flow

Solid arrows show how the checked-in files were made. Files outside this
folder are shown with their path. Dotted arrows are inputs read over the
network.

```mermaid
flowchart TD
    %% sources
    NLR[("NREL dGen nodal distributed solar<br/>eudoxys/wecc240 data/dgen.csv.gz<br/>(2026-04-10, kW, 108 nodes)")]
    W240MAP[("eudoxys/wecc240<br/>data/county_nodes.csv<br/>county → one node")]
    W240BUS[("eudoxys/wecc240<br/>bus_gis.csv, county_node_map.csv,<br/>Canada/ Mexico/ node files")]
    EPA[("EIA Electric Power Annual<br/>Table 3.21 small-scale solar")]
    E861[("EIA-861 2018 workbooks")]
    E930[("EIA-930 BA demand<br/>_test/data/WECC_BA_hourly_load_2018-2022.csv<br/>_test/data/ba_minmax_target.csv")]

    %% county energy
    TOTAL["loads.Total (TSGAM, before decision 20)<br/>via loads.energy.Energy"] -->|"python3 -m loads.energy"| MWH[county_mwh.csv]
    TOTAL --> CF[county_cf.csv]

    %% DG
    NLR --> DGEN[dgen.csv.gz]
    DGEN -->|"former loads.dgen compile()"| CDG["county_dg.csv(.gz)"]
    W240MAP -.-> CDG
    MWH -->|"county share of its node's energy"| CDG
    CDG --> SCALE[county_dg_scale.py]
    EPA --> EIAPV[eia_smallscale_pv.csv] --> SCALE
    VALX[("validation load matrix<br/>calibrate_X_2020.csv.gz (cache)")] --> SCALE
    SCALE --> CDGS[county_dg_scaled.csv.gz]
    SCALE --> CDGF[county_dg_scaling.csv]

    %% county estimates
    EST["loads.Estimator<br/>(medoid harmonics)"] --> WE[wecc_estimate.py]
    MWH -->|"monthly energy"| WE
    CDG -->|"+ monthly DG"| WE
    WE --> WECC[wecc_estimate.csv.gz]
    WE --> CACHE[("county estimate cache<br/>Estimate_2018-2022.csv.gz")]
    EST --> WTE[wecc_total_estimate.py] --> WTOT[wecc_total_estimate.csv.gz]

    %% nodes
    CACHE --> NE[node_estimate.py]
    W240BUS -.-> NE
    NE --> NODE[node_estimate.csv.gz]
    NE --> NCF[node_estimate_cf.csv]
    WTOT -->|"-i"| NE2["node_estimate.py -i"] --> NODET[node_estimate_total.csv.gz]

    %% BA factors and calibration
    E861 --> BA[county_ba.py]
    MWH --> BA
    OVR[county_ba_overrides.csv] --> BA
    BA --> CBA[county_ba.csv]
    WECC --> REV["_review/review_wecc_calibrate_eia930_marimo.py<br/>(CalibratePeaks per BA)"]
    CDG --> REV
    CBA --> REV
    E930 --> REV
    NCF --> REV
    REV --> NTOT[node_total.csv.gz]
    REV --> BANET[ba_net.csv.gz]
    WECC --> VAL["_validate/validate_calibrate_hourly.py<br/>(CalibrateHourly)"]
    CDG --> VAL
    CBA --> VAL
    E930 --> VAL
    NCF --> VAL
    VAL --> NCAL[node_calibrated_ba_hourly_net.csv.gz]
```

## Files

Commits and dates are the last change to each file on `main`. "PR #n"
refers to `eudoxys/loads`.

### DG

| File | Contents | Made by | Inputs | Last changed |
|---|---|---|---|---|
| `dgen.csv.gz` | NREL dGen hourly distributed (rooftop) solar of 108 WECC240 nodes, **kW**, positive, columns `<node geohash>_dist_solar`, 2018-01-01 07:00 to 2023-01-01 07:00 UTC | copied from `eudoxys/wecc240` `wecc240/data/dgen.csv.gz` as added there in commit `e803559` (2026-04-10); same nodes and hours, 2018 energy within 0.002% of that copy (341 of 4.7 million values differ by more than 1 kW) | NREL dGen | `0a65b09` 2026-05-08 |
| `county_dg.csv.gz` | county DG made from `dgen.csv.gz` (MW, positive), 369 counties, same hours | the former `loads.dgen` `compile()` (first in commit `0a65b09`, removed in PR #43) | `dgen.csv.gz`, `wecc240` `county_nodes.csv`, `county_mwh.csv` | `36535b0` 2026-05-08 |
| `county_dg.csv` | uncompressed variant of `county_dg.csv.gz`, rebuilt later: 368 counties (no Santa Cruz AZ), values differ by up to 2.1 MW | re-added in commit `fbdb767` | as above | `fbdb767` 2026-07-10 |
| `county_dg_scaled.csv.gz` | `county_dg.csv` scaled per state and UTC year to EIA small-scale solar, all 407 WECC counties (MW, positive) | `county_dg_scale.py` (PR #41) | `county_dg.csv`, `eia_smallscale_pv.csv`, the cached validation load matrix `loads/1/_validate/calibrate_X_2020.csv.gz` | `12378b6` 2026-10-21 |
| `county_dg_scaling.csv` | state × year factors of `county_dg_scaled.csv.gz` (`eia_GWh`, `wecc_share`, `target_GWh`, `model_GWh`, `factor`) | `county_dg_scale.py` | as above | `12378b6` 2026-10-21 |
| `eia_smallscale_pv.csv` | EIA estimated small-scale solar generation by state, 2018–2022, GWh, all sectors (Electric Power Annual Table 3.21), whole states | curated by hand (PR #41) | EIA | `12378b6` 2026-10-21 |
| `county_dg_scale.py` | script for the two files above | | | |

### County energy

| File | Contents | Made by | Inputs | Last changed |
|---|---|---|---|---|
| `county_mwh.csv` | monthly electric energy (MWh) of every county in the 13 states that have WECC counties (all of Texas and South Dakota, for example), January 2018 to December 2022 | `python3 -m loads.energy` (the `__main__` block of `loads/energy.py`) | `loads.energy.Energy`, which at the time summed the `elec_total_MW` of `loads.Total(state,county,date_range,samples=0)`, the TSGAM prediction that `Total` then made (removed by DESIGN decision 20) | `608b9c4` 2026-10-21 (PR #45, which fixed the duplicated `Pinal AZ.1`/missing `Santa Cruz AZ` columns) |
| `county_cf.csv` | each county's share of its state's monthly energy in `county_mwh.csv` | same | same | `608b9c4` 2026-10-21 |

These files are model energy, **not EIA retail sales**. For example, the
2018 energy in `county_mwh.csv` is 69.8 TWh for Arizona and 326.2 TWh for
California. Alameda CA has 10,991 GWh, against 11,630 GWh from today's
`Total` (which has since added the commercial load of buildings outside
ComStock, #79). See [Known discrepancies](#known-discrepancies).

### County and node load estimates

| File | Contents | Made by | Inputs | Last changed |
|---|---|---|---|---|
| `wecc_estimate.csv.gz` | hourly load of the 407 WECC counties, 2018–2022 UTC (MW): the TSGAM estimate rescaled month by month to `county_mwh.csv` + monthly `county_dg.csv.gz` (gross load) | `wecc_estimate.py` | `Estimator` with the MAPE-best medoid harmonics (`loads/clusters.csv`, `loads/_explore/explore_estimator_clusters.csv`), NSRDB weather, `county_mwh.csv`, `county_dg.csv.gz` | `608b9c4` 2026-10-21 |
| `wecc_total_estimate.csv.gz` | the same counties and hours, uncalibrated `Estimator` load (no rescaling, no DG); its commercial buildings are scaled to CBECS 2018 by census division (DESIGN decision 3e) | `wecc_total_estimate.py --refresh` (PR #68; rebuilt in PR #100) | `Estimator` with the PES GM 2027 Table II medoid harmonics | PR #100 2026-12-31 |
| `wecc_total_estimate_marimo.py` | viewer for `wecc_total_estimate.csv.gz` | | | |
| `node_estimate.csv.gz` | hourly load of 115 WECC240 nodes (US counties plus Canadian and Mexican node loads), uncalibrated, no DG | `node_estimate.py` | the raw county estimates in the `wecc_estimate.py` cache (`Estimate_2018-2022.csv.gz`, before rescaling), `wecc240` `bus_gis.csv`, `county_node_map.csv` and foreign node files | `608b9c4` 2026-10-21 |
| `node_estimate_cf.csv` | county → node factors of `node_estimate.py` (`county_st`, `node`, `cf`, `method`: 112 `bus`, 339 `nearest` rows) | `node_estimate.py` | `wecc240` busses and nearest-node map | `12378b6` 2026-10-21 |
| `node_estimate_total.csv.gz` | `node_estimate.py -i wecc_total_estimate.csv.gz` (with the CBECS scaling) | `node_estimate.py` (PR #67; rebuilt in PR #100) | `wecc_total_estimate.csv.gz` | PR #100 2026-12-31 |
| `node_estimate_total_marimo.py` | viewer for `node_estimate_total.csv.gz` | | | |

### Balancing authorities and calibrated outputs

| File | Contents | Made by | Inputs | Last changed |
|---|---|---|---|---|
| `county_ba.csv` | share of each WECC county's load served by each EIA balancing authority (`county_st`, `ba`, `factor`, `method`: 634 `eia861`, 17 `override`) | `county_ba.py` | EIA-861 2018 service territory, sales and short-form workbooks (the checked-in file used the mirror in `IMMM-SFA/electricity_entity_boundaries`), `county_mwh.csv` (2018 county energy used to fit counties), `county_ba_overrides.csv` | `2cd0daa` 2026-12-17 (PR #65) |
| `county_ba_overrides.csv` | hand-set factors, with the basis of each, for counties the fit gets wrong (e.g., Los Angeles CA split between CISO and LDWP) | curated | EIA-930, `loads/_test/data/state_groups.csv` | `2cd0daa` 2026-12-17 |
| `node_total.csv.gz` | calibrated total (gross) load of 113 WECC240 nodes, US counties only, 2018–2022 (MW) | saved from `_review/review_wecc_calibrate_eia930_marimo.py` (peak 1.0, trough 0.0): `CalibratePeaks` of each BA's county net loads to the EIA-930 monthly min/max, then counties → nodes with `node_estimate_cf.csv` | `wecc_estimate.csv.gz`, `county_dg.csv.gz` (unscaled, fixed), `county_ba.csv`, `_test/data/ba_minmax_target.csv` | `2cd0daa` 2026-12-17 |
| `ba_net.csv.gz` | calibrated net load of the 28 US WECC BAs (MW) | same notebook | same | `2cd0daa` 2026-12-17 |
| `node_calibrated_ba_hourly_net.csv.gz` | node net load calibrated hourly to EIA-930 BA demand (MW, 113 nodes; first 8 hours of 2018 `NaN`) | the `form930_node_net.csv.gz` output of `_validate/validate_calibrate_hourly.py` (no options): `CalibrateHourly`, then counties → nodes with `node_estimate_cf.csv` | `wecc_estimate.csv.gz`, `county_dg.csv.gz` (unscaled, fixed, not clipped), `county_ba.csv`, `_test/data/WECC_BA_hourly_load_2018-2022.csv` | `2cd0daa` 2026-12-17 |

### Scripts

| File | Writes |
|---|---|
| `wecc_estimate.py` | `wecc_estimate.csv.gz` and the county estimate cache |
| `wecc_total_estimate.py` | `wecc_total_estimate.csv.gz` (own cache) |
| `node_estimate.py` | `node_estimate.csv.gz`, `node_estimate_cf.csv`; with `-i`, `node_estimate_total.csv.gz` |
| `county_dg_scale.py` | `county_dg_scaled.csv.gz`, `county_dg_scaling.csv` |
| `county_ba.py` | `county_ba.csv` |

`county_mwh.csv` and `county_cf.csv` are written by `python3 -m loads.energy`.
`dgen.csv.gz` and `county_dg*.csv` have no script in the repository: the
`loads.dgen` code that made `county_dg*.csv` was replaced in PR #43 (see
`git show 36535b0:loads/dgen.py`).

## DG provenance: node-level DG as county DG

No county-level DG data was used to make any file in this folder. The
county DG files come from **node-level** NREL dGen solar, and the node
outputs map that DG to nodes again through a different county → node map.

1. **Node DG.** `dgen.csv.gz` is the NREL dGen distributed solar of 108
   WECC240 nodes (kW), copied from `eudoxys/wecc240` in May 2026.

2. **Node → county** (former `loads.dgen` `compile()`, commit `0a65b09`).
   Each WECC county is assigned to **one** node by the `wecc240`
   `data/county_nodes.csv` map (by county geohash), so 407 counties fall on
   86 nodes. Each month, a node's DG is split among its counties in
   proportion to their `county_mwh.csv` energy (the county's share of the
   node's monthly model energy). The result is converted from kW to MW and
   rounded to 0.001 MW. As a consequence:

   - only the 76 nodes that some county is mapped to contribute. In 2018
     they hold 8,590.8 GWh of the 15,207.4 GWh in `dgen.csv.gz` (56%). The
     DG of the other 32 nodes (6,616.6 GWh) is not in any county;
   - 10 of the mapped nodes have no DG in `dgen.csv.gz`, so their 38
     counties have **no DG**: Ada, Adams, Blaine, Boise, Camas, Canyon,
     Custer, Elmore, Gem, Gooding, Jerome, Lincoln, Owyhee, Payette, Twin
     Falls, Valley and Washington ID; Baker, Clackamas, Grant, Harney, Hood
     River, Malheur, Union and Wasco OR; Bernalillo, McKinley, San Juan and
     Torrance NM; Inyo, Kern, Mono, San Bernardino and Trinity CA; Juab and
     Millard UT; La Paz AZ; Esmeralda NV;
   - a county's DG follows its node's shape and its own energy share, not
     its own rooftops or weather;
   - the hours are those of `dgen.csv.gz`: 2018-01-01 07:00 UTC to
     2023-01-01 07:00 UTC, so the first 7 hours of 2018 have no DG.

   These numbers are reproduced from `dgen.csv.gz`, `county_dg.csv.gz` and
   the current `wecc240` `county_nodes.csv` (unchanged since it was created
   on 2026-04-17).

3. **County DG → state EIA totals** (`county_dg_scale.py`, PR #41). The
   counties missing from `county_dg.csv` get their state's DG profile in
   proportion to their 2020 gross load. Each state's DG is then scaled per
   UTC year to EIA small-scale solar times the WECC share of the state.
   `county_dg_scaled.csv.gz` is used only by `loads.skill.wecc_dg(scaled=True)`.
   The estimate, calibration, validation and review files all use the
   **unscaled** `county_dg.csv.gz`.

4. **County → node again.** `node_total.csv.gz` and
   `node_calibrated_ba_hourly_net.csv.gz` take county loads net of
   `county_dg.csv.gz` and allocate them to nodes with `node_estimate_cf.csv`.
   That file splits a county among its in-county load busses (by WECC240
   bus load) or assigns it to its nearest load node. This is not the
   `county_nodes.csv` map of step 2, so node DG is not returned to the node
   it came from. `node_estimate.csv.gz` and `node_estimate_total.csv.gz`
   have no DG.

DG from `eudoxys/dgen` (what `loads` uses now) is different. It is
allocated to every county from EIA-861M state small-scale solar by sector,
using roof area, housing units or floor area, and shaped by PVWatts with
each county's weather. For example, in 2018 `county_dg.csv.gz` has
174.7 GWh for Alameda CA and `eudoxys/dgen` has 568.5 GWh.

## Known discrepancies

- `wecc_estimate.py` (docstring step 2), `MANIFEST.md` (before this README)
  and the `loads.skill` WECC readers describe `county_mwh.csv` as EIA-861M
  retail sales allocated to counties. The file holds `Total`/`Energy` model
  energy (see [County energy](#county-energy)). So `wecc_estimate.csv.gz` is
  rescaled to model energy plus unscaled node-derived DG, not to EIA sales.
  Its docstring and the skill have not been changed yet.
- `county_dg.csv` and `county_dg.csv.gz` are not the same data (368 vs 369
  counties, values differ by up to 2.1 MW).
- Only `wecc_total_estimate.csv.gz` and `node_estimate_total.csv.gz` have the
  CBECS scaling of the commercial buildings, with the division factors of
  DESIGN decision 3e, not the state factors of decision 3f (see `TODO.md`).
  `wecc_estimate.csv.gz`, `node_estimate.csv.gz` and the calibrated files
  derived from them are from before it; `wecc_estimate.csv.gz` is rebuilt
  after `county_mwh.csv` holds EIA retail sales (see `TODO.md`).
- `examples/county_dg.csv.gz` and `examples/county_cf.csv` are copies of
  `county_dg.csv.gz` and `county_cf.csv`.
