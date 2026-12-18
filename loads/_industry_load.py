"""@private Hourly industrial and agricultural load from `eudoxys/industry`

`Industrial` and `Agricultural` use `county_load()` to build a county's
hourly electric load for a year from the `industry` package
(https://github.com/eudoxys/industry): its county electricity inventory by
NAICS code (`industry.Inventory`, NREL #97 scaled so that each state's total
equals the year's EIA-861 industrial retail sales) shaped hour by hour with
its NAICS load shapes (`industry.LoadShape`: Census QPC operating schedules
for manufacturing, flat otherwise). NAICS 11 (agriculture, forestry, fishing
and hunting) goes to `Agricultural` and every other code to `Industrial`, so
the two sectors add up to the county's inventory, once (DESIGN decision 4b).

The non-electric columns come from the deprecated `loads.industry` and
`loads.agriculture` modules (NREL #97, 2014, not scaled), shaped like the
electric load (DESIGN decision 4c).

`industry` is the `eudoxys/industry` package, not the `loads.industry`
module.
"""

import logging
import warnings

import numpy as np
import pandas as pd

from fips import Counties
import industry

_logger = logging.getLogger(__file__)

SECTORS = {"industrial":False,"agricultural":True}
"""Sectors and whether they hold the agricultural NAICS codes (NAICS 11)"""

COLUMNS = [
    "elec_baseload_MW","elec_cooling_MW","elec_dg_MW","elec_heating_MW",
    "elec_net_MW","elec_total_MW","nonelec_baseload_MW","nonelec_cooling_MW",
    "nonelec_heating_MW","nonelec_total_MW",
    ]
"""Columns of the sector frames, sorted"""

_INVENTORY = {}
"""@private `industry.Inventory` by year (the national table is read once)"""

_QPC = {}
"""@private `industry.QPC` by year"""

_REFRESHED = set()
"""@private Sources downloaded again in this process (`refresh` downloads each once)"""

def _get(store:dict,source,name:str,year:int,refresh:bool):
    """@private Memoized `industry` source; `refresh` downloads it once per process"""
    refresh = refresh and (name,year) not in _REFRESHED
    if refresh or year not in store:
        store[year] = source(year,refresh=refresh)
        if refresh:
            _REFRESHED.add((name,year))
    return store[year]

def inventory(year:int,refresh:bool=False) -> pd.DataFrame:
    """@private County electricity by NAICS code scaled to `year` (cached in memory)"""
    return _get(_INVENTORY,industry.Inventory,"inventory",year,refresh)

def qpc(year:int,refresh:bool=False) -> pd.DataFrame:
    """@private Census QPC table for `year` (cached in memory)"""
    return _get(_QPC,industry.QPC,"qpc",year,refresh)

def hours(year:int) -> pd.DatetimeIndex:
    """@private Hours of a calendar year in UTC, hour-beginning, named `timestamp`"""
    return pd.date_range(f"{year}-01-01",f"{year+1}-01-01",freq="h",inclusive="left",
        tz="UTC",name="timestamp")

def county(state:str,name:str) -> tuple[str,float]:
    """@private County FIPS code and local standard time offset (hours)"""
    counties = Counties()
    found = counties[(counties["ST"] == state) & (counties["COUNTY"] == name)]
    assert len(found) == 1, f"{state=} {name=} is not a valid county"
    return str(found["FIPS"].iloc[0]),float(found["TZOFFSET"].iloc[0])

def utc_shape(naics:str,year:int,tzoffset:float,table:pd.DataFrame|None) -> np.ndarray:
    """@private NAICS shape (mean 1) on the UTC hours of `year`

    `industry.LoadShape` indexes the hours of `year` in local standard time;
    the shape is rotated by the time zone offset so its values fall on the
    UTC hours of `year` (the first local hours of the next year wrap to the
    start of the year).
    """
    shape = industry.LoadShape(naics,year,tzoffset=tzoffset,qpc=table)
    return np.roll(shape.to_numpy(),int(round(-tzoffset)))

def electric_load(
    state:str,
    name:str,
    year:int,
    agricultural:bool,
    refresh:bool=False,
    ) -> tuple[pd.Series,pd.Series]:
    """@private Hourly electric load (MW) of a county's industrial or agricultural NAICS codes

    Returns
    -------

      - `pd.Series`: hourly load in MW on the UTC hours of `year`

      - `pd.Series`: annual energy in MWh by NAICS code
    """
    fips,tzoffset = county(state,name)
    index = hours(year)
    table = inventory(year,refresh=refresh)
    try:
        rows = table.loc[fips,"elec_MWh"]
    except KeyError:
        rows = pd.Series(dtype=float)
    rows =rows[rows.index.astype(str).str.startswith("11") == agricultural]
    rows = rows[rows > 0].groupby(level=0).sum()
    load = np.zeros(len(index))
    shapes = None
    for naics,energy in rows.items():
        if str(naics).startswith(("31","32","33")) and shapes is None:
            shapes = qpc(year,refresh=refresh)
        load += energy / len(index) * utc_shape(str(naics),year,tzoffset,shapes)
    _logger.debug(f"{state=} {name=} {year=} {agricultural=}: "
        f"{len(rows)} NAICS codes, {rows.sum():.0f} MWh")
    return pd.Series(load,index=index,name="elec_total_MW"),rows

def nonelec_average(state:str,name:str,agricultural:bool) -> float:
    """@private Average non-electric load (MW) of the deprecated NREL modules (decision 4c)"""
    # pylint: disable=import-outside-toplevel
    from loads.industry import Industry
    from loads.agriculture import Agriculture
    with warnings.catch_warnings():
        warnings.simplefilter("ignore",DeprecationWarning)
        try:
            legacy = (Agriculture if agricultural else Industry)(state,name)
            return float(legacy.loc["nonelec_total_MW"].values[0])
        except KeyError:
            _logger.debug(f"{state=} {name=} {agricultural=}: no NREL non-electric load")
            return 0.0

def county_load(
    state:str,
    name:str,
    year:int,
    agricultural:bool,
    refresh:bool=False,
    ) -> pd.DataFrame:
    """@private Sector frame (`COLUMNS`) of a county, without DG

    `elec_baseload_MW = elec_total_MW = elec_net_MW` is the shaped electric
    load; `nonelec_baseload_MW = nonelec_total_MW` is the NREL non-electric
    average load times the electric shape (flat where the county has no
    electric load); cooling, heating and DG are zero.
    """
    elec,_ = electric_load(state,name,year,agricultural,refresh=refresh)
    mean = elec.mean()
    shape = elec / mean if mean > 0 else pd.Series(1.0,index=elec.index)
    nonelec = nonelec_average(state,name,agricultural) * shape
    data = pd.DataFrame(0.0,index=elec.index,columns=COLUMNS)
    for column in ["elec_baseload_MW","elec_total_MW","elec_net_MW"]:
        data[column] = elec
    for column in ["nonelec_baseload_MW","nonelec_total_MW"]:
        data[column] = nonelec
    return data.round(4)
