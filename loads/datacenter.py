"""Data center load data accessor

Provides the hourly load of the listed data centers of a county from the
`datacenters` package (https://www.eudoxys.com/datacenters), in the columns of
the other sector classes. `loads.total.Total` and
`loads.estimator.Estimator` add this load as the `datacenter` sector (DESIGN
decision 21, issue #49).

The IT load of each facility is flat over the year. Fixed overhead is added
to it in `elec_baseload_MW`, and the cooling load that follows the county's
hourly weather is `elec_cooling_MW`. There is no heating, distributed
generation or non-electric load.

Examples
--------

To get the 2024 data center load of Prince William County VA use

    from loads import Datacenter
    Datacenter("VA","Prince William",year=2024)

which returns 8784 hourly rows. The IT load alone needs no weather:

    Datacenter("VA","Prince William",year=2024,weather=False)["elec_total_MW"].mean()

which outputs

    172.0

The average load of every county of a state with a listed data center is

    Datacenter.table("VA",2024,weather=False)["elec_total_MW"]

which outputs

    county
    Chesterfield       27.0
    Henrico           194.0
    Loudoun           374.7
    Mecklenburg       114.0
    Prince William    172.0
    Name: elec_total_MW, dtype: float64

Caveats
-------

  - Only the facilities in the `datacenters` inventory are included: those
    with more than 40 MW of current or planned IT power that Epoch AI tracks,
    or that have public power data for the site. Many large sites have none
    and are missing here. Their load is estimated as one national remainder,
    spread over the counties, in the commercial sector of `Total` and
    `Estimator` (issue #92, DESIGN decision 3d);
    `Datacenter.table(...,unlisted=True)` returns it. The US total of the
    listed facilities is 1,602
    MW of IT load in 2018 and 10,817 MW in 2025.

  - Some utilities report their data centers as industrial in EIA-861, to
    which `Industrial` is scaled. Those found in the sales of six utilities
    (5.2 TWh in 2018, in OR, OK, SC and WY) are taken out of that load, so
    they are counted once (issue #92, DESIGN decision 4e). Others may remain
    in it.

  - Years before `datacenters.Datacenters.FIRST_YEAR` (2018) have zero load.

  - For 2018-2025 the December 31 power of the Epoch AI facilities applies to
    the whole year, so a year of growth has more than its average load. The
    load steps on January 1 of each year (UTC).

  - `LOAD_FACTOR` (1.0) is an assumption for the facilities whose power is a
    capacity (Epoch AI and colocation sites). The power of the Google, Meta,
    Amazon, Microsoft and Apple sites that Epoch AI does not track is an
    average load, for which 1.0 is right.

  - The default weather is the NSRDB weather of the year, which needs an
    NSRDB key (see `eudoxys/weather`). No weather is read for a county with no
    operating data center.
"""

import logging

import pandas as pd

from datacenters import Datacenters
from fips import States, Counties

_logger = logging.getLogger(__file__)

class Datacenter(pd.DataFrame):
    """County data center load data frame"""

    YEAR = 2018
    """Default year (the reference year of the other sectors)"""

    LOAD_FACTOR = 1.0
    """Ratio of the average IT load to the reported IT power (an assumption)"""

    UNLISTED = True
    """Add the data centers that are not in the inventory to the commercial
    sector of `loads.total.Total` and `loads.estimator.Estimator`, and take the
    CBECS "other" computing that they replace out of
    `loads.commercial.Commercial` (DESIGN decision 3d). `False` turns both
    off."""

    FLOORAREA_SHARE = 1.0
    """Fraction (0 to 1) of the energy of the unlisted data centers that is
    spread over the counties by commercial floor area. The rest is spread by
    the data center building area in the IM3 Open Source Data Center Atlas
    (https://github.com/IMMM-SFA/datacenter-atlas), without the listed sites;
    the atlas is downloaded when the fraction is less than 1."""

    COLUMNS = [
        "elec_baseload_MW","elec_cooling_MW","elec_dg_MW","elec_heating_MW",
        "elec_net_MW","elec_total_MW","nonelec_baseload_MW","nonelec_cooling_MW",
        "nonelec_heating_MW","nonelec_total_MW",
        ]
    """Columns, as in the other sector frames"""

    def __init__(self,
        state:str,
        county:str,
        *,
        year:int|list[int]=None,
        weather:int|str|bool|pd.DataFrame|dict=None,
        ):
        """Construct a county data center load data frame

        Arguments
        ---------

          - `state`: state abbreviation, e.g., `"VA"`

          - `county`: county name, e.g., `"Loudoun"`

          - `year`: calendar year (UTC) or list of years (default `YEAR`)

          - `weather`: weather of the cooling load, as in
            `datacenters.Datacenters` (default the NSRDB weather of each year,
            or of the latest NSRDB year known to `datacenters`; `False` for
            the IT load only)

        Returns
        -------

        The data frame has the columns `COLUMNS` (MW) for every hour of the
        years, indexed by a UTC `timestamp`. A county with no operating data
        center in a year has zero load in that year.
        """
        assert state in States()["ST"].values, f"{state=} is not valid"
        assert county in Counties().set_index(["ST","COUNTY"]).loc[state].index, \
            f"{state=} {county=} is not valid"
        if year is None:
            year = self.YEAR
        years = sorted(set(year)) if hasattr(year,"__iter__") else [year]
        super().__init__(pd.concat([self._load(state,county,int(x),weather) for x in years]))

    @classmethod
    def _load(cls,state:str,county:str,year:int,weather) -> pd.DataFrame:
        """@private Hourly load of one year"""
        index = pd.date_range(f"{year}-01-01",f"{year+1}-01-01",
            freq="1h",inclusive="left",tz="UTC",name="timestamp")
        # check the IT load first, so counties without one need no weather
        if year < Datacenters.FIRST_YEAR or \
                Datacenters(state,county,year=year,weather=False).loc["elec_total_MW"].iloc[0] == 0:
            _logger.debug(f"{state=} {county=} {year=}: no data center load")
            return pd.DataFrame(0.0,index=index,columns=cls.COLUMNS)
        data = Datacenters(state,county,
            year=year,
            load_factor=cls.LOAD_FACTOR,
            loadshape=pd.DataFrame({"shape":1.0},index=index),
            weather=weather,
            )
        return pd.DataFrame(data)[cls.COLUMNS].rename_axis("timestamp")

    @classmethod
    def table(cls,
        state:str=None,
        year:int=None,
        weather:int|str|bool|pd.DataFrame|dict=None,
        unlisted:bool=False,
        ) -> pd.DataFrame:
        """Average load of every county with a listed data center

        With `unlisted=True`, the average load of the data centers that are
        not listed, which `Total` and `Estimator` have in their commercial
        sector (DESIGN decision 3d).

        Arguments
        ---------

          - `state`: state abbreviation (default all states)

          - `year`: calendar year (default `YEAR`)

          - `weather`: weather of the cooling load (see `Datacenter`; not used
            with `unlisted=True`)

          - `unlisted`: return the unlisted data centers instead of the listed
            ones, spread by `FLOORAREA_SHARE` (calculated even when
            `UNLISTED` is `False`)

        Returns
        -------

          - `pd.DataFrame`: `elec_baseload_MW`, `elec_cooling_MW` and
            `elec_total_MW` annual averages (MW), indexed by `county` (by
            `state` and `county` without `state`); empty when there is none.
            With `unlisted=True`, `elec_total_MW` only

        Exceptions
        ----------

          - `ValueError`: invalid `state`, or `year` before
            `datacenters.Datacenters.FIRST_YEAR`
        """
        if unlisted:
            from loads._datacenter_remainder import county_table # pylint: disable=import-outside-toplevel
            if state is not None and state not in States()["ST"].values:
                raise ValueError(f"{state=} is not valid")
            return county_table(state,year)
        data = Datacenters(state,year=cls.YEAR if year is None else year,
            load_factor=cls.LOAD_FACTOR,weather=weather)
        return pd.DataFrame(data)[["elec_baseload_MW","elec_cooling_MW","elec_total_MW"]]

    @classmethod
    def makeargs(cls,**kwargs):
        """@private Return dict of accepted kwargs by this class constructor"""
        return {x:y for x,y in kwargs.items()
            if x in cls.__init__.__annotations__}
