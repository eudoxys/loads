# Modeling notes

Findings and modeling choices behind the `loads` sector models that are too
long for a docstring. The docstrings say what the code does; `DESIGN.md`
holds the numbered decisions. This file explains why, with the numbers
that support it. Figures are for 2018 unless stated.

## Water and Wastewater Loads

### The problem

Water supply and wastewater treatment (NAICS 2213) enter `Total` twice
unless something is done about it.

- `public_services` supplies the load of water supply and wastewater
  (EPRI/WRF national totals allocated by population served). `Total` adds it
  to the commercial sector, as EIA's sector definitions place it (DESIGN
  decision 3c).
- `Industrial` and `Agricultural` scale the NREL #97 inventory so that each
  state's total equals its EIA-861 industrial retail sales. Utilities report
  some water and wastewater accounts as industrial, by rate class, so those
  sales include part of the same energy.
- The inventory has no NAICS 2213 rows. The industrial-billed water energy
  is not at any water plant: the state scaling spreads it over every
  industrial and agricultural NAICS code in proportion to their energy.

No public source gives the industrial-billed share: EIA-861 reports sales by
customer class, not by customer NAICS code.

### How large it can be

The `public_services` water supply and wastewater energy, compared with
EIA-861 industrial sales:

| State | Water and wastewater (GWh) | EIA industrial sales (GWh) | Water / industrial | Worst-case error with share 0.5 |
|---|---:|---:|---:|---:|
| CA | 9,413 | 49,588 | 19.0% | ±9.5% |
| AZ | 1,952 | 13,994 | 13.9% | ±7.0% |
| UT | 965 | 9,393 | 10.3% | ±5.1% |
| CO | 1,433 | 16,047 | 8.9% | ±4.5% |
| NV | 841 | 12,198 | 6.9% | ±3.4% |
| OR | 954 | 13,899 | 6.9% | ±3.4% |
| WA | 1,563 | 25,263 | 6.2% | ±3.1% |
| NM | 465 | 8,187 | 5.7% | ±2.8% |
| SD | 156 | 2,935 | 5.3% | ±2.7% |
| MT | 237 | 4,720 | 5.0% | ±2.5% |
| ID | 421 | 8,889 | 4.7% | ±2.4% |
| TX | 5,823 | 123,439 | 4.7% | ±2.4% |
| WY | 155 | 10,359 | 1.5% | ±0.7% |
| CONUS and DC | 69,400 | 995,728 | 7.0% | ±3.5% |

Across states the water energy is 1.5% (WY) to 38% (DC) of industrial
sales, median 6.0%. Water supply and wastewater are 27% of all
`public_services` energy (69.4 of 255.7 TWh).

### Options considered

| Option | Where the error of the unknown share falls | Assessment |
|---|---|---|
| Leave both | `Industrial`, `Agricultural` | Counts the industrial-billed share twice, at the wrong places and with the wrong shape. |
| Reduce the `public_services` water by the share | `public_services` | An error of up to ±50% of water and wastewater, which are 27% of `public_services`: large compared with that package's load. |
| Drop water from `public_services` | `public_services` | Loses the copy with the better location and shape and keeps the misplaced one. |
| Take the share out of the EIA industrial sales before scaling | `Industrial`, `Agricultural` | **Chosen.** The error falls on the larger loads, and the duplicate leaves where it entered. |

### What the code does (DESIGN decision 4d)

Before `industry.Inventory` scales the inventory, each state's EIA-861
industrial sales are reduced by `WATER_SHARE` times its `public_services`
water supply and wastewater energy (`loads._industry_load.industrial_sales`).
The scaling then makes each state's `Industrial` + `Agricultural` electricity
equal the reduced sales. `public_services` is not changed.

- `Industrial.WATER_SHARE` (inherited by `Agricultural`) is `None` by
  default, which uses `DEFAULT_WATER_SHARE = 0.5`. It can be a float for
  every state or a `{state: share}` dict where local data exist (other
  states keep 0.5). Any setting other than `None` is not cached.
- 0.5 is an assumption, not a measurement. With the true share anywhere
  from 0 to 1 it minimizes the worst-case error, which is then half the
  state's water energy and falls entirely on `Industrial` and
  `Agricultural` (last column of the table).
- Retail conveyance pumping (1.2 TWh, CVP project use in CA) is left out of
  the deduction, and wholesale conveyance pumping is not in retail sales at
  all.
- States that `public_services` does not cover (outside CONUS and DC) are
  not reduced. A deduction larger than the sales would leave zero and is
  logged; none does at any share up to 1.
- Alameda CA, 2018: CA industrial sales drop from 49,588 to 44,881 GWh, and
  Alameda's industrial electricity from 1,490.1 to 1,348.7 GWh (agricultural
  from 23.4 to 21.1 GWh).

### Remaining work

- The `industry` catalog scales to the same EIA industrial sales without
  water rows, so its facility energy has the same inflation
  (eudoxys/industry#15).
- Check the share where state data exist: compare `Industrial` +
  `Agricultural` + `public_services` water with EIA-861 industrial +
  commercial sales by state. CA matters most (19% of its industrial sales)
  (#86).

## Data Centers in Industrial Sales

Issue #92 (DESIGN decision 4e). Some utilities report data centers as
industrial in EIA-861. The `industry` inventory has none (NAICS 518210 is left
out), so the state scaling spread their energy over factories and farms, and
`loads.datacenter` counts the same load where it is.

`Industrial` and `Agricultural` are therefore scaled to the EIA-861 industrial
sales less the industrial-billed water (above) and less the data centers in
`industrial_datacenters.csv`. `Industrial.DATACENTERS = False` leaves them in.

### `industrial_datacenters.csv`

Source: EIA, *Form EIA-861 detailed data files*, 2018-2025,
https://www.eia.gov/electricity/data/eia861/, read through `eia.Form861Sales`,
2026-12-28. To rebuild it, run `python3 -m loads._industrial_datacenters`.

Six utilities have one dominant data center customer. Its energy is the
utility's sales less those of the other customers (GWh):

| State | Utility (EIA number) | Data center | Other customers (MWh) | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| OK | Grand River Dam Authority (7490) | Google Pryor | 940,000 | 1,400 | 1,576 | 2,030 | 2,337 | 2,701 | 3,086 | 3,340 | 4,151 |
| OR | Northern Wasco County PUD (13788) | Google The Dalles | 93,554 | 532 | 652 | 730 | 856 | 911 | 1,053 | 1,170 | 0 |
| OR | Umatilla Electric Coop (19325) | Amazon | 722,797 | 1,432 | 1,914 | 2,682 | 3,791 | 4,785 | 0 | 0 | 0 |
| SC | Berkeley Electric Coop (1613) | Google Berkeley County | 37,030 | 1,253 | 1,421 | 1,691 | 2,017 | 0 | 0 | 0 | 0 |
| VA | Mecklenburg Electric Coop (12260) | Microsoft | 112,072 | 0 | 0 | 0 | 0 | 273 | 0 | 0 | 0 |
| WY | Cheyenne Light Fuel & Power (3461) | Microsoft Cheyenne | 206,751 | 623 | 680 | 730 | 722 | 849 | 0 | 0 | 0 |
| | **Total** | | | **5,240** | **6,243** | **7,863** | **9,722** | **9,519** | **4,139** | **4,510** | **4,151** |

- Years with zero have no row. The customer is then in the commercial class
  (for Mecklenburg before 2022, no such load was found).
- The other customers' energy is the industrial sales after the class change
  (1613, 3461, 12260, 19325) or before the campus opened (13788, 2005). For
  7490 it is from Google's part of the utility's revenue, and commercial and
  industrial sales are used together.
- Columns: `year`, `state`, `utility_id` (EIA number), `utility`, `facility`,
  `industrial_MWh`, `method`.
- `datacenters/data/supplement.csv` is not used, because it holds the older part
  of a campus at an earlier value once other buildings are listed separately.
  The utility's sales include all buildings.

### Effect

- Oregon industrial and agricultural electricity falls by 1,965 GWh in 2018
  (14.1% of its industrial sales) and by 5,696 GWh in 2022. States without a
  row don't change.
- Wasco OR, 2018: industrial 73.8 GWh, agricultural 17.1 GWh and data centers
  512.1 GWh, of 857.3 GWh.

### Limits

- Only sites found from utility sales are taken out. Other data centers that
  utilities report as industrial stay in, spread over the state's industry.
- After the table's last year (2025), its values hold.
- Data centers that are not listed in `datacenters` are only in commercial, and
  only as far as ComStock offices and the CBECS "other" floor area hold them.
  Part 2 of #92 is to add the rest.
- The `industry` catalog still scales to the full sales.

## Industrial and Agricultural Loads

`Industrial` and `Agricultural` (DESIGN decisions 4, 4b, 4c) replace the
flat 2014 energy of the deprecated `Industry` and `Agriculture`.

- **Energy.** `industry.Inventory`: NREL #97 county electricity by NAICS
  code (2014), scaled so each state's total equals the year's EIA-861
  industrial sales less the industrial-billed water and data centers (above). The county and
  NAICS mix stays the 2014 one. NAICS 11 goes to `Agricultural`, every other
  inventory code to `Industrial`. That includes codes the `industry` catalog
  leaves out, such as construction, so the state total matches EIA less
  the deductions.
- **Shape.** `industry.LoadShape` by NAICS code: Census QPC operating
  schedules for manufacturing (`BASELOAD = 0.35` off shift, operation from
  06:00 local standard time, both assumptions), flat for agriculture,
  mining and the rest. The shapes are in local standard time and are
  rotated onto the UTC hours of the year, so the first local hours of the
  next year fall at the start of the year. No shape responds to weather,
  and irrigation pumping has no summer peak.
- **Non-electric load.** `industry` has electricity only, so `nonelec_*` is
  the unscaled 2014 NREL #97 non-electric energy of the deprecated modules,
  shaped like the electric load.
- **Catalog.** The facility `industry.Catalog` is not used. At county level
  its rows and unallocated energy add up to the same inventory, and it
  needs the national EPA FRS downloads (2.7 GB unzipped).
- **State tables.** `Industrial.table(state)` and `Agricultural.table(state)`
  give the average MW of every county without DG. The CLI prints them for
  `loads print -S=ST -D=industrial` without `-C`.

Alameda CA, 2018 (GWh): industrial 1,348.7 (the flat 2014 energy was
1,928.7), agricultural 21.1 (30.2).

## Industrial Distributed Generation

Issue #82 (DESIGN decision 10d): `dgen` reports small-scale solar for the
residential, commercial, industrial and `other` sectors. `Residential` and
`Commercial` carry their own sector's DG.

- **Industrial DG** is split between `Industrial` and `Agricultural` by
  their share of the county's annual electricity (`Industrial.share()`).
  EIA reports agricultural accounts as commercial or industrial depending
  on the utility, and `dgen` has no agricultural sector. Alameda CA, 2018:
  87.1 GWh to `Industrial` and 1.4 GWh to `Agricultural`, the 88.5 GWh of
  `dgen` industrial DG.
- **Other DG**, the EIA small-scale solar reported in no sector, goes to no
  sector frame. It is only in the all-sector `elec_dg_MW` of `DG.merge`, the
  CLI `-G` and `loads.skill`. It is zero in the WECC states.
- **Net load is not clipped.** The industrial and agricultural loads are
  flat or nearly flat, so where the DG is large compared with them,
  midday `elec_net_MW` is negative. These hours are reported (logged at
  DEBUG), as `CalibrateHourly` reports negative net load (decision 12d).

## Public-Service Loads in Total

`Total` adds the `public_services` load of the county (DESIGN decision 3c,
`public_services` decision 12): transit to `elec_transportation_MW`, every
other category to `elec_commercial_MW`.

- Alameda CA, 2018: 2,327.7 GWh in commercial and 160.2 GWh of transit.
- The wholesale water conveyance pumping (State Water Project, Central
  Arizona Project, Colorado River Aqueduct) is included because it is in
  balancing-authority demand. It is not in EIA-861 retail sales, so the
  commercial load of the few counties with those pumping plants exceeds
  what retail sales show.
- Counties outside CONUS and DC get no public-service load.
- `public_services` has no non-electric load.

## Total and Estimator

`Estimator` fits its model to the same 2018 sectors as `Total`: with the
default `EstimatorConfig(public_services=True)`, its `commercial` sector
includes the `public_services` load except transit and its `transportation`
sector is the transit (DESIGN decision 3c). The load is added only for the
`elec_total_MW` and `elec_net_MW` enduses. The default training data then
equals `Total`'s `elec_total_MW` in every hour (Alameda CA, 2018: 13,528.5
GWh, of which 2,487.9 GWh is `public_services`).

## Large Data Centers

DESIGN decision 21 (issue #49): `loads.datacenter.Datacenter` gives the hourly
load of the large data centers of a county from
[`datacenters`](https://www.eudoxys.com/datacenters).

- **Coverage.** Facilities with more than 40 MW of current or planned IT power
  that Epoch AI tracks, and large sites that it does not track but that have
  public power data (for example Google at The Dalles). Many large sites have
  no public data and are missing. IT load (MW):

  | | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
  |---|---:|---:|---:|---:|---:|---:|---:|---:|
  | US | 1,602 | 1,849 | 2,372 | 2,815 | 3,277 | 4,092 | 6,009 | 10,817 |
  | WECC | 723 | 823 | 994 | 1,202 | 1,419 | 1,840 | 2,201 | 3,021 |

  In 2018 the WECC load is in Clark and Storey NV; Crook, Morrow, Umatilla and
  Wasco OR; Laramie WY; Maricopa AZ; Utah UT; and Valencia NM. The checked-in
  2018-2022 WECC files were built without it.
- **`Total`** has the column `elec_datacenter_MW`, the 2018 load. It is zero
  in counties with no listed data center. In the others, the cooling load
  needs the county's 2018 NSRDB weather.
- **`Estimator`** does not train on the load, because it follows the build-out
  of the sites and not the weather. It adds the load of each target year to
  its prediction. Prince William VA, 2024: 1,721 GWh (172 MW of
  IT load, 196 MW on average with overhead and cooling) on a prediction of
  3,709 GWh.
- **Calibration** holds the load fixed. EIA sales and BA demand include it,
  so targets include it, and only the rest of the load is scaled. Without
  this, the load of a county with a data center would absorb part of the
  error of the estimate, and vice versa.
- **Counted once (#92).** Data centers that utilities report as industrial are
  taken out of `Industrial` where they could be found (see *Data Centers in
  Industrial Sales*).
- **Unlisted data centers.** Commercial has the server rooms of offices, and
  some data centers in the CBECS "other" buildings. Those that are neither
  there nor in the inventory are missing (#92).
- **Shape.** The IT load is flat at the reported power (load factor 1.0); no
  public hourly shape is used. Cooling follows the county's NSRDB weather.
- **Future years.** `Estimator` stops at the last year with NSRDB weather.
  `Datacenter` alone gives the planned load of later years.

## Deprecated Modules

`loads/industry.py` (`Industry`) and `loads/agriculture.py`
(`Agriculture`) are deprecated and kept in place. They issue a
`DeprecationWarning` on construction. Package code uses them only for the
non-electric columns of `Industrial`/`Agricultural` and for the deprecated
`Total.INDUSTRY_LOADSHAPE`/`AGRICULTURE_LOADSHAPE`. Removing them (#88) is a
separate PR, once a non-electric source replaces them (#87).
