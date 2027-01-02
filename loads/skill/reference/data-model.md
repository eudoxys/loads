# Data model

What a `loads` frame contains, in what units and conventions. Verified
against the `loads` source in this repository;
`loads/_test/test_skill_loads_api.py` guards the parts that can be checked
without data.

## Frames are DataFrames

Every accessor (`RESstock`, `COMstock`, `Residential`, `Commercial`,
`Industrial`, `Agricultural`, the deprecated `Industry` and `Agriculture`,
`Total`, `Calibrate` and the `Calibrate*`
classes, `Energy`, `Estimator`,
`DG`, `Aggregator`) subclasses `pd.DataFrame` and does all its work in
`__init__`. Constructing one *is* the computation (and the download, the
first time). `Units` subclasses `float` (housing units for a county/year).

Wrap results in `pd.DataFrame(...)` before heavy manipulation if you want
to shed the subclass; `loads.skill` does this.

## Index

- Name `timestamp`, tz-aware **UTC**, hourly, sorted, unique.
- 8760 rows for a normal year, 8784 for a leap year.
- ResStock/ComStock and `Total` are **2018** (`Total.TRAINING_YEAR`).
  `Industrial`/`Agricultural` take a `year` (default 2018): the 2014 NLR
  inventory scaled to that year's EIA-861 industrial sales (NAICS 11 in
  agricultural only), on that year's hours. The deprecated
  `Industry`/`Agriculture` are 2014 averages with no time shape.
- `Estimator` estimates have NaN in the first 3 rows of the first
  estimated year (the weather lags of `loads.estimator.WEATHER_CONFIG`,
  `schema.ESTIMATOR_LAGS`).
- Local time is never applied. `fips` gives each county a standard-time
  offset (`TZOFFSET`) and a DST flag; `loads.Cluster` rolls by `TZOFFSET`.

## Units and naming

All load columns are average power over the hour in **MW**; the column
name ends `_MW`. Summing an hourly MW column gives **MWh**. Weather:

| column             | unit | meaning                         |
|--------------------|------|---------------------------------|
| `temperature_degF` | °F   | dry-bulb outdoor air            |
| `humidity_pc`      | %    | relative humidity               |
| `global_Wpms`      | W/m² | global horizontal irradiance    |
| `direct_Wpms`      | W/m² | direct normal irradiance        |
| `diffuse_Wpms`     | W/m² | diffuse horizontal irradiance   |

### Sector-model frames (`Residential`, `Commercial`, `Industrial`, `Agricultural`)

`{elec|nonelec}_{category}_MW` with categories:

- `baseload`, `cooling`, `heating` — end uses collected from the stock data
  (`Residential.COLLECT`, `Commercial.COLLECT` list the source end uses);
- `total` — `baseload + cooling + heating` (recomputed, so it holds exactly);
- `dg` (electric only) — distributed generation, **negative**;
- `net` (electric only) — `total + dg`, i.e. `total - |dg|`.

`baseload` is every end use other than space cooling and heating
(lighting, appliances, plug loads, refrigeration, pumps, water heating);
`cooling`/`heating` are the space-conditioning end uses. `nonelec` is gas,
oil, propane (`lng_`), wood, district and other fuels expressed as MW of
energy use. `Industrial`/`Agricultural` put everything in `baseload`
(NAICS operating schedules), with always-zero cooling/heating columns and
their share of the `dgen` industrial DG in `dg` (net may be negative). The
deprecated `Industry`/`Agriculture` are flat with always-zero DG.

Raw stock frames (`RESstock`, `COMstock`) use `{fuel}_{enduse}` names
(`elec_`, `gas_`, `oil_`, `lng_`, `wood_`, `district_`, `other_`) in W per
housing unit (ResStock) or W/sf (ComStock), plus `units` or `floor_area`.

### `Total` frames

`Total(state, county)`, one row per hour of 2018, these columns in this
order and nothing else (`schema.TOTAL_COLUMNS`):

| column | meaning |
|---|---|
| `elec_residential_MW` | `Residential(...)["elec_total_MW"]` |
| `elec_commercial_MW` | `Commercial(...)["elec_total_MW"]` (scaled to each state's part of CBECS by census division) + `public_services` (all but transit) + the data centers that are not listed |
| `elec_industrial_MW` | `Industrial(..., dgen=False)["elec_total_MW"]` |
| `elec_agricultural_MW` | `Agricultural(..., dgen=False)["elec_total_MW"]` |
| `elec_transportation_MW` | `public_services` electric transit |
| `elec_datacenter_MW` | `Datacenter(...)["elec_total_MW"]`: data centers listed in `datacenters` |
| `elec_total_MW` | sum of the six sector columns |

With `fuel="nonelec"` the columns are `nonelec_` instead. `Total` has no
weather, DG or net load; `DG.merge` adds `elec_dg_MW` and `elec_net_MW`.

### `Estimator` frames

`Estimator("County ST", years)` holds the `EstimatorConfig.weather`
columns, the one `EstimatorConfig.enduse` column and its data center part,
`elec_datacenter_MW`. See
[api.md](api.md#estimator).

## Invariants

What should hold, and what `ls.validate` checks:

1. complete hourly UTC coverage of the requested period;
2. `elec_total_MW = Σ sectors` (Total) / `= baseload + cooling + heating`
   (sector models);
3. `elec_dg_MW ≤ 0`;
4. `elec_net_MW = elec_total_MW + elec_dg_MW`;
5. loads other than DG and net are non-negative.

`Total` satisfies (2), and `DG.merge` output satisfies (3)–(4).
Check rather than assume: frames you assemble yourself (e.g. an estimated
total with DG) only satisfy (4) if you compute net from them,
and calibrated or rescaled frames only if the same factor was applied to
every part.

## Sign conventions outside `Total`

| where | DG sign |
|---|---|
| `Residential`, `Commercial`, `loads.skill` frames (`elec_dg_MW`) | ≤ 0 (negative load) |
| `CalibrateEnergyPeak(dg=...)`, `CalibrateEnergyPeak.net = L − D` | ≥ 0 (generation) |
| `CalibrateEnergy(dg=...)`, `CalibrateHourly(dg=...)` | either, one sign (magnitude used); `.dg` of `CalibrateHourly` ≥ 0 |
| `Calibrate` (reads `elec_dg_MW` of its frame) | either (magnitude used); `elec_dg_MW` returned unchanged |
| `loads.DG(...)` (`dgen.DG`), `DG.merge(...)`, `dgen.dg.compile()` output | ≤ 0 |
| `loads/wecc/county_dg*.csv.gz`, legacy `loads.dgen.compile()` output | ≥ 0 (generation) |
| `ls.wecc_dg(convention="load")` (default) | ≤ 0 |

## Precomputed WECC files (`loads/wecc/`)

Hourly UTC (hour beginning), 2018–2022, `"County ST"` columns unless noted:

| file | values |
|---|---|
| `wecc_estimate.csv.gz` | gross load (MW) of 407 counties, 4 decimals; monthly energy = `county_mwh.csv` + `county_dg.csv.gz` |
| `node_estimate.csv.gz` | uncalibrated gross load (MW) of WECC240 load nodes, geohash columns |
| `county_dg.csv.gz`, `county_dg_scaled.csv.gz` | rooftop PV output (MW, ≥ 0), from 2018-01-01 07:00 UTC |
| `county_mwh.csv` | monthly EIA-861M retail MWh allocated to counties (`Jan 2018` row labels) |
| `county_cf.csv` | monthly county contribution factors used for that allocation |

## Building types

Residential (`RESstock.BUILDING_TYPES`): `RSD` single-family detached,
`RSA` single-family attached, `RSM` multi-family 2–4 units, `RMM`
multi-family 5+ units, `RMH` mobile home.

Commercial (`COMstock.BUILDING_TYPES`): `CLF` full-service restaurant, `CLH`
hospital, `CLL` large hotel, `CLO` large office, `CSH` outpatient, `CMO`
medium office, `CSE` primary school, `CSF` quick-service restaurant, `CSR`
retail standalone, `CMR` retail strip mall, `CME` secondary school, `CSL`
small hotel, `CSO` small office, `CMW` warehouse.

Some building types have no data in some counties; `loads` returns zeros
and logs at DEBUG rather than raising.

## Locations

- `state`: two-letter postal code. `county`: `fips` spelling without
  "County"/"Parish" (`"Alameda"`, `"Doña Ana"`, `"East Baton Rouge"`).
- `Estimator`, `Cluster`, `loads/clusters.csv`, `CalibrateEnergyPeak` columns and the
  `loads/wecc/` files use one string `"Alameda CA"`.
- `fips.Counties` holds duplicate `(state, county)` keys for independent
  cities that share a county's name (MD Baltimore, MO St. Louis, VA Fairfax,
  Franklin, Richmond, Roanoke). `loads` cannot distinguish them.
- `fips` also gives `LAT`/`LON` (centroid used for weather and aggregation),
  `GEOHASH`, `SYSTEM` (`WECC`, `EAST`, `ERCOT`, `AK`, `HI`), `RO`, `REGION`.

`ls.resolve` returns all of this as a `County`.
