"""Data centers that are not listed (issue #92, DESIGN decision 3d)

The tests run offline with a synthetic inventory, floor area and weather.
"""
# pylint: disable=redefined-outer-name,protected-access,unused-argument

import numpy as np
import pandas as pd
import pytest
from cache import Cache
from datacenters import Datacenters

import loads._datacenter_remainder as remainder
import loads.estimator as estimator_module
import loads.total as total_module
from loads.commercial import Commercial
from loads.datacenter import Datacenter
from loads.estimator import Estimator, EstimatorConfig
from loads.total import Total

TWH = 1e6 # MWh

@pytest.fixture
def inventory(monkeypatch,tmp_path):
    """Synthetic inventory: one site, 1000 MW from 2018 and 2000 MW from 2024"""
    monkeypatch.setattr(Cache,"CACHEDIR",str(tmp_path))
    monkeypatch.setattr(remainder,"_LISTED",{})
    monkeypatch.setattr(remainder,"_SHARES",{})
    monkeypatch.setattr(Datacenter,"UNLISTED",True)
    monkeypatch.setattr(Datacenter,"FLOORAREA_SHARE",1.0)
    sites = {"A":lambda year: 1000.0 if year < 2024 else 2000.0}
    def facilities(year,weather=None):
        return pd.DataFrame({"elec_total_MW":[x(year) for x in sites.values()]},index=list(sites))
    monkeypatch.setattr(Datacenters,"facilities",facilities)
    monkeypatch.setattr(Datacenter,"table",classmethod(
        lambda cls,state=None,year=None,weather=None: facilities(year)))
    monkeypatch.setattr(remainder,"floor_area",
        lambda: pd.Series({"06001":3e6,"06037":1e6}))
    monkeypatch.setattr(remainder,"atlas_area",
        lambda: pd.Series({"06037":1e5,"51107":3e5}))
    index = pd.date_range("2018-01-01",periods=8760,freq="1h",tz="UTC")
    hour = np.arange(8760)
    weather = pd.DataFrame({"temperature_degF":60+20*np.sin(2*np.pi*(hour-2900)/8760),
        "humidity_pc":60.0},index=index)
    calls = []
    def get_weather(state,county,year):
        calls.append(year)
        return weather
    monkeypatch.setattr("datacenters.cooling.get_weather",get_weather)
    return sites,calls

# --- energy ------------------------------------------------------------------------

@pytest.mark.parametrize("year",sorted(remainder.NATIONAL_TWH))
def test_energy_balance(inventory,year):
    """Listed + unlisted + office server rooms is the national total"""
    total = remainder.listed_energy(year) + remainder.remainder_energy(year) + remainder.OFFICE_ENERGY
    assert total == pytest.approx(remainder.NATIONAL_TWH[year]*TWH)
    assert remainder.remainder_energy(year) > 0

def test_office_energy():
    """The office server rooms are 28.3 TWh with cooling, 21.2 TWh without"""
    assert remainder.OFFICE_ENERGY/TWH == pytest.approx(28.33,abs=0.01)
    assert remainder.OFFICE_ENERGY/remainder.OFFICE_PUE/TWH == pytest.approx(21.25,abs=0.01)

def test_years_outside_the_national_data(inventory):
    """After 2023 the national total grows with the listed sites, before 2014 it is held"""
    assert remainder.national_energy(2013) == 58*TWH
    assert remainder.listed_energy(2017) == 0.0
    growth = 2000*8760 - 1000*8760
    assert remainder.national_energy(2025) == pytest.approx(176*TWH + growth)
    for year in (2024,2025,2030):
        assert remainder.remainder_energy(year) == pytest.approx(remainder.remainder_energy(2023))

def test_new_site_moves_energy(inventory):
    """A site added to the inventory lowers the remainder, and the sum stays"""
    sites,_ = inventory
    before = remainder.remainder_energy(2020)
    sites["B"] = lambda year: 500.0
    after = remainder.remainder_energy(2020)
    assert before - after == pytest.approx(500*8784)
    assert after + remainder.listed_energy(2020) + remainder.OFFICE_ENERGY == pytest.approx(105*TWH)

def test_listed_energy_is_cached(inventory,monkeypatch):
    """The listed energy is read from the cache file, not calculated again"""
    value = remainder.listed_energy(2020)
    monkeypatch.setattr(remainder,"_LISTED",{})
    def fail(*args,**kwargs):
        raise AssertionError("calculated again")
    monkeypatch.setattr(Datacenter,"table",fail)
    assert remainder.listed_energy(2020) == pytest.approx(value)

def test_listed_energy_needs_no_county_weather(inventory,monkeypatch):
    """The inventory is read without county weather, so no NSRDB download is needed"""
    weathers = []
    def facilities(year,weather=None):
        weathers.append(weather)
        return pd.DataFrame({"elec_total_MW":[1000.0]},index=["A"])
    monkeypatch.setattr(Datacenters,"facilities",facilities)
    remainder.listed_energy(2020)
    assert weathers and all(x is False for x in weathers)

def test_negative_remainder(inventory,caplog):
    """A remainder below zero is zero, with a warning"""
    sites,_ = inventory
    sites["B"] = lambda year: 20000.0
    assert remainder.remainder_energy(2018) == 0.0
    assert "no unlisted data center load" in caplog.text

# --- counties ----------------------------------------------------------------------

@pytest.mark.parametrize("fraction,expected",[
    (1.0,{"06001":0.75,"06037":0.25}),
    (0.5,{"06001":0.375,"06037":0.25,"51107":0.375}),
    (0.0,{"06001":0.0,"06037":0.25,"51107":0.75}),
    ])
def test_floorarea_share(inventory,monkeypatch,fraction,expected):
    """`FLOORAREA_SHARE` mixes the floor area and the atlas; the energy is kept"""
    monkeypatch.setattr(Datacenter,"FLOORAREA_SHARE",fraction)
    share = remainder.county_share()
    assert share.to_dict() == pytest.approx(expected)
    assert remainder.county_energy(2018).sum() == pytest.approx(remainder.remainder_energy(2018))

def test_atlas_not_read_by_default(inventory,monkeypatch):
    """The atlas is only used when the fraction is less than 1"""
    def fail():
        raise AssertionError("atlas read")
    monkeypatch.setattr(remainder,"atlas_area",fail)
    remainder.county_share()

@pytest.mark.parametrize("fraction",[-0.1,1.1,float("nan")])
def test_invalid_share(inventory,monkeypatch,fraction):
    """A fraction outside 0 to 1 is refused"""
    monkeypatch.setattr(Datacenter,"FLOORAREA_SHARE",fraction)
    with pytest.raises(ValueError):
        remainder.county_share()

def test_atlas_area():
    """Listed sites, repeated rows, land area with buildings, and Puerto Rico are left out"""
    columns = ["id","FIPS","sqft","lon","lat","xmin","xmax","ymin","ymax"]
    building = pd.DataFrame([
        ["1","51107",100.0,-77.5,39.0,0,0,0,0],
        ["1","51107",100.0,-77.5,39.0,0,0,0,0], # repeated
        ["2","51107",900.0,-77.6,39.0,0,0,0,0], # listed
        ["3","72127",500.0,-66.0,18.4,0,0,0,0], # Puerto Rico
        ],columns=columns)
    campus = pd.DataFrame([
        ["4","51107",5000.0,-77.5,39.0,-77.51,-77.49,38.99,39.01], # has a building
        ["5","06085",1000.0,-122.0,37.4,-122.01,-121.99,37.39,37.41], # has none
        ["2","06085",1000.0,-122.5,37.4,-122.51,-122.49,37.39,37.41], # not the listed building
        ],columns=columns)
    matches = pd.DataFrame({"atlas_id":["2"],"type":["building"],"data_center":["X"]})
    area = remainder._atlas_area(building,campus,matches)
    assert area.to_dict() == pytest.approx({"51107":100.0,"06085":2000*remainder.CAMPUS_RATIO})

def test_atlas_matches():
    """Every match names a data center in the inventory"""
    matches = pd.read_csv(remainder.ATLAS_MATCHES,dtype=str)
    assert not matches.duplicated(["atlas_id","type"]).any()
    assert set(matches["type"]) == {"building","campus"}
    listed = set()
    for year in (2018,2030):
        frame = pd.DataFrame(Datacenters.facilities(year,weather=False)).reset_index()
        for column in frame.select_dtypes(exclude="number"):
            listed |= set(frame[column].astype(str))
    assert set(matches["data_center"]) <= listed

def test_county_load(inventory):
    """The hourly load has the county's energy, and cooling that follows the weather"""
    _,calls = inventory
    data = remainder.county_load("CA","Alameda",2018)
    assert list(data.columns) == Datacenter.COLUMNS and len(data) == 8760
    assert calls == [None] # reference weather in 2018
    assert data["elec_total_MW"].sum() == pytest.approx(0.75*remainder.remainder_energy(2018))
    assert np.allclose(data["elec_total_MW"],data["elec_baseload_MW"]+data["elec_cooling_MW"])
    assert data["elec_baseload_MW"].nunique() == 1
    assert data.loc["2018-08","elec_cooling_MW"].mean() > data.loc["2018-01","elec_cooling_MW"].mean()
    assert (remainder.county_load("CA","Kern",2018) == 0).all().all()

def test_table(inventory,monkeypatch):
    """`Datacenter.table(unlisted=True)` returns the remainder by county"""
    monkeypatch.undo()
    monkeypatch.setattr(remainder,"county_energy",
        lambda year: pd.Series({"06001":8760.0,"51107":17520.0}))
    data = Datacenter.table(unlisted=True)["elec_total_MW"]
    assert data.to_dict() == {("CA","Alameda"):1.0,("VA","Loudoun"):2.0}
    assert Datacenter.table("VA",2018,unlisted=True)["elec_total_MW"].to_dict() == {"Loudoun":2.0}
    with pytest.raises(ValueError):
        Datacenter.table("XX",unlisted=True)

# --- Commercial, Total and Estimator -------------------------------------------------

def test_cbecs_computing():
    """The computing of the CBECS "other" activity and its HVAC are 26 of 70 TWh"""
    assert Commercial._computing_fraction()*70 == pytest.approx(21*70/57)

def _sectors(monkeypatch,index):
    """Synthetic cached sectors that show the state of the switch"""
    calls = []
    def sum_sectors(cls,state,county,fuel,refresh=False):
        calls.append(Datacenter.UNLISTED)
        data = pd.DataFrame({f"{fuel}_{x}_MW":1.0 for x in Total.SECTORS if x != "datacenter"},index=index)
        data[f"{fuel}_total_MW"] = data.sum(axis=1)
        return data
    monkeypatch.setattr(Total,"_sum_sectors",classmethod(sum_sectors))
    monkeypatch.setattr(Commercial,"CBECS",False) # tested in test_commercial_cbecs.py
    class Load(pd.DataFrame):
        """No listed data centers"""
        UNLISTED = True
        def __init__(self,state,county,year):
            super().__init__({"elec_total_MW":0.0,"nonelec_total_MW":0.0},index=index)
    monkeypatch.setattr(total_module,"Datacenter",Load)
    monkeypatch.setattr(total_module,"county_load",
        lambda state,county,year: pd.DataFrame({"elec_total_MW":2.0},index=index))
    return calls

def test_total(monkeypatch,tmp_path):
    """The remainder is added to commercial after the cache; off leaves the cache alone"""
    monkeypatch.setattr(Cache,"CACHEDIR",str(tmp_path))
    index = pd.date_range("2018-01-01",periods=24,freq="1h",tz="UTC",name="timestamp")
    calls = _sectors(monkeypatch,index)
    for _ in range(2): # built, then read from the cache
        data = Total("CA","Alameda",refresh=not calls)
        assert (data["elec_commercial_MW"] == 3.0).all()
        assert np.allclose(data["elec_total_MW"],data.drop(columns="elec_total_MW").sum(axis=1))
    assert len(calls) == 1
    path = Cache(package="loads",version=9,path=["CA","Alameda","T_elec_1h_sectors.csv.gz"]).pathname
    assert (pd.read_csv(path)["elec_commercial_MW"] == 1.0).all()

    monkeypatch.setattr(total_module.Datacenter,"UNLISTED",False)
    data = Total("CA","Alameda")
    assert (data["elec_commercial_MW"] == 1.0).all() and len(calls) == 2

    monkeypatch.setattr(total_module.Datacenter,"UNLISTED",True)
    assert (Total("CA","Alameda",fuel="nonelec",refresh=True)["nonelec_commercial_MW"] == 1.0).all()

def test_estimator(monkeypatch):
    """The remainder of each year is added to the estimate with the commercial sector"""
    def january(year):
        index = pd.date_range(f"{year}-01-01",f"{year}-02-01",freq="h",tz="UTC",inclusive="left",name="timestamp")
        hour = np.arange(len(index))
        noise = np.random.default_rng(year).normal(0,1,len(index))
        return pd.DataFrame({"temperature_degF":50+10*np.sin(2*np.pi*(hour-15)/24)+noise,
            "humidity_pc":60+10*np.cos(2*np.pi*hour/24)+noise},index=index)
    monkeypatch.setattr(estimator_module,"Weather",lambda state,county,year: january(year))
    monkeypatch.setattr(Estimator,"_load_sectors",classmethod(
        lambda cls,*args,**kwargs: (300+2*(january(2018)[["temperature_degF"]]-50)).set_axis(["elec_total_MW"],axis=1)))
    monkeypatch.setattr(estimator_module,"county_load",
        lambda state,county,year: pd.DataFrame({"elec_total_MW":float(year-2000)},index=january(year).index))

    def estimate(sectors):
        config = EstimatorConfig(sectors=sectors,harmonics=(0,0,2))
        return pd.concat([Estimator("Alameda CA",[x],config=config)["elec_total_MW"] for x in (2018,2020)])
    data = estimate(["commercial"])
    without = estimate(["residential"])
    added = (data - without).dropna()
    assert np.allclose(added.loc["2018"],18.0) and np.allclose(added.loc["2020"],20.0)
    monkeypatch.setattr(Datacenter,"UNLISTED",False)
    pd.testing.assert_series_equal(estimate(["commercial"]),without)
