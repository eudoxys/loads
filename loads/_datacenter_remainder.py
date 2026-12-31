"""@private Data centers that are not in the `datacenters` inventory

`loads.datacenter.Datacenter` holds the listed data centers. This module
supplies the others, as a part of the commercial sector (issue #92, DESIGN
decision 3d). For a year $y$ the annual energy is

$R(y) = \\max(N(y) - L(y) - E, 0)$

where

  - $N(y)$ is the national data center energy (`national_energy()`);

  - $L(y)$ is the energy of the listed data centers (`listed_energy()`);

  - $E$ is the energy of the server rooms that ComStock already has in office
    buildings (`OFFICE_ENERGY`).

`county_share()` spreads $R(y)$ over the counties, and `county_load()` gives
it the hourly shape of a flat IT load with overhead and with cooling that
follows the county's weather. `loads.total.Total` and
`loads.estimator.Estimator` add it to their commercial sector.

The settings are `Datacenter.UNLISTED` and `Datacenter.FLOORAREA_SHARE`. The
sources, numbers and limits are in `loads/README.md`.

To calculate `OFFICE_AREA` again from the ComStock state files use

    python3 -m loads._datacenter_remainder
"""

import os
import io
import json
import hashlib
import logging
import sqlite3
import urllib.request

import numpy as np
import pandas as pd

from cache import Cache
from datacenters import Datacenters
from datacenters.cooling import Cooling
from fips import Counties
from loads.datacenter import Datacenter
from loads.floorarea import Floorarea

_logger = logging.getLogger(__file__)

NATIONAL_TWH = {
    2014:58.0, 2015:60.0, 2016:60.0, 2017:68.0, 2018:76.0,
    2019:88.0, 2020:105.0, 2021:127.0, 2022:150.0, 2023:176.0,
    }
"""US data center energy without cryptocurrency (TWh/yr), LBNL-2001637. The
text gives 2014-2016, 2018 and 2023. The others are read from a figure: +/- 1
TWh in 2019-2022, and less certain in 2017."""

OFFICE_AREA = {"large":4846e6,"medium":4575e6}
"""US office floor area (sf) as `loads.commercial.Commercial` scales the
ComStock building types `CLO` and `CMO` (`office_area()`)"""

OFFICE_FRACTION = {"large":0.38,"medium":0.20}
"""Fraction of ComStock offices with a server room (NREL/TP-5500-83819)"""

OFFICE_AREA_FRACTION = 0.02
"""Server room part of the floor area of those offices (NREL/TP-5500-83819)"""

OFFICE_WPSF = 44.0
"""Equipment power density of the server rooms (W/sf, NREL/TP-5500-83819)"""

OFFICE_PUE = 4/3
"""Ratio of the server room energy to its equipment energy (an assumption:
the building cooling system removes the heat with a COP of 3)"""

OFFICE_ENERGY = sum(OFFICE_AREA[x]*OFFICE_FRACTION[x] for x in OFFICE_AREA) \
    * OFFICE_AREA_FRACTION * OFFICE_WPSF * OFFICE_PUE * 8760 / 1e6
"""Energy of the ComStock office server rooms (MWh/yr). An upper estimate,
because the power density is a design value."""

ATLAS_URL = "https://raw.githubusercontent.com/IMMM-SFA/datacenter-atlas/main/" \
    "data_center_database/im3_us_data_center_locations.gpkg"
"""IM3 Open Source Data Center Atlas (PNNL, Open Database License)"""

ATLAS_MATCHES = os.path.join(os.path.dirname(__file__),"datacenter_atlas_matches.csv")
"""Atlas rows that are listed in `datacenters`"""

CAMPUS_RATIO = 0.2
"""Building area per land area of an atlas campus without buildings (an
assumption: the median of the 82 campuses that have them)"""

ATLAS_FIPS = {"09110":"09003","09120":"09001","09170":"09009","09190":"09001"}
"""County of the Connecticut planning regions in the atlas"""

_LISTED = {}
_SHARES = {}

def national_energy(year:int) -> float:
    """@private US data center energy (MWh/yr)

    Years before 2014 have the 2014 value. Years after 2023 have the 2023
    value plus the growth of the listed data centers since 2023.
    """
    first,last = min(NATIONAL_TWH),max(NATIONAL_TWH)
    energy = NATIONAL_TWH[min(max(year,first),last)] * 1e6
    if year > last:
        energy += listed_energy(year) - listed_energy(last)
    return energy

def listed_energy(year:int) -> float:
    """@private Energy of the listed data centers (MWh/yr), reference weather

    The result is cached with a key made from the inventory, so a change of
    the inventory changes the result.
    """
    if year < Datacenters.FIRST_YEAR:
        return 0.0
    facilities = pd.DataFrame(Datacenters.facilities(year,weather=False))
    key = hashlib.sha256(json.dumps([
        year,Datacenter.LOAD_FACTOR,facilities.to_csv(),
        ]).encode()).hexdigest()[:16]
    if key in _LISTED:
        return _LISTED[key]
    cache = Cache(package="loads",version=0,path=["US",f"datacenters_{year}_{key}.csv"])
    if os.path.exists(cache.pathname): # this file is never in the archive
        try:
            _LISTED[key] = float(pd.read_csv(cache.pathname)["elec_total_MWh"].iloc[0])
            return _LISTED[key]
        except (OSError,ValueError,KeyError,IndexError) as err:
            _logger.debug(f"{cache=} {err}")
    power = Datacenter.table(year=year,weather="reference")["elec_total_MW"].sum()
    _LISTED[key] = float(power * _hours(year))
    pd.DataFrame({"elec_total_MWh":[_LISTED[key]]}).to_csv(cache.pathname,index=False)
    return _LISTED[key]

def remainder_energy(year:int) -> float:
    """@private Energy of the unlisted data centers (MWh/yr)"""
    energy = national_energy(year) - listed_energy(year) - OFFICE_ENERGY
    if energy < 0:
        _logger.warning(f"{year=}: the listed data centers and the office server rooms "
            f"exceed the national data center energy by {-energy/1e6:.1f} TWh; "
            "no unlisted data center load is added")
        return 0.0
    return energy

def county_share() -> pd.Series:
    """@private Share of the unlisted data center energy by county FIPS code

    `Datacenter.FLOORAREA_SHARE` of the energy follows the commercial floor
    area, and the rest follows the building area in the IM3 atlas.
    """
    fraction = Datacenter.FLOORAREA_SHARE
    if not 0 <= fraction <= 1:
        raise ValueError(f"Datacenter.FLOORAREA_SHARE={fraction} is not between 0 and 1")
    share = fraction * _shares("floorarea",floor_area)
    if fraction < 1: # the atlas is only read when it is used
        share = share.add((1-fraction) * _shares("atlas",atlas_area),fill_value=0.0)
    return share.rename_axis("FIPS").rename("share")

def _shares(name:str,area) -> pd.Series:
    """@private Normalized county areas, kept in memory"""
    if name not in _SHARES:
        data = area()
        _SHARES[name] = data / data.sum()
    return _SHARES[name]

def floor_area() -> pd.Series:
    """@private Commercial floor area (sf) by county, without apartments"""
    data = Floorarea()
    data = data[data.BUILDING_TYPE != "+".join(Floorarea.BUILDING_TYPES["apartment"])]
    return data.groupby("FIPS").FLOORAREA.sum()

def atlas_area() -> pd.Series:
    """@private Data center building area (sf) by county in the IM3 atlas

    The listed data centers (`ATLAS_MATCHES`) are left out. A campus is used
    only when the atlas has no building in it. Points have no area.
    """
    cache = Cache(package="loads",version=0,path=["US","im3_data_center_atlas.gpkg"])
    if not os.path.exists(cache.pathname):
        with urllib.request.urlopen(ATLAS_URL,timeout=60) as response:
            content = response.read()
        with open(cache.pathname,"wb") as file:
            file.write(content)
    return _atlas_area(*[_read_layer(cache.pathname,x) for x in ("building","campus")],
        pd.read_csv(ATLAS_MATCHES,dtype=str))

def _read_layer(pathname:str,layer:str) -> pd.DataFrame:
    """@private Read a layer of the atlas with the bounds of each geometry"""
    connection = sqlite3.connect(pathname)
    try:
        data = pd.read_sql(f"SELECT id,state_id,county_id,sqft,lon,lat,geom FROM {layer}",connection)
    finally:
        connection.close()
    # GeoPackage header: 8 bytes, then xmin, xmax, ymin, ymax
    bounds = [np.frombuffer(x[8:40],dtype="<f8" if x[3] & 1 else ">f8") for x in data.pop("geom")]
    data[["xmin","xmax","ymin","ymax"]] = np.array(bounds)
    data["FIPS"] = (data.pop("state_id") + data.pop("county_id")).replace(ATLAS_FIPS)
    return data

def _atlas_area(building:pd.DataFrame,campus:pd.DataFrame,matches:pd.DataFrame) -> pd.Series:
    """@private Building area by county, without the listed data centers"""
    building = building.drop_duplicates("id")
    campus = campus.drop_duplicates("id")
    empty = [not (building.lon.between(x.xmin,x.xmax) & building.lat.between(x.ymin,x.ymax)).any()
        for x in campus.itertuples()]
    campus = campus[np.array(empty,dtype=bool)]
    campus = campus.assign(sqft=campus.sqft*CAMPUS_RATIO)
    data = []
    for name,layer in [("building",building),("campus",campus)]:
        listed = matches[matches["type"] == name]["atlas_id"]
        data.append(layer[~layer.id.isin(listed)][["FIPS","sqft"]])
    data = pd.concat(data)
    data = data[data.FIPS.isin(Counties().FIPS)] # leaves out Puerto Rico
    return data.groupby("FIPS").sqft.sum()

def county_energy(year:int) -> pd.Series:
    """@private Energy of the unlisted data centers (MWh/yr) by county FIPS code"""
    return (remainder_energy(year) * county_share()).rename("elec_total_MWh")

def county_load(state:str,county:str,year:int,weather=None) -> pd.DataFrame:
    """@private Hourly load of the county's unlisted data centers

    Arguments
    ---------

      - `state`, `county`: the county, as in `loads.datacenter.Datacenter`

      - `year`: calendar year (UTC)

      - `weather`: weather of the cooling load, as in
        `datacenters.cooling.Cooling` (default `"reference"`, the COMstock
        AMY2018 weather, for 2018, and the NSRDB weather of the year for the
        others)

    Returns
    -------

      - `pd.DataFrame`: the columns `Datacenter.COLUMNS` (MW). All are zero
        when `Datacenter.UNLISTED` is `False`.
    """
    index = pd.date_range(f"{year}-01-01",f"{year+1}-01-01",
        freq="1h",inclusive="left",tz="UTC",name="timestamp")
    data = pd.DataFrame(0.0,index=index,columns=Datacenter.COLUMNS)
    if not Datacenter.UNLISTED:
        return data
    fips = Counties().set_index(["ST","COUNTY"]).loc[(state,county),"FIPS"]
    energy = county_energy(year).get(fips,0.0)
    if energy <= 0:
        _logger.debug(f"{state=} {county=} {year=}: no unlisted data center load")
        return data
    if weather is None and year == Datacenter.YEAR:
        weather = "reference"
    shape = Cooling(state,county,year,weather=weather,operator="other",index=index)
    baseload = 1 + shape["overhead_pu"]
    scale = energy / (baseload + shape["cooling_pu"]).sum() # rows are hourly
    data["elec_baseload_MW"] = baseload * scale
    data["elec_cooling_MW"] = shape["cooling_pu"] * scale
    data["elec_total_MW"] = data["elec_baseload_MW"] + data["elec_cooling_MW"]
    data["elec_net_MW"] = data["elec_total_MW"]
    return data

def county_table(state:str=None,year:int=None) -> pd.DataFrame:
    """@private Average load of the unlisted data centers of every county"""
    year = Datacenter.YEAR if year is None else year
    data = county_energy(year) / _hours(year)
    names = Counties().set_index("FIPS")[["ST","COUNTY"]].reindex(data.index)
    data = pd.DataFrame({"state":names.ST,"county":names.COUNTY,"elec_total_MW":data})
    data = data.set_index(["state","county"]).sort_index()
    return data if state is None else data.loc[state]

def _hours(year:int) -> int:
    """@private Hours in a year"""
    return 8784 if year%4 == 0 and (year%100 != 0 or year%400 == 0) else 8760

def office_area() -> dict[str,float]:
    """@private Calculate `OFFICE_AREA` from the ComStock state files

    Each state's stock floor area is scaled to its `Floorarea` without
    apartments and unmatched floor area, as `Commercial` does by county.
    """
    # pylint: disable=import-outside-toplevel
    from concurrent.futures import ThreadPoolExecutor
    from fips import States
    from loads.commercial import Commercial
    from loads.comstock import COMstock

    def read(args):
        state,btype = args
        request = urllib.request.Request(f"{COMstock.SOURCE}/by_state/state={state}/"
            f"{state.lower()}-{COMstock.BUILDING_TYPES[btype]}.csv",headers={"Range":"bytes=0-4000"})
        try:
            with urllib.request.urlopen(request,timeout=60) as response:
                head = response.read().decode().split("\n")[:2]
        except urllib.error.HTTPError as err:
            if err.code in (403,404): # no such buildings in the state
                return state,btype,0.0
            raise
        return state,btype,float(pd.read_csv(io.StringIO("\n".join(head)))["floor_area_represented"].iloc[0])

    with ThreadPoolExecutor(8) as pool:
        stock = pd.DataFrame(pool.map(read,[(x,y) for x in States().ST for y in COMstock.BUILDING_TYPES]),
            columns=["ST","type","area"]).pivot(index="ST",columns="type",values="area")
    actual = Floorarea()
    excluded = ["+".join(Floorarea.BUILDING_TYPES[x]) for x in Commercial.EXCLUDED_FLOORAREA]
    actual = actual[~actual.BUILDING_TYPE.isin(excluded)].groupby("ST").FLOORAREA.sum()
    stock = stock.mul(actual / stock.sum(axis=1),axis=0).sum()
    return {"large":float(stock["CLO"]),"medium":float(stock["CMO"])}

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(office_area())
