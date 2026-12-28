"""Industrial load data

`Industrial` returns the hourly industrial load of a county for a year from
the [`industry`](https://www.eudoxys.com/industry) package: the county's
electricity by NAICS code (`industry.Inventory`, the [NREL US County-Level
Industrial Energy Use](https://data.nrel.gov/submissions/97) inventory scaled
so that each state's total equals the year's EIA-861 industrial retail
sales less the water, wastewater and data center energy reported as
industrial, see below), shaped hour by hour with the NAICS load shapes of `industry.LoadShape`
(Census QPC operating schedules for manufacturing, continuous operation
otherwise). NAICS 11 (agriculture, forestry, fishing and hunting) is left
out; `loads.agricultural.Agricultural` reports it, so `loads.total.Total`
counts it once (DESIGN decision 4b). It replaces the deprecated
`loads.industry.Industry`.

`elec_dg_MW` is the county's share of the `dgen` industrial small-scale solar
(EIA-861M), split between `Industrial` and `Agricultural` by their annual
electricity (issue #82, DESIGN decision 10d), unless `dgen=False`.

Example
-------

Get the 2018 industrial load of Alameda County CA:

    from loads.industrial import Industrial
    data = Industrial("CA","Alameda")
    print(data.loc["2018-07-02 19:00":"2018-07-02 21:00",
        ["elec_total_MW","elec_dg_MW","elec_net_MW"]])

which outputs (noon to 2 pm PDT on a Monday)

                               elec_total_MW  elec_dg_MW  elec_net_MW
    timestamp
    2018-07-02 19:00:00+00:00       233.5651    -33.6234     199.9417
    2018-07-02 20:00:00+00:00       233.5651    -33.9767     199.5884
    2018-07-02 21:00:00+00:00       233.5462    -32.4378     201.1084

Get its 2018 electric energy (GWh):

    print((data[["elec_total_MW","elec_dg_MW","elec_net_MW"]].sum()/1000).round(1))

which outputs

    elec_total_MW    1348.7
    elec_dg_MW        -87.1
    elec_net_MW      1261.5
    dtype: float64

The `dgen` industrial DG of Alameda County in 2018 is 88.5 GWh; the other
1.4 GWh is in `loads.agricultural.Agricultural` (issue #82).

Get the 2018 average load (MW) of every California county (the CLI prints
this table for `loads print -S=CA -D=industrial`):

    print(Industrial.table("CA").head(3).round(3))

which outputs

             elec_baseload_MW  elec_total_MW  nonelec_baseload_MW  nonelec_total_MW
    county
    Alameda           153.957        153.957              478.039           478.039
    Alpine              0.009          0.009                0.036             0.036
    Amador             10.998         10.998               53.321            53.321

`Industrial.table()` without a state gives every county of every state,
indexed by `state` and `county`. The table has no DG.

Caveats
-------

  - The inventory's base year is 2014 and its county and NAICS mix is not
    updated; only state totals follow EIA-861 (see `industry.Inventory`).

  - Every NAICS code of the inventory other than NAICS 11 is included,
    including codes that the `industry` catalog leaves out (e.g.,
    construction), so that the state total of `Industrial` and
    `Agricultural` is the EIA-861 industrial retail sales of the year less
    the deductions below.

  - Loads do not respond to weather: cooling and heating are zero.

  - Manufacturing shapes are the QPC schedules of `industry.LoadShape`,
    built in local standard time and rotated onto the UTC hours of the year
    (the first local hours of the next year fall at the start of the year).

  - The non-electric columns are the 2014 NREL non-electric energy of the
    deprecated `loads.industry.Industry` (not scaled), shaped like the
    electric load (DESIGN decision 4c).

  - With `dgen=True`, `elec_net_MW` may be negative around midday where the
    county's industrial DG is large compared with its load; it is reported,
    not clipped. The `dgen` `other` DG (EIA small-scale solar reported in no
    sector) is not in any sector frame; it is only in the all-sector
    `elec_dg_MW` of `loads.DG` (`dgen.DG.merge`).

  - Water and wastewater utilities (NAICS 2213) are commercial by EIA's
    sector definitions and are not in the inventory; `public_services`
    supplies them and `loads.total.Total` folds them into the commercial
    sector. Utilities report some water and wastewater accounts as
    industrial in EIA-861 retail sales, by rate class, and the state scaling
    would spread that share over the industrial NAICS codes, so it would be
    counted twice in `Total`. To avoid this, `WATER_SHARE` (default 0.5, an
    assumption) times the state's `public_services` water supply and
    wastewater energy is taken out of its EIA industrial sales before the
    scaling (DESIGN decision 4d). The error of an assumed share falls on
    `Industrial` and `Agricultural`, the larger loads, and not on
    `public_services`; at most it is half the state's water energy, which is
    about 3% of the median state's industrial sales (9.5% in CA). See
    `loads/README.md`.

  - Some utilities also report data centers as industrial. The inventory
    has none, and `loads.datacenter.Datacenter` supplies them, so the data
    centers found in the EIA-861 industrial sales of six utilities (OK, OR,
    SC, VA, WY; 5.2 TWh in 2018) are taken out of their states' sales before
    the scaling (issue #92, DESIGN decision 4e). Other utilities may have
    some, so the deduction is a lower limit. `DATACENTERS=False` leaves them
    in. See `loads/README.md`.

References
----------

  - https://www.eudoxys.com/industry

  - https://data.nrel.gov/submissions/97
"""

import logging

import pandas as pd

from fips import States
from cache import Cache
from loads._industry_load import county_load, county_table, COLUMNS
from loads._sector_dg import replace_dg

_logger = logging.getLogger(__file__)

class Industrial(pd.DataFrame):
    """Hourly industrial load of a county (without NAICS 11)

    Columns
    -------

      - `elec_baseload_MW`, `elec_total_MW`: hourly electric load (MW)

      - `elec_dg_MW`: share of the `dgen` industrial DG ($\\leq 0$), or 0
        with `dgen=False`

      - `elec_net_MW`: `elec_total_MW - |elec_dg_MW|`

      - `nonelec_baseload_MW`, `nonelec_total_MW`: hourly non-electric load
        (MW)

      - `elec_cooling_MW`, `elec_heating_MW`, `nonelec_cooling_MW`,
        `nonelec_heating_MW`: always 0
    """

    CACHEDIR = None
    """Cache folder path (`None` is the `cache` package default)"""

    AGRICULTURAL = False
    """@private Whether the sector holds the NAICS 11 codes"""

    CODE = "I"
    """@private Cache file code"""

    DGEN = True
    """Default of the `dgen` argument"""

    YEAR = 2018
    """Default year"""

    WATER_SHARE = None
    """Share of the `public_services` water supply and wastewater energy that
    utilities report as industrial in EIA-861, taken out of each state's EIA
    industrial sales before the inventory is scaled (DESIGN decision 4d): a
    float for every state, a `{state: share}` dict (other states get the
    default), or `None` for the default
    `loads._industry_load.DEFAULT_WATER_SHARE` (0.5, an assumption). With any
    setting other than `None` the hourly load is not cached."""

    DATACENTERS = True
    """Take the data centers that utilities report as industrial in EIA-861
    out of each state's EIA industrial sales before the inventory is scaled
    (DESIGN decision 4e). With `False` they are left in, spread over the
    industrial and agricultural codes, and the hourly load is not cached."""

    def __init__(self,
        state:str,
        county:str,
        *,
        year:int=None,
        dgen:bool=None,
        refresh:bool=False,
        ):
        """Construct the hourly load of a county

        Arguments
        ---------

          - `state`: state abbreviation

          - `county`: county name

          - `year`: calendar year of the inventory scaling and of the hourly
            index (default `YEAR`, i.e., 2018)

          - `dgen`: put the county's share of the `dgen` industrial DG in
            `elec_dg_MW` (default `DGEN`, i.e., `True`)

          - `refresh`: rebuild the cached load (and download the `industry`
            sources again)

        Returns
        -------

        Hourly rows for `year` (UTC, hour-beginning, index `timestamp`) with
        the columns listed in the class documentation.

        Description
        -----------

        The load without DG is cached in `loads/3/ST/COUNTY/{code}_{year}.csv.gz`
        (`I` industrial, `A` agricultural). With `dgen` the DG is applied
        after the cache is read: `elec_dg_MW` is the `industrial` DG of
        `dgen.DG(state,county,year)` times the sector's share of the
        county's industrial and agricultural electricity in `year`.

        Exceptions
        ----------

          - `AssertionError`: invalid state or county
        """
        assert state in States()["ST"].values, f"{state=} is not valid"
        if year is None:
            year = self.YEAR
        if dgen is None:
            dgen = self.DGEN
        data = self._gross(state,county,year,refresh)
        if dgen:
            data = replace_dg(data,state,county,"industrial",share=self.share(state,county,year))
        super().__init__(data[COLUMNS])

    @classmethod
    def _gross(cls,state:str,county:str,year:int,refresh:bool=False) -> pd.DataFrame:
        """@private Cached load without DG (cached only with the default deductions)"""
        if cls.WATER_SHARE is not None or cls.DATACENTERS is not True:
            _logger.debug(f"{cls.WATER_SHARE=} {cls.DATACENTERS=}: {state=} {county=} {year=} not cached")
            return county_load(state,county,year,cls.AGRICULTURAL,refresh=refresh,
                share=cls.WATER_SHARE,datacenters=cls.DATACENTERS)
        if cls.CACHEDIR:
            Cache.CACHEDIR = cls.CACHEDIR
        cache = Cache(package="loads",version=3,path=[state,county,f"{cls.CODE}_{year}.csv.gz"])
        data = None
        if not refresh and cache.download():
            try:
                data = pd.read_csv(cache.pathname,index_col=[0],parse_dates=[0])
                _logger.debug(f"{cache=} ok")
            except Exception as err: # pylint: disable=broad-exception-caught
                cache.delete()
                data = None
                _logger.debug(f"{cache=} {err}")
        else:
            _logger.debug(f"{cache=} (re)generation required")
        if data is None:
            data = county_load(state,county,year,cls.AGRICULTURAL,refresh=refresh)
            data.to_csv(cache.pathname,index=True,header=True)
        if data.index.tz is None:
            data.index = data.index.tz_localize("UTC")
        return data.rename_axis("timestamp")

    @classmethod
    def table(cls,state:str=None,year:int=None,refresh:bool=False) -> pd.DataFrame:
        """Average load of every county of a state (or of every state)

        Arguments
        ---------

          - `state`: state abbreviation (default all states)

          - `year`: calendar year of the inventory scaling (default `YEAR`)

          - `refresh`: download the `industry` sources again

        Returns
        -------

          - `pd.DataFrame`: `elec_baseload_MW`, `elec_total_MW`,
            `nonelec_baseload_MW` and `nonelec_total_MW`, the annual average
            load (MW) of each county, indexed by `county` (by `state` and
            `county` without `state`); no DG; counties with no load are left
            out

        Exceptions
        ----------

          - `AssertionError`: invalid state, or a state with no data
        """
        if state is not None:
            assert state in States()["ST"].values, f"{state=} is not valid"
        return county_table(cls.YEAR if year is None else year,cls.AGRICULTURAL,
            state=state,refresh=refresh,share=cls.WATER_SHARE,datacenters=cls.DATACENTERS)

    @classmethod
    def share(cls,state:str,county:str,year:int=None) -> float:
        """Share of the county's industrial DG that goes to this sector

        Arguments
        ---------

          - `state`: state abbreviation

          - `county`: county name

          - `year`: calendar year (default `YEAR`)

        Returns
        -------

          - `float`: annual electricity of this sector over that of
            `Industrial` and `Agricultural` together (0 to 1); a county with
            neither gives all of it to `Industrial`
        """
        # pylint: disable=import-outside-toplevel
        from loads.agricultural import Agricultural
        if year is None:
            year = cls.YEAR
        energy = {x:x._gross(state,county,year)["elec_total_MW"].sum() # pylint: disable=protected-access
            for x in (Industrial,Agricultural)}
        total = sum(energy.values())
        if not total > 0:
            return 1.0 if cls is Industrial else 0.0
        return float(energy[cls] / total)

    @classmethod
    def makeargs(cls,**kwargs):
        """@private Return dict of accepted kwargs by this class constructor"""
        return {x:y for x,y in kwargs.items()
            if x in cls.__init__.__annotations__}

if __name__ == "__main__":
    """Main script

    The main script builds the 2018 cache of every WECC county.
    """
    import sys
    from fips import Counties
    refresh = "--refresh" in sys.argv
    debug = "--debug" in sys.argv
    logging.basicConfig(level=logging.DEBUG if debug else logging.INFO)

    for _state,_county in Counties(use_index="SYSTEM",selection="WECC")[["ST","COUNTY"]].values:
        try:
            Industrial(_state,_county,dgen=False,refresh=refresh)
            _logger.info(f"{_county} {_state} ok")
        except Exception as err: # pylint: disable=broad-exception-caught
            (_logger.exception if debug else _logger.error)(f"{_county} {_state}: {err}")
