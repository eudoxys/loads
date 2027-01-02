# `loads` API, verified

Signatures below are copied from the `loads` source in this repository and
checked by `loads/_test/test_skill_loads_api.py`. "Fetches" lists the
first-call downloads (cached afterwards). "Returns" is what the constructed
frame contains. Read [footguns.md](footguns.md) for the traps each entry
mentions.

Public exports (`from loads import ...`): `Aggregator`, `Agricultural`, `Agriculture` (deprecated),
`Calibrate`, `CalibrateTotal`, `CalibrateNet`, `CalibrateConfig`,
`CalibrationError`, `CalibrateEnergy`,
`CalibrateEnergyPeak`, `CalibratePeaks`, `CalibrateHourly`, `COMstock`, `Cluster`, `Commercial`, `Datacenter`, `DG`, `Energy`,
`Estimator`, `Floorarea`, `Industrial`, `Industry` (deprecated), `Normalize`, `RESstock`,
`Residential`, `Total`, `Transportation`, `Units`, `main` (CLI). `aggregate()` lives in
`loads.aggregate` (`loads.aggregate` is the module, not the function);
the calibration classes and `CalibrationError` also in `loads.calibrate`
(each class is defined in a private `loads._calibrate_*` module); `EstimatorConfig` and
`EstimatorError` in `loads.estimator`. `import loads` does not import
`loads.skill`.

## Total

```python
Total(state: str, county: str, *, fuel: str = "elec", refresh: bool = False, sites: bool | None = True)
Total.add_site(state: str, county: str, energy_MWh: float, *, sector: str = "industrial",
               name: str | None = None, replaces: str | float | None = None, share: float = 1.0,
               shape=None, source: str | None = None) -> None
Total.remove_sites(state: str | None = None, name: str | None = None) -> None
Total.sites(state: str | None = None, *, default: bool = True) -> pd.DataFrame
Total.read_sites(csvfile: str) -> None
```

The 2018 sector loads of a county and their sum, and nothing more
(`DESIGN.md` decision 20): no weather, no DG, no net load, no prediction or
sampling. Use [Estimator](#estimator) for other years and [DG](#dg) for
distributed generation.

- Columns, in order: `{fuel}_residential_MW`, `{fuel}_commercial_MW`,
  `{fuel}_industrial_MW`, `{fuel}_agricultural_MW`,
  `{fuel}_transportation_MW`, `{fuel}_datacenter_MW` and `{fuel}_total_MW`, their sum
  **[tested]**. `fuel` is `"elec"` (default) or `"nonelec"`; anything else
  raises `ValueError`.
- 8760 hourly rows of 2018, index UTC `timestamp`. There is no `year`
  argument.
- Industrial and agricultural are `Industrial(state, county, year=2018,
  dgen=False)` and `Agricultural(...)` `{fuel}_total_MW` (see
  [Industrial / Agricultural](#industrial--agricultural)) **[tested]**.
  Setting the deprecated `Total.INDUSTRY_LOADSHAPE` /
  `AGRICULTURE_LOADSHAPE` uses the deprecated flat `Industry` /
  `Agriculture` with that shape instead and warns (`DeprecationWarning`)
  **[tested]**; the cache does not record which, so `refresh=True` after
  changing them.
- `elec_commercial_MW` includes, and `elec_transportation_MW` is, the
  county's `public_services` load (`PublicServices(state, county, 2018,
  collect=PublicServices.SECTORS)`: transit → transportation, street
  lighting, traffic signals, water, wastewater, conveyance pumping and public
  buildings → commercial; `DESIGN.md` decision 3c) **[tested]**. Zero outside
  CONUS and DC **[tested]**. The `nonelec_` columns don't change
  (`nonelec_transportation_MW` is 0).
- `{fuel}_datacenter_MW` is `Datacenter(state, county, year=2018)`, zero in
  counties with no listed data center **[tested]**; it is added after the
  cache is read.
- `elec_commercial_MW` also has the data centers that are not listed
  (`Datacenter.UNLISTED`, decision 3d) **[tested]**, added after the cache is read.
  With `UNLISTED = False` the cache is not used.
- **Site loads** (`DESIGN.md` decision 22, issue #77) **[tested]**.
  `sites=True` (default) applies the 2018 rows of the `industry` site data
  (`industry.Sites`, `industry/data/sites.csv`: the Arizona Freeport copper
  sites) plus the sites registered with `Total.add_site(...)`; a registered
  site with the same state and name replaces a site-data row. `sites=None`
  applies the registered sites only, `sites=False` none. For each sector
  with sites in the state (electric columns only), `Total` takes the energy
  each site replaces out of its county (`replaces`: `share` of the county's
  `industry` inventory energy of a NAICS code prefix, industrial and
  agricultural only; or MWh; default nothing), scales the remaining sector
  load of every county of the state by one factor
  `(S − ΣE_site) / (S − ΣR_site)`, and adds the site's hourly load to its
  county. The state total of the sector does not change (AZ 2018: Greenlee
  industrial 306.4 → 2,391.2 GWh, factor 0.692). `shape` is flat
  (default), `"sector"`, 12 monthly weights or an hourly `pd.Series`.
  `frame.attrs["sites"]` lists the sites applied, with `replaced_MWh`,
  `origin`, `factor` and `county_change_MWh`; `Total.sites()` lists them
  (`default=False`: registered only). `Total` raises `ValueError` when the
  sites of a sector use more than the state total or one replaces more than
  its county has. Registered sites last for the Python session and are not
  cached. No site is used by `Industrial`, `Agricultural`, `Commercial`,
  `Estimator` or the WECC files, so AZ county results of `Total` and
  `Estimator` differ. The first `Total` of a state with sites builds
  `Total(..., sites=False)` for every county of the state to get the state
  energy. An `industry` without `Sites` warns and uses registered sites only.
- Not calibrated to EIA or any reported total.
- Cached as `loads/9/{state}/{county}/T_{fuel}_1h_sectors.csv.gz`; built
  from the cached `Residential`, `Commercial`, `Industrial` and
  `Agricultural` frames and `public_services` (package data).

Fetches: ResStock/ComStock (OEDI S3), Census housing units, OpenEI floor
area, the `industry` sources (NLR #97 inventory, EIA-861 industrial sales,
Census QPC) and the NLR #97 non-electric energy of the deprecated modules.
No weather, so no NSRDB credentials.

Class attributes worth knowing: `TRAINING_YEAR = 2018`, `SECTORS`,
`FUELS`, `COLUMNS` (electric column descriptions), `CACHEDIR`,
`INDUSTRY_LOADSHAPE`/`AGRICULTURE_LOADSHAPE` (deprecated; None uses
`Industrial`/`Agricultural`).
`Total.makeargs(**kw)` keeps only kwargs annotated in `__init__` (CLI
plumbing; drops `year` and `dg`).

## Residential / Commercial

```python
Residential(state: str, county: str, *, collect=None, dgen: bool = None, refresh=False)
Commercial(state: str, county: str, *, collect=None, unmatched=None, dgen: bool = None, cbecs: bool = None, refresh=False)
```

2018 hourly sector loads by category (see [data-model.md](data-model.md)).
`Residential` sums the five ResStock building types weighted by stock
units and rescales to Census housing units for `year=2018`, which the
2020-2024 estimates table does not have, so `Units` falls back to its
earliest year and logs a warning. `Commercial` sums the 14
ComStock types and rescales stock floor area to OpenEI floor area,
excluding apartments and unmatched area. Unless `unmatched=False`, it then
adds `Commercial.unmatched_energy(state, county)` (MWh/yr): the CBECS 2018
electricity of service, other and vacant buildings, which ComStock does
not model, allocated by the county's unmatched floor area and spread over
the electric columns with the county's ComStock shape (non-electric
columns unchanged). The computing of the "other" buildings is left out while
`Datacenter.UNLISTED` is `True` **[tested]**, because `Total` and `Estimator` add the
unlisted data centers. Unless `cbecs=False` (default `CBECS = True`
**[tested]**), the electric columns are then multiplied by one factor for the
county's state (`loads._commercial_cbecs.factor`, DESIGN decisions 3e and
3f; `CBECS_BY_STATE = True` **[tested]**), so the state's modeled buildings
use its part of the CBECS 2018 electricity of its division (split by EIA-861
commercial sales less the listed data centers in them) less the
`public_services` public buildings and, while `Datacenter.UNLISTED` is
`True`, the computing that the unlisted data centers replace (CA 0.583, AZ
1.433, WY 4.28). `CBECS_BY_STATE = False` uses one factor per division
(0.70 Pacific to 1.58 West North Central). The cached `C` file is unscaled;
`Total` applies the same factor to its commercial buildings after its own
cache is read. `collect` overrides the end-use → category map (`COLLECT`).
There is no year argument.

`elec_total_MW` is gross of on-site PV. Unless `dgen=False` (default
`DGEN = True`), `elec_dg_MW` is not the ResStock/ComStock PV but the
county's EIA-861M small-scale solar of the sector from the `dgen` package
(`dgen.DG(state, county, 2018)["elec_dg_residential_MW"]` or
`["elec_dg_commercial_MW"]`, ≤ 0; issue #76), applied after the cache is
read, and `elec_net_MW = elec_total_MW − |elec_dg_MW|`. This needs EIA
access and the county's 2018 weather (archive or NSRDB). `Total` builds its
sectors with `dgen=False` (it uses gross load only); `Estimator` uses the
sector DG only when `EstimatorConfig.enduse` is `elec_net_MW` or
`elec_dg_MW`.

## RESstock / COMstock

```python
RESstock(state: str, county: str = None, building_type: list[str] = None, refresh=False)
COMstock(state: str, county: str = None, building_type: list[str] = None, refresh=False)
```

Raw end-use data per building type: W per housing unit (`units` column) or
W/sf (`floor_area` column). Use for end-use studies (e.g. electrifying
heating: compare `gas_heating` and `elec_heating`).

## Industrial / Agricultural

```python
Industrial(state: str, county: str, *, year: int = None, dgen: bool = None, refresh: bool = False)
Agricultural(state: str, county: str, *, year: int = None, dgen: bool = None, refresh: bool = False)
```

Hourly county load of `year` (default `YEAR = 2018`; 8784 rows in leap
years) from the `industry` package (`DESIGN.md` decision 4b): the NLR #97
county electricity by NAICS code scaled so each state's total equals that
year's EIA-861 industrial retail sales less the industrial-billed water
(`industry.Inventory`), times the
NAICS shape (`industry.LoadShape`: Census QPC operating schedule for
manufacturing, flat otherwise) rotated onto UTC hours. NAICS 11 is
`Agricultural`, every other code `Industrial` **[tested]**.

- Columns are those of `Commercial`; electric load is all in
  `elec_baseload_MW`; cooling and heating are 0 **[tested]**.
- `nonelec_*` is the 2014 NLR non-electric average load of the deprecated
  `Industry`/`Agriculture`, shaped like the electric load (decision 4c)
  **[tested]**.
- Unless `dgen=False` (default `DGEN = True`), `elec_dg_MW` is
  `share(state, county, year)` × `dgen.DG(state, county, year)
  ["elec_dg_industrial_MW"]` (≤ 0), the share being the sector's part of the
  county's industrial + agricultural electricity (issue #82, decision 10d),
  and `elec_net_MW = elec_total_MW − |elec_dg_MW|`; net load is **not
  clipped** and can be negative around midday **[tested]**. The `dgen`
  `other` DG is in no sector frame **[tested]**.
- A county with no inventory energy has zero load **[tested]**.
- `Industrial.table(state=None, year=None, refresh=False)` (and
  `Agricultural.table`): average MW of every county with load, no DG,
  columns `elec_baseload_MW`, `elec_total_MW`, `nonelec_baseload_MW`,
  `nonelec_total_MW`, indexed by `county` (by `state, county` without
  `state`) **[tested]**. The CLI prints it for `-D industrial` or
  `-D agricultural` without `-C` **[tested]**.
- Cached without DG as `loads/3/{state}/{county}/{I|A}_{year}.csv.gz`.
- The EIA industrial sales are first reduced by `Industrial.WATER_SHARE`
  (default `None` = 0.5, an assumption) × the state's `public_services`
  water supply + wastewater energy, so the water that utilities bill as
  industrial isn't counted again in `Total` (decision 4d) **[tested]**. A
  float or `{state: share}` dict overrides it (and the result is not
  cached). `public_services` is not changed.
- They are also reduced by the data centers found in the industrial sales of
  six utilities (OK, OR, SC, VA, WY; 5.2 TWh in 2018), which `Datacenter`
  supplies (decision 4e) **[tested]**. A lower limit: others may remain.
  `Industrial.DATACENTERS = False` leaves them in (not cached).

Fetches: `data.nlr.gov` (#97 inventory), EIA-861 annual sales, Census QPC
(manufacturing only), the deprecated modules' #97 files; with `dgen`, EIA
and the county's weather.

## Industry / Agriculture (deprecated)

```python
Industry(state=None, county=None, loadshape=None, refresh=False)
Agriculture(state=None, county=None, loadshape=None, refresh=False)
```

Deprecated (`DeprecationWarning` on construction **[tested]**); use
`Industrial`/`Agricultural`. Annual county energy from NLR submission #97
converted to average MW.

- No arguments → all counties (MultiIndex `state, county`); state only →
  that state's counties; state + county without `loadshape` → a one-column
  frame indexed by column name (`Industry("CA","Alameda").loc["elec_total_MW"]`).
- `loadshape` as a one-column DataFrame (column `0`, date/time index) or a
  dict (`shape`, `start`, `end`, `freq`) → hourly frame = shape × average
  MW. The shape must **average** 1.0 to preserve annual energy (a vector of
  ones gives the flat load). It is ignored unless both `state` and `county`
  are given.
- Unmatched NREL FIPS codes are folded into the previous county; a county
  absent from the NREL data has zero load (since `608b9c4`; before that it
  got the previous county's load, so rebuild older caches with
  `refresh=True`).
- Also carries always-zero `elec_cooling_MW`, `elec_heating_MW`,
  `elec_dg_MW`, `nonelec_cooling_MW`, `nonelec_heating_MW` columns.

## Datacenter

```python
Datacenter(state: str, county: str, *, year: int | list[int] = None, weather=None)
Datacenter.table(state=None, year=None, weather=None, unlisted=False)   # annual averages by county
```

Hourly load of the large data centers of a county (`eudoxys/datacenters`,
`DESIGN.md` decision 21), in the `Industrial` columns, for each `year`
(default 2018): flat IT load at reported power
(`LOAD_FACTOR = 1.0`) plus overhead in `elec_baseload_MW`, and cooling from
the county's NSRDB weather in `elec_cooling_MW`. `weather=False` gives the
IT load only. Only the facilities listed in `datacenters` (more than 40 MW of
current or planned IT power), so a lower bound. A county with none operating gives zeros
and reads no weather **[tested]**. Years after 2025 use the planned power, so
this, not `Estimator`, gives future data center load.

`table(..., unlisted=True)` gives the average load (`elec_total_MW`) of the data
centers that are not listed, which `Total` and `Estimator` have in commercial
(`DESIGN.md` decision 3d; needs the reference weather, network). Class attributes
**[tested]**: `UNLISTED = True` (`False` leaves them out and restores the CBECS
computing) and `FLOORAREA_SHARE = 1.0`, the fraction spread by commercial
floor area; the rest follows the IM3 data center atlas.

## Units / Floorarea

```python
Units(state: str, county: str = None, year: int = None, refresh=False, aggregate=sum,
      backcast: bool = False)  # -> float
Floorarea(state=None, county=None, year=None, refresh=False)
```

Census housing units (2020–2024 estimates) and OpenEI commercial floor area
(2019) by building type. Scaling inputs for the sector models.

`Units` matches the whole Census name of the `fips` county, so `"Baltimore"`
is the county and `"Baltimore City"` the independent city; a county with no
Census row raises `ValueError` instead of returning 0 (#89; `_test/test_units.py`).
Connecticut counties come from the 2020–2021 estimates, because later ones
list planning regions, so they are extrapolated after 2021.

Load growth (#19): `Units` extrapolates years after 2024 at
`Units.GROWTH_RATE` (1%/yr) and, with `backcast=True`, years before 2020
(otherwise it uses 2020 and logs a warning). `Floorarea` scales its 2019
data to any other `year` at `Floorarea.GROWTH_RATE` (1.75%/yr), forward or
back. Both rates are class attributes; set them before constructing. The
sector models do **not** use the growth: `Residential` asks for
`Units(year=2018)` without `backcast` (so 2020 units) and `Commercial` for
the 2019 floor area, so `Estimator` estimates for any year carry no growth.
Apply growth yourself (e.g. scale a predicted residential series by
`Units(st, co, 2030) / Units(st, co, 2020)`) and say so.

## Estimator

```python
Estimator(county_st: str, years: list[int] = None, *, config: EstimatorConfig = None)
EstimatorConfig(verbose=False, debug=False, log=True, ar=False,
                solver="SCS", harmonics=(3, 3, 8),
                sectors=["residential","commercial","industrial","agricultural","transportation","datacenter"],
                enduse="elec_total_MW", weather=["temperature_degF","humidity_pc"],
                keep_actuals=True, holdout="5w", fold=0,
                samples=None, percentile=96, random_state=42,
                public_services=True)
```

`outlier_regularizer` (default `None`) is a class attribute of
`EstimatorConfig`, not a field: it cannot be passed to the constructor.
With the default `None` the TSGAM outlier component is not used.
`debug=True` adds the fitted model's `decomposition` to `attrs`.

The prediction API (`DESIGN.md` decision 20), one string location
(`"Alameda CA"`). It builds its own 2018 sector sum (the same numbers as
`Total`) and 2018 weather; it does not call `Total`. With
`public_services=True` (default) and `enduse` `elec_total_MW` or
`elec_net_MW`, `commercial` includes the `public_services` load except
transit and `transportation` is the transit, as in `Total` (decision 3c),
so the default training data equals `Total`'s `elec_total_MW`
**[tested]**. For any other `enduse` (`nonelec_*`, `elec_baseload_MW`,
...) nothing is added and `transportation` is zero. An unknown sector
raises `EstimatorError`.

- `years=None` → hold-out test on 2018: columns weather, `actual`,
  `prediction`, `status` (`T` train / `H` held out). `holdout` is `"<N>h|d|w|m"`
  (every N-th hour/day/week/month) or a callable `frame -> index`.
- Folds (#38): a `"<N>…"` holdout splits the intervals into N groups,
  `(ndx + 1) % N`, and `fold` picks the withheld group. `fold=0` (default)
  is the old every-Nth-interval holdout; `0 < k < N` shifts it by k;
  `fold=True` fits N models, so `prediction` holds each row's
  **out-of-fold** prediction, every valid row has `status == "H"`, a `fold`
  column says which fit withheld it, and `attrs["folds"]` holds per-fold
  `MAE`, `RMSE`, `MAPE` (%) and their `mean` row. Costs N fits. A nonzero
  `fold` with a callable `holdout` raises `EstimatorError`. `attrs` are
  dropped by most pandas operations: read `attrs["folds"]` right away.
- `datacenter` is not trained on: the `Datacenter` load of each target year,
  with that year's weather, is added to the prediction (and to every
  sample), and its part of `enduse` is in `elec_datacenter_MW`. Leave it out
  of `sectors` to estimate without data centers; alone it raises
  `EstimatorError`. The holdout test leaves it out.
- The unlisted data centers of each target year are added the same way when
  `commercial` is in `sectors`, without a column of their own.
- `years=[...]` → weather + `{fuel}_datacenter_MW` + `enduse` for those years, predicting every year
  from min to max then dropping the unrequested ones. 2018 rows are the
  actual training data when `keep_actuals`.
- Fits in log space by default (`log=True`), so it cannot represent zero
  or negative loads (no DG/net). AR off by default (`ar=True`: lags 1–9,
  as `Total` had; an integer `n`: lags 1–`n`).
- Years without NSRDB weather raise `EstimatorError`.
- The first hours of each prediction are NaN (exogenous lags).
- `sectors=["residential"]` skips the national commercial, industrial and
  agricultural downloads (what the package's own tests do).

- Sampling (`years` required, else `EstimatorError`): `samples=None`/`0`
  predicts; `samples=1` puts one AR sample in `enduse`; `samples>1` puts
  the `percentile` (default 96) of that many samples in `enduse`, or with
  `percentile=None` every sample in `sample_0..sample_{n-1}` instead of
  `enduse` **[tested]**. Without `ar` (the default) the samples are the prediction plus
  independent Laplace noise (scale 0.1 in log space), not autocorrelated
  paths. `random_state` (default 42) seeds the model and the samples, so
  reruns return the same samples; `None` draws new ones **[tested]**. With
  `keep_actuals`, 2018 rows hold the actual data in every sample column.

Without `samples` estimates are deterministic. Add DG with
`DG.merge(estimate, state, county)`.
`loads/wecc/wecc_estimate.csv.gz` is built from `Estimator` with per-medoid
harmonics (see [workflows.md](workflows.md)).

## Normalize

```python
Normalize(source: str | pd.DataFrame, *, timestamps: dict, timezone: str = None,
          scales: dict[str, float] = None, mapping: dict[str, str] = None,
          groups: dict = None, weather: str = None)
Normalize.STANDARD_COLUMNS   # elec_{baseload,heating,cooling,dg,total,net}_MW,
                             # nonelec_{baseload,heating,total}_MW
```

Imports measured or third-party load data (AMI, SCADA, a utility CSV) as an
hourly `loads`-style frame (#36), for comparison with or calibration of
model output.

- `source`: a DataFrame, or a CSV path or URL.
- `timestamps` (required): exactly one source column mapped to
  `pd.DatetimeIndex` (the primary time) plus columns mapped to callables
  returning a `TimedeltaIndex` that are added to it (e.g. hour-ending →
  hour-beginning, a UTC offset column). Naive times are localized to
  `timezone` (default `"UTC"`, an IANA name otherwise; DST handled by
  `DST_STRATEGY`); the result is converted to UTC.
- `mapping` (required): standard column → source column, one to one.
  `scales`: source column → factor (e.g. `1e-3` for kW → MW).
- `groups`: source column → grouping column(s); the result gets a
  MultiIndex `(group..., timestamp)`. Select one group (`.xs(...)`) to get
  a plain hourly frame.
- `weather="County ST"` merges `weather.Weather` columns (NSRDB
  credentials).
- Aggregation: every source row in the same hour (and group) is
  **summed** **[tested]**. Without `groups` that is the total over all
  units, e.g. every meter in an AMI file (21.7 MW in the first hour of
  `loads/_test/ami.csv.gz`); with `groups` it is the total per group, and
  the groups add up to the ungrouped total **[tested]**. So source values
  must be **energy per interval** (kWh per 15 minutes, per hour, ...):
  `scales={"kwh": 1e-3}` turns kWh into MWh per hour, i.e. average MW.
  Sub-hourly **power** readings (kW every 15 minutes) would be summed too,
  so divide by the readings per hour (`scales={"kw": 1e-3 / 4}`). Hours
  with no rows are NaN. Super-hourly data is not upsampled.

## Calibrate and CalibrateConfig

```python
CalibrateConfig(*, energy=None, peak=None, peaks=None, demand=None, dg=None, fixed=None, factors=None,
                basis=None, **options)
Calibrate(data: pd.DataFrame, config: CalibrateConfig)
```

The front end for calibrating **one** standard `loads` frame (a `Total`
sector sum, an `Estimator` result, either with `DG.merge` applied).
The data given to the config chooses the method (`config.method`):

| Data | Method | Matches |
| ---- | ------ | ------- |
| `energy` | `CalibrateEnergy` | energy of the whole period (number) or of each UTC month (Series by month start) |
| `energy` + `peak` | `CalibrateEnergyPeak` | monthly energy and peak ceiling (numbers only for data within one month; else Series by month start) |
| `peaks` | `CalibratePeaks` | `max`/`min` of each interval; `peak`/`trough` are then the percentiles |
| `demand` | `CalibrateHourly` | every hour of a Series (e.g., one BA's EIA-930 demand) |

Anything else (nothing, `peak` alone, `energy` with `demand`, `peaks` with
`energy`) raises `CalibrationError` when the config is built and again when
`Calibrate` uses it. Options are the chosen class's keyword-only arguments
that `Calibrate` does not set (`config.option_names()`; e.g. `search`,
`shape_weight`, `energy_weight` for `CalibrateEnergyPeak`, `trough` for
`CalibratePeaks`, `missing` for `CalibrateHourly`, none for
`CalibrateEnergy`). They are keyword arguments of `CalibrateConfig` and
attributes afterwards (`config.search = True`; an unset option reads as the
class default); an option the method doesn't have raises
`CalibrationError`. `config.options` is what is passed.

- `basis`: the column matched (default `elec_net_MW` if present, else
  `elec_total_MW`, else the only `_MW` column). For `{prefix}_net_MW` the
  DG `{prefix}_dg_MW` is held fixed (through `np.abs`, whatever its sign)
  and the gross load is calibrated; for `{prefix}_total_MW` the total is
  matched and DG ignored; any other column is calibrated alone.
- With a net or total basis, `{prefix}_datacenter_MW` is held fixed when
  present: the targets include it and only the rest is calibrated. Drop the
  column to calibrate everything.
- The basis and DG must have no NaN: drop or fill `Total`'s lag-window
  edges first (`CalibrationError` names them).
- Returns a frame with the **same index and columns**: `{prefix}_total_MW`
  is the calibrated gross load, every other `{prefix}_..._MW` column (the
  sectors) is scaled by calibrated/uncalibrated gross load in each hour
  (hours with no gross load share it by mean share), `{prefix}_net_MW =
  total − |dg|`, and `elec_dg_MW`, weather and other columns are unchanged.
  With `CalibrateHourly` missing demand hours are NaN unless
  `missing="keep"`.
- Attributes: `config`, `method`, `calibration` (the class result, single
  column `load`, e.g. `.calibration.parameters`), `uncalibrated` (input),
  `basis`.

`Calibrate` raises `CalibrationError` when the config has `dg`, `fixed`
or `factors` (it reads DG and data centers from the frame) or the panel options `states` and
`regions`.

## CalibrateTotal and CalibrateNet

```python
CalibrateTotal(data: pd.DataFrame, config: CalibrateConfig)
CalibrateNet(data: pd.DataFrame, config: CalibrateConfig)
```

The same method selection and options as `Calibrate`, for a **panel**: one
column per county (`"County ST"`, checked against `fips`) or node (a
geohash); any other column name raises `CalibrationError`.
`CalibrateTotal` takes and returns total (gross) load, `CalibrateNet` net
load; each also has the other as `.total` / `.net`.

- `config.dg`: the panel's DG (columns a subset of `data`'s, one sign,
  magnitude used), held fixed; the targets are then net of it. Any DG
  works, scaled (`county_dg_scaled.csv.gz`) or not (`county_dg.csv.gz`);
  the classes don't care. Without `dg`, `CalibrateTotal` matches the totals
  themselves and `CalibrateNet` calibrates the net load directly (which
  must then be ≥ 0 for every method but `CalibratePeaks`).
- `config.fixed`: load that is part of the total and is returned unchanged
  (MW ≥ 0, columns a subset of `data`'s), e.g. each county's
  `Datacenter(...)["elec_total_MW"]`. Targets include it. With `peaks`, the
  rest is shared among the units in proportion to their load of the hour.
  A panel has no data center column, so nothing is fixed unless given.
- Targets for a panel are those of the chosen class: `energy` by unit
  (`CalibrateEnergy`) or by state with `peak` by region
  (`CalibrateEnergyPeak`, with options `states`, required for geohash
  columns, and `regions`); `peaks` of the panel **sum**; `demand` as one
  series for all units, or by BA with `config.factors` (e.g.
  `wecc/county_ba.csv`; a multi-column demand without factors raises).
- `basis` is refused (every column is calibrated); NaN raises.
- Attributes: `config`, `method`, `calibration`, `uncalibrated`, `dg`
  (magnitude or `None`), `fixed`, `total`, `net`, `counties`, `geohashes`.

For coupled targets with more control (e.g. `CalibrateHourly.allocate`),
call the classes below directly.

## CalibrateEnergy

```python
CalibrateEnergy(load: pd.DataFrame | pd.Series, energy, *, dg=None, fixed=None)
```

Proportional energy-only calibration (the package form of
`scale_to_energy`/`scale_monthly`): each unit's **gross** load is
multiplied by one factor per block so its **net** energy (gross − DG)
equals the target; shape and load factor are unchanged.

- `load`: gross load (MW), one column per unit, no NaN, nothing negative.
- `energy`: dict/Series by unit (energy over the whole period) or a
  DataFrame indexed by month start with one column per unit (each UTC
  month; every month of `load` needs a row). Partial months are matched
  over the hours present.
- `dg`: DG (MW) of one sign (either convention; magnitude used), columns a
  subset of `load`'s, fixed.
- `fixed`: part of `load` that is not scaled (MW ≥ 0); the target includes
  it. `CalibrateEnergyPeak` and `CalibrateHourly` take it too.
- A target needing a factor ≤ 0, a missing unit or month, or NaN raises
  `CalibrationError`. A unit with no load and a zero target is unchanged.

Returns the calibrated gross load with `parameters` (block, unit: target,
input, DG and calibrated MWh, `scale`), `scale` (hourly) and `net`.

## CalibrateEnergyPeak

```python
CalibrateEnergyPeak(load: pd.DataFrame, *, energy, peak, dg=None, fixed=None, states=None, regions=None,
          energy_weight=100.0, drive=None, shape_weight=1.0, ridge=1e-8,
          peak_multiple=5.0, relative_rmse=2.0, search=False, verbose=False,
          progress=None)
```

Convex net-load shaping (second-order-cone program, CVXPY + CLARABEL) of a
panel of units (counties or nodes) to published regional totals.

- `load`: hourly **gross** load `X` (MW), one column per unit, no NaN, no
  negative values (`CalibrationError` otherwise). With `states=None` each
  column must be `"County ST"`: the state is the last word.
- `dg`: DG **output** `D` (MW, ≥ 0) with the same columns. Passing
  `elec_dg_MW` (≤ 0) raises `CalibrationError`; negate it first.
- `energy`: **net-load** (`L − D`) energy targets in MWh per state;
  `peak`: net-load peak ceilings in MW per region. Each may be a dict or
  Series (same targets for every month) or a DataFrame indexed by UTC month
  start (one row per month). Both are required, keyword-only, and `peak`
  needs at least one region: `peak={}` raises `KeyError` while building
  the region table (use `CalibrateEnergy` for energy only). A state with load but no target raises.
- `regions`: unit × region membership in [0, 1] (or dict of region → unit
  list); default makes every unit a full member of every region.
- Each **UTC calendar month** is solved independently with its own targets,
  choosing per unit a scale `s ≥ 0` and offset `b` so `L = s·X + b`: an
  affine shaping, not a proportional rescale. Expect small steps at month
  boundaries. Identically zero units are left unchanged.
- `search=True` solves the predeclared grid (`ENERGY_WEIGHTS` × `DRIVE_SCALES`; 88
  candidates for two regions, 32 for one) per month and picks the
  least-distorting candidate within `PEAK_SHORTFALL_TOL` (1e-4),
  `STATE_ENERGY_TOL` (0.5%) and nonnegativity, else falls back (logged as
  a warning, `summary.selection` says so). `search=False` uses
  `energy_weight`/`drive` as given. `progress(done, total, info)` reports
  each solve.
- Hard unit safeguards (`peak_multiple`, `relative_rmse`) can make the
  program infeasible → `CalibrationError`.

Returns the shaped gross load `L` (same index/columns) with attributes
`net` (`L − D`), `parameters` (scale, offset, per block and unit),
`states` (target, input and shaped energy and errors), `regions` (target,
input and shaped peak, peak times, duals), `summary` (per block: selection,
weights, fit metrics), `constraints` (dual summaries) and `sweep` (every
candidate when searching). Derived frames are plain DataFrames, so the
attributes are lost after arithmetic.

WECC 2018–2022 targets used by the package's own test and validation are in
`loads/_test/data/` (`energy_target.csv`, `peak_target.csv`,
`state_groups.csv` with fractional CAISO membership; see its README); the
DG they use is the unscaled `loads/wecc/county_dg.csv.gz` (counties missing
from it have no DG).

`loads.skill.shape_to_targets` wraps it (DG sign conversion, input checks,
provenance). For a proportional match to one county's energy use
`CalibrateEnergy` (or `scale_to_energy`/`scale_monthly`); for an affine energy + peak fit of one
series, `fit_energy_peak`. The pre-rewrite API (`fit_load`, `integrate`,
`CalibrateEnergyPeak.load`, `CalibrateEnergyPeak.solar`, `start`/`end`/`scale`/`offset`) no
longer exists.

## CalibratePeaks

```python
CalibratePeaks(load: pd.DataFrame | pd.Series, peaks: pd.DataFrame, *,
               peak: float = 1.0, trough: float = 0.0,
               basis: str | list[str] | None = None,
               columns: str | list[str] | None = None)
```

Solver-free calibration (no CVXPY) of a load to observed peaks and
troughs only; no energy targets, no DG.

- `load`: uncalibrated load (MW), timestamp index, one or more columns (a
  Series becomes a one-column frame). The `basis` and `columns` columns
  must be numeric with no NaN (`CalibrationError`); other columns may hold
  anything and are passed through.
- `peaks`: observed peak and trough (MW) per interval, columns `max` and
  `min`, indexed by interval **start** timestamp (e.g. daily or monthly).
  Interval `i` runs to the next timestamp; the last one has the index's
  inferred frequency, else the length of the one before. Naive timestamps
  in either frame are taken as UTC. `max < min` raises.
- `basis`: column name or list whose **sum** is the basis `x` (default
  every column whose name ends in `_MW`). `columns`: column name or list
  to calibrate (default every `_MW` column); the rest are returned
  unchanged. Unknown, repeated, empty or non-numeric selections, and a
  default when no column ends in `_MW`, raise `CalibrationError`.
- `peak`, `trough`: fractions with `0 <= trough < peak <= 1`. In each
  interval the basis `x` is mapped affinely, `y = a·x + b`, so its
  `peak` percentile (numpy method `"higher"`) equals `max` and its `trough`
  percentile (method `"lower"`) equals `min`. Hence at most `1 − peak` of
  the interval's hours exceed `max` and at most `trough` fall below `min`.
  The defaults reproduce `max` and `min` exactly.
- Every calibrated column `k` becomes `a·X_k + b·mean(X_k)/mean(x)` (means
  over the interval): calibrated columns that sum to the basis still sum to
  `y`, and a calibrated column that *is* the basis maps to `y` exactly.
  With the defaults this means the `_MW` columns sum to `y`.
- BA load reports (EIA-930) are net of behind-the-meter DG: use
  `basis="elec_net_MW"`. DG known from another source (EIA small-scale
  solar via `DG`/`DG.merge`, dGen) is not calibrated: keep `elec_dg_MW` out of
  `columns`, calibrate `elec_net_MW` alone and rebuild
  `elec_total_MW = elec_net_MW + np.abs(elec_dg_MW)` (and the sectors in
  proportion); see [workflows.md](workflows.md). Uncalibrated columns are
  not recomputed, so cross-column identities are yours to restore. Fractions in
  `parameters` refer to `y`, not to the individual columns.
- `Calibrate(frame, CalibrateConfig(peaks=..., peak=..., trough=...))`
  does that rebuild for you.
- Hours outside every interval, or in an interval with NaN `max`/`min`,
  are returned unchanged (warning logged). An interval with no spread
  between the two percentiles is only shifted (`scale` 1). Negative output
  is possible when the offset is large and negative.

Returns the calibrated load (same index/columns) with attributes
`parameters` (per interval start: `end`, `hours`, `max`, `min`,
`peak_quantile`, `trough_quantile`, `scale`, `offset_MW`,
`fraction_above`, `fraction_below`), `uncalibrated` (the input),
`calibrated` (bool Series of the hours that were calibrated), `basis` and
`calibrated_columns` (the resolved column lists).


## CalibrateHourly

```python
CalibrateHourly(load: pd.DataFrame, factors: pd.DataFrame, demand: pd.DataFrame | None = None, *,
                dg=None, fixed=None, missing="nan", refresh=False)
```

Proportional disaggregation (no solver) of hourly balancing authority (BA)
demand, e.g. Form EIA-930, to the units (counties) each BA serves; every BA
hour with demand is matched exactly.

- `load`: hourly load (MW, ≥ 0), one column per unit: the **gross** load
  with `dg`, else a nonnegative net load (clip it first).
- `factors`: BA participation factors, wide (units × BAs) or long with a
  `factor` column (e.g. `wecc/county_ba.csv`: `county_st,ba,factor,method`);
  each unit's factors must sum to one.
- `demand`: hourly MW by BA code; `None` downloads EIA-930 with
  `eia.Form930` (needs an EIA API key; `refresh` refreshes that cache).
- `dg`: DG of one sign (magnitude used), fixed; BA gross demand
  `D + Σf·P` is split by gross load and the unit's DG subtracted, so net
  load may be **negative**.
- `missing`: `"nan"` (default) makes the units of a BA NaN in hours its
  demand is missing/negative/non-finite; `"keep"` keeps their estimate.
  BAs without demand keep the estimate (`.uncalibrated`); units without
  factors are unchanged (`.unassigned`).

Returns the net load (same index/columns) with `gross`, `dg`, `factors`,
`demand`, `estimate`, `scale`, `uncalibrated`, `unassigned`, and
`.allocate(node_factors)` to sum units onto nodes (e.g.
`wecc/node_estimate_cf.csv`).

## Energy

```python
Energy(state: str, counties: str | list[str] | None, year: int | tuple | list,
       month: int = None, *, groupby="1MS", datetime_format=None,
       progress=None, refresh=False)
```

Periodic MWh per county (`"County ST"` columns) from
`Estimator("County ST", years)` estimates of `elec_total_MW` (default
configuration, so 2018 hours are the 2018 sector loads). Pass `year` as a
2-item list/tuple (`[2018, 2022]`); a bare int fails at `min(year)` when
building the cache name. The cache name does not include the county list:
calling it twice for different counties in the same state and period
returns the first result unless `refresh=True`. A county whose `Estimator`
fails is omitted with a warning (its column is absent, not zero);
`RuntimeError` if every county fails.

## DG

`loads.DG` is `dgen.DG` from `eudoxys/dgen` (https://www.eudoxys.com/dgen;
DESIGN decision 10c). The CLI `-G`, `county_loads(dg=True)`, `Residential`
and `Commercial` use it.

```python
DG(state: str, county: str, year: int | list[int] = 2018, *, weights=None,
   system=PVSystem(), source=None, rooftop=True, refresh=False)
DG.merge(data, state, county, sector=None, **kwargs)   # set elec_dg_MW, recompute net
dgen.dg.compile(counties="WECC", years=(2018,), sector=None, target=None, refresh=False)
```

Hourly county behind-the-meter solar by EIA sector: each local month's
state EIA-861M small-scale solar generation of the sector, times the
county's share (developable roof area where the NREL PV Rooftop lidar
covers the county; housing units or commercial floor area otherwise),
shaped by a PVWatts simulation with the county's NSRDB weather and rescaled
so monthly county energy matches EIA. Columns `elec_dg_residential_MW`,
`elec_dg_commercial_MW`, `elec_dg_industrial_MW`, `elec_dg_other_MW` and
their sum `elec_dg_MW`, all **≤ 0**, UTC `timestamp` index for the whole
`year`s.

- Works for any US county with EIA-861M data (2017 on) and NSRDB weather;
  needs EIA access, and NSRDB credentials when the county's weather is not
  in the Eudoxys archive. Hours of months EIA has not published are NaN
  (and not cached).
- `DG.merge` reads the years from the frame's index; `sector=None` uses
  `elec_dg_MW`. It sets `elec_net_MW = elec_total_MW + elec_dg_MW` when
  `elec_total_MW` is present.
- `dgen.dg.compile` returns one `County ST` column per county, **≤ 0**; negate
  it for `CalibrateEnergyPeak(dg=...)`.

### Legacy `loads.dgen` (not used)

```python
loads.dgen.DG(state, county, date_range=None, profile="weather", source=None, refresh=False)
```

Kept in place but not used by `loads`; its docstring says how to replace
its results with `dgen` by hand. It was hourly county rooftop PV (#43), following the REGROW EIA-861M procedure:
for each UTC month, the state's EIA-861M small-scale solar generation
(all sectors) times the county's share of the state's energy use
(`loads/wecc/county_mwh.csv`), spread over the hours by a profile, so
monthly county DG energy matches EIA. Returns one column `elec_dg_MW`,
**≤ 0** (negative load), indexed by UTC `timestamp`.

- `date_range` defaults to 2018; naive times are taken as UTC.
- `profile="weather"`: NSRDB global horizontal irradiance (needs NSRDB
  credentials; ignores panel orientation and temperature). `"dgen"`: the
  bundled `county_dg.csv.gz` dGen shape, 2018–2022 only; counties missing
  or all zero there use their state's total dGen shape.
- `source`: a local EIA-861M file ("Monthly Totals- States" layout);
  `None` downloads with `eia.Form861m`. Hours of months EIA has not
  published are NaN (and not cached).
- Reads `loads/wecc/county_mwh.csv` and, for `profile="dgen"`,
  `wecc/county_dg.csv.gz`; both are package data, so `DG` works from a pip
  install with either profile.
- Shares exist only for counties in `county_mwh.csv`, i.e. every county of
  the 13 WECC states, 2018–2022; other years use the same month of the
  nearest year. Any other county gets **zero DG with a `UserWarning`**
  **[tested]**.
- Months are UTC; EIA's are local (less than 1% energy shift).
- `compile` (`python3 -m loads.dgen --target=...`) writes every WECC
  county as **positive** output, the convention `CalibrateEnergyPeak(dg=...)`
  expects.

This replaces the earlier `DG(..., source="wecc/county_dg.csv.gz")` file
reader. The bundled `county_dg.csv.gz`/`county_dg_scaled.csv.gz` files
still hold positive dGen output; `loads.skill.wecc_dg` reads them in the
`loads` convention.

## Aggregator / aggregate

```python
Aggregator(targets: list[str], start, end)          # zero panel, .add(target, frame)
aggregate(targets: dict[str, (lat, lon)], dt_range: int | list[int] | DatetimeIndex,
          column: str, refresh=False) -> (DataFrame, mapping)
```

`aggregate` maps every **WECC** county to its nearest target and sums
`Estimator(..., config=EstimatorConfig(enduse=column))` estimates, then caches
by year and column only (changing targets needs `refresh=True`). A list of
years is not handled correctly. `Aggregator.add(target, frame)` takes a
frame with a column named `target`. Prefer `loads.skill.nearest_nodes` +
`allocate` on frames you produced and validated, or the precomputed
`node_estimate` for WECC240.

## Cluster

```python
Cluster(counties: list[str], column: str, threshold=0.99, preprocess=None,
        progress=None, refresh=False)
cluster.kmeans(n_clusters: int)  # sets .medoids, .members, .closest, .centroids
```

SVD + energy-weighted k-means of county load shapes (rolled to local
standard time). `loads/clusters.csv` maps each WECC county to one of six
`elec_total_MW` medoids (Lincoln OR, Maricopa AZ, Multnomah OR, San Luis
Obispo CA, Solano CA, Spokane WA), and
`loads/_explore/explore_estimator_clusters.csv` holds the hold-out error of
each `Estimator` harmonics choice per medoid (used by
`wecc/wecc_estimate.py`). The `configs.csv` of `Total` settings that some
docs still mention was removed with the deprecated modules (#39).

## CLI

```
loads {print,plot} [-S STATE] [-C COUNTY] [-D DATASET] [-B BUILDING_TYPE]
      [-Y YEAR] [-G] [-o OUTPUT] [-f FORMAT] [-p PRECISION] [-w] [-d]
```

Commands: `print`, `plot` (`viewer`, `test`, `help`, `info` are accepted
but not functional). `-D total` (default) prints the **2018 sector loads**
(`Total`): `-Y` only reaches the `weather` dataset. `-G` adds `elec_dg_MW`
and `elec_net_MW` to the `total` dataset with `DG.merge`. `plot` draws only `weather` and
`total`. Use `python3 -m loads.skill county|series` for year-aware output.
