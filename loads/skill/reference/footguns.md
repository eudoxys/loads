# Footguns

Rough edges in `loads`, each traced to the source in this repository, with
the workaround. Items marked **[tested]** are reproduced offline in
`loads/_test/test_skill_loads_api.py`; if such a test starts failing,
`loads` changed: update this file in the same change, do not just delete the
test.

Tracking: #26 (items 1, 3), #29 (16), #33 (17), #15 (22), #12 (DG
sign), all at
https://github.com/eudoxys/loads/issues. #27 and #28 described the
calibration API that the `Calibrate` rewrite (#20; now `CalibrateEnergyPeak`) replaced, and #30
described the `DG` file reader that #43 replaced; #31 and #44 are fixed.
`DESIGN.md` decision 20 (`Total` only sums the sectors; `Estimator` is the
prediction API) removed the `Total` modes behind the old items 2, 6, 7, 9
and 25 and #32 with them; their numbers are kept so references stay valid. Check whether an issue is closed before relying on a workaround
below.

Do not silently "fix" these in `loads` from inside a workflow. Work around
them and mention them to the user when they affect results; offer to check
the tracking issues above or open a new one.

## Front ends and arguments

1. **`Total` has no `year`.** `Total("CA","Alameda",2020)`, a pattern
   older docs and notebooks used, raises `TypeError` **[tested]**. `Total`
   is always 2018. → `Estimator("Alameda CA", [2020])`, `ls.series` /
   `county_loads`.

2. *(Removed by decision 20: `Total` no longer has a `samples` argument or
   a `date_range` to ignore.)* What remains: `Total` returns 2018 whatever
   you meant. → check `df.index.year`.

3. **CLI `-Y` is dropped for totals.** `Total.makeargs` keeps only
   annotated `__init__` args; `year` is not one **[tested]**. `loads print
   -S CA -C Alameda -Y 2020` prints 2018 (the CLI docs now say so). →
   `python3 -m loads.skill county`.

4. **`Total` and estimates hold no DG, no net, and estimates no sectors.**
   `Total` has the sectors and their sum only **[tested]**; `Estimator`
   returns weather + one `enduse`. Sector columns need one `Estimator` per
   sector, and DG/net need `DG.merge`. → `county_loads(sectors=True,
   dg=True)`.

5. **Industrial/agricultural cannot be estimated meaningfully.** They follow
   NAICS operating schedules (agriculture flat), not weather. → copy the 2018
   level (`county_loads(sectors=True)` copies the mean; `series` refuses
   them), or build `Industrial`/`Agricultural` for the year you need (they
   take `year`).

6. **A percentile series is not a load trajectory.** With
   `EstimatorConfig(samples=n, percentile=p)` each hour is the `p`th
   percentile across samples (default `p = 96`, not 50), taken hour by
   hour: its daily energy and its peak are not those of any one sample.
   → `percentile=None` for the paths; compute peak and energy statistics
   per path.

7. **Samples without `ar` are just noise, and seeded ones repeat.** With
   the default `ar=False`, TSGAM adds independent Laplace noise to the
   prediction instead of autocorrelated AR paths, and the default
   `random_state=42` returns the same samples every run. → `ar=True` (lags
   1–9); vary `random_state` (or `None`) for independent ensembles. (`loads.aggregate.
   aggregate` sums predictions, not samples.)

8. **Lag-window NaN.** The first 3 hours of the first estimated year are
   NaN (weather lags, `schema.ESTIMATOR_LAGS`). Downstream tools that
   reject NaN (players, solvers) fail or hold stale values. →
   `edges="fill"`/`"pad"`; `validate` reports edge NaN.

9. *(Removed by decision 20: `Estimator` estimates whole years and fills
   the gaps between requested years itself, so nothing is bridged.)*

10. **`Estimator` is log-space.** It fits log load (`log=True`), so it
    cannot model zero or negative columns (DG, net). `wecc_estimate.csv.gz`
    is `Estimator`-based with per-medoid harmonics, so its shapes differ
    from a default `Estimator` run. → state the configuration you used.

## Calibration and energy

11. **`CalibrateEnergyPeak` takes DG as positive output.** `dg` must be ≥ 0 (it is
    subtracted from load); passing an `elec_dg_MW` panel raises
    `CalibrationError` **[tested]**. Its `load` is gross load
    (`elec_total_MW`), and its `energy` targets are *net-load* (load − DG)
    energy. → `ls.shape_to_targets(dg=..., dg_convention="load")`
    negates for you; the bundled WECC DG files are already positive
    (`dg_convention="output"`).

12. **`CalibrateEnergyPeak` is an affine shaping per UTC month, not a rescale.**
    Each unit gets a scale and an offset per calendar month (UTC), chosen
    to meet coupled state energy and regional peak targets while limiting
    shape change **[tested]**. Months are solved independently (small steps
    at month boundaries), every month in the frame needs a target row, and
    with `search=True` each month costs 88 solves (two regions). → for one
    county's own energy use `CalibrateEnergy` (or `Calibrate` with
    `CalibrateConfig(energy=...)`, or `scale_to_energy`/`scale_monthly`),
    which is proportional; check `.summary.selection` and `.states.shaped_error`
    after shaping.

13. **`CalibrateEnergyPeak` needs a peak region and clean input.** `peak={}` raises
    `KeyError` while building the region table **[tested]**, so it does
    no energy-only shaping; NaN (e.g. an `Estimator`
    estimate's lag-window edges) raises `CalibrationError` **[tested]**; columns without a
    `"County ST"` name need `states=`. → `shape_to_targets` checks all three
    up front; for energy only, use `CalibrateEnergy` **[tested]**.

14. **The old calibration API is gone.** `fit_load`, `integrate`,
    `CalibrateEnergyPeak.load`, `CalibrateEnergyPeak.solar` and the `start`/`end`/`scale`/
    `offset` arguments were removed with the rewrite (#20) **[tested]**;
    code written against them fails at import or call. → port to
    `CalibrateEnergyPeak(load, energy=..., peak=..., dg=...)`,
    `CalibrateEnergy` or the `ls.scale_*` helpers; `ls.fit_energy_peak` reproduces `fit_load`'s energy + peak fit.

15. **Nothing in `Total` or `Estimator` is calibrated.** Neither the 2018
    sector loads nor estimates are adjusted to EIA sales; scaling only
    enters through Census housing units and OpenEI floor area. Only the DG
    is EIA-based (`dgen.DG`), so net load mixes uncalibrated load
    with EIA-matched DG. → calibrate explicitly
    (above), or for WECC 2018–2022 use `wecc_estimate`, whose monthly
    energy matches EIA-861M retail allocations plus rooftop PV; state which
    figures you matched.

16. **`Energy` needs a year pair.** An int `year` fails at `min(year)`
    **[tested]**. Its cache key ignores the county list (second call for a
    different county in the same state/period returns the first result).
    A county whose `Estimator` fails is omitted with a warning, so check the
    columns you got. → `Energy(state, counties, [y0, y1], refresh=True)` or
    `ls.energy(frame, "MS")`.

## Locations and data

17. **Duplicate county names.** `fips` lists independent cities and
    counties with the same name (MD Baltimore, MO St. Louis, VA Fairfax,
    Franklin, Richmond, Roanoke). `loads` keys on `(state, county)` and
    cannot select one. → `resolve()` sets `County.ambiguous`; tell the user.

18. **Two location formats.** `Total`/sector classes: `state=, county=`.
    `Estimator`, `Cluster`, CSV maps: `"County ST"`.

19. **One DG, by sector, and not in `Total` or estimates.** `Total` and
    `Estimator` have no DG. All DG is `dgen.DG` from `eudoxys/dgen`
    (`loads.DG` is the same class **[tested]**; DESIGN decision 10c):
    `DG.merge` and `county_loads(dg=True)` add all sectors (`elec_dg_MW`),
    while `Residential` and `Commercial` carry only their own sector unless
    `dgen=False`, which restores the ResStock/ComStock PV, and `Industrial`
    and `Agricultural` split the industrial DG by their energy (issue #82)
    **[tested]**. So the sum of the sector frames' DG leaves out only the
    `other` DG (EIA small-scale solar in no sector; zero in the WECC states)
    that `DG.merge` includes **[tested]**. `Industrial`/`Agricultural` net
    load is not clipped and can be negative at midday. `dgen.DG` needs EIA access and the county's weather
    (archive or NSRDB credentials), and months EIA has not published are
    NaN. The legacy `loads.dgen.DG` (load-share allocation, zero outside
    the 13 WECC states) is not used; don't mix it with `dgen.DG`. → say
    which DG and which sectors.

19b. **Load growth (#19) is not in estimates.** `Units` (1%/yr after
    2024; before 2020 only with `backcast=True`) and `Floorarea`
    (1.75%/yr from 2019) now extrapolate, but `Residential` and `Commercial`
    still request their 2018/2019 bases, so an `Estimator` estimate for 2030 has
    2020 housing units and 2019 floor area **[tested]**. → apply growth to
    the predicted sector series yourself and state the rate.

19c. **Residential caches built before #89 can be wrong.** `Units` used to
    match county names by prefix: residential load was zero in Connecticut
    and 40 independent cities (e.g. Baltimore City MD), and included another
    county's homes in some others (e.g. Clay GA, Ada ID). Cached and archived
    `R`, `T_*` and `Estimator` files keep the old values, and this
    fix did not change the cache versions. → for the counties listed in #89, rebuild with
    `Residential(st, co, refresh=True)`, then `Total` and `Estimator`.

19d. **Listed data centers are in estimates as their own column.**
    `Estimator` adds the `Datacenter` load of each year to `elec_total_MW`
    (also in `elec_datacenter_MW`; don't add it again). It covers the
    facilities over 40 MW listed in `datacenters`, from 2018, at reported
    power. `Industrial` leaves out the ones found in industrial sales (19e).
    The December 31
    power of Epoch AI facilities applies to the whole year through 2025. `Calibrate`
    holds the column fixed; a panel needs `CalibrateConfig(fixed=...)`. →
    say so; leave `datacenter` out of `EstimatorConfig.sectors` to exclude it.

19e. **Some data centers were in industrial load.** Before #92, the data
    centers that utilities bill as industrial (OK, OR, SC, VA, WY) were spread
    over the state's `Industrial` and `Agricultural` load. The caches changed
    version, but the archive ignores versions, so an archived `T_*` file may
    still hold them. → `Total(st, co, refresh=True)` in those states.

19f. **Unlisted data centers are in commercial, spread by floor area.** `Total`
    and `Estimator` add them to the commercial sector (32 TWh in 2018, 108 in
    2023 and later), with no column of their own; `Commercial` alone doesn't
    have them. Counties with many unlisted sites (Loudoun VA) are far too low.
    → get the part with `Datacenter.table(year=y, unlisted=True)`; set
    `Datacenter.FLOORAREA_SHARE` below 1 to spread the rest by the IM3 data
    center atlas, or `Datacenter.UNLISTED = False` to leave them out. Set
    these before loading, and don't reuse `Energy` or `aggregate` caches made
    with other settings. Archived `T_*` files from before #92 count part of
    them twice; use `refresh=True`.

19g. **Commercial is scaled to CBECS by state.** The division's CBECS
    electricity is split by EIA-861 commercial sales (CA 0.583, AZ 1.433).
    States whose EIA commercial sales include oil, gas or irrigation loads
    get large factors on their buildings (MT 2.95, WY 4.28, ND 3.87), and
    CA and OR are 11% to 12% below their sales because Pacific CBECS is 16%
    below them. → compare a state with EIA-861 sales before using it alone
    (`loads/_validate/validate_eia_classes.py`);
    `Commercial.CBECS_BY_STATE = False` uses one factor per division,
    `Commercial.CBECS = False` (or `cbecs=False`) the unscaled ComStock
    load, in `Total` too.

19h. **Large sites are spread by establishment count.** The `industry`
    inventory gives each county the same energy per establishment, so a
    county with one very large plant (the Morenci mine in Greenlee AZ:
    306 GWh modeled, 2,391 GWh reported in 2018) gets too little and the
    rest of the state too much; state totals are right. `Total` corrects
    the sites in the `industry` site data by default (`sites=True`; the
    Arizona Freeport sites), so AZ `Total` county values differ from
    `Industrial`, `Estimator` and the WECC files, which don't use sites.
    `sites=None` gives the inventory distribution. → for another site,
    `Total.add_site(...)` before calling `Total` (it lasts for the
    session); check that the site energy is metered at the site, excludes
    the utility's other customers and is billed in the given sector
    **[tested]**.

20. **`Industry`/`Agriculture` are deprecated** (`DeprecationWarning`;
    use `Industrial`/`Agricultural`), and so are `Total.INDUSTRY_LOADSHAPE`/
    `AGRICULTURE_LOADSHAPE`, which make `Total` use them. Their
    `loadshape` must average 1.0 (values are
    `shape × average MW`) and is ignored unless both `state` and `county`
    are given. Counties absent from the NREL inventories now get zero load;
    caches built before `608b9c4` may still hold the previous county's
    load (e.g. San Juan CO had Saguache CO's agriculture). → rebuild with
    `refresh=True` if your cache predates that commit.

21. **Missing building types become zeros** (logged at DEBUG). A county
    with suspiciously low commercial load may lack ComStock coverage. →
    enable DEBUG logging for the `loads` modules when results look thin.

22. **`aggregate()` is WECC-only, nearest-node only**, caches
    by year+column (changing targets needs `refresh=True`), and mishandles
    a list of years. → `nearest_nodes` + `allocate`, or `node_estimate`
    for WECC240.

## Environment

23. **Missing NSRDB credentials open a browser.** `weather` calls
    `webbrowser.open(SIGNUP)`; headless runs hang or fail obscurely. →
    `ls.configure()` checks first.

24. **Cache lives in site-packages by default** and `Total`/sector classes
    overwrite the global `Cache.CACHEDIR` when their own `CACHEDIR` is set.
    → set it once with `configure(cachedir=...)`.

25. *(Removed by decision 20: the `Total.cache` of fitted estimators is
    gone; `Estimator` keeps none.)*

26. **Python 3.12 only** (`requires-python == 3.12.*`).

27. **Legacy `loads.dgen.SolarModel` prints** (`print(len(weather.index))`) to
    stdout, which corrupts stdout-JSON pipelines. `loads` no longer uses
    `loads.dgen` (decision 10c). → avoid it.

## Precomputed WECC files

28. **What a pip install leaves out.** The files the code reads are
    package data: `wecc/county_mwh.csv`, `county_dg.csv.gz`,
    `county_dg_scaled.csv.gz`, `wecc_estimate.csv.gz` and
    `node_estimate.csv.gz`, so the legacy `loads.dgen.DG` and every `ls.wecc_*`
    reader work from any install (about 126 MB). Repository-only: the build
    inputs and by-products in `loads/wecc/` (`dgen.csv.gz`,
    `county_dg.csv`, `county_cf.csv`, `node_estimate_cf.csv`,
    `county_dg_scaling.csv`, `eia_smallscale_pv.csv`), the calibration
    targets in `loads/_test/data/` used by the `CalibrateEnergyPeak` recipe, and
    `loads/caiso/`, `loads/isone/`. → for those, use a clone (or download
    the file from GitHub).

29. **Two DG datasets.** `county_dg.csv.gz` (dGen, 369 counties, no
    year-to-year growth; `county_dg.csv` is an uncompressed copy missing
    Santa Cruz AZ) is what `wecc_estimate.csv.gz` was calibrated with;
    `county_dg_scaled.csv.gz` (all 407 counties, scaled per state and year
    to EIA small-scale solar) is what calibration validation uses. Both are positive and start at
    2018-01-01 07:00 UTC. → choose with `wecc_dg(scaled=...)` and say
    which; `wecc_estimate + wecc_dg(scaled=False)` reproduces each month's
    EIA retail allocation **[tested in `test_skill_wecc.py`]**.

30. **`node_estimate` is uncalibrated** and allocates counties to nodes by
    constant factors from one WECC240 case snapshot
    (`node_estimate_cf.csv`); its county loads are the raw `Estimator`
    output, not `wecc_estimate`. → say so, or allocate calibrated county
    loads yourself with `ls.allocate`.

## Imported data (`Normalize`)

31. **`Normalize` sums, so a missing meter is missing load.** Every row in
    an hour is added up **[tested]**: right for a fleet total, but an hour
    in which some meters didn't report comes out low rather than NaN, and
    duplicate rows are double counted. → check the number of reporting
    units per hour in the source (`source.groupby(hour)[meter].nunique()`)
    and drop duplicates before normalizing.

32. **`Normalize` expects energy per interval.** Because rows are summed,
    sub-hourly kWh per interval comes out right (15-minute kWh × `1e-3` →
    MW) **[tested]**, but sub-hourly **power** readings are summed too and
    come out N times too large (4× for 15-minute kW). → for power
    readings, divide by the readings per hour in `scales`
    (`{"kw": 1e-3 / 4}`).

33. **Meter data is net of rooftop PV.** Map AMI or feeder deliveries to
    `elec_net_MW`, not `elec_total_MW`, and compare with model net load
    (and say which DG the model used).

34. **`CalibratePeaks` leaves hours above the observed peak on purpose.**
    With `peak=0.95` up to 5% of each interval's hours exceed the observed
    `max` (and with `trough=0.05` up to 5% fall below `min`); only the
    defaults `peak=1.0, trough=0.0` reproduce the extremes **[tested]**.
    A multi-column load is matched on the sum of its `basis` columns (every
    `_MW` column by default), not per column; columns not in `columns` (e.g.
    `elec_net_MW`, `elec_dg_MW` or weather when you pass only sectors) are
    left as they were, so identities such as `elec_net_MW = elec_total_MW +
    elec_dg_MW` are not recomputed **[tested]**; and hours outside the
    `peaks` intervals are returned unchanged. With the default `basis` on a
    `Total` frame, `elec_total_MW`, `elec_dg_MW` and `elec_net_MW` are
    summed with the sectors, which is rarely meant; a frame with no `_MW`
    column raises unless `basis` and `columns` are given **[tested]**.
    Matching EIA-930 or other BA demand on `elec_total_MW` overstates
    load by the rooftop PV: BA demand is net load, so use
    `basis="elec_net_MW"`, and when DG comes from NSRDB or dGen keep
    `elec_dg_MW` out of `columns` and rebuild the gross load from the
    calibrated net load (calibrating net and total together breaks the net
    identity) **[tested]**. → pass `basis="elec_total_MW"` and the columns
    to change, check `.parameters.fraction_above` and `.calibrated.all()`,
    recompute net load, and say which percentiles were used; or use
    `Calibrate(total, CalibrateConfig(peaks=..., peak=..., trough=...))`,
    which matches `elec_net_MW` with the DG fixed and rebuilds the total,
    net and sector columns **[tested]**.

35. **`CalibrateConfig` data choose the method, and `peak` changes
    meaning.** `energy` → `CalibrateEnergy`; `energy` + `peak` →
    `CalibrateEnergyPeak` (`peak` is a MW ceiling); `peaks` →
    `CalibratePeaks` (`peak` is then the *percentile*, 0–1); `demand` →
    `CalibrateHourly`. Other combinations raise `CalibrationError`, and so
    does an option the chosen method doesn't take (e.g. `search` with
    `energy` alone) **[tested]**. A number as an `energy` or `peak` target
    of `CalibrateEnergyPeak` applies to every month, so it is refused for
    data that spans months; `CalibrateEnergy` treats a number as the energy
    of the whole period **[tested]**. Lag-window NaN must be dropped first;
    with `demand`, hours of missing demand become NaN unless
    `missing="keep"` **[tested]**. → print `config` (its `repr` names the
    method) before running, and say which basis (`result.basis`) matched.

36. **`Calibrate` returns one frame, not a panel.** It calibrates a single
    `loads` frame (unit `load` in `.calibration`). For coupled targets over
    many counties (state energy, regional peaks, BAs serving several
    counties) use `CalibrateTotal` or `CalibrateNet` on the panel (or the
    classes directly); calibrating counties one by one with their BA's
    demand would give each county the whole BA. `Calibrate` refuses
    `config.dg`, `config.factors` and the `states`/`regions` options
    **[tested]**.

37. **Panel DG comes from the config, and decides what "net" means.**
    `CalibrateTotal`/`CalibrateNet` hold `config.dg` fixed and match the
    targets net of it; without it they match the panel's own values, so
    EIA-930 demand against a total panel without `dg` overstates load by
    the rooftop PV. Either sign and any DG (scaled or not) is accepted, so
    say which DG you passed **[tested]**. Columns must be `"County ST"`
    names known to `fips` or geohashes (a typo raises), geohash panels need
    the `states` option for `CalibrateEnergyPeak`, and `peaks` are matched
    on the panel **sum** **[tested]**.
