# eudoxys/loads — package design (draft 11)

Status: draft, 2026-10-22. Reconstructed from the code on `main` at
`608b9c4` to record the design for version 1; the decisions below describe
what is implemented and need the maintainer's confirmation. Issue and PR
numbers (`#n`) refer to `github.com/eudoxys/loads`. Draft 2, 2026-10-22:
adds decision 19 and `skill/` (the agent skill merged from
`eudoxys/loads-skill`), proposed in the PR that adds them. 2026-11-11: adds
decision 20, which resolves open question 2 (`Total` only sums the sectors;
`Estimator` is the prediction API). Draft 3, 2026-12-17: adds decision 3b
(commercial load of buildings outside ComStock, #79). Draft 4, 2026-12-18:
adds decision 10b (sector DG from `eudoxys/dgen` in place of the
ResStock/ComStock PV, #76) and decision 10c (all DG from `eudoxys/dgen`;
resolves open question 9). Draft 5, 2026-12-18: adds decisions 3c
(`public_services` in `Total`), 4b and 4c (industrial and agricultural load
from `eudoxys/industry`; `loads.industry` and `loads.agriculture`
deprecated), 4d (industrial-billed water and wastewater taken out of the
EIA industrial sales) and 10d (industrial DG in `Industrial` and
`Agricultural`, #82), and edits decisions 2, 4 and 10b. Modeling notes and
their numbers are in `loads/README.md`. 2026-12-18: decision 3c edited
(`Estimator` trains with the `public_services` loads). Draft 6, 2026-12-28:
adds decision 21 (large data centers from `eudoxys/datacenters`, #49). Draft 7,
2026-12-28: adds decision 4e (industrial-billed data centers taken out of the
EIA industrial sales, #92). Draft 8, 2026-12-28: adds decision 3d (unlisted
data centers in commercial, #92). Draft 9, 2026-12-31: adds decision 3e
(commercial buildings scaled to CBECS 2018 by census division). Draft 10,
2026-12-31: adds decision 22 (site loads in `Total`, #77). Draft 11, 2027-01-01:
edits decision 22 (`Total` uses the `industry` site data by default).

## Purpose

`loads` estimates hourly electricity demand (MW) for each US county, broken
down by economic sector, for a requested period, driven by that county's
actual weather. It is meant for power-system planning studies that need a
realistic county or network-node load shape for a specific year.

- **Provides:** 2018 reference-year sector loads (residential, commercial,
  industrial, agricultural) and their end-use split; TSGAM predictions and
  samples of a load column for other periods; county rooftop-PV distributed
  generation (DG) and net load; calibration of a panel of county loads to
  state energy and regional peak targets; aggregation of counties onto
  network nodes (WECC240).
- **Excluded:** transportation load other than the electric transit of
  `eudoxys/public_services` (stub); wind DG;
  utility-scale generation; load growth and electrification scenarios
  (planned, #19); weather data (lives in `eudoxys/weather`); EIA form access
  (lives in `eudoxys/eia`); the WECC240 network model (lives in
  `eudoxys/wecc240`).
- **Coverage:** the accessors work for any US county with ResStock/ComStock
  data; the TSGAM, calibration, DG and node work has been exercised for the
  407 US WECC counties in 2018–2022.

## Decisions settled

Numbers are permanent: add `Nb` rows for related later decisions; edit a
reversed decision in place and note the date.

| # | Decision |
|---|---|
| 1 | The county is the modeling unit. Network nodes are built by aggregating counties (`loads.aggregate`, `wecc/node_estimate.py`), never modeled directly. |
| 2 | 2018 is the reference (training) year, because ResStock/ComStock 2018 AMY is the hourly source. Industrial and agricultural electricity is the 2014 NREL #97 county inventory scaled to the year's EIA-861 industrial retail sales by `eudoxys/industry` (decision 4b; edited 2026-12-18, it was the unscaled 2014 energy); NAICS 11 is counted in agriculture only, once (corrected 2026-12-15, #74: the inventories were described as 2019, and NAICS 11 was counted three times). `Total.TRAINING_YEAR = 2018`. |
| 3 | Residential load is ResStock building-type shapes scaled by Census housing units; commercial load is ComStock building-type shapes scaled by OpenEI floor area. |
| 3b | Commercial load also includes the electricity of the non-public buildings that ComStock does not model (CBECS 2018 service, other and vacant; about 118 TWh/yr, or 92 without the data center computing of decision 3d): the CBECS 2018 census-region totals are allocated to counties by OpenEI `no_match` floor area and shaped like the county's ComStock electric load; non-electric load is not added. On by default, `Commercial(...,unmatched=False)` turns it off; it is added after `C.csv.gz` is read, so that cache holds ComStock load only. The public buildings in that floor area come from `eudoxys/public_services` (its decision 8). (#79, 2026-12-17) |
| 3c | `Total` folds the county's `eudoxys/public_services` load (`PublicServices(state,county,2018,collect=PublicServices.SECTORS)`) into its existing sectors, as that package's decision 12 says: transit into `elec_transportation_MW`, every other category (street lighting, traffic signals, water supply, wastewater, retail and wholesale water conveyance pumping, public buildings) into `elec_commercial_MW`. No new column; `nonelec_` columns are unchanged (the package has no non-electric load); counties it does not cover (outside CONUS and DC) get zero. `Commercial` itself does not include it. `Total` cache version 7. `Estimator` trains on the same sectors: its `commercial` includes the load except transit and its `transportation` sector (in the default `EstimatorConfig.sectors`) is the transit, for `enduse` `elec_total_MW` or `elec_net_MW`, unless `EstimatorConfig.public_services=False`. (#82, 2026-12-18; `Estimator` edited 2026-12-18) |
| 3d | Data centers that are not listed in `eudoxys/datacenters` are in the commercial sector of `Total` and `Estimator`, not in `Commercial` itself (`loads._datacenter_remainder`). Their energy in a year is the LBNL national data center energy, less the listed sites (`Datacenter.table`, reference weather), less the server rooms in ComStock offices (28.3 TWh/yr, an upper estimate): 31.8 TWh in 2018 and 107.9 TWh in 2023. After 2023 the national energy is the 2023 value plus the growth of the listed sites, so the remainder stays at its 2023 value. All of it is spread by commercial floor area by default; `Datacenter.FLOORAREA_SHARE` (1.0) sets that fraction, and the rest follows the building area in the IM3 Open Source Data Center Atlas without the listed sites (`datacenter_atlas_matches.csv`). The hourly shape is a flat IT load with the overhead and weather-dependent cooling of `datacenters.cooling`, operator class `other`. The CBECS "other" computing and its part of cooling and ventilation (26 of 70 TWh/yr) are taken out of decision 3b, because the remainder supplies it. `Datacenter.UNLISTED = False` turns off both. `Total` adds the load after its cache is read (version 9), because it depends on the inventory, and doesn't use its cache with the switch off. `Estimator` does not train on it: it adds the load of each target year when `commercial` is one of its sectors. Calibration scales it with the rest of commercial. The `Energy` and `aggregate` caches go to version 3. (#92, 2026-12-28) |
| 3e | Commercial building electricity is scaled to CBECS 2018 by census division (added 2026-12-31): `Commercial` multiplies its electric columns by one factor per division, $f_D = c_D(E_D - P_D - K_D)/M_D$, where $E_D$ is the CBECS 2018 Table C13 electricity of the division, $P_D$ the `public_services` public buildings (public assembly, public order and safety, religious worship) that `Total` adds and CBECS also counts, $K_D$ the CBECS "other" computing that the unlisted data centers replace while `Datacenter.UNLISTED` is `True` (decision 3d), $c_D$ the share of the division's EIA-861 commercial sales in states with ComStock buildings, and $M_D$ the modeled ComStock and unmatched-building electricity of the division. The factors (0.70 Pacific to 1.58 West North Central) are in `loads/commercial_cbecs.csv` (`python3 -m loads._commercial_cbecs` makes them again). The cached and archived `C` and `T_*` files are not updated and hold the unscaled load: `Commercial` and `Total` apply the factor after reading them. `Commercial.CBECS = False` (or `cbecs=False`) turns it off. One factor corrects the division, not each state; shapes and non-electric load are unchanged. |
| 3f | The CBECS factor is applied by state (issue #102, added 2027-01-01; `Commercial.CBECS_BY_STATE = True`, default). The CBECS 2018 electricity of each division is split over its states by their EIA-861 commercial sales less the listed data centers in those sales (listed `Datacenter` energy less `datacenters.Datacenters.industrial_MWh`, not below zero), and each state's modeled buildings are scaled to its part: $f_s = c_D(E_D S_s/S_D - P_s - K_s)/M_s$, in `loads/commercial_cbecs_states.csv`. The division total stays the CBECS value. One division factor had moved the error of one state onto the others (California's ComStock intensity lowered Oregon and Washington; the Mountain floor-area deficit raised Nevada, whose ComStock load alone was 84% of its sales). The split uses EIA sales, so EIA commercial load that is not in buildings (oil and gas fields, irrigation, lighting billed as commercial) raises the factor of the states that have it (MT 2.95, WY 4.28, ND 3.87, SD 2.60). `CBECS_BY_STATE = False` restores decision 3e. |
| 4 | Industrial and agricultural load are shaped by NAICS code with the `eudoxys/industry` load shapes (`industry.LoadShape`: Census QPC operating schedules for manufacturing, continuous operation for agriculture, mining and the rest), built in local standard time and rotated onto the UTC hours of the year. They do not respond to weather. Edited 2026-12-18: they were flat unless a `loadshape` was supplied; the deprecated `Total.INDUSTRY_LOADSHAPE`/`AGRICULTURE_LOADSHAPE` still select the deprecated flat modules with that shape. |
| 4b | `loads.industrial.Industrial(state,county,*,year=None,dgen=None,refresh=False)` and `loads.agricultural.Agricultural` (same signature) return the hourly county load of a year (default 2018) from `eudoxys/industry`: `industry.Inventory(year)` (NREL #97 by county and NAICS code, scaled so each state's total over all codes equals EIA-861 industrial retail sales) times the NAICS shapes of decision 4. NAICS 11 goes to `Agricultural`, every other inventory code (including those the `industry` catalog leaves out, e.g. construction) to `Industrial`, so the state sum of the two is the EIA-861 industrial sales. Columns are those of `Commercial`; electric load is all baseload. Cached without DG as `I_{year}.csv.gz`/`A_{year}.csv.gz` (version 2). `Industrial.table(state=None,year=None)` (and `Agricultural.table`) gives the average MW of every county of a state, or of every state, without DG; the CLI prints it when `-C` is not given, in place of the deprecated modules' state-wide tables. The facility `industry.Catalog` is not used: at county level its rows and `energy` add up to the same inventory, and it needs national FRS downloads. `loads.industry.Industry` and `loads.agriculture.Agriculture` are deprecated (`DeprecationWarning` on construction) and kept in place; package code no longer uses them except for decision 4c. (#82, 2026-12-18) |
| 4c | `eudoxys/industry` has electricity only, so the `nonelec_` columns of `Industrial` and `Agricultural` are the 2014 NREL #97 non-electric average load of the deprecated `Industry`/`Agriculture` (not scaled), times the sector's electric shape (flat where the county has no electric load). (#82, 2026-12-18) |
| 5 | Other periods are predicted with a TSGAM (`tsgam`) fitted to the 2018 load and the county's NSRDB weather (`temperature_degF`, `humidity_pc` by default), on log load, by `Estimator` (decision 20). Edited 2026-11-11: the separate `Total` TSGAM (which also predicted `elec_dg_MW` from `direct_Wpms`, `diffuse_Wpms`) is removed. |
| 6 | Every data accessor subclasses `pd.DataFrame` and does its work in `__init__`; `Units` subclasses `float`. |
| 7 | Every expensive accessor is cache-first through `eudoxys/cache`, namespaced `package="loads"` with a cache `version` that is bumped when the cached format changes; `CACHEDIR` class attribute and `refresh` argument. |
| 8 | Columns encode fuel, category and unit: `{elec\|nonelec}_{baseload\|cooling\|heating\|total\|dg\|net}_MW`; `Total` reports `elec_{sector}_MW`. Weather columns keep `weather.Weather` names. |
| 9 | Time index is hourly, tz-aware UTC, named `timestamp`, hour-beginning. |
| 4d | Water supply and wastewater (NAICS 2213) are commercial by EIA's sector definitions and are in `public_services`, but utilities report some of their accounts as industrial in EIA-861 retail sales, and the inventory has no NAICS 2213 rows, so the state scaling would spread that share over the industrial and agricultural codes and count it twice. Before `industry.Inventory` scales the inventory, each state's EIA-861 industrial sales are reduced by `Industrial.WATER_SHARE` times its `public_services` `water_supply` + `wastewater` energy; `public_services` is unchanged. `WATER_SHARE=None` uses 0.5 (`loads._industry_load.DEFAULT_WATER_SHARE`), an assumption: no public source gives the industrial-billed share, and 0.5 minimizes the worst-case error for a share from 0 to 1. That error (at most half the state's water energy: 3.0% of industrial sales in the median state, 9.5% in CA, 19% in DC) falls on `Industrial`/`Agricultural`, the larger loads, rather than on `public_services`, where water is 27% of the load. A float or a `{state: share}` dict overrides it (not cached). Retail and wholesale conveyance pumping are not deducted; states outside CONUS and DC are not reduced. Options and numbers in `loads/README.md`. (#82, 2026-12-18) |
| 4e | Data centers that utilities report as industrial in EIA-861 are taken out of the state's industrial sales before `industry.Inventory` scales the inventory, together with the water of decision 4d. The inventory has no data centers (NAICS 518210), so the scaling would spread them over the industrial and agricultural codes, and `loads.datacenter` would count them again. The energy is `datacenters.Datacenters.industrial_MWh(year)` (its decision 20; by state, from a table by year and utility, 2018-2025: the sales of six utilities with one dominant data center customer less those of their other customers): 5.2 TWh in 2018, in OK, OR, SC and WY. The year is that of the sales used; after the table's last year, that year holds. Only sites found this way are deducted, so it is a lower limit. `Industrial.DATACENTERS=False` (inherited by `Agricultural`) leaves them in and is not cached. Cache versions: `I`/`A` 3, `Total` 8. (#92, 2026-12-28; edited 2026-12-28: the table moved from `loads` to `eudoxys/datacenters`, with the same values, #94) |
| 10 | DG is a negative load in `elec_dg_MW`; `elec_net_MW = elec_total_MW + elec_dg_MW`. |
| 10b | `Residential` and `Commercial` keep ResStock/ComStock `elec_total_MW` (gross of on-site PV) but replace their PV in `elec_dg_MW` with the county's EIA-861M small-scale solar of the same sector from `eudoxys/dgen` (`dgen.DG(state,county,2018)["elec_dg_{residential,commercial}_MW"]`, ≤ 0), so `elec_net_MW` is on the basis of EIA-861 retail sales, which are net of behind-the-meter generation. On by default; `dgen=False` (or the class attribute `DGEN`) keeps the stock PV. Applied after `R.csv.gz`/`C.csv.gz` are read (they still hold the stock PV, cache versions unchanged); `dgen` caches its own result. `Total` builds its sectors with `dgen=False` (it sums gross load only, decision 20); `Estimator` asks for the sector DG only when `enduse` is `elec_net_MW` or `elec_dg_MW`. The industrial DG goes to `Industrial` and `Agricultural` (decision 10d); exports are not modeled. (#76, 2026-12-18; edited 2026-12-18 for #82) |
| 10c | All DG comes from `eudoxys/dgen`. `loads.DG` is `dgen.DG` (re-exported), and the CLI `-G` and `loads.skill` (`county_loads(dg=True)`) merge its all-sector `elec_dg_MW` with `dgen.DG.merge`. `loads/dgen.py` (EIA-861M by load share) is left in place, unchanged, but no package code uses it; its module docstring explains how to replace its results with `eudoxys/dgen` by hand. The checked-in `wecc/county_dg*.csv.gz` files are not regenerated. Resolves open question 9 (2026-12-18). |
| 10d | `Industrial` and `Agricultural` put the county's `dgen` industrial small-scale solar (`elec_dg_industrial_MW`) in `elec_dg_MW`, split between them by their share of the county's annual electricity in the year (`Industrial.share()`; all to `Industrial` in a county with neither), because EIA reports agricultural accounts as commercial or industrial depending on the utility and `dgen` has no agricultural sector. On by default; `dgen=False` (or `DGEN`) gives zero. Applied after the cache is read; `Total` and its cache don't use it. The `dgen` `other` DG (EIA small-scale solar reported in no sector) goes to no sector frame: it is only in the all-sector `elec_dg_MW` of `DG.merge`, the CLI `-G` and `loads.skill`. Net load is not clipped: where the DG exceeds the nearly flat load, `elec_net_MW` is negative (logged at DEBUG). Resolves the decisions of #82 (2026-12-18). |
| 12 | Energy and peak calibration (`CalibrateEnergyPeak`, `Calibrate` before 2026-11-11) solves the Meyers–Chassin hierarchical net-load shaping SOCP: per-unit affine map $L=sX+b$, soft per-state energy targets, hard regional peak ceilings, DG fixed; solved independently per UTC calendar month. |
| 12b | Calibration weights are not tuned per run: with `search=True` a predeclared grid (`CalibrateEnergyPeak.GRID`) is solved and a fixed rule selects the result (peak shortfall ≤ `PEAK_SHORTFALL_TOL`, state energy error ≤ `STATE_ENERGY_TOL`, nonnegative load, then least shape RMSE). |
| 12c | `CalibratePeaks` is the solver-free alternative: within each interval of the observed peak/trough data (columns `max`, `min`, indexed by interval start) the sum of the `basis` columns is mapped affinely so its `peak` percentile (method `higher`) equals the observed max and its `trough` percentile (method `lower`) equals the observed min; each of the `columns` to calibrate is scaled and gets the offset times its interval mean over the basis mean. Both default to the columns whose names end in `_MW`. Other columns and hours outside the intervals are unchanged. |
| 12d | Calibration to EIA-930 BA demand (`CalibrateHourly`) is a proportional disaggregation, not an optimization: each balancing authority's hourly demand is split among the units it serves in proportion to their estimated load times their BA participation factor (method of `eudoxys/wecc240` PR #2). Every BA hour with demand is matched exactly; BAs without demand keep the estimate; missing demand hours are `NaN` by default. Factors are inputs, not built by the class. EIA-930 demand is net of DG, so the result is net load and may be negative: with `dg`, the BA's gross demand (demand + the DG of its units) is split in proportion to the units' gross load and each unit's fixed DG is subtracted (as in decision 12, DG is never scaled). Without `dg` the load must be nonnegative (the `wecc240` method clips net load at zero); revised 2026-11-09. (`CalibrateForm930` before 2026-11-11.) |
| 12e | Energy-only calibration (`CalibrateEnergy`) is the proportional rescale of the `loads` agent skill (`scale_to_energy`, `scale_monthly`): each unit's gross load is multiplied by one positive factor per block (the whole period, or each UTC calendar month) so its net energy (gross − fixed DG) equals the target. The shape and load factor are unchanged. Added 2026-11-11. |
| 12f | `Calibrate(data,config)` calibrates one standard `loads` frame (e.g., `Total`, `Estimator`) and returns a frame with the same index and columns. The data in its `CalibrateConfig` chooses the class: `demand` → `CalibrateHourly`, `peaks` → `CalibratePeaks`, `energy` and `peak` → `CalibrateEnergyPeak`, `energy` → `CalibrateEnergy`; any other combination raises `CalibrationError`. Options are the chosen class's keyword arguments that `Calibrate` doesn't set; they are given when the configuration is constructed and are mutable attributes afterwards. The basis (default `elec_net_MW`, else `elec_total_MW`) is matched with `elec_dg_MW` fixed; the calibrated gross load replaces `elec_total_MW`, the other `elec_..._MW` columns are scaled hour by hour by calibrated/uncalibrated gross load, and `elec_net_MW = elec_total_MW − |elec_dg_MW|`. Each calibration class lives in its own private module (`_calibrate_energy.py`, `_calibrate_energypeak.py`, `_calibrate_peaks.py`, `_calibrate_hourly.py`) and is re-exported by `loads.calibrate`. Added 2026-11-11. |
| 12g | `CalibrateTotal(data,config)` and `CalibrateNet(data,config)` calibrate a panel whose columns are counties (`"County ST"`, checked against `fips`) or nodes (geohashes) with the same method selection as `Calibrate`. The DG to consider is `CalibrateConfig.dg` (panel, either sign, magnitude used); it is held fixed and the targets are net of it, and the classes don't care whether it is scaled (e.g., `county_dg.csv.gz` or `county_dg_scaled.csv.gz`). `CalibrateTotal` returns total (gross) load, `CalibrateNet` net load (total − DG, may be negative); both carry the other as `.net`/`.total`. Panel targets may couple units: `CalibrateEnergyPeak` takes the `states` and `regions` options (required `states` for geohash columns), `CalibratePeaks` matches the panel sum, and `CalibrateHourly` takes `CalibrateConfig.factors` for demand by BA. `Calibrate` rejects `dg`, `factors`, `states` and `regions`. Added 2026-11-11. |
| 13 | Counties are clustered by SVD + k-means on `elec_total_MW`; k = 6 (`loads/clusters.csv`). A cluster's medoid stands in for its members when per-county tuning is too costly. |
| 14 | Estimator harmonics for each medoid are the most parsimonious within 1% of the best found in the sweep (`_explore/explore_estimator_clusters.csv`); the WECC estimate uses the MAPE row. |
| 15 | The WECC county estimate keeps 2018 actual sector loads and rescales each month of 2018–2022 so its energy equals the EIA 861M retail sales allocated to the county plus the county's DG (gross load). |
| 16 | County → node allocation: counties containing WECC240 load busses split in proportion to bus load; other counties go wholly to the nearest load node; Canadian and Mexican node loads come from `wecc240` node files. Factors are constant in time. |
| 17 | Sibling packages are dependencies through `git+` URLs in `requirements.txt`; dependencies are dynamic in `pyproject.toml`. Python is pinned to 3.12. |
| 18 | Tests have two tiers: fast offline tests always run; networked tests are marked `network`, use Alameda CA or a single month, and are skipped when they would need a full WECC build that is not in the cache. |
| 19 | The agent skill for users of the package (`SKILL.md`, `reference/`) and its helpers ship inside the package as the `loads.skill` subpackage (the one exception to the flat layout, because a skill is a folder), so the skill always describes the installed version. `import loads` does not import it. `loads/_test/test_skill_loads_api.py` pins, offline, every `loads` behavior the skill documents; a change that breaks one updates the skill in the same PR. |
| 20 | `Total` only sums the sectors: `Total(state,county,*,fuel="elec",refresh=False)` returns the 2018 `{fuel}_{sector}_MW` columns and `{fuel}_total_MW`, their sum, and nothing more (no weather, DG, net load, prediction or sampling). `Estimator` is the supported prediction API; DG is added to either with `DG.merge`. Resolves open question 2 (2026-11-11). Edited 2026-11-11: AR sampling, removed with the `Total` TSGAM, moved to `Estimator` (`EstimatorConfig.samples`, `percentile`, `random_state`; seeded by default), and `EstimatorConfig(ar=True)` uses `Total`'s AR lags 1–9 (AR stays off by default). Edited 2026-12-31: `sites=True` applies the site loads of decision 22. |
| 21 | Large data centers are the sector `datacenter`, from `eudoxys/datacenters` through `loads.datacenter.Datacenter(state,county,*,year=None,weather=None)`: the inventory of the year (facilities with more than 40 MW of current or planned IT power that Epoch AI tracks or that have public power data for the site), flat IT load at `LOAD_FACTOR = 1.0` (assumptions), fixed overhead in `elec_baseload_MW` and weather-dependent cooling in `elec_cooling_MW`; years before 2018 are zero. `Total` has `{fuel}_datacenter_MW` (the 2018 load), added after its cache is read, so cached and archived files stay valid and its version is unchanged. `Estimator` does not train on it (it follows the build-out of the sites, not the weather): it adds the load of each target year, with the NSRDB weather of that year, to the prediction or every sample, and reports it in `{fuel}_datacenter_MW`. On by default; leaving `datacenter` out of `EstimatorConfig.sectors` turns it off. Calibration holds it fixed, because it is known by facility: `Calibrate` keeps the frame's `{prefix}_datacenter_MW`, and `CalibrateTotal`/`CalibrateNet` the `CalibrateConfig.fixed` panel; targets include it and the rest of the load is calibrated to meet them. The `Energy` and `aggregate` caches go to version 2. (#49, 2026-12-28) |
| 22 | Large sites of known energy move their energy to their own county in `Total` (private `loads._sites`; issue #77, added 2026-12-31, edited 2027-01-01). The sites are the 2018 rows of the `industry` site data (`industry.Sites`, `industry/data/sites.csv`, eudoxys/industry decision 31) and the sites registered with `Total.add_site(state,county,energy_MWh,*,sector="industrial",name=None,replaces=None,share=1.0,shape=None,source=None)`; a registered site with the same state and name replaces a row of the site data. `Total(...,sites=True)` (default) uses both, `sites=None` the registered sites only, `sites=False` none. For each sector with sites in the state, `Total` takes the energy that each site stands for out of its county (`replaces`: `share` of the county inventory energy of a NAICS code prefix, or MWh), scales the remaining sector load of every county of the state by $f = (S - \sum_k E_k)/(S - \sum_k R_k)$ and adds each site's hourly load (flat, the county's sector shape, monthly weights or an hourly series) to its county. The state total of the sector, and so its match to EIA-861 sales, does not change; this equals taking the site energy out of the state's sales before the inventory is scaled. The correction is applied after the cache is read, so cached and archived files stay valid. `Industrial`, `Agricultural`, `Commercial`, `Estimator` and the WECC files don't use sites yet, and equipment capacity limits are left for later (`TODO.md`). |

## Conventions inherited

From the `eudoxys-package` skill (`github.com/eudoxys/claude`) and sibling
packages:

- `eudoxys/cache`: cache paths, `Cache.CACHEDIR`, `cache backup`.
- `eudoxys/fips`: `States()`/`Counties()` lookups and validation; county
  names without "County"; WECC membership via `Counties(...).loc["WECC"]`.
- `eudoxys/weather`: NSRDB weather columns and credentials in
  `~/.nsrdb/credentials.json`.
- `eudoxys/eia`: `Form861m` (small-scale solar), `HS861m` (retail sales).
- `eudoxys/industry`: `Inventory` (county electricity by NAICS code, EIA
  scaled), `QPC`, `LoadShape` (mean 1, local standard time); `industry`
  does not import `loads` (its decision 19). The import name `industry` is
  the package; `loads.industry` is this package's deprecated module.
- `eudoxys/public_services`: `PublicServices(...,collect=SECTORS)`
  `elec_commercial_MW`, `elec_transportation_MW`; it does not import
  `loads` (its decision 7).
- `eudoxys/datacenters`: `Datacenters` county loads by year in the `loads`
  columns, and `Datacenters.industrial_MWh` (decision 4e); it does not import
  `loads`.
- `eudoxys/dgen`: `DG` sector columns `elec_dg_{sector}_MW` (≤ 0) and
  `DG.merge`; `dgen` does not import `loads` (its decision 12). The import
  name `dgen` is the package; `loads.dgen` is this package's own module.
- pdoc docstrings with dashed-underline sections; `@private` hides helpers.
- CLI options named as constructor arguments; `makeargs` filters on
  `__init__.__annotations__`.

## Module layout

```
loads/
  __init__.py        package docs (spec, columns, data-flow diagram)
  cli.py             main(): loads {print,plot} -S -C -D -Y -B -f -o -p -w -d
  # raw sources
  resstock.py        RESstock(state,county=None,building_type=None,refresh=False)
  comstock.py        COMstock(state,county=None,building_type=None,refresh=False)
  units.py           Units(state,county=None,year=None,refresh=False,aggregate=sum) -> float
  floorarea.py       Floorarea(state=None,county=None,year=None,refresh=False)
  # sector models
  residential.py     Residential(state,county,*,collect=None,dgen=None,refresh=False)
  commercial.py      Commercial(state,county,*,collect=None,unmatched=None,dgen=None,cbecs=None,refresh=False)
  _commercial_cbecs.py factor(state,unlisted,by_state), calculate(), calculate_states(): CBECS 2018 factors (private, decisions 3e, 3f)
  _sites.py          apply(data,state,county,sites,...): site loads in Total (private, decision 22)
  commercial_cbecs.csv the division factors
  _sector_dg.py      replace_dg(data,state,county,sector,share=1.0): eudoxys/dgen sector DG (private, decisions 10b, 10d)
  industrial.py      Industrial(state,county,*,year=None,dgen=None,refresh=False); Industrial.share(state,county,year)
  agricultural.py    Agricultural(state,county,*,year=None,dgen=None,refresh=False) (NAICS 11)
  _industry_load.py  county_load(state,county,year,agricultural): eudoxys/industry inventory x NAICS shapes (private, decision 4b)
  industry.py        deprecated (decision 4b): Industry(state=None,county=None,loadshape=None,refresh=False)
  agriculture.py     deprecated (decision 4b): Agriculture(state=None,county=None,loadshape=None,refresh=False)
  transportation.py  Transportation() -> NotImplementedError
  datacenter.py      Datacenter(state,county,*,year=None,weather=None); Datacenter.table(state,year,weather) (decision 21)
  dgen.py            legacy, not used (decision 10c): DG(state,county,date_range=None,profile="weather",...);
                     DG.merge(data,state,county); SmallScaleSolar(year,state=None,source=None); compile()
  __init__.py        re-exports DG = dgen.DG from eudoxys/dgen (decision 10c)
  _solar_estimator.py SolarEstimator (private, unused by DG default)
  # models
  total.py           Total(state,county,*,fuel="elec",refresh=False,sites=True|None|False), Total.add_site(...): 2018 sector sum only (with public_services, decision 3c, and data centers, decision 21)
  estimator.py       Estimator(county_st,years=None,*,config=EstimatorConfig()): prediction API
  energy.py          Energy(state,counties,year,month=None,*,groupby="1MS",...)
  calibrate.py       Calibrate(data,config); CalibrateTotal(data,config); CalibrateNet(data,config)
                     CalibrateConfig(*,energy=None,peak=None,peaks=None,demand=None,dg=None,fixed=None,factors=None,basis=None,**options)
  _calibrate_fixed.py       fixed_load(fixed,load): checks a load that is not calibrated (private, decision 21)
  _calibrate_energy.py      CalibrateEnergy(load,energy,*,dg=None,fixed=None)
  _calibrate_energypeak.py  CalibrateEnergyPeak(load,*,energy,peak,dg=None,fixed=None,states=None,regions=None,search=False,...)
  _calibrate_peaks.py       CalibratePeaks(load,peaks,*,peak=1.0,trough=0.0,basis=None,columns=None)
  _calibrate_hourly.py      CalibrateHourly(load,factors,demand=None,*,dg=None,fixed=None,missing="nan",refresh=False); .allocate(factors)
  cluster.py         Cluster(counties,column,threshold=0.99,...)
  aggregate.py       Aggregator(targets,start,end); aggregate(targets,dt_range,column)
  clusters.csv       county_st -> medoid
  skill/             agent skill: SKILL.md, reference/*.md, examples/; loads.skill helpers
                     (resolve, series, county_loads, validate, shape_to_targets,
                     wecc_estimate, allocate, to_csv, ...; CLI python3 -m loads.skill)
  wecc/              WECC maintenance scripts and their data (see MANIFEST.md)
  caiso/ isone/      reference ISO hourly loads
  _test/ _validate/ _explore/ _review/
  # planned
  normalize.py       import arbitrary load data into a standard frame (#35, PR #36)
  growth            load growth for commercial floor area and beyond (#8, PR #19)
  estimator.py       holdout folds (#24, PR #38)
  transportation.py  transportation load (no issue yet)
```

### Constructors and columns

Location arguments are `state` (two-letter) and `county` (name without
"County") for the accessors and `Total`; `Estimator`, `Cluster`,
`clusters.csv` and the WECC outputs use `"County ST"`. Every cached
accessor takes `refresh:bool=False`.

| class | index | columns |
|---|---|---|
| `RESstock`, `COMstock` | `timestamp` (2018) | `{fuel}_{enduse}` per building type |
| `Residential`, `Commercial` | `timestamp` (2018) | `elec_{baseload,cooling,heating,total,dg,net}_MW` (`dg` from `eudoxys/dgen` unless `dgen=False`, decision 10b), `nonelec_{baseload,cooling,heating,total}_MW` |
| `Industrial`, `Agricultural` | `timestamp` (`year`) | `elec_{baseload,cooling,heating,total,dg,net}_MW` (`dg` share of the `dgen` industrial DG unless `dgen=False`, decision 10d), `nonelec_{baseload,cooling,heating,total}_MW`; cooling and heating always zero |
| `Datacenter` | `timestamp` (`year`) | as `Industrial`; heating, DG and non-electric columns always zero |
| `Industry`, `Agriculture` (deprecated) | `timestamp` (flat shape) | `elec_`/`nonelec_` `baseload`, `total`, `net` (flat); cooling, heating, DG columns always zero |
| `DG` (`dgen.DG`) | `timestamp` | `elec_dg_{residential,commercial,industrial,other}_MW`, `elec_dg_MW` (all ≤ 0) |
| `Total` | `timestamp` (2018) | `{fuel}_{residential,commercial,industrial,agricultural,transportation,datacenter}_MW`, `{fuel}_total_MW` |
| `Estimator` | `timestamp` (`years`) | weather, `{fuel}_datacenter_MW` (unless left out of `sectors`), `enduse`; with `years=None` also `status` (`T`/`H`), `actual`, `prediction` |
| `Energy` | period start | one column per county, MWh |
| `Calibrate` | as `data` | `data` with calibrated `_MW` columns; `.config`, `.method`, `.calibration`, `.uncalibrated`, `.basis` |
| `CalibrateTotal`, `CalibrateNet` | as `data` (county or geohash columns) | calibrated total or net load (MW); `.total`, `.net`, `.dg`, `.config`, `.method`, `.calibration`, `.uncalibrated`, `.counties`, `.geohashes` |
| `CalibrateEnergy` | as `load` | scaled gross load (MW); `.parameters`, `.scale`, `.net` |
| `CalibrateEnergyPeak` | as `load` | shaped load (MW); `.parameters`, `.summary`, `.states`, `.constraints` |
| `CalibratePeaks` | as `load` | calibrated load (MW); `.parameters`, `.uncalibrated`, `.calibrated`, `.basis`, `.calibrated_columns` |
| `CalibrateHourly` | as `load` | net load calibrated to BA demand (MW, may be negative with `dg`); `.gross`, `.dg`, `.factors`, `.demand`, `.estimate`, `.scale`, `.uncalibrated`, `.unassigned`; `.allocate(factors)` → node loads |

Composition: `Total` sums the sector frames on the 2018 index, with the
`public_services` load in commercial and transportation (decision 3c);
`elec_total_MW` is their sum and excludes DG. `Total` adds nothing else
(decision 20). `Estimator` returns only its weather columns, `enduse` and
its data center part,
not the sector breakdown. `DG.merge` (`dgen.DG.merge`) adds the all-sector
`elec_dg_MW` and `elec_net_MW` to either.

## Sources

| output | primary source | fallback | anchor/reconciliation |
|---|---|---|---|
| residential shape | NREL ResStock 2018 AMY (OEDI S3), by county | — (zero frame if a building type is absent) | — |
| residential scale | US Census housing units, 2020-2024 estimates; Connecticut counties from the 2020-2021 estimates, the latest by county instead of planning region (#89) | error if a county has no Census row | — |
| commercial shape | NREL ComStock 2018 AMY (OEDI S3), by county | — (zero frame if a building type is absent) | — |
| commercial scale | OpenEI #906 floor area | zero load (logged) | — |
| commercial, CBECS division scaling (decision 3e) | CBECS 2018 Table C13 electricity by census division; ComStock AMY2018 building metadata; `public_services` public buildings; EIA-861 2018 commercial sales (coverage) | factor 1.0 for a state without a division | division electricity of the modeled buildings equals CBECS less the public buildings and, with unlisted data centers, their computing |
| commercial, buildings outside ComStock (decision 3b) | CBECS 2018 Tables C15 (region) and C13 (national, for suppressed cells) | flat baseload where the county has no ComStock load | allocated by OpenEI `no_match` floor area |
| industrial, agricultural electricity (decisions 4b, 4d, 4e) | `eudoxys/industry`: NREL #97 county inventory by NAICS code (2014), Census QPC schedules | — | state totals scaled to EIA-861 industrial retail sales of the year less 0.5 × `public_services` water and wastewater and less the industrial-billed data centers (decision 4e; forced by `industry.Inventory`) |
| industrial, agricultural non-electric (decision 4c) | NREL #97 (2014) through the deprecated `loads.industry`/`loads.agriculture`; NAICS 11 from the agriculture end-use rows only | — | not checked |
| public services (decision 3c) | `eudoxys/public_services` county table (2018 basis) and schedules | zero outside CONUS and DC | none in `loads` |
| data centers (decision 21) | `eudoxys/datacenters`: inventory by year (Epoch AI, EIA-861, operator reports), NSRDB weather | zero (no listed facility, or before 2018) | none in `loads` |
| industrial DG (decision 10d) | `dgen` `elec_dg_industrial_MW`, split by annual electricity | `dgen=False`: zero | as `dgen` |
| weather | NSRDB via `eudoxys/weather` | — | — |
| DG (`DG` = `dgen.DG`, `DG.merge`; `Residential`, `Commercial` by sector; decisions 10b, 10c) | `eudoxys/dgen`: EIA-861M small-scale PV by state, month and sector, allocated by OEDI developable roof area (lidar counties) or housing units/floor area, shaped by PVWatts with NSRDB weather | `dgen=False`: ResStock/ComStock PV | monthly county sector DG = EIA × share (forced by `dgen`) |
| legacy DG (`loads.dgen`, not used; decision 10c) | EIA-861M small-scale PV by state and month (`eia.Form861m`), allocated by county share of state load (`wecc/county_mwh.csv`), shaped by NSRDB GHI or dGen county profiles | state dGen profile for counties missing or all zero in dGen; NaN for months without EIA data | monthly county DG = EIA × load share |
| DG (calibration) | NREL dGen nodal DG → `wecc/county_dg.csv.gz`, unscaled (calibration test, validation and review) | none (counties missing from it have no DG) | not scaled; `county_dg_scale.py` builds an EIA-scaled copy that they do not use |
| county monthly energy | EIA 861M retail sales (`HS861m`), allocated by `Energy` | — | state sales |
| regional peaks | EIA-930 BA demand, cleaned (`_test/data`) | — | CAISO, WECC |
| BA monthly min/max (review) | EIA-930 BA demand, cleaned (`_test/data/ba_minmax_target.csv`) | — | 28 US WECC BAs |
| county → BA factors | EIA-861 2018 service territory and utility sales by BA, fitted to `wecc/county_mwh.csv` (`wecc/county_ba.py`) | state BA shares for unlisted counties | curated overrides (`wecc/county_ba_overrides.csv`) |
| BA demand (`CalibrateHourly`) | EIA-930 demand by BA, given or downloaded with `eia.Form930` | — (missing hours `NaN` or kept) | each BA's hourly demand, matched exactly |
| node map | `eudoxys/wecc240` bus GIS and county–node map | nearest load node | WECC240 bus loads |

## Method

1. **Sector loads (2018).** Build each sector frame from its source, scale
   to the county, scale the commercial buildings to CBECS 2018 by census
   division (decision 3e), add the `public_services` load to commercial and
   transportation (decision 3c), and sum them (`Total`). Sites of known
   energy (the `industry` site data and registered sites) replace their
   inventory allocation, with the state total of the sector unchanged
   (decision 22).
2. **Prediction.** `Estimator` fits TSGAM on the 2018 sector sum and 2018
   weather (log load, yearly/weekly/daily harmonics, temperature and
   humidity) and predicts the requested years from their weather. The large
   data centers of each year are then added (decision 21).
3. **DG and net load.** `dgen.DG` allocates the state's monthly EIA-861M
   small-scale PV of each sector to the county and shapes it hourly with
   PVWatts (decisions 10b, 10c); `DG.merge` adds it (negative) to a load
   frame and sets net load.
4. **Calibration (optional).** `Calibrate` calibrates one county's frame
   with the method its data supports (decision 12f), and `CalibrateTotal`/
   `CalibrateNet` a panel of counties or nodes (12g). For a panel of
   counties, decision 12 is solved month by month. State energy is soft (reported, not forced); regional
   peaks are hard ceilings. Alternatively, `CalibrateHourly` splits each
   balancing authority's hourly EIA-930 demand among its counties in
   proportion to their estimated gross load, with their rooftop PV fixed, so
   the calibrated net load may be negative (decision 12d); `CalibratePeaks`
   matches interval peaks and troughs (12c) and `CalibrateEnergy` energy
   alone (12e).
5. **WECC estimate.** For each WECC county, estimate 2018–2022 with the
   medoid's harmonics and rescale monthly to gross load (decision 15). The
   monthly energy is forced to match; the hourly shape is not adjusted.
6. **Nodes.** Allocate county loads to WECC240 nodes (decision 16) and add
   foreign node loads. Node loads are not calibrated.

## Outputs

### `loads/wecc/wecc_estimate.csv.gz`

Key: `timestamp`. One column per WECC county (`COUNTY ST`), sorted by state
then county; 407 counties; 2018-01-01 to 2022-12-31 hourly.

| column | dtype | notes |
|---|---|---|
| `timestamp` | datetime, UTC | hour beginning |
| `COUNTY ST` | float | calibrated gross load, MW, 4 decimals |

```
timestamp,Apache AZ,Cochise AZ,Coconino AZ,...
2018-01-01 00:00:00+00:00,123.4279,162.813,174.1101,...
2018-01-01 01:00:00+00:00,127.7161,176.4158,176.2965,...
```

### `loads/wecc/wecc_total_estimate.csv.gz` and `node_estimate_total.csv.gz`

Same layout as `wecc_estimate.csv.gz` and `node_estimate.csv.gz`, but the
`Estimator` load is not rescaled (uncalibrated gross load, no DG). They are
built from the current sector loads, with the CBECS scaling of decision 3e;
the 2018 values equal `Total`. `wecc_estimate.csv.gz` and
`node_estimate.csv.gz` are from before decisions 3b–3e and 4b–4e.

### `loads/wecc/node_estimate.csv.gz` and `node_estimate_cf.csv`

Key: `timestamp`; one column per WECC240 node geohash (uncalibrated MW).
Factors: `county_st, node, cf, method` with `method` in `bus`, `nearest`;
each county's `cf` sums to 1.

## Files and formats

- Cache: `{cache dir}/loads/{version}/{state}/{county}/{code}.csv.gz`, codes
  `R`, `C`, `I_{year}`/`A_{year}` (`Industrial`/`Agricultural`, version 3), `T_{fuel}_1h_sectors` (`Total`, version 8), building types, `units`, `MWH_*`, `CF_*`.
- Checked-in outputs are `.csv.gz` with hourly UTC rows and `County ST`
  columns. Their sizes (18–82 MB) make the repo large to clone (see open
  questions).

## Dependencies and gaps in sibling packages

| need | status |
|---|---|
| county lookup by name | `fips.Counties` ✔; duplicate names (Baltimore, St. Louis, VA cities) can't be disambiguated (#33) |
| cache outside site-packages | `Cache.CACHEDIR` override ✔ (used by `conftest.py`); default is inside the `cache` install |
| hourly weather | `weather.Weather` ✔ (NSRDB credentials required) |
| EIA retail sales, small-scale solar | `eia.HS861m`, `eia.Form861m` ✔ |
| county sector DG (decisions 10b, 10d) | `dgen.DG` ✔ (`eudoxys/dgen`, draft design; its `version` is `0.0.0`) |
| industrial and agricultural electricity and shapes (decision 4b) | `industry.Inventory`, `industry.QPC`, `industry.LoadShape` ✔ (`eudoxys/industry`, `version` `0.0.0`; GDR 1832 manufacturing and OpenEI 6461 water shapes not read yet; no non-electric energy) |
| public-service loads (decision 3c) | `public_services.PublicServices` ✔ (`eudoxys/public_services`, `version` `0.0.0`; CONUS and DC only) |
| large data centers (decision 21) | `datacenters.Datacenters` ✔ (`eudoxys/datacenters`; over 40 MW, tracked by Epoch AI or with public power data; no IT load shape) |
| industrial-billed data centers (decision 4e) | `datacenters.Datacenters.industrial_MWh` ✔ (six utilities, a lower limit) |
| TSGAM | `tsgam` (`cvxgrp/tsgam`) ✔; not a Eudoxys package |
| WECC240 bus/node data | read from `eudoxys/wecc240` raw URLs or a sibling clone; not a declared dependency |

## Known issues to handle

Tracked in issues or `CLAUDE.md` "Known rough edges"; listed here because
they bear on the version 1 contract.

- **Packaging.** `pyproject.toml` ships `*.py` only, so `clusters.csv`,
  `wecc/*` and `caiso/*` are missing after a non-editable install (CI uses
  `pip install .`). `version = "0.0.0"` hides the package from `epm`, and
  `keywords` lacks `"eudoxys"`.
- **Stale references.** `loads/__init__.py` and `CLAUDE.md` name
  `loads.cast`, `configs.csv`, `evaluate_lag.py` and `tsgam_evaluate.py`,
  which are not in the repo.
- **Public API.** `loads/__init__.py` re-exports nothing; users import from
  submodules.
- **Legacy DG.** `loads.dgen` is kept but not used (decision 10c). It and
  `eudoxys/dgen` use the same EIA data with different county allocations and
  shapes, so its results (and the `wecc/county_dg*.csv.gz` files) don't
  agree with `dgen` county by county. The module name also shadows the
  `dgen` package when `loads/` itself is on `sys.path`.
- **DG sign.** `wecc/county_dg*.csv*` and `CalibrateEnergyPeak(dg=...)` use positive
  DG; `elec_dg_MW` is negative (decision 10). Conversions must be explicit.
- **`Total`.** No `year` argument by design (decision 20); CLI `-Y` only
  reaches `weather` (#26). The prediction issues of #32 (bridged
  non-contiguous `date_range`, unseeded sampling) left with the `Total`
  TSGAM: `Estimator` fills gaps between years and seeds its samples
  (`EstimatorConfig.random_state=42`). `Estimator` estimates start with NaN hours (weather lags).
- **`DG`.** Months are taken in UTC (EIA's are local, well under 1% of
  monthly energy); `profile="weather"` ignores panel orientation and
  temperature; `profile="dgen"` covers 2018–2022 only. The EIA-861M rewrite
  (PR #43) replaces the cwd-relative source and broken `SolarModel` of #30.
- **`CalibrateEnergyPeak`.** Issues #27, #28.
- **Commercial scaling.** Under-scaling by an extra building-type share (#3);
  equal weighting of overloaded building types (#1); no floor-area growth (#8).
- **Other reviews.** `aggregate.py` (#15), `units.py` (#14), `floorarea.py`
  (#13), `total.py` (#12), `cluster.py` (#10).
- **CLI.** `viewer`, `test`, `help`, `info` are accepted but not functional;
  `plot` draws nothing for sector datasets (`case "_":`).
- **Data provenance.** `caiso/`, `isone/` and `wecc/` have no README with
  source URL and retrieval date; `isone/` is not used by any code.
- **Industrial and agricultural.** The QPC schedules (`industry.LoadShape`
  `BASELOAD`, `SHIFT_START`) are assumptions; agriculture and mining are
  flat; the county and NAICS mix is the 2014 inventory's. Net load can be
  negative where the industrial DG is large (decision 10d). The
  non-electric columns stay on the unscaled 2014 basis (decision 4c).
- **Public services.** The
  wholesale conveyance pumping is outside EIA-861 retail sales. Water and
  wastewater are in commercial, as EIA's sector definitions place them
  (sewage treatment is commercial; industrial is NAICS 11, 21, 23 and
  31–33, without water utilities, NAICS 2213). Utilities still report some
  water and wastewater accounts as industrial in EIA-861 retail sales, by
  rate class. `Industrial` is scaled to those sales and has no NAICS 2213
  rows, so that share is spread over the industrial NAICS codes and is
  also in `public_services`. Decision 4d takes an assumed share (0.5) of
  the `public_services` water out of the EIA industrial sales before
  scaling; the remaining error is that of the assumed share, and the
  `industry` catalog still scales to the full sales.
- **Data centers.** Only the facilities listed in `eudoxys/datacenters`, at
  reported power (load factor 1.0, flat), so county loads are lower bounds;
  the December 31 power of the Epoch AI facilities applies to the whole year
  in 2018-2025. The listed data centers that
  six utilities report as industrial in EIA-861 are taken out of the
  industrial sales (decision 4e); others may remain in `Industrial`. The
  `industry` catalog still scales to the full sales. Unlisted data centers
  are an estimate spread by commercial floor area (decision 3d), so counties
  with large unlisted sites (Loudoun VA) are far too low. `Estimator` needs NSRDB
  weather, so it can't give the planned load of future years; `Datacenter`
  can.
- **Commercial by state.** The CBECS factor is split by state (decision 3f).
  In 2018, AZ, NV and UT commercial load is 4% to 10% above EIA-861
  commercial sales, and CA and OR 11% and 12% below, because the Pacific
  CBECS electricity is 16% below the Pacific commercial sales
  (`loads/README.md`, *Commercial coverage by state*). Rural states with
  commercial-billed oil, gas and irrigation loads get large factors.
- **Assumptions.** WECC240 snapshot bus loads for node splits;
  transportation other than transit not modeled.

## Version 1 release (proposed)

Proposed scope, for the maintainer to confirm:

1. Packaging: ship curated data (`package-data`), set the version, add
   `"eudoxys"` to `keywords`, verify a non-editable install runs the tests.
2. Fix or explicitly document the known issues above that affect `Total`,
   `DG`, `CalibrateEnergyPeak` and the CLI (#26, #27, #28, #30); remove
   non-functional CLI verbs or implement them.
3. Clean up stale references in `loads/__init__.py` and `CLAUDE.md`; add
   re-exports of the public classes.
4. Add data READMEs for `caiso/`, `isone/`, `wecc/`.
5. Decide which open PRs (#19, #36, #38, #43) land before the release.

## Open questions

1. **Version number.** `1.0.0` (stable contract) or `0.1.0` with
   `Development Status :: 3 - Alpha` kept?
2. ~~**Front end.**~~ Resolved 2026-11-11 by decision 20: `Total` only sums
   the sectors; `Estimator` is the prediction API.
3. **Large outputs.** Keep `wecc_estimate.csv.gz`, `node_estimate.csv.gz`,
   `county_dg.csv`, `examples/*.csv.gz` in the repo, ship them as release
   assets, or regenerate on demand? (`county_dg.csv` duplicates its `.gz`;
   `examples/` duplicates two `wecc/` files.)
4. **DG convention at the `CalibrateEnergyPeak` boundary.** Accept `elec_dg_MW`
   (negative) directly, or keep positive `D` and document it?
5. **Open PRs.** Which of #19 (growth), #36 (normalize), #38 (folds),
   #43 (EIA DG) are in version 1?
6. **Transportation.** Implement for version 1, or declare it out of scope
   and drop the zero column?
7. **`isone/`.** Keep (for a future non-WECC validation) or remove?
8. **`loads.skill` style.** Keep its PEP 8 spacing and prose docstrings, or
   convert it to the house style (no spaces after commas, pdoc sections)?
9. ~~**One DG.**~~ Resolved 2026-12-18 by decision 10c: use `eudoxys/dgen`;
   leave `loads.dgen` in place, unused.
