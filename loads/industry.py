"""Industrial load data (deprecated)

**Deprecated:** use `loads.industrial.Industrial`, which takes its electric load from
the `industry` package (https://www.eudoxys.com/industry), scaled to EIA-861
industrial sales and shaped by NAICS code (DESIGN decision 4b, issue #82).
This module is kept in place as a legacy module: constructing
`Industry` issues a `DeprecationWarning`, and `loads.industrial.Industrial` still reads its
non-electric energy (DESIGN decision 4c).

Collects industrial load data at state/county level. Data is based on [NREL US
County-Level Industrial Energy Use](https://data.nrel.gov/submissions/97),
which describes 2014 energy use.

Industrial non-electric total load and electric net load are converted from
total annual energy use to average MWh/h assuming a flat load. If you wish to
impose a load shape, use the `loadshape` argument of the
`loads.industry.Industry` constructor. 

All industries in each county are aggregated, except agriculture, forestry,
fishing and hunting (NAICS 11, see `Industry.EXCLUDE_NAICS`), which
`loads.agriculture.Agriculture` reports, so that `loads.total.Total` counts it
once.

The data frame also contains the columns `elec_cooling_MW`,
`elec_heating_MW`, `elec_dg_MW`, `nonelec_cooling_MW`, and
`nonelec_heating_MW`, which are always zero (see Caveats). These columns are
omitted from the example outputs below.

Examples
--------

Get the industrial load data for all US counties using the command

    from loads.industry import Industry
    print(Industry())

which outputs the following

                          nonelec_total_MW  elec_net_MW  elec_baseload_MW  elec_total_MW  nonelec_baseload_MW
    state county                                                                                             
    AK    Aleutians East         41.336819    15.518773         15.518773      15.518773            41.336819
          Aleutians West         42.319171    16.922788         16.922788      16.922788            42.319171
          Anchorage             165.521716    38.824554         38.824554      38.824554           165.521716
          Bethel                 15.566359     7.720212          7.720212       7.720212            15.566359
          Bristol Bay             0.226564     0.044128          0.044128       0.044128             0.226564
    ...                                ...          ...               ...            ...                  ...
    WY    Sweetwater           2697.327664    84.300090         84.300090      84.300090          2697.327664
          Teton                  18.007022     2.287564          2.287564       2.287564            18.007022
          Uinta                 234.985325    10.562660         10.562660      10.562660           234.985325
          Washakie               62.965304     6.592149          6.592149       6.592149            62.965304
          Weston                111.302053    15.328077         15.328077      15.328077           111.302053

Get the industrial load data for all California counties using the command

    print(Industry("CA"))

which outputs the following

                     nonelec_total_MW  elec_net_MW  elec_baseload_MW  elec_total_MW  nonelec_baseload_MW
    county                                                                                              
    Alameda                478.038684   220.167857        220.167857     220.167857           478.038684
    Alpine                   0.036415     0.012809          0.012809       0.012809             0.036415
    .
    .
    .
    Ventura                595.503367   216.603949        216.603949     216.603949           595.503367
    Yolo                   234.586580    38.479774         38.479774      38.479774           234.586580
    Yuba                    6.694403     1.819940          1.819940       1.819940             6.694403

Get the industrial load data for Alameda County in California using the command

    print(Industry("CA","Alameda"))

which outputs the following

                                 CA
                            Alameda
    nonelec_total_MW     478.038684
    elec_net_MW          220.167857
    elec_baseload_MW     220.167857
    elec_total_MW        220.167857
    nonelec_baseload_MW  478.038684

Generate a load shape for Alameda County CA from a Pandas data frame using the command

    print(Industry("CA","Alameda",
        loadshape=pd.DataFrame(
            data=[0.1, 0.2, 0.3, 0.2],
            index=pd.date_range(
                start="2018-01-01 00:00:00+0000",
                end="2018-01-01 03:00:00+0000",
                freq="1h"
                ))))

which outputs the following

                               elec_baseload_MW  elec_net_MW  elec_total_MW  nonelec_baseload_MW  nonelec_total_MW
    2018-01-01 00:00:00+00:00         22.016786    22.016786      22.016786            47.803868         47.803868
    2018-01-01 01:00:00+00:00         44.033571    44.033571      44.033571            95.607737         95.607737
    2018-01-01 02:00:00+00:00         66.050357    66.050357      66.050357           143.411605        143.411605
    2018-01-01 03:00:00+00:00         44.033571    44.033571      44.033571            95.607737         95.607737

Generate a load shape for Alameda County CA from a dict using the command

    print(Industry("CA","Alameda",
        loadshape={
            "shape": [0.1,0.2,0.3,0.2],
            "start": "2020-08-01 00:00:00+0000",
            "end": "2020-08-02 00:00:00+0000",
            "freq": "1h",
        }))

which output the following

                               elec_baseload_MW  elec_net_MW  elec_total_MW  nonelec_baseload_MW  nonelec_total_MW
    2020-08-01 00:00:00+00:00         22.016786    22.016786      22.016786            47.803868         47.803868
    2020-08-01 01:00:00+00:00         44.033571    44.033571      44.033571            95.607737         95.607737
    2020-08-01 02:00:00+00:00         66.050357    66.050357      66.050357           143.411605        143.411605
    .
    .
    .
    2020-08-01 22:00:00+00:00         66.050357    66.050357      66.050357           143.411605        143.411605
    2020-08-01 23:00:00+00:00         44.033571    44.033571      44.033571            95.607737         95.607737
    2020-08-02 00:00:00+00:00         22.016786    22.016786      22.016786            47.803868         47.803868

Caveats
-------

  - Any industry for which a county FIPS code in the NREL data does not match
    a valid county FIPS code is matched to the previous county FIPS code,
    e.g., `2270` is aggregated with `2265` and not `2275`.

  - A county that has no industrial data in the NREL source has zero
    industrial load.

  - The NREL source allocates national energy use to counties in proportion
    to establishment counts by NAICS code and employment class. A county with
    one very large plant (e.g., the Morenci copper mine in Greenlee AZ) can
    therefore be underestimated by an order of magnitude.

  - Many industries have cooling and heating loads that are weather sensitive.
    However there is no data available to enable computing this sensitivity.
    Consequently the `(non)elec_heating_MW` and `(non)elec_cooling_MW` data
    is zero.

  - Some industries have distributed generation. However there is no data
    available to enable computing this power. Consequenty the `elec_dg_MW`
    data is zero and the `elec_total_MW` and `elec_net_MW` are equal.
"""

import os
import logging
import warnings

import numpy as np
import pandas as pd

from fips import Counties
from cache import Cache

_logger = logging.getLogger(__file__)

CACHE = None
"""Global cache of industrial load data"""

class Industry(pd.DataFrame):
    """Deprecated: use `loads.industrial.Industrial`. Industrial loads data"""

    # pylint: disable=invalid-name
    CACHEDIR = None
    """Cache folder path (`None` is package source folder)"""

    SOURCE = "https://data.nlr.gov/system/files/97/County_industry_energy_use.gz"
    """Source of industry energy use data"""

    EXCLUDE_NAICS = ("11",)
    """NAICS code prefixes left out of industry because `loads.agriculture.Agriculture`
    reports them (NAICS 11 is agriculture, forestry, fishing and hunting)"""

    COLUMNS = {
        "fips_matching":None,
        "Coal": "nonelec_total_MW",
        "Coke_and_breeze": "nonelec_total_MW",
        "Diesel": "nonelec_total_MW",
        "LPG_NGL": "nonelec_total_MW",
        "Natural_gas": "nonelec_total_MW",
        "Net_electricity": "elec_net_MW",
        "Other": "nonelec_total_MW",
        "Residual_fuel_oil": "nonelec_total_MW",
    }
    """Mapping of source data columns to `Industry` columns"""

    def __init__(self,
        state:str=None,
        county:str=None,
        loadshape:pd.DataFrame|dict|None=None,
        refresh:bool=False,
        ):
        """Construct an industrial load data frame

        Arguments
        ---------

          - `state`: state (default all states)

          - `county`: county (default all counties)

          - `loadshape`: load shape to roll out county load

          - `refresh`: refresh cache data

        Description
        -----------

        By default the Industry loads data frame contains the annual total
        non-electric and net electric energy consumed by industry in US counties,
        rescaled to an average hourly power in MW.

        The load can be shaped for a single county using the `loadshape`
        parameter, which multiplies the average hourly power. Loadshapes can be
        a Pandas data frame or a dict. If a data frame is used it must have only
        1 column named `0` for the scaling of the load data and the index must
        be a Pandas date/time index.  If a dict is used, the following must be
        included

          - `shape`: the load scaling vector, which may be shorter than the
            date/time index implied by the start/end/freq values given, in
            which case the shape is repeated and/or truncated to fit the
            date/time index.

          - `start`: the start date/time of the date/time index

          - `end`: the end date/time of the date/time index (inclusive)

          - `freq`: the interval of the date/time index, e.g., (`"1h"`)

        Caveats
        -------

          - The load shape must average 1.0 over a year for the total annual
            energy use to match the original industry energy use data, e.g.,
            a flat load shape is all ones.

          - The `loadshape` argument is ignored unless both `state` and
            `county` are specified.
        """

        warnings.warn("loads.industry.Industry is deprecated; use loads.industrial.Industrial",
            DeprecationWarning,stacklevel=2)

        # set cache location
        if self.CACHEDIR :
            Cache.CACHEDIR = self.CACHEDIR

        # load data
        global CACHE
        if CACHE is None:
            cache = Cache(package="loads",version=0,path=["industry.csv.gz"])
            if not refresh and cache.download():
                try:
                    data = pd.read_csv(cache.pathname,low_memory=False)
                    _logger.debug(f"{cache=} ok")
                except Exception as err:
                    data = None
                    cache.delete()
                    _logger.debug(f"{cache=} {err}")
            else:
                data = None
                _logger.debug(f"{cache=} (re)generation required")

            if data is None:
                try:
                    data = pd.read_csv(self.SOURCE,
                        low_memory=False).sort_values("fips_matching")
                    _logger.debug(f"download of '{self.SOURCE}' ok")
                    data.to_csv(cache.pathname,index=False,header=True,compression="gzip"
                        if cache.pathname.endswith(".gz") else None)
                except Exception as err:
                    _logger.error(f"url={self.SOURCE}, {err=}")
                    raise

            # leave out the industries reported by Agriculture, so that the
            # NAICS 11 energy is counted once in Total (see issue #74)
            data = data[~data["naics"].astype(str).str.startswith(self.EXCLUDE_NAICS)]

            # remove unwanted columns, aggregate, and convert from TBTU/y to MWh/h
            data = data\
                .drop([x for x in data.columns if x not in self.COLUMNS],axis=1) \
                .groupby(["fips_matching"]) \
                .sum() \
                * 1e12 \
                * 0.2931 \
                / 1e6 \
                / 365.2425 \
                / 24
                # convert from TBTU/y -> BTU/y -> Wh/y -> MWh/y -> MWh/d -> MWh/h

            # collect columns
            for column,group in [(x,y) for x,y in self.COLUMNS.items() if not y is None]:
                if not group in data.columns:
                    data[group] = 0.0
                data[group] += data[column]
                data.drop(column,inplace=True,axis=1)
            data.reset_index(inplace=True)

            # merge state/county data
            counties = Counties()
            data.fips_matching = [f"{x:05d}" for x in data.fips_matching]
            data = pd.merge(
                left=counties[["FIPS","ST","COUNTY"]],
                right=data,
                left_on="FIPS",
                right_on="fips_matching",
                how="outer",
                )\
                .drop({"FIPS","fips_matching"},axis=1)\
                .rename({"ST":"state","COUNTY":"county"},axis=1)
            # fold unmatched NREL FIPS into the previous county, but don't
            # copy the previous county's load into counties missing from the
            # NREL data (see issue #44)
            data[["state","county"]] = data[["state","county"]].ffill()
            data = data.fillna(0.0)\
                .groupby(["state","county"])\
                .sum()
            CACHE = data.copy()
        else:
            data = CACHE.copy()

        # return all states/counties
        if state is None and county is None:
            data["elec_baseload_MW"] = data["elec_net_MW"]
            data["elec_total_MW"] = data["elec_net_MW"]
            data["nonelec_baseload_MW"] = data["nonelec_total_MW"]
            data["elec_cooling_MW"] = 0.0
            data["elec_heating_MW"] = 0.0
            data["elec_dg_MW"] = 0.0
            data["nonelec_cooling_MW"] = 0.0
            data["nonelec_heating_MW"] = 0.0
            super().__init__(data)

        # return requested state
        elif county is None:
            data["elec_baseload_MW"] = data["elec_net_MW"]
            data["elec_total_MW"] = data["elec_net_MW"]
            data["nonelec_baseload_MW"] = data["nonelec_total_MW"]
            data["elec_cooling_MW"] = 0.0
            data["elec_heating_MW"] = 0.0
            data["elec_dg_MW"] = 0.0
            data["nonelec_cooling_MW"] = 0.0
            data["nonelec_heating_MW"] = 0.0
            super().__init__(data.loc[state,:])

        # return requested county raw data
        elif loadshape is None:
            data["elec_baseload_MW"] = data["elec_net_MW"]
            data["elec_total_MW"] = data["elec_net_MW"]
            data["nonelec_baseload_MW"] = data["nonelec_total_MW"]
            data["elec_cooling_MW"] = 0.0
            data["elec_heating_MW"] = 0.0
            data["elec_dg_MW"] = 0.0
            data["nonelec_cooling_MW"] = 0.0
            data["nonelec_heating_MW"] = 0.0
            super().__init__(data.loc[state,county])

        # return rollout of county load
        elif isinstance(loadshape,pd.DataFrame):
            nonelec_total_MW,elec_net_MW = data.loc[state,county].values.tolist()
            assert len(loadshape.columns) == 1, "loadshape must have only one column"
            super().__init__(pd.DataFrame(
                data={
                "elec_baseload_MW":loadshape[0]*elec_net_MW,
                "elec_net_MW":loadshape[0]*elec_net_MW,
                "elec_total_MW":loadshape[0]*elec_net_MW,
                "nonelec_baseload_MW":loadshape[0]*nonelec_total_MW,
                "nonelec_total_MW":loadshape[0]*nonelec_total_MW,
                "elec_heating_MW":loadshape[0]*0.0,
                "elec_cooling_MW":loadshape[0]*0.0,
                "elec_dg_MW":loadshape[0]*0.0,
                "nonelec_heating_MW":loadshape[0]*0.0,
                "nonelec_cooling_MW":loadshape[0]*0.0,
                },
                index=loadshape.index,
                ))
        elif isinstance(loadshape,dict):
            assert "shape" in loadshape, "'shape' required in loadshape"
            assert "start" in loadshape, "'start' required in loadshape"
            assert "end" in loadshape, "'end' required in loadshape"
            assert "freq" in loadshape, "'freq' required in loadshape"
            dt_index = pd.date_range(
                start=loadshape["start"],
                end=loadshape["end"],
                freq=loadshape["freq"],
                )
            n,m = len(dt_index), len(loadshape["shape"])
            shape = np.array(loadshape["shape"] * int( n / m ) + loadshape["shape"][:n%m])
            nonelec_total_MW,elec_net_MW = data.loc[state,county].values.tolist()
            super().__init__(pd.DataFrame(
                data={
                "elec_baseload_MW":shape*elec_net_MW,
                "elec_net_MW":shape*elec_net_MW,
                "elec_total_MW":shape*elec_net_MW,
                "nonelec_baseload_MW":shape*nonelec_total_MW,
                "nonelec_total_MW":shape*nonelec_total_MW,
                "elec_heating_MW":shape*0.0,
                "elec_cooling_MW":shape*0.0,
                "elec_dg_MW":shape*0.0,
                "nonelec_heating_MW":shape*0.0,
                "nonelec_cooling_MW":shape*0.0,
                },
                index=dt_index,
                ))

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

    counties = Counties(use_index="RO").loc["WECC"].set_index(["ST","COUNTY"]).sort_index()
    for state,county in counties.index.values:
        try:
            Industry(state,county,refresh=refresh)
            refresh = False # no need to download again
            _logger.debug(f"{county} {state} ok")
        except Exception as err:
            (_logger.exception if debug else _logger.error)(f"{county} {state}: {err}")
