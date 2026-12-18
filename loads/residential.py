"""Residential building load model

The residential load data frame collects and consolidates `RESstock` data. Housing units are
obtained from `Units` data to scale loads for the specified year.

Data Flow
---------

The data flow from RESstock to the `Residential` data frame is shown in Figure 1.

```mermaid
flowchart LR

    subgraph Residential
        subgraph relec[elec]
            e_baseload[baseload]
            e_cooling[cooling]
            e_heating[heating]
            e_dg[dg]
            e_total[total]
            e_net[net]
        end
        subgraph rnonelec[nonelec]
            ne_baseload[baseload] --> ne_total[total]
            ne_heating[heating] --> ne_total
        end
    end
    subgraph RESstock
        subgraph elec
            others --> e_baseload

            elec_cooling[cooling] --> e_cooling
            elec_coolingfan[coolingfan] --> e_cooling
            elec_cooling_pump[coolingpump] --> e_cooling

            elec_heating[heating] --> e_heating
            elec_heatingfan[heatingfan] --> e_heating
            elec_heatingsupplement[heatingsupplement] --> e_heating
            elec_heatingpump[heatingpump] --> e_heating

            pv -->|dgen=False| e_dg

            e_baseload --> e_total
            e_cooling --> e_total
            e_heating --> e_total
            e_dg --> e_net
            e_total --> e_net

        end
        subgraph nonelec
            n_others[others] --> ne_baseload

            oilheating --> ne_heating
            gasheating --> ne_heating
            gasfireplace --> ne_heating
            lngheating --> ne_heating
            woodheating --> ne_heating
        end
    end
    DGEN[("dgen<br/>EIA-861M residential<br/>small-scale PV")] -->|dgen=True| e_dg
```
Figure 1: RESstock to Residential data frame data flow (by default the
RESstock PV is replaced by the `dgen` residential DG, see issue #76)

In addition, the loads are scaled by the number of housing units as shown in
Figure 2. Each building type's per-unit load (W/unit) is weighted by its share
of the RESstock housing units and multiplied by the county's Census housing
units (`loads.units.Units` for 2018, which uses the earliest available
estimate, i.e., 2020).

```mermaid
flowchart LR

    subgraph Unscaled
        subgraph u_nonelec[nonelec]
            un_baseload[baseload]
            un_heating[heating]
            un_total[total]
        end
        subgraph u_elec[elec]
            ue_baseload[baseload]
            ue_cooling[cooling]
            ue_heating[heating]
            ue_dg[dg]
            ue_total[total]
            ue_net[net]
        end
    end

    Unscaled --> Units --> Scaled

    subgraph Scaled
        subgraph s_nonelec[nonelec]
            sn_baseload[baseload]
            sn_heating[heating]
            sn_total[total]
        end
        subgraph s_elec[elec]
            se_baseload[baseload]
            se_cooling[cooling]
            se_heating[heating]
            se_dg[dg]
            se_total[total]
            se_net[net]
        end
    end
```
Figure 2: Residential load scaling

Examples
--------

The residential load data for Alameda County CA is obtained using the command

    from loads import Residential
    print(Residential(state="CA",county="Alameda"))

which outputs the following

                               elec_baseload_MW  ...  nonelec_total_MW
    timestamp                                    ...
    2018-01-01 00:00:00+00:00          441.3577  ...          481.0362
    2018-01-01 01:00:00+00:00          514.3441  ...          582.6943
    2018-01-01 02:00:00+00:00          557.0207  ...          672.8539
    2018-01-01 03:00:00+00:00          543.5846  ...          777.9780
    2018-01-01 04:00:00+00:00          523.7445  ...          874.2152
    ...                                     ...  ...               ...
    2018-12-31 19:00:00+00:00          393.1549  ...          693.8243
    2018-12-31 20:00:00+00:00          393.8137  ...          590.2744
    2018-12-31 21:00:00+00:00          372.5781  ...          489.3604
    2018-12-31 22:00:00+00:00          359.3770  ...          415.0970
    2018-12-31 23:00:00+00:00          381.2073  ...          393.9751

    [8760 rows x 10 columns]

The 2018 electric energy (GWh) of the default frame and of the frame with
the ResStock PV (`dgen=False`) is

    columns          dgen=True  dgen=False
    elec_total_MW       3552.7      3552.7
    elec_dg_MW          -329.9      -172.9
    elec_net_MW         3222.8      3379.8
"""

import logging

import pandas as pd

from fips import States, Counties
from loads.units import Units
from loads.resstock import RESstock
from loads._sector_dg import replace_dg
from cache import Cache

_logger = logging.getLogger(__file__)

class Residential(pd.DataFrame):
    """Residential building data frame class

    The `Residential` class is a data frame that contains the collected
    building loads for each residential building types, aggregated by load
    category, i.e., `baseload`,`cooling`, `heating`, and `total` for both
    electric and non-electric loads, plus `elec_dg_MW` and `elec_net_MW`.
    Values are delivered in MW.

    By default (`dgen=True`), `elec_dg_MW` is the county's residential
    small-scale solar from the `dgen` package (EIA-861M, $\\leq 0$) in
    place of the RESstock PV (issue #76). With `dgen=False` it keeps the
    sign of the RESstock PV data. In both cases `elec_net_MW` is
    `elec_total_MW` less the magnitude of `elec_dg_MW`.
    """
    COLLECT = {
            "elec_baseload": [
                "elec_bathfan",
                "elec_ceilingfan",
                "elec_dryer",
                "elec_washer",
                "elec_cooking",
                "elec_dishwasher",
                "elec_holidaylight",
                "elec_extlighting",
                "elec_extrarefrigerator",
                "elec_freezer",
                "elec_garagelighting",
                "elec_hottubheater",
                "elec_hottubpump",
                "elec_housefan",
                "elec_interiorlighting",
                "elec_plugs",
                "elec_poolheater",
                "elec_poolpump",
                "elec_rangefan",
                "elec_recircpump",
                "elec_refrigerator",
                "elec_vehicle",
                "elec_watersystems",
                "elec_wellpump",
                ],
            "elec_cooling": [
                "elec_cooling",
                "elec_coolingfan",
                "elec_coolingpump",
                ],
            "elec_heating": [
                "elec_heating",
                "elec_heatingfan",
                "elec_heatingsupplement",
                "elec_heatingpump",
                ],
            "elec_dg":[
                "elec_pv",
                ],
            "elec_total": [
                "elec_total",
                ],
            "nonelec_baseload": [
                "gas_cooking",
                "gas_dryer",
                "gas_grill",
                "gas_hottubheater",
                "gas_lighting",
                "gas_poolheater",
                "gas_watersystems",
                "lng_dryer",
                "lng_range",
                "lng_watersystems",
                "oil_watersystems",
                ],
            "nonelec_cooling": [
                ],
            "nonelec_heating": [
                "gas_fireplace",
                "gas_heating",
                "lng_heating",
                "oil_heating",
                "wood_heating",
                ],
            "nonelec_dg": [
                ],
            "nonelec_total": [
                "gas_total",
                "lng_total",
                "oil_total",
                "wood_total",
                ],
            }
    """Mapping of `RESstock` columns to `Residential` columns"""

    # pylint: disable=invalid-name
    CACHEDIR = None
    """Cache folder"""

    DGEN = True
    """Default of the `dgen` argument"""

    def __init__(self,
        # pylint: disable=too-many-arguments,too-many-positional-arguments
        state:str,
        county:str,
        *,
        collect=None,
        dgen:bool=None,
        refresh:bool=False,
        ):
        """Construct building types data frame

        Arguments
        ---------

          - `state`: specify the state abbreviation (required)

          - `county`: specify the county name (required)

          - `collect`: specify how RESstock columns are collected (default
            is `COLLECT`)

          - `dgen`: replace the RESstock PV in `elec_dg_MW` with the
            county's 2018 residential DG from the `dgen` package (default
            is `DGEN`, i.e., `True`)

          - `refresh`: force regeneration of the cached data

        Description
        -----------

        This class compiles the building type data for a county by collecting
        RESstock columns, scaling by the number of housing units, and finally
        computing the electric and non-electric total and net loads in MW.

        The result is cached as `R.csv.gz`. When the file is not in the local
        cache, it is downloaded from the `cache` package archive (the
        Eudoxys WECC data archive, https://github.com/eudoxys/wecc) if the
        archive has it, and is only built from RESstock data if it does not
        (or if the download fails, e.g., offline).

        RESstock `elec_total` is gross of on-site PV, and RESstock models its
        own PV adoption, which does not match the small-scale solar EIA
        reports. EIA-861 retail sales are net of that generation. When
        `dgen` is `True`, `elec_dg_MW` is replaced, after the cache is read,
        by `dgen.DG(state,county,2018)["elec_dg_residential_MW"]`: the
        state's monthly EIA-861M residential small-scale PV generation
        allocated to the county and shaped hourly by PVWatts with the
        county's NSRDB weather (see https://www.eudoxys.com/dgen). The
        other columns are not changed, so `elec_total_MW` stays gross and
        `elec_net_MW` is comparable with EIA residential retail sales.

        Caveats
        -------

          - The result is cached regardless of `collect`, so a cached result
            is returned for a custom `collect` unless `refresh=True` is
            given.

          - `refresh=True` always rebuilds the result from RESstock data and
            never downloads it from the archive.

          - The archive holds only the latest version of each file, so an
            archived file is assumed to match this cache version.

          - The cache (`R.csv.gz`) holds the RESstock PV; the `dgen` DG
            is applied after the cache is read and is cached by `dgen`
            (`dgen/2/ST/COUNTY/DG_2018.csv.gz`). `refresh=True` does not
            refresh the `dgen` cache.

          - With `dgen=True`, a county whose 2018 weather is not in the
            Eudoxys data archive needs NSRDB credentials (see
            https://www.eudoxys.com/weather).
        """

        # pylint: disable=too-many-locals
        assert state in States()["ST"].values, f"{state=} is not valid"
        assert county in Counties().set_index(["ST","COUNTY"]).loc[state].index, \
            f"{state=} {county=} is not valid"

        if self.CACHEDIR:
            Cache.CACHEDIR = self.CACHEDIR
        cache = Cache(package="loads",version=1,path=[state,county,"R.csv.gz"])

        # load data from cache, downloading it from the cache archive (the
        # eudoxys/wecc repository) if it is not in the local cache yet
        if not refresh and cache.download():

            if cache.archive:
                _logger.debug(f"{cache=} downloaded from {cache.archive}")
            try:
                data = pd.read_csv(cache.pathname,index_col=[0],parse_dates=[0])
                _logger.debug(f"{cache=} ok")
            except Exception as err:
                data = None
                cache.delete()
                _logger.debug(f"{cache=} {err}")

        else:
            data = None
            _logger.debug(f"{cache=} (re)generation required")

        # no data in cache or cache needs to be refreshed
        if data is None:

            if collect is None:
                collect = self.COLLECT

            units = {}
            total_units = 0.0
            data = {}

            # collect building type data
            for btype in RESstock.BUILDING_TYPES:
                bdata = RESstock(
                    state=state,
                    county=county,
                    building_type=btype,
                    )
                units[btype] = bdata["units"].max()
                total_units += units[btype]
                for aggr,columns in collect.items():
                    data[f"{btype}_{aggr}_MW"] = bdata[columns].sum(axis=1) / 1e6
            data = pd.DataFrame(data)

            # prepare consolidation columns
            for ctype in collect.keys():
                data[f"{ctype}_MW"] = 0.0

            # scale by number of residential units and calculate fractional loads
            actual_units = Units(state=state,county=county,year=2018)

            for btype in RESstock.BUILDING_TYPES:

                # collect building type data
                for ctype in {x.split("_",1)[0] for x in collect.keys()}:
                    for kwname in [x for x in data.columns if x.startswith(f"{btype}_{ctype}_")]:
                        data[kwname] *= units[btype] / total_units * actual_units

                # consolidate building type data
                for ctype in collect.keys():
                    data[f"{ctype}_MW"] += data[f"{btype}_{ctype}_MW"]
                    data.drop(f"{btype}_{ctype}_MW",axis=1,inplace=True)

            # update totals
            data["elec_total_MW"] = sum(data[f"elec_{x}_MW"] for x in ["baseload","cooling","heating"])
            if "elec_dg_MW" in data.columns:
                data["elec_net_MW"] = data["elec_total_MW"] - data["elec_dg_MW"].abs() # ignore the DG sign from Resstock
            else:
                data["elec_dg_MW"] = 0.0
                data["elec_net_MW"] = data["elec_total_MW"]
            data["nonelec_total_MW"] = sum(data[f"nonelec_{x}_MW"] for x in ["baseload","cooling","heating"])
            data.drop("nonelec_dg_MW",axis=1,inplace=True)

            # move year-end data to beginning
            data.index = pd.DatetimeIndex([str(x).replace("2019","2018") for x in data.index])
            data.index.name = "timestamp"
            data.sort_index(inplace=True)
            data = data.round(4)
            data.to_csv(cache.pathname,index=True,header=True)

        # replace the RESstock PV with the EIA-based DG (issue #76)
        if dgen is None:
            dgen = self.DGEN
        if dgen:
            data = replace_dg(data,state,county,"residential")

        super().__init__(data[sorted(data.columns)])

    @classmethod
    def makeargs(cls,**kwargs):
        """@private Return dict of accepted kwargs by this class constructor"""
        return {x:y for x,y in kwargs.items()
            if x in cls.__init__.__annotations__}

if __name__ == "__main__":
    """Main script

    The main script refreshes the cache with debugging enabled.
    """
    import sys
    refresh = "--refresh" in sys.argv
    debug = "--debug" in sys.argv
    logging.basicConfig(level=logging.DEBUG if debug else logging.INFO)

    from fips.counties import Counties

    for state,county in Counties(use_index=["RO","ST","COUNTY"]).loc["WECC"].index.values:
        try:
            Residential(state,county,refresh=refresh)
            _logger.info(f"{state} {county} ok")
        except Exception as err:
            (_logger.exception if debug else _logger.error)(f"{state} {county} {err}")
