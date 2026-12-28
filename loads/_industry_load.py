"""@private Hourly industrial and agricultural load from `eudoxys/industry`

`Industrial` and `Agricultural` use `county_load()` to build a county's
hourly electric load for a year from the `industry` package
(https://github.com/eudoxys/industry): its county electricity inventory by
NAICS code (`industry.Inventory`, NREL #97 scaled so that each state's total
equals the year's EIA-861 industrial retail sales less the share of the
`public_services` water and wastewater energy billed as industrial, decision
4d, and less the data centers billed as industrial, decision 4e) shaped hour by hour with
its NAICS load shapes (`industry.LoadShape`: Census QPC operating schedules
for manufacturing, flat otherwise). NAICS 11 (agriculture, forestry, fishing
and hunting) goes to `Agricultural` and every other code to `Industrial`, so
the two sectors add up to the county's inventory, once (DESIGN decision 4b).

The non-electric columns come from the deprecated `loads.industry` and
`loads.agriculture` modules (NREL #97, 2014, not scaled), shaped like the
electric load (DESIGN decision 4c).

`county_table()` gives the average load of every county of a state (or of
every state) for `Industrial.table()` and the CLI.

`industry` is the `eudoxys/industry` package, not the `loads.industry`
module.
"""

import logging
import warnings

import numpy as np
import pandas as pd

from fips import Counties
import industry

from loads import _industrial_datacenters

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

WATER_CATEGORIES = ["water_supply","wastewater"]
"""`public_services` categories whose industrial-billed share is taken out of
the EIA-861 industrial sales before the inventory is scaled (decision 4d)"""

DEFAULT_WATER_SHARE = 0.5
"""Assumed share of water and wastewater electricity that utilities report as
industrial in EIA-861 (decision 4d; no public source; 0.5 minimizes the
worst-case error for a share anywhere from 0 to 1)"""

def _get(store:dict,source,name:str,year:int,refresh:bool,key=None,**kwargs):
    """@private Memoized `industry` source; `refresh` downloads it once per process"""
    key = year if key is None else key
    refresh = refresh and (name,year) not in _REFRESHED
    if refresh or key not in store:
        store[key] = source(year,refresh=refresh,**kwargs)
        if refresh:
            _REFRESHED.add((name,year))
    return store[key]

def water_shares(share:float|dict[str,float]|None) -> pd.Series:
    """@private Industrial-billed water share by state (`DEFAULT_WATER_SHARE` where not given)"""
    states = water_energy().index
    if share is None:
        share = DEFAULT_WATER_SHARE
    if isinstance(share,dict):
        result = pd.Series(DEFAULT_WATER_SHARE,index=states)
        result.update(pd.Series(share,dtype=float))
    else:
        result = pd.Series(float(share),index=states)
    bad = result[(result < 0) | (result > 1)]
    if len(bad):
        raise ValueError(f"water shares {bad.to_dict()} are not between 0 and 1")
    return result

def water_energy() -> pd.Series:
    """@private Annual `public_services` water supply and wastewater energy by state (MWh)"""
    # pylint: disable=import-outside-toplevel
    from public_services import Annual
    data = Annual()
    return data.groupby("ST")[[f"{x}_GWh" for x in WATER_CATEGORIES]].sum().sum(axis=1)*1000

def sales_year(year:int) -> int:
    """@private Year of the EIA-861 sales that `industry.inventory.state_sales`
    returns for `year` (the latest published year at or before it)"""
    from eia import Form861Sales # pylint: disable=import-outside-toplevel
    for result in range(year,2015,-1):
        try:
            Form861Sales(result)
            return result
        except (RuntimeError,ValueError):
            continue
    raise RuntimeError(f"no EIA-861 sales for {year=} or earlier")

def datacenter_energy(year:int) -> pd.Series:
    """@private Annual energy (MWh) by state of the data centers in the EIA-861
    industrial sales of `year` (decision 4e, `loads._industrial_datacenters`)

    A year after the last one in the table uses the last year. States without
    a row have none known.
    """
    table = _industrial_datacenters.read()
    first,last = table["year"].min(),table["year"].max()
    if year < first:
        _logger.warning(f"{year=}: no table of industrial-billed data centers before {first}, none taken out")
    elif year > last:
        _logger.debug(f"{year=}: using the industrial-billed data centers of {last}")
    table = table[table["year"] == min(year,last)]
    return table.groupby("state")["industrial_MWh"].sum().astype(float)

def industrial_sales(year:int,share:float|dict[str,float]|None=None,datacenters:bool=True) -> pd.Series:
    """@private EIA-861 industrial sales by state (MWh) less the industrial-billed
    `public_services` water and wastewater energy (decision 4d) and data
    centers (decision 4e, unless `datacenters` is `False`)

    States with no `public_services` data (outside CONUS and DC) are not
    reduced; a reduction larger than the sales leaves zero (logged).
    """
    sales = industry.inventory.state_sales(year).astype(float)
    water = (water_energy()*water_shares(share)).reindex(sales.index).fillna(0.0)
    if datacenters:
        servers = datacenter_energy(sales_year(year)).reindex(sales.index).fillna(0.0)
    else:
        servers = pd.Series(0.0,index=sales.index)
    result = sales - water - servers
    negative = result[result < 0]
    if len(negative):
        _logger.warning(f"water and data center deductions exceed EIA industrial sales in {list(negative.index)}")
    _logger.debug(f"{year=}: {water.sum():.0f} MWh of water and wastewater and {servers.sum():.0f} MWh of data centers taken out "
        f"of {sales.sum():.0f} MWh of EIA industrial sales")
    return result.clip(lower=0.0)

def _share_key(share:float|dict[str,float]|None,datacenters:bool=True):
    """@private Hashable form of the deduction settings"""
    if isinstance(share,dict):
        share = tuple(sorted(share.items()))
    else:
        share = DEFAULT_WATER_SHARE if share is None else float(share)
    return share,bool(datacenters)

def inventory(year:int,refresh:bool=False,share:float|dict[str,float]|None=None,
        datacenters:bool=True) -> pd.DataFrame:
    """@private County electricity by NAICS code scaled to `year`'s EIA-861
    industrial sales less the industrial-billed water and data centers
    (cached in memory)"""
    key = (year,_share_key(share,datacenters))
    if key in _INVENTORY and not (refresh and ("inventory",year) not in _REFRESHED):
        return _INVENTORY[key]
    return _get(_INVENTORY,industry.Inventory,"inventory",year,refresh,key=key,
        sales=industrial_sales(year,share,datacenters))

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
    share:float|dict[str,float]|None=None,
    datacenters:bool=True,
    ) -> tuple[pd.Series,pd.Series]:
    """@private Hourly electric load (MW) of a county's industrial or agricultural NAICS codes

    Returns
    -------

      - `pd.Series`: hourly load in MW on the UTC hours of `year`

      - `pd.Series`: annual energy in MWh by NAICS code
    """
    fips,tzoffset = county(state,name)
    index = hours(year)
    table = inventory(year,refresh=refresh,share=share,datacenters=datacenters)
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

TABLE_COLUMNS = ["elec_baseload_MW","elec_total_MW","nonelec_baseload_MW","nonelec_total_MW"]
"""Columns of `county_table()`"""

def county_table(year:int,agricultural:bool,state:str|None=None,
        refresh:bool=False,share:float|dict[str,float]|None=None,
        datacenters:bool=True) -> pd.DataFrame:
    """@private Average load (MW) of every county, without DG

    Returns
    -------

      - `pd.DataFrame`: `TABLE_COLUMNS` indexed by `state` and `county` (all
        states), or by `county` when `state` is given; electric load is the
        `industry` inventory energy of `year` over its hours, non-electric
        load the deprecated modules' 2014 NREL average (decision 4c);
        counties in neither source are left out
    """
    # pylint: disable=import-outside-toplevel
    from loads.industry import Industry
    from loads.agriculture import Agriculture
    table = inventory(year,refresh=refresh,share=share,datacenters=datacenters)["elec_MWh"].reset_index()
    table = table[table["naics"].astype(str).str.startswith("11") == agricultural]
    elec = table.groupby("fips")["elec_MWh"].sum() / len(hours(year))
    counties = Counties().set_index("FIPS")[["ST","COUNTY"]]
    elec = elec[elec.index.isin(counties.index)]
    elec.index = pd.MultiIndex.from_frame(counties.loc[elec.index].rename(
        columns={"ST":"state","COUNTY":"county"}))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore",DeprecationWarning)
        legacy = (Agriculture if agricultural else Industry)()
    nonelec = legacy["nonelec_total_MW"]
    nonelec.index = nonelec.index.set_names(["state","county"])
    data = pd.DataFrame({"elec_total_MW":elec,"nonelec_total_MW":nonelec}).fillna(0.0)
    data["elec_baseload_MW"] = data["elec_total_MW"]
    data["nonelec_baseload_MW"] = data["nonelec_total_MW"]
    data = data[(data["elec_total_MW"] > 0) | (data["nonelec_total_MW"] > 0)]
    data = data[TABLE_COLUMNS].sort_index().round(6)
    if state is not None:
        assert state in data.index.get_level_values("state"), f"{state=} has no data"
        data = data.loc[state]
    return data

def county_load(
    state:str,
    name:str,
    year:int,
    agricultural:bool,
    refresh:bool=False,
    share:float|dict[str,float]|None=None,
    datacenters:bool=True,
    ) -> pd.DataFrame:
    """@private Sector frame (`COLUMNS`) of a county, without DG

    `elec_baseload_MW = elec_total_MW = elec_net_MW` is the shaped electric
    load; `nonelec_baseload_MW = nonelec_total_MW` is the NREL non-electric
    average load times the electric shape (flat where the county has no
    electric load); cooling, heating and DG are zero.
    """
    elec,_ = electric_load(state,name,year,agricultural,refresh=refresh,share=share,
        datacenters=datacenters)
    mean = elec.mean()
    shape = elec / mean if mean > 0 else pd.Series(1.0,index=elec.index)
    nonelec = nonelec_average(state,name,agricultural) * shape
    data = pd.DataFrame(0.0,index=elec.index,columns=COLUMNS)
    for column in ["elec_baseload_MW","elec_total_MW","elec_net_MW"]:
        data[column] = elec
    for column in ["nonelec_baseload_MW","nonelec_total_MW"]:
        data[column] = nonelec
    return data.round(4)
