# Methodology

How `loads` produces a county load, what it promises, and what it does
not. Use this to explain results and to decide whether `loads` fits the
question. Summarized from the `loads` package docstring and source
(https://www.eudoxys.com/loads).

## Pipeline

```
ResStock 2018 (5 types) ─┐ × Census housing units ─────────► Residential
ComStock 2018 (14 types) ┘ × OpenEI floor area (no apts) ──► Commercial
CBECS 2018 service/other/vacant × unmatched floor area ────► Commercial
CBECS 2018 electricity by census division ÷ modeled ───────► × Commercial (one factor per division)
NLR #97 × EIA-861 industrial sales (industry) × NAICS shape ─► Industrial, Agricultural
public_services: transit ────────────────────────────────────► transportation
public_services: lighting, water, public buildings, ... ─────► + commercial
                      Σ sectors (2018)                         →  Total
                      Σ sectors (2018)  +  NSRDB 2018 weather  →  Estimator TSGAM fit
                      NSRDB weather for the target period      →  Estimator predict
datacenters: large facilities of the target year ────────────► + Estimator result
LBNL national data centers − listed − ComStock offices ──────► + commercial (Total, Estimator result)
EIA-861M small-scale solar × county share × PVWatts shape  →  DG (dgen; DG.merge adds it)
one frame or county panel + energy / peaks / hourly demand + DG  →  Calibrate (optional)
```

1. **Building-stock end uses.** NLR (formerly NREL) ResStock and ComStock
   2018 AMY end-use load profiles per county and building type (OEDI S3).
   End uses are collected into `baseload`, `cooling`, `heating` and DG
   (`Residential.COLLECT`, `Commercial.COLLECT`).
2. **Scaling.** Residential types are weighted by their stock unit counts
   and rescaled to Census housing units (the 2020s estimates; `Units`
   falls back to their earliest year for 2018; Connecticut counties use
   the 2020–2021 estimates, the last by county). Commercial is rescaled from
   stock floor area to OpenEI floor area, excluding apartments (counted in
   residential) and unmatched floor area. The CBECS 2018 census-region
   electricity of service, other and vacant buildings (not in ComStock;
   about 92 TWh/yr, without the "other" computing that the unlisted data
   centers replace) is then allocated by unmatched floor area and added
   with the county's ComStock electric shape (`unmatched=False` turns it
   off). Public buildings in that floor area are left to `public_services`.
3. **Industry and agriculture.** The `industry` package's county
   electricity by NAICS code (NLR submission #97, scaled so each state's
   total equals the year's EIA-861 industrial retail sales less 0.5 × the
   state's `public_services` water and wastewater, the share assumed to
   be billed as industrial; decision 4d, and less the data centers found
   in the industrial sales of six utilities; decision 4e) times its NAICS
   shape: Census QPC operating schedules for manufacturing, flat for
   agriculture, mining and the rest. NAICS 11 is agricultural. Not
   weather-driven. Non-electric load is the unscaled 2014 #97 energy of the
   deprecated `Industry`/`Agriculture`, shaped like the electric load.
   Their DG is the `dgen` industrial DG split by energy (#82).
4. **Sector sum.** `Total` sums the 2018 sector loads, with the
   `public_services` loads in commercial (all but transit) and
   transportation (transit): total = Σ sectors, and nothing more (no
   weather, DG or net load). `Estimator` trains on the same sectors
   (`EstimatorConfig.public_services=True`, `elec_total_MW`/`elec_net_MW`
   only).
5. **TSGAM.** `Estimator` sums the configured sectors' 2018 `enduse` and
   fits, on its log, a time-series generalized additive model
   (`tsgam`): Fourier terms for yearly/weekly/daily periodicity
   and spline responses to lagged county-centroid NSRDB weather
   (temperature and humidity by default); AR off by default (`ar=True`
   adds an AR residual model with lags 1–9). It is solved
   as a convex problem (CVXPY, SCS by default).
6. **Prediction.** Applying the fitted model to another year's weather
   gives the expected load; `EstimatorConfig.samples` instead draws AR
   sample paths (autocorrelated when `ar` is on), optionally reduced to a
   percentile per hour, seeded by `random_state`. The large data centers
   operating in each year (`Datacenter`: flat IT load, weather-driven
   cooling) are then added. They are not trained on, because they follow the
   build-out of the sites and not the weather.
7. **Distributed generation.** `dgen.DG` (`eudoxys/dgen`, `loads.DG`)
   allocates the state's EIA-861M small-scale solar of each sector to the
   county by roof area (or housing units and floor area), shapes it with a
   PVWatts simulation of the county's weather, and rescales each month to
   EIA; `DG.merge` adds it as `elec_dg_MW ≤ 0` and sets net load, and
   `Residential`/`Commercial` carry their own sector's DG. The legacy
   `loads.dgen` (energy-share allocation) is not used.
8. **Calibration (a separate step).** Neither `Total` nor `Estimator` is adjusted to any
   reported total. `loads.calibrate.CalibrateEnergyPeak` shapes a panel of county (or
   node) gross loads with a convex program (Meyers and Chassin's
   hierarchical net-load shaping): per unit and UTC month, a scale and an
   offset so that state net-load energy matches EIA-based targets (soft)
   and regional net-load peaks reach but do not exceed CAISO/WECC
   ceilings from EIA-930 (hard), with DG held fixed. Validated on 2020 WECC
   (see `loads/_validate/README.md`): every state within 0.5% of its energy
   target; CAISO-region net load vs CAISO's reported load −3.7% energy,
   −0.7% peak, 11.2% MAPE.
   `loads.calibrate.CalibratePeaks` is a simpler alternative for a single
   load series or panel: per interval of observed peak/trough data, an
   affine map that sends chosen percentiles of a basis load (the sum of
   chosen columns) to the observed peak and trough, applied to the chosen
   columns (no solver, no energy target).
   `loads.calibrate.CalibrateEnergy` scales each unit's gross load
   proportionally to period or monthly net-energy targets with DG fixed,
   and `loads.calibrate.CalibrateHourly` splits each balancing authority's
   hourly EIA-930 demand among its counties in proportion to their gross
   load, matching every hour (net load may be negative where rooftop PV
   exceeds the calibrated load). `loads.calibrate.Calibrate` applies the
   method that the data in a `CalibrateConfig` supports to one `loads`
   frame and rebuilds its total, sector and net columns.
9. **Precomputed WECC estimate.** `loads/wecc/wecc_estimate.py` predicts
   every WECC county for 2018–2022 with `loads.estimator.Estimator` (using
   the harmonics chosen for the county's cluster medoid) and rescales each
   UTC month to the county's EIA-861M retail sales allocation
   (`county_mwh.csv`, from `Energy` contribution factors) plus its rooftop
   PV (`county_dg.csv.gz`). `node_estimate.py` allocates the *uncalibrated*
   county estimates to WECC240 nodes.

## Promises (from the package)

- `Total`: one row per hour of 2018 (UTC), a sector breakdown whose sum is
  `elec_total_MW`, and nothing more;
- `Estimator`: the weather inputs and one TSGAM-estimated column for every
  hour of the requested years;
- estimated load follows temperature and humidity; industrial,
  agricultural and public-service load do not depend on weather;
- `DG.merge`: DG never positive, net = total + DG;
- inputs and sector loads are cached (`refresh=True` to rebuild);
  estimates are deterministic, samples too for a given `random_state`.

## Not promised

- Agreement with EIA or any reported total, for 2018 or any other year,
  unless calibration is applied afterwards (`Calibrate` or a `Calibrate*`
  class, or the
  precomputed `wecc_estimate`).
- Industrial/agricultural shape beyond assumed operating schedules
  (agriculture is flat), or their county mix after 2014.
- Load growth: predicted years inherit the 2018 stock scaling. `Units` and
  `Floorarea` can extrapolate growth (#19), but the sector models don't
  use it, so it must be applied separately.
- The full sector breakdown in estimates (one column per call).
- Coverage outside years with NSRDB weather; most exercise has been
  2018–2022 in WECC states. Future years need future weather that NSRDB
  does not have.
- Where the data centers that are not in the `datacenters` inventory are: their
  national energy is spread by commercial floor area (decision 3d). Other NERC "large loads", EV/transportation load
  other than transit,
  behind-the-meter storage.
- The first lag hours of an estimate.

## Interpreting results

- **Expected vs realized.** Predictions are conditional means given
  weather; they are smoother than real load. Peaks from predictions are
  biased low relative to realized peaks. For peak planning use AR sample
  ensembles (`EstimatorConfig(ar=True, samples=n, percentile=None)`).
- **Weather drives differences between years**, not economics. Year-on-year
  changes in predicted load reflect weather plus whatever growth enters
  through scaling inputs.
- **County centroid weather.** Large counties (e.g. San Bernardino) span
  climates; one weather point is used.
- **Accuracy.** `loads/_validate/README.md` has the `Estimator`
  validation and the 2020 calibration validation against CAISO's reported
  load (calibrated: −3.7% energy, −0.7% peak, 11.2% MAPE, R² 0.53;
  uncalibrated TSGAM: +20.7% energy, 21.6% MAPE), and
  `loads/_explore/explore_estimator_clusters.csv` the hold-out error of
  each harmonics choice per cluster medoid. For a specific county, measure
  it: `Estimator(county_st)` hold-out mode (folds with
  `EstimatorConfig(fold=True)`), then
  report RMSE/MAPE on the held-out rows.
- **Calibrated is not validated per county.** `CalibrateEnergyPeak`,
  `CalibrateHourly` and `wecc_estimate` match state and regional totals; individual counties
  inherit the allocation's errors (e.g. how EIA state sales are split
  among counties).
