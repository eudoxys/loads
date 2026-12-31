[![Validation](https://github.com/eudoxys/loads/actions/workflows/validate.yaml/badge.svg)](https://github.com/eudoxys/loads/actions/workflows/validate.yaml)
[![Documentation](https://github.com/eudoxys/loads/actions/workflows/deploy-pages.yaml/badge.svg)](https://github.com/eudoxys/loads/actions/workflows/deploy-pages.yaml)
[![Coverage](https://img.shields.io/endpoint?url=https%3A%2F%2Fwww.eudoxys.com%2Floads%2Fcoverage%2Fbadge.json)](https://www.eudoxys.com/loads/coverage/)

Electric loads data accessor and multi-sector load data tool

`loads` builds hourly, county-level US electric (and non-electric) load models
from public data sources, mostly for the WECC region. It compiles residential,
commercial, industrial, and agricultural loads for 2018 (industrial and
agricultural from [`industry`](https://www.eudoxys.com/industry), plus the
public-service loads of
[`public_services`](https://www.eudoxys.com/public_services)), predicts them for
other years from weather with a time-series model (TSGAM), calibrates
county loads to state energy and regional peak targets, and aggregates
counties onto network nodes such as the WECC 240-bus model.

## Documentation

See https://www.eudoxys.com/loads

## Installation

Install using Eudoxys Package Manager:

    pip install --upgrade eudoxys
    epm install loads

Install using `pip`.

    pip install git+https://github.com/eudoxys/loads

## Maintenance

### Update docs

To update the documentation run the command

    make docs

### Run tests

To run the tests run the commands

    pip install -e . pytest
    pytest loads/_test

Most tests download data and require NSRDB credentials in
`~/.nsrdb/credentials.json` (see https://www.eudoxys.com/weather). See
[`loads/_test/README.md`](loads/_test/README.md) for details.

### Cache Build

To rebuild the cache for all WECC counties run the main script of the
relevant modules, e.g.,

    python3 -m loads.residential --refresh
    python3 -m loads.commercial --refresh

Building the cache for all WECC counties downloads a large amount of data and
can take many hours. Without `--refresh`, cache files missing locally are
first downloaded from the Eudoxys WECC data archive
(https://github.com/eudoxys/wecc), which holds prebuilt files for the WECC
counties, so filling an empty cache is much faster than rebuilding it.

To save the cache run the command

    cache backup -f filename.tar.gz

To restore the cache run the command

    cache restore -f filename.tar.gz

## Examples

### Command line

Get the Alameda county California residential load data in CSV format

    loads print -S=CA -C=Alameda -D=residential -f=csv

Outputs

    timestamp,elec_baseload_MW,elec_cooling_MW,elec_dg_MW,elec_heating_MW,elec_net_MW,elec_total_MW,nonelec_baseload_MW,nonelec_cooling_MW,nonelec_heating_MW,nonelec_total_MW
    2018-01-01 00:00:00+00:00,441.358,8.974,-8.714,17.608,459.226,467.939,401.072,0.0,79.964,481.036
    2018-01-01 01:00:00+00:00,514.344,6.555,0.0,22.381,543.28,543.28,456.709,0.0,125.985,582.694
    2018-01-01 02:00:00+00:00,557.021,4.321,0.0,36.233,597.575,597.575,465.231,0.0,207.623,672.854
    2018-01-01 03:00:00+00:00,543.585,3.586,0.0,51.264,598.435,598.435,468.396,0.0,309.582,777.978
    ...
    2018-12-31 20:00:00+00:00,393.814,7.173,-154.653,35.648,281.981,436.634,392.421,0.0,197.854,590.274
    2018-12-31 21:00:00+00:00,372.578,8.461,-141.49,27.155,266.704,408.194,343.848,0.0,145.512,489.36
    2018-12-31 22:00:00+00:00,359.377,11.447,-113.365,20.174,277.633,390.998,322.181,0.0,92.916,415.097
    2018-12-31 23:00:00+00:00,381.207,12.816,-73.848,15.142,335.318,409.166,327.85,0.0,66.125,393.975

Without `-D`, the command prints the 2018 county load by sector and their
sum (see `loads.total.Total`). Add `-G` to add the county's EIA-861M
distributed generation (all sectors) and net load (see
https://www.eudoxys.com/dgen).

### Python code

Get the COMstock data frame for medium office buildings in Alameda County CA.

    from loads import COMstock
    print(COMstock(state="CA",county="Alameda",building_type="CMO"))

Outputs

                               district_cooling  district_heating  district_hotwater  elec_cooling  ...  other_watersystems  other_total     total    floor_area
    2018-01-01 00:00:00+00:00               0.0               0.0                0.0      0.248472  ...            0.001661     0.001661  2.031439  1.035391e+08
    2018-01-01 01:00:00+00:00               0.0               0.0                0.0      0.148115  ...            0.000957     0.000957  1.857834  1.035391e+08
    2018-01-01 02:00:00+00:00               0.0               0.0                0.0      0.112703  ...            0.001011     0.001011  1.742692  1.035391e+08
    2018-01-01 03:00:00+00:00               0.0               0.0                0.0      0.091315  ...            0.000938     0.000938  1.659679  1.035391e+08
    2018-01-01 04:00:00+00:00               0.0               0.0                0.0      0.079424  ...            0.000930     0.000930  1.580334  1.035391e+08
    ...                                     ...               ...                ...           ...  ...                 ...          ...       ...           ...
    2018-12-31 19:00:00+00:00               0.0               0.0                0.0      0.332330  ...            0.003769     0.003769  2.693050  1.035391e+08
    2018-12-31 20:00:00+00:00               0.0               0.0                0.0      0.356295  ...            0.004248     0.004248  2.704405  1.035391e+08
    2018-12-31 21:00:00+00:00               0.0               0.0                0.0      0.390223  ...            0.004254     0.004254  2.719034  1.035391e+08
    2018-12-31 22:00:00+00:00               0.0               0.0                0.0      0.396624  ...            0.004203     0.004203  2.627227  1.035391e+08
    2018-12-31 23:00:00+00:00               0.0               0.0                0.0      0.367452  ...            0.004202     0.004202  2.395476  1.035391e+08

    [8760 rows x 26 columns]

Get the residential building loads data frame for Alameda County CA. Its
`elec_dg_MW` is the county's EIA-861M residential small-scale solar from the
`dgen` package (use `dgen=False` for the ResStock PV).

    from loads import Residential
    print(Residential(state="CA",county="Alameda"))

Outputs

                               elec_baseload_MW  elec_cooling_MW  elec_dg_MW  ...  nonelec_cooling_MW  nonelec_heating_MW  nonelec_total_MW
    timestamp                                                                 ...
    2018-01-01 00:00:00+00:00          441.3577           8.9739     -8.7135  ...                 0.0             79.9641          481.0362
    2018-01-01 01:00:00+00:00          514.3441           6.5552      0.0000  ...                 0.0            125.9850          582.6943
    2018-01-01 02:00:00+00:00          557.0207           4.3208      0.0000  ...                 0.0            207.6226          672.8539
    2018-01-01 03:00:00+00:00          543.5846           3.5855      0.0000  ...                 0.0            309.5824          777.9780
    2018-01-01 04:00:00+00:00          523.7445           2.5156      0.0000  ...                 0.0            419.9840          874.2152
    ...                                     ...              ...         ...  ...                 ...                 ...               ...
    2018-12-31 19:00:00+00:00          393.1549           5.1439   -152.2842  ...                 0.0            252.4745          693.8243
    2018-12-31 20:00:00+00:00          393.8137           7.1728   -154.6533  ...                 0.0            197.8537          590.2744
    2018-12-31 21:00:00+00:00          372.5781           8.4614   -141.4903  ...                 0.0            145.5120          489.3604
    2018-12-31 22:00:00+00:00          359.3770          11.4469   -113.3650  ...                 0.0             92.9163          415.0970
    2018-12-31 23:00:00+00:00          381.2073          12.8161    -73.8476  ...                 0.0             66.1254          393.9751

    [8760 rows x 10 columns]

### Sector totals

Get the 2018 load of Alameda County CA by sector and the sum of the sectors.

    from loads import Total
    print(Total("CA","Alameda"))

which returns 8760 hourly rows with the columns `elec_residential_MW`,
`elec_commercial_MW`, `elec_industrial_MW`, `elec_agricultural_MW`,
`elec_transportation_MW`, `elec_datacenter_MW` and `elec_total_MW`. Commercial includes the
county's public-service loads (street lighting, water, wastewater, public
buildings, ...) and transportation its electric transit, from
`public_services`. The commercial buildings are scaled to the CBECS 2018
electricity of the census division (`Commercial.CBECS`; see
[`loads/README.md`](loads/README.md)). Its 2018 energy (GWh) is

    print((Total("CA","Alameda").sum()/1000).round(1))

which outputs

    elec_residential_MW        3552.7
    elec_commercial_MW         6691.4
    elec_industrial_MW         1348.7
    elec_agricultural_MW         21.1
    elec_transportation_MW      160.2
    elec_datacenter_MW            0.0
    elec_total_MW             11774.1
    dtype: float64

`Total` only sums the sectors: it has no weather, distributed generation or
net load columns and does not predict other years. `elec_datacenter_MW` is the
2018 load of the data centers listed in
[`datacenters`](https://www.eudoxys.com/datacenters) (none in Alameda County).
The data centers that are not listed are estimated as one national total and
added to commercial (`Datacenter.UNLISTED`, `Datacenter.FLOORAREA_SHARE`; see
[`loads/README.md`](loads/README.md)).
`Estimator` adds the load of those operating in each year it estimates, and
`Datacenter("VA","Prince William",year=2024)` gives the load alone.

The `industry` inventory spreads a very large plant over its state by
establishment count. When the plant's energy is known, register it before
calling `Total`, for example the Morenci copper mine (2018 purchased
electricity, Freeport-McMoRan 2022 Climate Report, p. 74):

    Total.add_site("AZ","Greenlee",2391111,name="Morenci",replaces="212234")

Every later `Total` of Arizona then puts the mine in Greenlee County and
takes the energy from the other counties' industrial load, so the state total
does not change (see [`loads/README.md`](loads/README.md), *Site Loads*).

### Industrial and agricultural loads

`Industrial` and `Agricultural` give a county's hourly industrial and
agricultural (NAICS 11) load for a year: the `industry` inventory of
electricity by NAICS code, scaled to the year's EIA-861 industrial sales (less
the water and wastewater energy reported as industrial, see
[`loads/README.md`](loads/README.md)) and shaped by NAICS operating schedule, with their share of the county's
industrial rooftop solar in `elec_dg_MW`:

    from loads import Industrial
    print((Industrial("CA","Alameda")[["elec_total_MW","elec_dg_MW","elec_net_MW"]].sum()/1000).round(1))

which outputs the 2018 energy (GWh)

    elec_total_MW    1348.7
    elec_dg_MW        -87.1
    elec_net_MW      1261.5
    dtype: float64

The older `loads.industry.Industry` and `loads.agriculture.Agriculture`
(flat 2014 NREL energy) are deprecated.

### Load estimates

Estimate the total load of Alameda County CA for 2020 from 2020 weather.

    from loads import Estimator
    print(Estimator("Alameda CA",[2020]))

`Estimator` fits its model to the same 2018 sectors as `Total`, including
the `public_services` loads (DESIGN decision 3c); use
`EstimatorConfig(public_services=False)` to leave them out.

To get the 95th percentile of 100 autoregressive samples instead of the
prediction use

    from loads.estimator import EstimatorConfig
    print(Estimator("Alameda CA",[2020],config=EstimatorConfig(ar=True,samples=100,percentile=95)))

Distributed generation (DG) is not included. To add the county's hourly 2020
DG, i.e., EIA-861M small-scale solar allocated to the county and shaped by
a PVWatts simulation of its weather (`loads.DG` is `dgen.DG` from
https://github.com/eudoxys/dgen), and the resulting net load use

    from loads import DG
    print(DG.merge(Estimator("Alameda CA",[2020]),"CA","Alameda"))

which adds the `elec_dg_MW` (never positive) and `elec_net_MW` columns. The
same DG, by sector, is available on its own with `DG("CA","Alameda",2020)`.
The `loads.dgen` module is a legacy DG that `loads` no longer uses; its
documentation says how to replace its results with `dgen`.

To calibrate a load to observed or published data, give the data to a
`CalibrateConfig`; the data chooses the calibration (`energy` →
`CalibrateEnergy`, `energy` and `peak` → `CalibrateEnergyPeak`, `peaks` →
`CalibratePeaks`, hourly `demand` → `CalibrateHourly`). `Calibrate` returns
the frame with the same columns, the net load matching the data and the DG
unchanged:

    from loads.calibrate import Calibrate, CalibrateConfig
    total = DG.merge(Estimator("Alameda CA",[2020]),"CA","Alameda").dropna()  # lag-window edges are NaN
    result = Calibrate(total,CalibrateConfig(energy=monthly_mwh))  # Series by month start
    result = Calibrate(total,CalibrateConfig(peaks=daily,peak=0.95,trough=0.05))  # columns max, min
    result = Calibrate(total,CalibrateConfig(demand=ba_demand))  # hourly MW, e.g., EIA-930

For a panel of county (`"County ST"`) or node (geohash) loads, use
`CalibrateTotal` (total loads) or `CalibrateNet` (net loads) with the same
configuration; give the panel's DG as `dg` to hold it fixed and match the
data net of it, e.g., to split EIA-930 demand among counties:

    from loads.calibrate import CalibrateNet
    config = CalibrateConfig(demand=ba_demand,factors=county_ba,dg=county_dg)  # county_ba: wecc/county_ba.csv
    result = CalibrateNet(county_net,config)  # result.total is net plus DG

A configuration's options are those of the chosen class (e.g., `search=True`
for `CalibrateEnergyPeak`) and can be changed after it is constructed. The
classes can also be used directly on a panel of county or node loads (one
column per unit), e.g., to split the EIA-930 demand of each balancing
authority among the counties it serves with `CalibrateHourly`. See
https://www.eudoxys.com/loads for the `Calibrate`, `Cluster`, and
`Aggregator` tools.

## Agent skill

[`loads/skill/`](loads/skill/) is an agent skill and helper package
(`loads.skill`) for using `loads` inside larger workflows run by a language
model agent such as Claude Code. [`SKILL.md`](loads/skill/SKILL.md) and
[`reference/`](loads/skill/reference/) describe how the package works, which
front end answers which question, the invariants to check, and the rough
edges to avoid; the helpers resolve place names, call `Total` and
`Estimator`, validate results, read the precomputed WECC estimates, calibrate,
aggregate counties onto nodes, and export with provenance.

To make the skill available to Claude Code, link the installed skill
folder into a skills folder:

    ln -s "$(python3 -c 'import loads.skill,os;print(os.path.dirname(loads.skill.__file__))')" ~/.claude/skills/loads

The package includes the precomputed WECC estimates and DG files the skill
reads (about 126 MB installed).

The helpers also work without an agent:

    import loads.skill as ls
    ls.wecc_estimate(["Alameda CA","Washoe NV"],2021)  # precomputed WECC county load, MW

    python3 -m loads.skill wecc "Alameda CA" --years 2021 -o alameda_2021.csv

The skill's tests (`loads/_test/test_skill_*.py`) check that what it says
about `loads` is still true, so a change to `loads` that breaks one of them
should update the skill documentation in the same pull request.

## Caveat

- Although a data cache is used extensively to avoid multiple/slow queries, the
  processing of this large amount of data can be very time-consuming.

- Some COMstock and RESstock building types have no data in some counties. In
  such cases, zero loads are provided. If logging is set to `DEBUG` a message
  is output.

- Weather data requires NSRDB credentials in `~/.nsrdb/credentials.json`
  (see https://www.eudoxys.com/weather).

## Acknowledgments

- This work was authored in part for the U.S. Department of Energy (DOE) by the National Laboratory of the Rockies under Contract No. DE-AC36-08GO28308 through a grant from the Grid Controls and Communications Devision and by Lawrence Livermore National Laboratory under Contract DE-AC52-07NA27344 through a grant from the Advanced Grid Modeling Program.
