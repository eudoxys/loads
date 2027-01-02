# Modeling notes

Findings and modeling choices behind the `loads` sector models that are too
long for a docstring. The docstrings say what the code does; `DESIGN.md`
holds the numbered decisions. This file explains why, with the numbers
that support it. Figures are for 2018 unless stated.

## Data Flow

The diagram shows how the sources become the sector columns of `Total`, the
`Estimator` prediction and the WECC files. Solid arrows carry load. Dotted
arrows are adjustments: energy that is taken out of a target so it isn't
counted twice, or a factor that scales a load.

```mermaid
flowchart LR
    subgraph RIN["Residential inputs"]
        RES[("ResStock 2018")]
        UNITS[("Census<br/>housing units")]
    end
    subgraph CIN["Commercial inputs"]
        COM[("ComStock 2018")]
        AREA[("OpenEI floor area")]
        CBECS[("CBECS 2018")]
    end
    subgraph IIN["Industrial inputs"]
        INV[("NREL #97 inventory<br/>via industry")]
        E861[("EIA-861<br/>industrial sales")]
        SITE[("industry site data<br/>and Total.add_site")]
    end
    subgraph DIN["Data center inputs"]
        DCS[("datacenters<br/>inventory")]
        LBNL[("LBNL national<br/>data center energy")]
    end
    subgraph OIN["Shared inputs"]
        PUB[("public_services")]
        WX[("NSRDB weather")]
        E861M[("EIA-861M<br/>small-scale solar")]
        E930[("EIA-930<br/>BA demand")]
    end

    R["Residential"]
    C["Commercial"]
    I["Industrial and<br/>Agricultural"]
    D["Datacenter<br/>listed sites"]
    U["unlisted<br/>data centers"]
    DG["dgen DG"]

    RES --> R
    UNITS --> R
    COM --> C
    AREA --> C
    CBECS -->|"buildings outside ComStock"| C
    CBECS -.->|"division factor"| C
    INV --> I
    E861 --> I
    DCS --> D
    LBNL --> U
    DCS -.->|"listed sites"| U
    DCS -.->|"billed as industrial"| I
    U -.->|"computing"| C
    PUB -.->|"water billed as industrial"| I
    PUB -.->|"public buildings"| C
    E861M --> DG

    T["Total<br/>sector columns"]
    R --> T
    C --> T
    I --> T
    D --> T
    U -->|"to commercial"| T
    PUB -->|"to commercial and<br/>transportation"| T
    SITE -.->|"replaces inventory share"| T

    EST["Estimator<br/>TSGAM"]
    T -->|"2018 fit"| EST
    WX --> EST
    WX --> D
    WX --> DG
    D -->|"each year"| EST

    WTE[("wecc_total_estimate.csv.gz<br/>node_estimate_total.csv.gz")]
    EST --> WTE

    CAL["Calibrate"]
    EST --> CAL
    DG -->|"net load"| CAL
    E930 --> CAL
```

- **Commercial** is ComStock scaled by OpenEI floor area, plus the CBECS
  buildings that ComStock doesn't model. One factor per census division then
  scales it to CBECS 2018, less the `public_services` public buildings and the
  computing of the unlisted data centers (*Commercial coverage by state*).
- **Industrial and agricultural** are the NREL #97 inventory scaled to EIA-861
  industrial sales, less the water and data centers that utilities bill as
  industrial (*Water and Wastewater Loads*, *Data Centers in Industrial
  Sales*).
- **Unlisted data centers** are the LBNL national energy less the listed
  sites and the ComStock office server rooms, added to commercial (*Unlisted
  Data Centers*).
- **Site loads** from the `industry` site data (and any registered with
  `Total.add_site()`) replace the inventory's share of a large site in its
  county; the state total does not change (*Site Loads*).
- **DG** is not in `Total`. The sector frames carry their own sector's DG, and
  calibration uses net load.
- `wecc_estimate.csv.gz`, `node_estimate.csv.gz` and the calibrated WECC files
  are from before several of these steps (see `loads/wecc/README.md`).

## EIA Data and Customer Classes

`loads` builds load from building stock models, inventories and
facility lists, not from utility sales. EIA data sets the totals that those
sources can't give, supplies the rooftop solar that retail sales are net of,
and provides targets for calibration. Residential and commercial load is
never scaled to EIA sales.

### Where EIA data is used

| EIA data | Form | Used by | Use |
|---|---|---|---|
| Annual retail sales by state, industrial class | EIA-861 | `Industrial`, `Agricultural` (through `industry.Inventory`) | State total of the two sectors, less industrial-billed water and data centers (DESIGN decisions 4b, 4d, 4e) |
| Annual retail sales by utility | EIA-861 | `datacenters.Datacenters.industrial_MWh` | Data centers that six utilities bill as industrial (decision 4e) |
| Monthly small-scale solar by state and sector | EIA-861M | `dgen.DG`: `elec_dg_MW` of `Residential`, `Commercial`, `Industrial`, `Agricultural` | Rooftop PV that retail sales are net of (decisions 10b, 10d) |
| Hourly demand by balancing authority | EIA-930 | `CalibrateHourly`, `CalibratePeaks` (`eia.Form930`, needs an EIA API key) | Hourly and peak targets; net of behind-the-meter generation |
| Monthly energy, supplied by the caller | EIA-861M or other | `CalibrateEnergy`, `CalibrateEnergyPeak` | Energy targets |
| 2018 Commercial Buildings Energy Consumption Survey | CBECS | `Commercial` | Buildings that ComStock does not model, and the computing load of unlisted data centers when `Datacenter.UNLISTED` is `False` (decision 3d) |

`loads/wecc/county_mwh.csv` is described as EIA-861M retail sales allocated
to counties, but it holds model energy (`Energy` sums of `Estimator`). Until
it is replaced (see [`TODO.md`](../TODO.md)), treat it, `county_cf.csv` and
`wecc_estimate.csv.gz` as model results, not EIA data.

### Customer classes and model columns

EIA-861 reports retail sales in four customer classes. A comparison of `Total`
with these sales needs the following mapping. `Total` is gross of rooftop
solar and has no DG column (decision 20), so the sector frames' `elec_dg_MW`
is subtracted separately.

| EIA-861 class | `Total` columns | Adjustments |
|---|---|---|
| Residential | `elec_residential_MW` | Less the `dgen` residential DG (`Residential(...).elec_net_MW`) |
| Commercial | `elec_commercial_MW` + `elec_datacenter_MW` | Less the wholesale water conveyance pumping in `elec_commercial_MW`; less `Industrial.WATER_SHARE` × the water supply and wastewater load in `elec_commercial_MW`; less the listed data centers that utilities bill as industrial; less the `dgen` commercial DG |
| Industrial | `elec_industrial_MW` + `elec_agricultural_MW` | Plus `Industrial.WATER_SHARE` × the water supply and wastewater load; plus the industrial-billed listed data centers; less the `dgen` industrial DG |
| Transportation | `elec_transportation_MW` | None. This is the `public_services` electric transit load |
| No retail class | Part of `elec_commercial_MW` | The State Water Project, Central Arizona Project and Colorado River Aqueduct pumping, which is in balancing-authority demand but not in retail sales |

The mapping depends on these assumptions:

- **Agriculture.** EIA has no agricultural class. Utilities report farm and
  irrigation accounts as commercial or industrial. `Industrial` and
  `Agricultural` share one state total, the industrial sales, so all
  agricultural sales are assumed to be in the industrial class. Where a
  utility bills irrigation as commercial, `Agricultural` takes its energy from
  the industrial sales: `Industrial` is too low by that energy, and the
  commercial gap looks larger by the same amount.
- **Water and wastewater.** `public_services` puts all of this load in
  commercial. `Industrial.WATER_SHARE` (0.5 by default, an assumption) is
  the share that utilities bill as industrial (decision 4d and *Water and
  Wastewater Loads*).
- **Data centers.** `elec_datacenter_MW` holds every listed site. Only the
  sites in `datacenters.Datacenters.industrial_MWh` are taken out of the
  industrial total. The others, and the unlisted data centers in
  `elec_commercial_MW`, are assumed to be billed as commercial.
- **Rooftop solar.** `elec_net_MW` = `elec_total_MW` − |`elec_dg_MW`| is
  comparable with retail sales if all PV generation offsets billed energy, as
  under net metering. Exports and on-site use are not modeled separately.
- **Industrial DG.** `Industrial` and `Agricultural` are scaled to retail
  sales, which are already net of on-site generation, and then the `dgen`
  industrial DG is subtracted. Their `elec_net_MW` is therefore below the
  sales by that DG (24.0 GWh in Arizona in 2018).

### Example: Arizona, 2018

All values in GWh. The model values are sums of `Total("AZ",county)` over the
15 counties, with the CBECS state scaling (Arizona, ×1.433), and the 2018
`dgen` DG. Arizona has 1,951.7 GWh of water supply and
wastewater load, 2,500.0 GWh of Central Arizona Project pumping and no
industrial-billed data centers.

| Class | Model, mapped | Adjustments | Model, comparable | EIA-861 | Ratio |
|---|---:|---|---:|---:|---:|
| Residential | 38,271.5 | DG −1,510.7 | 36,760.8 | 34,660.3 | 1.061 |
| Commercial | 35,115.1 | CAP −2,500.0, water −975.8, DG −730.5 | 30,908.8 | 29,683.6 | 1.041 |
| Industrial | 13,018.6 | water +975.8, DG −24.0 | 13,970.5 | 13,994.4 | 0.998 |
| Transportation | 31.8 | | 31.8 | 8.0 | 3.97 |
| Total | 86,437.1 | | 81,671.9 | 78,346.3 | 1.042 |

- Industrial matches by construction, apart from the industrial DG.
- Commercial includes the 889.9 GWh of listed data centers in Maricopa and the
  unlisted data centers in `elec_commercial_MW`. Without the CBECS scaling
  (`Commercial.CBECS = False`) it is 22,944.0 GWh comparable, 0.773 of the
  sales (see *Commercial coverage by state*).
- Residential is 6% above the sales after the DG is subtracted.
- The county distribution is not checked by this comparison. For example,
  Greenlee and Graham have 468.4 GWh of industrial load, but Morenci Water &
  Electric sold 2,606.3 GWh to the two mines there. `Total` corrects this
  with the `industry` site data (*Site Loads*).

### Commercial coverage by state

`loads/_validate/validate_eia_classes.py` makes the comparison above for
several states (2018, all counties, unlisted data centers included) and runs
two further checks: billing reclassification and CBECS. The results for five
states without the CBECS division scaling (`Commercial.CBECS = False`) follow;
the scaling that these checks led to is described at the end of the section.

| Model ÷ EIA-861, without CBECS scaling | AZ | CA | NV | OR | UT |
|---|---:|---:|---:|---:|---:|
| Residential | 1.061 | 1.208 | 1.056 | 0.985 | 0.966 |
| Commercial | 0.773 | 1.391 | 1.299 | 0.754 | 0.764 |
| Industrial | 0.998 | 0.990 | 0.997 | 0.999 | 0.999 |
| Total | 0.941 | 1.248 | 1.115 | 0.912 | 0.897 |

**The commercial error is not one gap.** The model is 23% to 25% below the
commercial sales in AZ, OR and UT, and 39% and 30% above them in CA and NV.
Listed data centers are in the NV (2,979 GWh) and OR (2,260 GWh) commercial
values. The CBECS check separates two causes:

| Census division | Mountain | Pacific |
|---|---:|---:|
| OpenEI floor area, all states, no apartments (million sf) | 4,843 | 10,875 |
| CBECS 2018 floorspace (million sf, Table B1) | 7,680 | 11,952 |
| ComStock electricity intensity, all states (kWh/sf) | 13.8 | 17.7 |
| ComStock intensity, modeled states (kWh/sf) | 14.2 (AZ, NV, UT) | 18.4 (CA, OR) |
| CBECS 2018 electricity intensity (kWh/sf, Table C14) | 12.8 | 11.7 |
| CBECS electricity ÷ EIA-861 commercial sales | 0.99 | 0.84 |

- **Floor area (Mountain).** The OpenEI inventory has 63% of the CBECS
  floorspace of the Mountain division. CBECS floorspace times CBECS intensity
  gives 99% of the division's commercial sales, so missing floor area can
  explain most of the AZ and UT shortfall. The Pacific inventory has 91% of
  the CBECS floorspace.
- **Intensity (Pacific).** The ComStock AMY2018 release 1 metadata gives
  19.1 kWh/sf for CA (118.2 TWh on 6,193 million sf, before the floor area
  scaling) and 15.5 kWh/sf for AZ. The CBECS Pacific value is 11.7 kWh/sf.
  The CA ComStock buildings alone use more electricity than the state's
  commercial sales. Schools (28 kWh/sf), strip malls (28 kWh/sf) and
  restaurants (64 and 110 kWh/sf) are among the most intense building types
  in the CA metadata. The floor area scaling keeps the ComStock intensity, so
  `Commercial` has the same excess.
- **Billing reclassification is small.** EIA-861 residential customers are
  91% to 96% of the housing units that scale `Residential` (2020 Census
  counts, which include vacant units). This is consistent with individually
  metered homes, so there is no sign of many master-metered apartments. The
  AZ residential excess (2.1 TWh) is less than the load of buildings with five
  or more units (3.4 TWh), but the CA excess (18.5 TWh) is more than that load
  (16.7 TWh), so apartment billing can't explain all of it. The AZ
  electrical and irrigation districts sell 384 GWh as commercial. The CA
  irrigation districts (Imperial, Merced, Modesto,
  Turlock) are full utilities, so their commercial sales are not irrigation.
- **Residential.** The model is 21% above the CA residential sales after the
  DG is subtracted. This check does not explain it.

#### CBECS division scaling

DESIGN decision 3e follows from these checks. `Commercial` and `Total`
multiply the commercial building electricity by one factor per census
division, so that the division's modeled buildings use the CBECS 2018
electricity (Table C13), less the `public_services` public buildings, which
CBECS also counts, and less the computing that the unlisted data centers
replace. The factors are in `loads/commercial_cbecs.csv`:

| Division | Factor | Division | Factor |
|---|---:|---|---:|
| New England | 0.901 | East South Central | 1.043 |
| Middle Atlantic | 1.112 | West South Central | 1.161 |
| East North Central | 1.400 | Mountain | 1.430 |
| West North Central | 1.582 | Pacific | 0.699 |
| South Atlantic | 1.106 | | |

With the scaling, the commercial load of the five states is 1.03 of their
EIA-861 commercial sales (1.19 without it), and the total load 1.06 (1.12):

| Model ÷ EIA-861, with CBECS scaling | AZ | CA | NV | OR | UT |
|---|---:|---:|---:|---:|---:|
| Commercial | 1.040 | 1.029 | 1.686 | 0.576 | 1.006 |
| Total | 1.042 | 1.084 | 1.239 | 0.853 | 0.991 |

One factor corrects a division, not each of its states. AZ, CA and UT are
within 4% of their sales, but NV is 69% above and OR 42% below, further
from them than without the scaling.

#### CBECS state scaling

The NV and OR errors come from the division factor itself. Before any
scaling, the modeled buildings of each state were a very different share of
its sales:

| ComStock and unmatched buildings ÷ EIA-861 commercial sales | AZ | CA | NV | OR | UT |
|---|---:|---:|---:|---:|---:|
| Without any CBECS scaling | 0.62 | 1.20 | 0.90 | 0.59 | 0.56 |

The Mountain factor (1.430) is set mostly by AZ, CO and UT, whose OpenEI
floor area is short; it raised NV, whose buildings already used 90% of its
sales. The Pacific factor (0.699) is set by CA, whose ComStock intensity is
high; it lowered OR and WA, whose intensity is not.

DESIGN decision 3f therefore splits the CBECS electricity of each division
over its states, in proportion to their EIA-861 commercial sales less the
listed data centers in those sales (`Total` adds the listed data centers
apart from the buildings; NV 2,534 GWh, AZ 736 GWh, UT 406 GWh, OR 148 GWh),
and scales each state's buildings to its part:

$$
    f_s = \frac{c_D \left(E_D S_s / S_D - P_s - K_s\right)}{M_s}
$$

The state factors are in `loads/commercial_cbecs_states.csv`
(`Commercial.CBECS_BY_STATE = True`, the default):

| State | Factor | State | Factor | State | Factor |
|---|---:|---|---:|---|---:|
| AZ | 1.433 | NM | 2.075 | CA | 0.583 |
| CO | 1.306 | UT | 1.544 | OR | 1.220 |
| ID | 1.647 | WY | 4.284 | WA | 1.324 |
| MT | 2.945 | NV | 0.780 | | |

| Model ÷ EIA-861, with CBECS state scaling | AZ | CA | NV | OR | UT |
|---|---:|---:|---:|---:|---:|
| Commercial | 1.041 | 0.890 | 1.101 | 0.884 | 1.071 |
| Total | 1.042 | 1.020 | 1.051 | 0.956 | 1.016 |

- NV and OR are now within 12% of their sales, as are the other three
  states. Commercial is 0.94 of the sales of the five states together (1.03
  with the division factors), and the total 1.02 (1.06).
- CA and OR are 11% and 12% below their sales because the Pacific CBECS
  electricity is 16% below the Pacific EIA-861 commercial sales; the
  division total is kept at the CBECS value.
- The split uses EIA sales, so commercial-billed load that is not in
  buildings (oil and gas fields, irrigation, lighting) goes into the
  factor of the states that have it: MT 2.95, WY 4.28, ND 3.87 and SD
  2.60 multiply sparse ComStock buildings. These states are not checked
  here.
- `Commercial.CBECS_BY_STATE = False` restores the division factors.
- The WECC files in `loads/wecc/` were made with the division factors
  (see [`TODO.md`](../TODO.md)).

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

### Limits

- `WATER_SHARE` is an assumption, not state data. CA matters most (19% of
  its industrial sales). Checking the share against state data is listed in
  [`TODO.md`](../TODO.md).
- The `industry` catalog scales to the same EIA industrial sales without
  water rows, so its facility energy has the same inflation. The correction
  is listed in [`TODO.md`](../TODO.md).

## Data Centers in Industrial Sales

DESIGN decision 4e. Some utilities report data centers as
industrial in EIA-861. The `industry` inventory has none (NAICS 518210 is left
out), so the state scaling spread their energy over factories and farms, and
`loads.datacenter` counts the same load where it is.

`Industrial` and `Agricultural` are therefore scaled to the EIA-861 industrial
sales less the industrial-billed water (above) and less the data centers in
`datacenters.Datacenters.industrial_MWh`, for the year of the sales.
`Industrial.DATACENTERS = False` leaves them in.

### Source

The energy comes from `eudoxys/datacenters`: the sales of six utilities with one
dominant data center customer, less those of their other customers (5.2 TWh in
2018 and 9.5 TWh in 2022). The states are OK, OR, SC, VA (2022 only) and WY. The
table by utility and year, its EIA-861 source, the method, and the command that
builds it are in
[`datacenters/data/README.md`](https://github.com/eudoxys/datacenters/blob/main/datacenters/data/README.md).
The table was previously in this package.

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
  as an estimate (see *Unlisted Data Centers*).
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

## Site Loads

### The problem

The NREL #97 inventory allocates the energy of each NAICS code to counties
by establishment counts (Census County Business Patterns, 2014). Each
establishment of a code in a state gets the same energy, so a county with
one very large plant gets too little and the other counties too much. The
state total is right, because it is scaled to EIA-861 sales.

Arizona copper mining (NAICS 212234) is the clearest case. Greenlee County
has the Morenci mine and gets 306.4 GWh of industrial load in 2018. Freeport
reports 2,391.1 GWh of purchased electricity at Morenci and 215.3 GWh at
Safford, in Graham County (2022 Climate Report, p. 74). Morenci Water &
Electric's EIA-861 2018 industrial sales to its two customers are 2,606.3
GWh, the sum of the two sites. The 2.1 TWh that the inventory doesn't put in
Greenlee and Graham is in the other counties, about half of it in Maricopa.

### Site data

The `industry` package holds a curated table of the reported electricity of
large single sites, `industry/data/sites.csv` (read by `industry.Sites`,
eudoxys/industry decision 31). Each row has the state, county, year, site
name, energy (GWh), the site's NAICS code, the share of that code's county
inventory energy that the site stands for, a source and notes. The first
rows are the five Arizona Freeport copper sites for 2018–2022 and 2024:

| Site | County | 2018 GWh | NAICS 212234 share |
|---|---|---:|---:|
| Morenci | Greenlee | 2,391.1 | 1 |
| Safford/Lone Star | Graham | 215.3 | 1 |
| Bagdad | Yavapai | 575.6 | 1 |
| Sierrita | Pima | 574.2 | 0.25 |
| Miami Smelter & Rod | Gila | 532.5 | 0.2 |

In each year with data, Morenci plus Safford matches Morenci Water &
Electric's EIA-861 industrial sales (2021: 1.0%; the other years within
0.2%). The shares below 1 assume that the site is one of 4 (Pima) or 5 (Gila)
equal parts of the county's NAICS 212234 inventory energy, as the inventory
gives 153.1 GWh to each.

### What the code does (DESIGN decision 22)

`Total(state,county,sites=...)` chooses the sites:

- `sites=True` (the default): the `industry` site data for 2018, the year of
  `Total`, and the sites registered with `Total.add_site()`. A registered
  site with the same state and name as a row of the site data replaces it.
- `sites=None`: the registered sites only; the site data is not used.
- `sites=False`: no sites.

For each sector with sites in the state, `Total` then corrects the sector
column:

1. The energy that each site stands for in its county is taken out of that
   county, in proportion to its hourly load of the sector. It is a share of
   the county's `industry` inventory energy of a NAICS code (`replaces` and
   `share`; industrial and agricultural sites only), a number of MWh, or
   nothing.
2. The remaining load of the sector in every county of the state is scaled
   by one factor,
   $f = (S - \sum_k E_k)/(S - \sum_k R_k)$, where $S$ is the state's energy
   of the sector, $E_k$ the energy of site $k$ and $R_k$ the energy it
   replaces.
3. Each site's hourly load is added to its county. The shape is flat by
   default; a registered site can use `shape="sector"` (the county's shape of
   the sector), 12 monthly weights (UTC months) or a `pd.Series` of hourly
   load.

The state total of the sector does not change, so it still matches EIA-861
sales. The result is the same as taking the site energy out of the state's
sales before the inventory is scaled (rule 1 of eudoxys/industry#16). The
correction is applied after the cache is read, like the data centers and the
CBECS factor, so cached and archived files stay valid. Only the electric
columns change.

```python
from loads import Total

data = Total("AZ", "Greenlee")                  # with the site data
print(data.attrs["sites"])
Total("AZ", "Greenlee", sites=None)             # without it

# a site that is not in the site data, or a new value for one that is
Total.add_site("AZ", "Graham", 430800, name="Safford/Lone Star", replaces="212234",
               source="Freeport-McMoRan 2024 Annual Report on Sustainability, p. 139")
```

`Total.sites()` lists the sites that `sites=True` applies (`origin` is
`"industry"` or `"registered"`; `Total.sites(default=False)` lists the
registered ones), `Total.read_sites(csvfile)` registers those of a CSV file
(columns `state`, `county`, `energy_MWh` and, optionally, `sector`, `name`,
`source` and `replaces_naics` or `replaces_MWh`; or a file in the format of
the `industry` site data), and `Total.remove_sites()` removes registered
sites. `data.attrs["sites"]` records, for each site of the state, its energy,
the energy it replaces, its origin, the factor and the change of the
county's sector energy.

### Effect

Arizona, 2018, industrial (GWh), with the site data. The five sites replace
918.8 GWh of NAICS 212234 inventory energy and add 4,288.7 GWh. The factor is
0.692.

| County | `sites=None` | `sites=True` |
|---|---:|---:|
| Greenlee | 306.4 | 2,391.2 |
| Graham | 162.0 | 221.4 |
| Yavapai | 590.8 | 878.3 |
| Pima | 1,207.6 | 1,303.5 |
| Gila | 789.6 | 972.7 |
| Maricopa | 6,408.3 | 4,432.2 |
| Pinal | 922.4 | 638.0 |
| Mohave | 646.3 | 447.0 |
| State | 11,846.8 | 11,846.8 |

The state's `elec_total_MW` (86,437.1 GWh) does not change either. Mines of
other operators (in Pinal, Gila and Pima) are not in the site data yet; as
they are added, further energy moves out of Maricopa.

### Before a site is added

These rules apply to a row of the site data and to a registered site.

- **Meter boundary.** The energy must be the electricity delivered to the
  site, at the utility meter. Self-generation, and an operator's "indirect
  energy", must be checked against the utility's sales where possible, as
  for Morenci above.
- **Served load.** A utility that serves a site often has other customers
  (Morenci Water & Electric also has residential and commercial ones). Only
  the site's own energy goes in.
- **Sector.** The site goes in the sector that EIA-861 bills it in, or the
  state total of the wrong sector is changed. The site data is industrial
  (agricultural for NAICS 11).
- **Location.** The county is the site's, not its utility's: Safford is in
  Graham, but Morenci Water & Electric's service territory lists only
  Greenlee.
- **What it replaces.** A NAICS code with share 1 replaces all of that code
  in the county. If other plants of the code are in the county, give a
  share (or `replaces` in MWh).

### Limits

- The site data covers few sites and years. `Total` uses only its 2018 rows;
  a site without a 2018 row is not used, and nothing is extrapolated.
- Registered sites last for the Python session and are not cached.
- Only `Total` uses sites. `Industrial`, `Agricultural`, `Commercial`,
  `Estimator`, the `loads.skill` helpers that don't call `Total`, and the
  WECC files in `loads/wecc/` do not, so their county distribution is still
  the inventory's.
- No equipment capacity limit is applied to a site's shape.
- The first `Total` of a state with sites builds `Total(..., sites=False)`
  for every county of the state, to get the state energy of the sector; it
  is kept for the session.
- An `industry` version without `industry.Sites` gives a warning, and
  `sites=True` then uses the registered sites only.

The remaining work (sites in `Estimator` and the WECC files, capacity limits,
more sites) is in [`TODO.md`](../TODO.md).

## Industrial Distributed Generation

DESIGN decision 10d: `dgen` reports small-scale solar for the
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
equals `Total`'s `elec_total_MW` in every hour (Alameda CA, 2018: 11,721.2
GWh with `Datacenter.UNLISTED = False`, of which 2,487.9 GWh is
`public_services`). `Total` also has the listed and unlisted data centers of
2018, which `Estimator` adds after the fit.

## Large Data Centers

DESIGN decision 21: `loads.datacenter.Datacenter` gives the hourly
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
- **Counted once.** Data centers that utilities report as industrial are
  taken out of `Industrial` where they could be found (see *Data Centers in
  Industrial Sales*).
- **Unlisted data centers** are in commercial (see the next section).
- **Shape.** The IT load is flat at the reported power (load factor 1.0); no
  public hourly shape is used. Cooling follows the county's NSRDB weather.
- **Future years.** `Estimator` stops at the last year with NSRDB weather.
  `Datacenter` alone gives the planned load of later years.

## Unlisted Data Centers

DESIGN decision 3d. `datacenters` lists only large sites with public
power data. The others are estimated as one national remainder and added to the
commercial sector of `Total` and `Estimator`. `Commercial` alone doesn't have
them. For a year `y`, in facility energy (IT, overhead and cooling):

    R(y) = N(y) - L(y) - E

| TWh/yr | 2014 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `N`, national | 58 | 68 | 76 | 88 | 105 | 127 | 150 | 176 | 194.7 | 241.2 |
| `L`, listed sites | 0 | 0 | 15.9 | 18.2 | 23.4 | 27.6 | 32.0 | 39.8 | 58.4 | 105.0 |
| `E`, ComStock offices | 28.3 | 28.3 | 28.3 | 28.3 | 28.3 | 28.3 | 28.3 | 28.3 | 28.3 | 28.3 |
| **`R`, remainder** | **29.7** | **39.7** | **31.8** | **41.4** | **53.2** | **71.1** | **89.7** | **107.9** | **107.9** | **107.9** |

- **`N`** is the US data center energy without cryptocurrency from LBNL, *2024
  United States Data Center Energy Usage Report* (LBNL-2001637). The text gives
  2014-2016, 2018 and 2023. 2019-2022 are read from the plot of the same series
  in the *2025 Update* (LBNL-2001758, Figure 2) to about 1 TWh; 2017 is less
  certain. Years before 2014 use 2014.
- **After 2023**, `N` is the 2023 value plus the growth of the listed sites, so
  `R` stays at its 2023 value. As a check, the *2025 Update* has 192 TWh for
  2024 (194.7 here) and about 235 for 2025 (241.2 here). It also lowers 2023 to
  about 168 TWh, which is not used here.
- **`L`** is calculated from the inventory with the COMstock reference weather.
  When a site is added to `datacenters`, `R` falls by its energy. The first use
  of a year takes several seconds, then `L` is read from the cache
  (`loads/0/US/datacenters_{year}_{key}.csv`, with a key of the inventory).
- **`E`** is the server rooms that ComStock has in offices: 38% of large offices
  (4,846 million sf) and 20% of medium offices (4,575 million sf), 2% of the
  floor area, 44 W/sf (ComStock Reference Documentation, NREL/TP-5500-83819),
  8,760 h, and one third more for cooling (an assumption). The density is a
  design value, so `E` is an upper estimate and `R` a lower one.
- **Range of `R`.** Without the cooling, `E` is 21.2 TWh. At half the design
  density, with cooling, it is 14.2 TWh. `R` is then 32 to 46 TWh in 2018 and
  108 to 122 TWh in 2023, before the error of `N` and `L`. The listed sites
  use their reported power at a load factor of 1.0, which can make `L` too high
  and `R` too low.

### CBECS "other" computing

The unmatched floor area (decision 3b) includes the CBECS "other" activity,
which has data centers in it. Of its 70 TWh, 21 is computing (CBECS 2018 Table
E5). That and its part of cooling and ventilation, together 26 TWh, are taken
out of `Commercial.unmatched_energy()`, because `R` supplies them. The activity
also has laboratories, so part of this is not data centers. The net change of
the national commercial load in 2018 is therefore +6 TWh.

### Settings

Both are attributes of `loads.Datacenter`:

- `UNLISTED` (default `True`): `False` leaves the remainder out and puts the
  CBECS computing back, always together. `Total` is then built without its
  cache.
- `FLOORAREA_SHARE` (default 1.0): the fraction of `R` that is spread over the
  counties by commercial floor area (`Floorarea` without apartments). The rest
  is spread by the data center building area in the IM3 Open Source Data Center
  Atlas (PNNL, https://github.com/IMMM-SFA/datacenter-atlas), without the listed
  sites. The atlas (0.8 MB) is downloaded on first use when the fraction is
  less than 1.

For example, to spread half of it by the atlas and review the result use

    from loads import Datacenter
    Datacenter.FLOORAREA_SHARE = 0.5
    Datacenter.table(year=2023,unlisted=True)

Set it before the loads are built. The caches of `Energy` and `aggregate` don't
have the settings in their names, so use `refresh=True` or another cache folder
after a change.

Average load of the unlisted data centers in 2023 (MW):

| `FLOORAREA_SHARE` | Los Angeles CA | Alameda CA | Loudoun VA |
|---|---:|---:|---:|
| 1.0 (default) | 359.6 | 74.4 | 18.4 |
| 0.5 | 204.7 | 49.4 | 1,064.3 |
| 0.0 | 49.8 | 24.4 | 2,110.1 |

### `datacenter_atlas_matches.csv`

The atlas rows that are sites in `datacenters`: `atlas_id`, `type` (`building` or
`campus`) and `data_center` (the name in `datacenters`). They were matched by
operator, name and distance with a rule for each site (2026-12-28). 51 sites have
a row; the maintainer has not checked them yet.
Add rows when `datacenters` gets a new site. The atlas is under the Open Database
License and uses OpenStreetMap data; only its row ids are kept here.

### Effect

- Alameda CA, 2018: 191.8 GWh of unlisted data centers are added and 150.6 GWh
  of CBECS computing is taken out. Commercial goes from 8,445.8 to 8,487.0 GWh
  (without the CBECS division scaling).
- The remainder is 1.9% of the EIA-861 commercial sales in 2018 and 6.4% in 2023.
  The largest state share is 3.4% in 2018 and 12.5% in 2023 (HI).
- Commercial load (with `public_services`) as a share of EIA-861 commercial sales
  in 2018: AZ 88%, CO 89%, ID 74%, NV 86%, OR 73%, UT 77%, WA 73%, WY 33%. CA is
  126%, and was 125% before this change: its sales are net of rooftop solar and
  don't have the wholesale conveyance pumping. The other states were not
  calculated.

### Limits

- Floor area doesn't show where data centers are. Counties with many unlisted
  sites, such as Loudoun VA, are far too low, and others are too high. Lower
  `FLOORAREA_SHARE` for studies of those counties.
- The atlas has no power or opening dates, so its present sites are used for all
  years. A campus without buildings is counted at 0.2 of its land area.
- Unlisted data centers that utilities bill as industrial are still in
  `Industrial` too, and are counted twice.
- An archived `T_*` file from before this change still has the CBECS computing.
  Use `Total(...,refresh=True)`.

## Deprecated Modules

`loads/industry.py` (`Industry`) and `loads/agriculture.py`
(`Agriculture`) are deprecated and kept in place. They issue a
`DeprecationWarning` on construction. Package code uses them only for the
non-electric columns of `Industrial`/`Agricultural` and for the deprecated
`Total.INDUSTRY_LOADSHAPE`/`AGRICULTURE_LOADSHAPE`. They can be removed only
after a non-electric source replaces them; both steps are listed in
[`TODO.md`](../TODO.md).
