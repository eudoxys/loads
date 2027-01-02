"""Electric load data accessors

Syntax
------

    loads {print,plot,viewer,test,help,info} [-h] [-S STATE] [-C COUNTY]
          [-D {residential,commercial,industrial,agricultural,datacenter,weather,total}]
          [-Y YEAR] [-o OUTPUT] [-B BUILDING_TYPE]
          [-f {csv,gzip,zip,xlsx,pie,scatter,plot}] [-p PRECISION] [-w] [-d]

Positional arguments
--------------------

  - `print`: output text

  - `plot`: output graphics

  - `viewer`, `test`, `help`, `info`: accepted by the parser but not
    functional in this version (see `loads.cli`)

Optional arguments
------------------

  - `-B|--building_type BUILDING_TYPE`: access raw building type stock data
    (`residential` and `commercial` datasets only)

  - `-C|--county COUNTY`: select county

  - `-D|--dataset {residential,commercial,industrial,agricultural,datacenter,weather,total}`:
    select dataset (default `total`)

  - `-d|--debug`: enable debug logging and traceback on exceptions

  - `-f|--format {csv,gzip,zip,xlsx,pie,scatter,plot}`: specify output format

  - `-h|--help`: show this help message and exit

  - `-o|--output OUTPUT`: set output file name

  - `-p|--precision PRECISION`: specify output precision (default 3)

  - `-S|--state STATE`: select state

  - `-w|--warning`: enable warning messages from python

  - `-Y|--year YEAR`: select year (used by the `weather`, `industrial`,
    `agricultural` and `datacenter` datasets; the others return their 2018
    reference data)

See https://www.eudoxys.com/loads for full documentation.

Description
-----------

`loads` estimates hourly electricity demand, in megawatts, for each county in
the United States, broken down by economic sector and driven by that county's
actual weather. It is intended for power-system planning studies that need a
realistic county load shape for a specific year, and it can sum county loads
onto network nodes (e.g., the WECC 240-bus model) with `loads.aggregate`.

Two classes form the front end:

  - `loads.total.Total` returns the 2018 reference-year sector loads of a
    county and their sum, and nothing more.

  - `loads.estimator.Estimator` is the prediction API: it estimates the
    county's load for other years from their weather.

They are expected to satisfy the following:

  1. **Reference-year sector breakdown.** `Total(state,county)` holds one
     row per hour of 2018 indexed by a UTC `timestamp`, with separate columns
     for residential, commercial, industrial, agricultural, transportation
     and data center load (`elec_residential_MW`, ...,
     `elec_datacenter_MW`).

  2. **Consistent totals.** `elec_total_MW` is the sum of the sector columns.
     `Total` has no weather, distributed generation or net load columns; add
     distributed generation with `loads.DG.merge` (`dgen.DG.merge` from
     https://github.com/eudoxys/dgen), which sets `elec_dg_MW` (never
     positive) and `elec_net_MW = elec_total_MW + elec_dg_MW`.

  3. **Estimates for other periods.** `Estimator("County ST",years)` holds
     the weather variables used as inputs and a TSGAM estimate of one load
     column (`EstimatorConfig.enduse`, default `elec_total_MW`) for every
     hour of the requested years. It includes the large data centers
     operating in each year, also given in `elec_datacenter_MW`.

  4. **Weather response.** Estimated load follows the county's outdoor
     temperature and humidity for the requested period. Industrial,
     agricultural and public-service load do not depend on weather.

  5. **Repeatability.** Sector loads and the downloaded inputs are cached
     locally after the first run unless `refresh=True` is given. Estimates
     are deterministic, and so are samples (`EstimatorConfig.samples`) for
     a given `EstimatorConfig.random_state`.

How the estimate is produced
----------------------------

  - Residential load uses NLR ResStock 2018 building-type load shapes, scaled
    by US Census housing-unit counts.

  - Commercial load uses NLR ComStock 2018 building-type load shapes, scaled
    by OpenEI commercial floor area, plus the CBECS 2018 electricity of the
    service, other and vacant buildings that ComStock does not model,
    allocated by their floor area and shaped like the county's ComStock
    load. The electric load of these buildings is then multiplied by one
    factor per state, so that each state matches its part of the CBECS 2018
    electricity of its census division (split by EIA-861 commercial sales
    less the listed data centers in them), less the public buildings that
    `public_services` adds and the computing of the unlisted data centers
    (DESIGN decisions 3e and 3f).

  - Residential and commercial `elec_total_MW` are gross of on-site PV, as
    in ResStock and ComStock. Their `elec_dg_MW` is the sector's EIA-861M
    small-scale solar allocated to the county and shaped hourly with
    PVWatts by the `dgen` package (https://www.eudoxys.com/dgen) in place
    of the ResStock/ComStock PV, so `elec_net_MW` is on the same basis as
    EIA-861 retail sales, which are net of behind-the-meter generation
    (issue #76). Exports to the grid are not modeled.

  - Industrial and agricultural load (`loads.industrial.Industrial`,
    `loads.agricultural.Agricultural`) come from the `industry` package
    (https://www.eudoxys.com/industry): the NLR county inventory of
    electricity by NAICS code, scaled so that each state's total equals the
    year's EIA-861 industrial retail sales less the water, wastewater and
    data center energy that utilities bill as industrial (an assumed half of
    the `public_services` water and the data centers of six utilities, which
    `Total` already holds; see
    `loads/README.md`), shaped hourly by NAICS code
    (Census QPC operating schedules for manufacturing, continuous operation
    otherwise). NAICS 11 is agricultural, every other code industrial. Their
    `elec_dg_MW` is the `dgen` industrial small-scale solar, split between
    them by annual electricity (issue #82). The deprecated
    `loads.industry` and `loads.agriculture` (flat 2014 NLR energy) remain
    for compatibility and supply only the non-electric columns.

  - Public-service loads come from the `public_services` package
    (https://www.eudoxys.com/public_services): `Total` adds street
    lighting, traffic signals, water, wastewater, water conveyance pumping
    and public buildings to the commercial sector and electric transit to
    the transportation sector.

  - Large data center load (`loads.datacenter.Datacenter`) comes from the
    `datacenters` package (https://www.eudoxys.com/datacenters): facilities
    with more than 40 MW of current or planned IT power, by county and year,
    with a flat IT load and weather-dependent cooling. `Total` has its 2018
    load as a sector, and `Estimator` adds the load of each year to its
    prediction, because it follows the build-out of the sites and not the
    weather.

  - Transportation other than electric transit is not modeled.

  - `loads.estimator.Estimator` trains a time-series model (TSGAM) on the
    2018 sector loads and the county's 2018 weather. Loads for other periods
    are predicted from that period's weather, so a hotter summer produces
    more cooling load.

  - Calibration to observed or published data is a separate step.
    `loads.calibrate.Calibrate` calibrates a standard `loads` frame (e.g.,
    a `Total` or `Estimator` result), and `CalibrateTotal` and
    `CalibrateNet` a panel of county or node total or net loads, with the
    calibration chosen by the data in a `loads.calibrate.CalibrateConfig`: `CalibrateEnergy` scales loads
    proportionally to energy targets; `CalibrateEnergyPeak` shapes a panel
    of county (or node) loads so that it honors monthly state energy targets
    and regional peak ceilings; `CalibratePeaks` maps percentiles of a load
    to observed interval peaks and troughs without a solver;
    `CalibrateHourly` splits the hourly demand (e.g., EIA-930) of each
    balancing authority among the counties it serves in proportion to their
    estimated load; and `loads/wecc/wecc_estimate.py` rescales each
    county's monthly energy
    to its gross load, i.e., the EIA 861M retail sales allocated to it plus
    its distributed generation.

The same approach applies to non-electric energy (`nonelec_*` columns) where
the building-stock data provides it.

What is not promised
--------------------

  - Industrial and agricultural shapes are operating schedules, not
    measured load; agriculture is flat, and neither responds to weather.
    Their state totals match EIA-861 industrial sales, but their county and
    NAICS mix is the 2014 inventory's: a very large plant is spread over the
    state by establishment count unless it is in the `industry` site data
    or registered with `Total.add_site()`, which correct `Total` only (see
    `loads.total`).

  - The CBECS factor is split over the states of a census division by
    their EIA-861 commercial sales. In 2018, the commercial load of AZ, NV
    and UT is 4% to 10% above their EIA-861 commercial sales and that of CA
    and OR 11% and 12% below, because the Pacific CBECS electricity is 16%
    below the Pacific commercial sales. States with commercial-billed oil,
    gas and irrigation loads (MT, WY, ND, SD) get large factors.

  - Neither `Total` nor `Estimator` calibrates to EIA totals. Their results
    are not adjusted to reported state sales unless `loads.calibrate` (or
    another rescaling) is applied afterwards.

  - Results are only available for periods with weather data and have
    mostly been exercised for 2018-2022 in western (WECC) states.

  - Estimates only contain the weather inputs, the one estimated column and
    its data center part, not the full sector breakdown.

  - Unlisted data centers are in the commercial load as one national estimate
    spread by commercial floor area (DESIGN decision 3d).

  - `Datacenter` loads cover only the facilities listed in the `datacenters`
    inventory, at their reported power, so they are lower bounds by county.
    Data centers that utilities bill as industrial are taken out of the
    industrial load where they could be found (DESIGN decision 4e). Estimates stop at the last year with weather
    data; use `loads.datacenter.Datacenter` for the planned load of later
    years.

  - The first few hours of an estimate are NaN (see `loads.estimator`).

  - Distributed generation is small-scale solar only. Exports of
    behind-the-meter generation to the grid are not modeled. The EIA
    small-scale solar reported in no sector (`dgen` `other`) is only in the
    all-sector `elec_dg_MW` of `loads.DG`. Industrial and agricultural net
    load may be negative around midday where their DG is large.

Load data
---------

Load data frames generally contain any of the following, indexed by date/time:

  - `elec_baseload_MW`: electric end uses other than space cooling and
    heating, e.g., lighting, appliances, plug loads, refrigeration, pumps,
    and water heating.

  - `elec_cooling_MW`: electric space cooling end uses (compressors, cooling
    fans and pumps).

  - `elec_heating_MW`: electric space heating end uses (heaters, heat pumps,
    heating fans and pumps, supplemental heat).

  - `elec_total_MW`: total electric loads, i.e., base load plus cooling and
    heating loads.

  - `elec_dg_MW`: distributed generation, i.e., negative loads from sources
    such as rooftop photovoltaics. In `Residential` and `Commercial` it is
    the county's EIA-861M small-scale solar of the sector from the `dgen`
    package unless `dgen=False`, which keeps the ResStock/ComStock PV
    (issue #76).

  - `elec_net_MW`: net load, i.e., total including distributed generation.

  - `nonelec_baseload_MW`: non-electric (gas, propane, fuel oil, district,
    other fuel) end uses other than space cooling and heating, e.g., water
    heating, cooking and drying.

  - `nonelec_cooling_MW`: non-electric space cooling end uses (e.g.,
    district cooling).

  - `nonelec_heating_MW`: non-electric space heating end uses (e.g., gas,
    propane, fuel oil and wood heating).

  - `nonelec_total_MW`: total non-electric loads, i.e., non-electric base
    load plus cooling and heating loads.

`loads.total.Total` instead reports electric load by sector
(`elec_residential_MW`, `elec_commercial_MW`, `elec_industrial_MW`,
`elec_agricultural_MW`, `elec_transportation_MW`, `elec_datacenter_MW`) and their sum
`elec_total_MW`.

Not all data frames will contain all these columns.

Package architecture
--------------------

```mermaid
---
config:
  flowchart:
    wrappingWidth: 700
    rankSpacing: 40
    nodeSpacing: 20
---
%% Data flow in github.com/eudoxys/loads
%% Orange dashed cylinders = external sources fetched over the network
%% Grey = files bundled in the repo · Green = outputs
flowchart TB

    NOTE["<b>eudoxys/loads</b> data flow · all modules cache results locally via <b>eudoxys/cache</b>"]

    %% ---------- all external sources, two rows ----------
    %% Split over two rows to keep the diagram narrow. The upper row holds the
    %% sources feeding the deepest consumers (their lines run down the sides);
    %% the lower row holds the sources feeding the sector models directly below.
    %% Declaration order is tuned for Mermaid 11 (which pdoc loads) to minimize
    %% the width; changing the order can change the layout substantially.
    subgraph EXT["EXTERNAL DATA SOURCES"]
        direction LR
        NODES[("wecc240 GitHub<br/>county_nodes.csv")]
        EIA[("EIA Form 861M<br/>/ HS861M<br/>via eudoxys/eia")]
        FIPS[("eudoxys/fips<br/>county metadata<br/>(used everywhere)")]
        GEOJSON[("Plotly county<br/>GeoJSON")]
        WECCGIS[("wecc240 GitHub<br/>node GIS, Canada,<br/>Mexico")]
        WX[("NLR weather<br/>via eudoxys/weather")]
        OEDI_RES[("NLR ResStock<br/>OEDI S3")]
        CENSUS[("US Census<br/>housing units")]
        OEDI_COM[("NLR ComStock<br/>OEDI S3")]
        OPENEI[("OpenEI #906<br/>floor area")]
        CBECS[("EIA CBECS 2018<br/>by census division")]
        NLR97[("eudoxys/industry<br/>NLR #97, EIA-861,<br/>Census QPC")]
        PUBSVC[("eudoxys/public_services<br/>public-service<br/>loads")]
    end

    %% Pin the upper row of sources just below the note (duplicate invisible
    %% links outweigh each source's outgoing edges so the layout won't pull it down).
    NOTE ~~~ NODES & NODES
    NOTE ~~~ EIA & EIA & EIA
    NOTE ~~~ FIPS
    NOTE ~~~ GEOJSON & GEOJSON
    NOTE ~~~ WECCGIS & WECCGIS
    NOTE ~~~ WX & WX

    %% Pin the lower row of sources just below the upper row.
    EIA ~~~ OEDI_RES & OEDI_RES
    EIA ~~~ CENSUS & CENSUS
    WX ~~~ OEDI_COM & OEDI_COM
    WX ~~~ OPENEI & OPENEI
    WX ~~~ NLR97 & NLR97 & NLR97
    WX ~~~ PUBSVC & PUBSVC
    WX ~~~ CBECS & CBECS

    %% ---------- sector models ----------
    RESID["residential.py"]
    COMM["commercial.py"]
    IND["industrial.py"]
    AGR["agricultural.py"]
    TRANS["transportation.py<br/>(not implemented)"]

    OEDI_RES -- resstock.py --> RESID
    CENSUS -- units.py --> RESID
    OEDI_COM -- comstock.py --> COMM
    OPENEI -- floorarea.py --> COMM
    CBECS -- _commercial_cbecs.py --> COMM
    NLR97 --> IND
    NLR97 --> AGR

    %% ---------- total load and estimator ----------
    subgraph TOTALG["total.py · Total"]
        SUM["2018 sector loads<br/>elec_total_MW = Σ sectors"]
    end

    subgraph ESTG["estimator.py · Estimator"]
        direction TB
        FIT["TSGAM fit<br/>(cvxgrp/tsgam)"]
        PREDICT["Predict hourly<br/>county load"]
        EST["elec_total_MW<br/>for other years"]
        FIT --> PREDICT --> EST
    end

    CAL(["calibrate.py · Calibrate, CalibrateTotal, CalibrateNet + CalibrateConfig<br/>CalibrateEnergy · energy<br/>CalibrateEnergyPeak · state energy & regional peaks<br/>CalibratePeaks · interval peaks & troughs<br/>CalibrateHourly · hourly BA demand (EIA-930)"])
    EST --> CAL

    RESID --> SUM
    COMM --> SUM
    IND --> SUM
    AGR --> SUM
    TRANS -.-> SUM
    PUBSVC --> SUM
    SUM -. "same 2018 sectors<br/>(no public services)" .-> FIT
    WX --> FIT

    DG["eudoxys/dgen · DG<br/>county hourly solar by sector"]

    EIA -- "861M small-scale PV" --> DG
    DG -- "residential, commercial" --> RESID
    DG -- "residential, commercial" --> COMM
    EIA -- "state sales" --> CAL
    DG --> CAL
    DG -. "DG.merge" .-> EST

    %% ---------- offline build of county DG ----------
    subgraph BUILD["Offline build (legacy loads.dgen.compile(), not used)"]
        direction TB
        ENERGY["energy.py · Energy<br/>monthly MWh"]
        DGEN_RAW["wecc/county_dg.csv.gz<br/>NLR dGen hourly shapes<br/>(profile=dgen)"]
        MWH_CF["wecc/county_mwh.csv<br/>wecc/county_cf.csv"]
        COMPILE["state monthly → county hourly DG"]
        DGOUT["county DG file<br/>(nonnegative MW)"]
        ENERGY --> COMPILE
        ENERGY --> MWH_CF
        DGEN_RAW --> COMPILE
        COMPILE --> DGOUT
    end
    EST -. "Energy() calls Estimator()" .-> ENERGY
    NODES --> COMPILE

    %% ---------- downstream uses ----------
    CLUSTER["cluster.py<br/>explore_clusters_marimo.py"]
    CLUSTERS["clusters.csv · configs.csv"]
    EVAL(["tsgam_evaluate.py<br/>evaluate_lag.py"])
    CLI(["cli.py · loads command<br/>Python API"])
    AGG(["aggregate.py<br/>WECC 240 node loads"])

    GEOJSON --> CLUSTER
    SUM --> CLUSTER
    CLUSTER --> CLUSTERS --> EVAL
    SUM --> CLI
    EST --> AGG
    WECCGIS --> AGG

    %% ---------- styles ----------
    classDef external fill:#fde7d2,stroke:#d9480f,stroke-width:2px,stroke-dasharray:5 3,color:#5c2200
    classDef bundled fill:#eceff1,stroke:#607d8b,color:#263238
    classDef output fill:#e8f5e9,stroke:#2e7d32,color:#1b4d20
    classDef note fill:#fffde7,stroke:#c9b458,color:#4a4000
    class FIPS,GEOJSON,EIA,OEDI_RES,CENSUS,OEDI_COM,OPENEI,CBECS,NLR97,PUBSVC,WX,WECCGIS,NODES external
    class DGEN_RAW,DGOUT,MWH_CF,CLUSTERS bundled
    class SUM,EST,CAL,CLI,AGG,EVAL output
    class NOTE note
    style EXT fill:#fff8f2,stroke:#d9480f,stroke-width:2px
```
  - `loads.aggregate`: load aggregation by geography

  - `loads.agricultural`: agricultural load data (NAICS 11) from
    `eudoxys/industry`

  - `loads.agriculture`: deprecated 2014 agricultural load data (NAICS 11);
    use `loads.agricultural`

  - `loads.calibrate`: calibration of a `loads` frame to energy, energy and
    peak, interval peak and trough, or hourly (e.g., EIA-930) demand data

  - `loads.cast`: weather-based back/forecast of a 2018 load to another year

  - `loads.cli`: command line interface

  - `loads.cluster`: SVD and k-means clustering of county load shapes

  - `loads.commercial`: 2018 commercial building compiled load data

  - `loads.comstock`: 2018 commercial building end-use load data

  - `loads.datacenter`: large data center load data from
    `eudoxys/datacenters`

  - `loads.dgen`: legacy county distributed generation; not used by
    `loads` (DESIGN decision 10c). `loads.DG` is `dgen.DG` from
    https://github.com/eudoxys/dgen

  - `loads.energy`: County and state-level periodic energy consumption

  - `loads.estimator`: TSGAM load estimator for target years

  - `loads.floorarea`: 2019 commercial building floor area data

  - `loads.industrial`: industrial load data (without NAICS 11) from
    `eudoxys/industry`

  - `loads.industry`: deprecated 2014 industrial load data (without NAICS
    11); use `loads.industrial`

  - `loads.residential`: 2018 residential building compiled load data

  - `loads.resstock`: 2018 residential building end-use load data

  - `loads.skill`: agent skill (`SKILL.md`) and workflow helpers for using
    `loads` in larger analyses

  - `loads.total`: total loads by sector

  - `loads.transportation`: transportation load data (not implemented;
    `Total` reports the `public_services` electric transit)

  - `loads.units`: 2020-2024 residential housing units data (2020-2021 for Connecticut counties)

Notebooks and scripts
---------------------

The following `marimo` notebooks and scripts are available to review the
results of applying the `loads` model tools on the WECC system.

  - `review_loads.py` reviews the load data of a county

  - `evaluate_lag.py` evaluates the exogenous lag window of the cluster
    medoid TSGAM configurations in `configs.csv`

  - `tsgam_evaluate.py` searches for the best TSGAM configuration of each
    cluster medoid

  - `wecc/wecc_estimate.py` generates the hourly 2018-2022 load estimate of
    every WECC county (`wecc/wecc_estimate.csv.gz`)

  - `_explore/` contains notebooks and scripts used to choose the cluster
    configuration, the estimator harmonics and the calibration weights (see
    `_explore/README.md`)

  - `_review/review_wecc_estimate_marimo.py` displays the WECC county load
    estimate and `_review/review_commercial_marimo.py` reviews the commercial
    load data

  - `_validate/validate_estimator_marimo.py` validates the estimator (see
    `_validate/README.md`)

Example
-------

The following command plots the 2018 sector loads for Alameda County CA:

    loads plot -S=CA -C=Alameda

Caveats
-------

  - Most of the data comes from online sources that are cached locally to help
    with performance. However, some of the initial downloads can take several
    minutes to complete before being cached.

  - A cache file that is not in the local cache is first downloaded from the
    `cache` package archive, the Eudoxys WECC data archive
    (https://github.com/eudoxys/wecc), which holds prebuilt files for the
    WECC counties (raw ResStock/ComStock data, sector loads, training data,
    and the national inventories). Only files the archive does not have, or
    all files when `refresh=True` is given, are built from the original
    sources. Offline, a failed archive download falls back to building from
    source.

  - Some residential and commercial building types are not available in some
    counties. In such cases a zero data frame is constructed (and an error is
    logged if the download failed for a reason other than missing data).

  - Weather data requires NSRDB credentials in `~/.nsrdb/credentials.json`
    (see https://www.eudoxys.com/weather).

Package information
-------------------

  - Source code: https://github.com/eudoxys/loads

  - Documentation: https://www.eudoxys.com/loads

  - Issues: https://github.com/eudoxys/loads/issues

  - License: https://github.com/eudoxys/loads/blob/main/LICENSE

  - Dependencies:

    - [cvxpy](https://pypi.org/project/cvxpy/)
    - [h5pyd](https://pypi.org/project/h5pyd/)
    - [marimo](https://pypi.org/project/marimo/)
    - [matplotlib](https://pypi.org/project/matplotlib/)
    - [numpy](https://pypi.org/project/numpy/)
    - [openpyxl](https://pypi.org/project/openpyxl/)
    - [pandas](https://pypi.org/project/pandas/)
    - [plotly](https://pypi.org/project/plotly/)
    - [pytz](https://pypi.org/project/pytz/)
    - [pyxlsb](https://pypi.org/project/pyxlsb/)
    - [requests](https://pypi.org/project/requests/)
    - [scikit-learn](https://pypi.org/project/scikit-learn/)
    - [spcqe](https://pypi.org/project/spcqe/)
    - [tsgam](https://github.com/cvxgrp/tsgam/)
    - [cache](https://github.com/eudoxys/cache/)
    - [eia](https://github.com/eudoxys/eia/)
    - [fips](https://github.com/eudoxys/fips/)
    - [datacenters](https://github.com/eudoxys/datacenters/)
    - [dgen](https://github.com/eudoxys/dgen/)
    - [geohash](https://github.com/eudoxys/geohash/)
    - [industry](https://github.com/eudoxys/industry/)
    - [public_services](https://github.com/eudoxys/public_services/)
    - [weather](https://github.com/eudoxys/weather/)
"""

from loads.aggregate import Aggregator
from loads.agricultural import Agricultural
from loads.agriculture import Agriculture
from loads.calibrate import Calibrate, CalibrateTotal, CalibrateNet, CalibrateConfig, CalibrationError
from loads.calibrate import CalibrateEnergy, CalibrateEnergyPeak, CalibratePeaks, CalibrateHourly
from loads.cli import main
from loads.cluster import Cluster
from loads.commercial import Commercial
from loads.comstock import COMstock
from loads.datacenter import Datacenter
from loads.estimator import Estimator
from dgen import DG # eudoxys/dgen, not loads.dgen (DESIGN decision 10c)
from loads.energy import Energy
from loads.floorarea import Floorarea
from loads.industrial import Industrial
from loads.industry import Industry
from loads.normalize import Normalize
from loads.residential import Residential
from loads.resstock import RESstock
from loads.total import Total
from loads.transportation import Transportation
from loads.units import Units

