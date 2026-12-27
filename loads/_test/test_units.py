"""Test county selection in `Units` (issue #89)

The offline tests read synthetic Census tables from a temporary cache. The
`network` test downloads the Census table of every state (about 1 MB) and
checks that every county in `fips` gets its own row or rows.
"""

import pandas as pd
import pytest

import cache.cache as cache_module
from cache import Cache
from fips.counties import Counties

from loads.units import Units

TABLES = {
    ("GA","units.csv.gz"): {
        "Georgia":1000,".Clay County, Georgia":10,".Clayton County, Georgia":500},
    ("MD","units.csv.gz"): {
        "Maryland":1000,".Baltimore County, Maryland":350,".Baltimore city, Maryland":290},
    ("VA","units.csv.gz"): {
        "Virginia":1000,".Richmond County, Virginia":4,".Richmond city, Virginia":112,
        ".Charles City County, Virginia":3},
    ("LA","units.csv.gz"): {
        "Louisiana":1000,".Jefferson Parish, Louisiana":190,".Jefferson Davis Parish, Louisiana":14},
    ("NV","units.csv.gz"): {"Nevada":1000,".Carson City, Nevada":25},
    ("DC","units.csv.gz"): {
        "District of Columbia":351,".District of Columbia, District of Columbia":351},
    ("AK","units.csv.gz"): {
        "Alaska":1000,".Chugach Census Area, Alaska":36,".Copper River Census Area, Alaska":28},
    ("CT","units.csv.gz"): {"Connecticut":1000,".Capitol Planning Region, Connecticut":414},
    ("CT","units_2021.csv.gz"): {"Connecticut":1000,".Hartford County, Connecticut":385},
    }
"""Synthetic tables: housing units in the first year by Census row"""

@pytest.fixture
def tables(tmp_path,monkeypatch):
    """Cache holding only the synthetic tables, with no archive"""
    monkeypatch.setattr(cache_module,"ARCHIVES",[])
    monkeypatch.setattr(Cache,"CACHEDIR",str(tmp_path))
    monkeypatch.setattr(Units,"CACHEDIR",str(tmp_path))
    for (state,name),rows in TABLES.items():
        last = 2021 if "2021" in name else 2024
        data = pd.DataFrame({str(y):pd.Series(rows,dtype=float)+(y-2020) for y in range(2020,last+1)})
        data.to_csv(Cache(package="loads",version=0,path=[state,name]).pathname)

@pytest.mark.parametrize("state,county,expected",[
    ("GA","Clay",10), # not Clayton
    ("GA","Clayton",500),
    ("MD","Baltimore",350),
    ("MD","Baltimore City",290),
    ("VA","Richmond",4),
    ("VA","Richmond City",112),
    ("VA","Charles City",3), # a county, not a city
    ("LA","Jefferson",190), # not Jefferson Davis
    ("NV","Carson City",25),
    ("DC","District of Columbia",351),
    ("AK","Valdez-Cordova",64), # split in 2019
    ("CT","Hartford",385), # county table, not planning regions
    ])
def test_county(tables,state,county,expected):
    """Each county gets its own housing units"""
    assert Units(state,county,2020) == expected

def test_connecticut_growth(tables):
    """Connecticut counties are extrapolated after 2021, not 2024"""
    assert Units("CT","Hartford",2021) == 386
    assert Units("CT","Hartford",2024) == pytest.approx(386*(1+Units.GROWTH_RATE)**3)

@pytest.mark.parametrize("state,county",[
    ("GA","Cla"), # not a county
    ("GA","Fulton"), # valid, but not in the table
    ("CT","Fairfield"),
    ])
def test_no_match(tables,state,county):
    """A county without a Census row is an error, not zero units"""
    with pytest.raises(ValueError):
        Units(state,county,2020)

@pytest.mark.network
def test_every_county(tmp_path,monkeypatch):
    """Every `fips` county has units, and together they use each Census county row once"""
    monkeypatch.setattr(cache_module,"ARCHIVES",[])
    monkeypatch.setattr(Units,"CACHEDIR",str(tmp_path))
    monkeypatch.setattr(Cache,"CACHEDIR",str(tmp_path))
    for state,counties in Counties().groupby("ST"):
        units = {x:Units(state,x,2020) for x in counties["COUNTY"]}
        assert min(units.values()) > 0, state
        name = "units_2021.csv.gz" if state == "CT" else "units.csv.gz"
        data = pd.read_csv(Cache(package="loads",version=0,path=[state,name]).pathname,index_col=[0])
        total = data.loc[[not x.startswith(".") for x in data.index],"2020"]
        assert len(total) == 1, state
        assert sum(units.values()) == total.iloc[0], state
