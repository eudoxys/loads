"""`Industrial` and `Agricultural` from `eudoxys/industry` (issue #82)

The tests run offline: `industry.Inventory` and `industry.QPC` are replaced
by synthetic tables, the legacy NREL modules read a synthetic national table,
the cache archives are disabled, and `dgen.DG` is the synthetic DG of
`test_sector_dg.py`, so the real `dgen.DG.merge` is exercised.
"""
# pylint: disable=redefined-outer-name,protected-access

import warnings

import numpy as np
import pandas as pd
import pytest

import dgen
import industry
import cache.cache as cache_module
from cache import Cache

import loads._industry_load as industry_load
from loads import industry as industry_module
from loads import agriculture as agriculture_module
from loads.industry import Industry
from loads.agriculture import Agriculture
from loads.industrial import Industrial
from loads.agricultural import Agricultural
from loads._test.test_sector_dg import _FakeDG, DG_MW

STATE,COUNTY,FIPS = "CA","Alameda","06001"
OTHER = "06003" # Alpine CA: not in the synthetic inventory

ENERGY = {"1111":8760.0*2,"112120":8760.0,"331110":8760.0*30,"212221":8760.0*7}
"""Synthetic county electricity (MWh/yr) by NAICS code: 3 MW agricultural,
37 MW industrial on average"""

NONELEC_MW = {"industry":50.0,"agriculture":4.0}
"""Synthetic NREL average non-electric load of the legacy modules (MW)"""

SALES_MWH = 1e8
"""Synthetic CA EIA-861 industrial sales after the default water deduction"""

def _water_mwh() -> float:
    """CA `public_services` water supply and wastewater energy (MWh)"""
    return float(industry_load.water_energy()["CA"])

def _fake_state_sales(year): # pylint: disable=unused-argument
    """EIA industrial sales such that the default deduction leaves `SALES_MWH` in CA"""
    return pd.Series({"CA":SALES_MWH+industry_load.DEFAULT_WATER_SHARE*_water_mwh(),"NV":5e6})

class _FakeInventory(pd.DataFrame):
    """`industry.Inventory` with the synthetic county energy, scaled by the CA
    sales it is given over `SALES_MWH`"""
    calls = []
    sales = []
    def __init__(self,year,*,sales=None,refresh=False): # pylint: disable=unused-argument
        _FakeInventory.calls.append(year)
        _FakeInventory.sales.append(sales)
        factor = 1.0 if sales is None else sales["CA"]/SALES_MWH
        data = pd.DataFrame({"fips":FIPS,"naics":list(ENERGY),
            "elec_MWh":[x*factor for x in ENERGY.values()]})
        data["base_MWh"] = data["elec_MWh"]
        super().__init__(data.set_index(["fips","naics"]).sort_index())

class _FakeQPC(pd.DataFrame):
    """`industry.QPC` with one group: 80 plant hours a week (16 hours on weekdays)"""
    def __init__(self,year,*,refresh=False): # pylint: disable=unused-argument
        data = pd.DataFrame({"group":"3311","quarter":[1,2,3,4],
            "utilization_pct":[70.0,75.0,80.0,75.0],"hours_per_week":80.0})
        super().__init__(data.set_index(["group","quarter"]))

def _legacy_table(nonelec:float) -> pd.DataFrame:
    """Legacy module national table (average MW by state and county)"""
    index = pd.MultiIndex.from_tuples([(STATE,COUNTY),(STATE,"Alpine")],names=["state","county"])
    return pd.DataFrame({"nonelec_total_MW":[nonelec,0.0],"elec_net_MW":[1.0,0.0]},index=index)

@pytest.fixture
def sources(tmp_path,monkeypatch):
    """Synthetic `industry` sources, legacy tables and DG; empty local cache, no archive"""
    cachedir = str(tmp_path)
    monkeypatch.setattr(Cache,"CACHEDIR",cachedir)
    monkeypatch.setattr(Industrial,"CACHEDIR",cachedir)
    monkeypatch.setattr(cache_module,"ARCHIVES",[])
    monkeypatch.setattr(cache_module,"DEPRECATED_ARCHIVES",[])
    monkeypatch.setattr(industry,"Inventory",_FakeInventory)
    monkeypatch.setattr(industry,"QPC",_FakeQPC)
    monkeypatch.setattr(industry.inventory,"state_sales",_fake_state_sales)
    monkeypatch.setattr(industry_load,"sales_year",lambda year: year)
    monkeypatch.setattr(industry_load,"_INVENTORY",{})
    monkeypatch.setattr(industry_load,"_QPC",{})
    monkeypatch.setattr(industry_load,"_REFRESHED",set())
    monkeypatch.setattr(industry_module,"CACHE",_legacy_table(NONELEC_MW["industry"]))
    monkeypatch.setattr(agriculture_module,"CACHE",_legacy_table(NONELEC_MW["agriculture"]))
    monkeypatch.setattr(dgen,"DG",_FakeDG)
    _FakeDG.calls = []
    _FakeInventory.calls = []
    _FakeInventory.sales = []
    return cachedir

def test_columns_and_index(sources): # pylint: disable=unused-argument
    """Both sectors have the `Commercial` columns on the UTC hours of the year"""
    for cls in (Industrial,Agricultural):
        data = cls(STATE,COUNTY,dgen=False)
        assert list(data.columns) == industry_load.COLUMNS
        assert len(data) == 8760 and data.index.name == "timestamp"
        assert str(data.index.tz) == "UTC" and data.index[0] == pd.Timestamp("2018-01-01",tz="UTC")
        for column in ["elec_cooling_MW","elec_heating_MW","elec_dg_MW",
                "nonelec_cooling_MW","nonelec_heating_MW"]:
            assert (data[column] == 0).all()
        assert np.allclose(data["elec_total_MW"],data["elec_baseload_MW"])
        assert np.allclose(data["elec_net_MW"],data["elec_total_MW"])
    assert len(Industrial(STATE,COUNTY,year=2020,dgen=False)) == 8784

def test_energy_split_by_naics(sources): # pylint: disable=unused-argument
    """NAICS 11 is agricultural, the rest industrial, and each is counted once"""
    ind = Industrial(STATE,COUNTY,dgen=False)["elec_total_MW"].sum()
    agr = Agricultural(STATE,COUNTY,dgen=False)["elec_total_MW"].sum()
    farm = sum(y for x,y in ENERGY.items() if x.startswith("11"))
    assert agr == pytest.approx(farm,rel=1e-6)
    assert ind == pytest.approx(sum(ENERGY.values())-farm,rel=1e-6)

def test_shapes(sources): # pylint: disable=unused-argument
    """Agriculture and mining are flat; manufacturing follows the QPC schedule in
    local standard time (Pacific, so operation starts at 14:00 UTC)"""
    agr = Agricultural(STATE,COUNTY,dgen=False)["elec_total_MW"]
    assert np.allclose(agr,agr.iloc[0])
    ind = Industrial(STATE,COUNTY,dgen=False)["elec_total_MW"]
    assert ind.std() > 0
    monday = ind.loc["2018-01-08"] # a Monday in quarter 1
    assert monday.iloc[14] > monday.iloc[13] # 06:00 PST start
    # local Saturday (08:00 UTC to 08:00 UTC): not operating at 80 hours a week
    weekend = ind.loc["2018-01-13 08:00":"2018-01-14 07:00"]
    assert np.allclose(weekend,weekend.min())

def test_nonelec_from_legacy_shaped(sources): # pylint: disable=unused-argument
    """Non-electric load is the legacy NREL average shaped like the electric load,
    and reading it issues no deprecation warning"""
    with warnings.catch_warnings():
        warnings.simplefilter("error",DeprecationWarning)
        ind = Industrial(STATE,COUNTY,dgen=False)
        agr = Agricultural(STATE,COUNTY,dgen=False)
    assert ind["nonelec_total_MW"].mean() == pytest.approx(NONELEC_MW["industry"],rel=1e-4)
    assert agr["nonelec_total_MW"].mean() == pytest.approx(NONELEC_MW["agriculture"],rel=1e-4)
    ratio = ind["nonelec_total_MW"] / ind["elec_total_MW"]
    assert np.allclose(ratio,ratio.iloc[0],rtol=1e-3)

def test_county_without_inventory(sources): # pylint: disable=unused-argument
    """A county with no inventory energy has zero load and gives the DG to `Industrial`"""
    data = Industrial(STATE,"Alpine",dgen=False)
    assert (data["elec_total_MW"] == 0).all() and (data["nonelec_total_MW"] == 0).all()
    assert Industrial.share(STATE,"Alpine") == 1.0
    assert Agricultural.share(STATE,"Alpine") == 0.0

def test_industrial_dg_split(sources): # pylint: disable=unused-argument
    """The `dgen` industrial DG is split by annual electricity (issue #82, decision 10d)"""
    ind = Industrial(STATE,COUNTY)
    agr = Agricultural(STATE,COUNTY)
    farm = sum(y for x,y in ENERGY.items() if x.startswith("11"))
    share = farm / sum(ENERGY.values())
    assert Agricultural.share(STATE,COUNTY) == pytest.approx(share)
    assert Industrial.share(STATE,COUNTY) + Agricultural.share(STATE,COUNTY) == pytest.approx(1.0)
    expected = _FakeDG(STATE,COUNTY,2018)["elec_dg_industrial_MW"]
    np.testing.assert_allclose(ind["elec_dg_MW"]+agr["elec_dg_MW"],expected,atol=2e-4)
    np.testing.assert_allclose(agr["elec_dg_MW"],share*expected,atol=1e-4)
    for data in (ind,agr):
        assert (data["elec_dg_MW"] <= 0).all()
        np.testing.assert_allclose(data["elec_net_MW"],
            data["elec_total_MW"]-np.abs(data["elec_dg_MW"]),atol=2e-4)

def test_other_dg_in_no_sector(sources,monkeypatch): # pylint: disable=unused-argument
    """The `dgen` other DG is not in `Industrial` or `Agricultural` (decision 10d)"""
    monkeypatch.setitem(DG_MW,"other",-0.25)
    total = Industrial(STATE,COUNTY)["elec_dg_MW"] + Agricultural(STATE,COUNTY)["elec_dg_MW"]
    expected = _FakeDG(STATE,COUNTY,2018)["elec_dg_industrial_MW"]
    np.testing.assert_allclose(total,expected,atol=2e-4)

def test_dgen_false_and_class_default(sources,monkeypatch): # pylint: disable=unused-argument
    """`dgen=False` and `DGEN=False` leave `elec_dg_MW` at zero without calling `dgen`"""
    assert (Industrial(STATE,COUNTY,dgen=False)["elec_dg_MW"] == 0).all()
    monkeypatch.setattr(Industrial,"DGEN",False)
    assert (Agricultural(STATE,COUNTY)["elec_dg_MW"] == 0).all()
    assert not _FakeDG.calls

def test_negative_net_load_not_clipped(sources,monkeypatch): # pylint: disable=unused-argument
    """Net load is negative where the DG exceeds the load; it is not clipped"""
    monkeypatch.setitem(DG_MW,"industrial",-1000.0)
    data = Industrial(STATE,COUNTY)
    assert (data["elec_net_MW"] < 0).any()
    np.testing.assert_allclose(data["elec_net_MW"],
        data["elec_total_MW"]-np.abs(data["elec_dg_MW"]),atol=2e-4)

def test_cache_is_read(sources,monkeypatch): # pylint: disable=unused-argument
    """The second construction reads `I_2018.csv.gz`/`A_2018.csv.gz` instead of the sources"""
    first = Industrial(STATE,COUNTY,dgen=False)
    Agricultural(STATE,COUNTY,dgen=False)
    def fail(*args,**kwargs):
        raise AssertionError("built from source")
    monkeypatch.setattr(industry_load,"_INVENTORY",{})
    monkeypatch.setattr(industry,"Inventory",fail)
    second = Industrial(STATE,COUNTY,dgen=False)
    np.testing.assert_allclose(second.values,first.values)
    Agricultural(STATE,COUNTY,dgen=False)
    with pytest.raises(AssertionError,match="built from source"):
        Industrial(STATE,COUNTY,dgen=False,refresh=True)

def test_refresh_downloads_sources_once(sources): # pylint: disable=unused-argument
    """`refresh=True` reads each `industry` source again only once per process"""
    Industrial(STATE,COUNTY,dgen=False,refresh=True)
    Agricultural(STATE,COUNTY,dgen=False,refresh=True)
    assert _FakeInventory.calls == [2018]

def test_invalid_location(sources): # pylint: disable=unused-argument
    """Invalid states and counties raise `AssertionError`"""
    with pytest.raises(AssertionError):
        Industrial("XX",COUNTY)
    with pytest.raises(AssertionError):
        Industrial(STATE,"Nowhere",dgen=False)

def test_makeargs():
    """The CLI passes `state`, `county`, `year` and `refresh`"""
    args = Industrial.makeargs(state=STATE,county=COUNTY,year=2020,dataset="industrial",dg=False)
    assert args == {"state":STATE,"county":COUNTY,"year":2020}

def test_legacy_modules_are_deprecated(sources): # pylint: disable=unused-argument
    """The legacy modules still work and issue a `DeprecationWarning`"""
    with pytest.warns(DeprecationWarning,match="loads.industrial.Industrial"):
        data = Industry(STATE,COUNTY)
    assert float(data.loc["nonelec_total_MW"].values[0]) == NONELEC_MW["industry"]
    with pytest.warns(DeprecationWarning,match="loads.agricultural.Agricultural"):
        Agriculture(STATE,COUNTY)

def test_table(sources): # pylint: disable=unused-argument
    """`table()` gives the average load of every county with load, without DG"""
    ind = Industrial.table(STATE)
    agr = Agricultural.table(STATE)
    assert list(ind.columns) == industry_load.TABLE_COLUMNS and ind.index.name == "county"
    farm = sum(y for x,y in ENERGY.items() if x.startswith("11"))
    assert ind.loc[COUNTY,"elec_total_MW"] == pytest.approx((sum(ENERGY.values())-farm)/8760)
    assert agr.loc[COUNTY,"elec_total_MW"] == pytest.approx(farm/8760)
    assert ind.loc[COUNTY,"nonelec_total_MW"] == NONELEC_MW["industry"]
    assert "Alpine" not in ind.index # no load in either source
    hourly = Industrial(STATE,COUNTY,dgen=False)["elec_total_MW"].mean()
    assert ind.loc[COUNTY,"elec_total_MW"] == pytest.approx(hourly,rel=1e-6)
    national = Industrial.table()
    assert list(national.index.names) == ["state","county"]
    assert national.loc[(STATE,COUNTY),"elec_total_MW"] == ind.loc[COUNTY,"elec_total_MW"]
    with pytest.raises(AssertionError):
        Industrial.table("XX")
    assert not _FakeDG.calls

def test_cli_tables(sources): # pylint: disable=unused-argument
    """The CLI prints the table without `-C` and the hourly load with it"""
    import argparse # pylint: disable=import-outside-toplevel
    from loads.cli import _getdata # pylint: disable=import-outside-toplevel
    args = argparse.Namespace(dataset="agricultural",state=STATE,county=None,year=None,
        building_type=None,dg=False,refresh=False,precision=3)
    pd.testing.assert_frame_equal(_getdata(args),Agricultural.table(STATE).round(3))
    args.county = COUNTY
    assert len(_getdata(args)) == 8760

def test_water_deduction(sources): # pylint: disable=unused-argument
    """The industrial-billed water share comes out of the EIA industrial sales
    before scaling (decision 4d), and `public_services` is not changed"""
    Industrial(STATE,COUNTY,dgen=False)
    sales = _FakeInventory.sales[-1]
    assert sales["CA"] == pytest.approx(SALES_MWH)
    assert sales["NV"] == pytest.approx(5e6-0.5*float(industry_load.water_energy()["NV"]))
    reduced = industry_load.industrial_sales(2018,share=1.0)
    assert reduced["CA"] == pytest.approx(SALES_MWH-0.5*_water_mwh())
    assert industry_load.industrial_sales(2018,share={"CA":0.0})["CA"] == \
        pytest.approx(SALES_MWH+0.5*_water_mwh())
    with pytest.raises(ValueError,match="between 0 and 1"):
        industry_load.water_shares(1.5)

def test_water_share_setting(sources,monkeypatch): # pylint: disable=unused-argument
    """`WATER_SHARE` changes the scaled load, is not cached, and leaves the default cache alone"""
    default = Industrial(STATE,COUNTY,dgen=False)["elec_total_MW"].sum()
    monkeypatch.setattr(Industrial,"WATER_SHARE",0.0)
    none = Industrial(STATE,COUNTY,dgen=False)["elec_total_MW"].sum()
    factor = (SALES_MWH+0.5*_water_mwh())/SALES_MWH
    assert none == pytest.approx(default*factor,rel=1e-5)
    farm = Agricultural(STATE,COUNTY,dgen=False)["elec_total_MW"].sum()
    assert farm == pytest.approx(factor*sum(y for x,y in ENERGY.items() if x.startswith("11")),rel=1e-5)
    monkeypatch.setattr(Industrial,"WATER_SHARE",None)
    assert Industrial(STATE,COUNTY,dgen=False)["elec_total_MW"].sum() == pytest.approx(default)

def test_water_deduction_clipped(sources,monkeypatch): # pylint: disable=unused-argument
    """A deduction larger than the sales leaves zero"""
    monkeypatch.setattr(industry.inventory,"state_sales",lambda year: pd.Series({"CA":1.0}))
    assert industry_load.industrial_sales(2018)["CA"] == 0.0

# --- data centers billed as industrial (issue #92, decision 4e) ------------------

DATACENTER_MWH = 2e7
"""Synthetic industrial-billed data center energy of CA in 2019 (MWh)"""

@pytest.fixture
def datacenters(sources,monkeypatch): # pylint: disable=unused-argument
    """Synthetic table: CA in 2018 and 2019, NV never"""
    table = pd.DataFrame({"year":[2018,2019,2019],"state":"CA",
        "industrial_MWh":[1e7,DATACENTER_MWH-5e6,5e6]})
    monkeypatch.setattr(industry_load._industrial_datacenters,"read",lambda: table)

def test_datacenter_deduction(datacenters): # pylint: disable=unused-argument
    """Data centers come out of the sales of their state only, for the year of the sales"""
    for year,energy in ((2018,1e7),(2019,DATACENTER_MWH)):
        with_,without = (industry_load.industrial_sales(year,datacenters=x) for x in (False,True))
        assert (with_-without)["CA"] == pytest.approx(energy)
        assert (with_-without)["NV"] == 0.0

def test_datacenter_energy_years(datacenters,caplog): # pylint: disable=unused-argument
    """The last year holds after the table; before it nothing is taken out, with a warning"""
    assert industry_load.datacenter_energy(2030)["CA"] == DATACENTER_MWH
    assert not caplog.records
    assert industry_load.datacenter_energy(2017).empty
    assert "before 2018" in caplog.text

def test_datacenter_deduction_uses_the_sales_year(datacenters,monkeypatch): # pylint: disable=unused-argument
    """Sales that fall back to an earlier year are reduced by that year's data centers"""
    monkeypatch.setattr(industry_load,"sales_year",lambda year: 2018)
    with_,without = (industry_load.industrial_sales(2019,datacenters=x) for x in (False,True))
    assert (with_-without)["CA"] == pytest.approx(1e7)

def test_datacenter_deduction_clipped(datacenters,monkeypatch,caplog): # pylint: disable=unused-argument
    """A deduction larger than the sales leaves zero, with a warning"""
    monkeypatch.setattr(industry.inventory,"state_sales",lambda year: pd.Series({"CA":1.5e7,"NV":5e6}))
    assert industry_load.industrial_sales(2019,share=0.0)["CA"] == 0.0
    assert "CA" in caplog.text and "NV" not in caplog.text

def test_datacenter_setting(datacenters,monkeypatch): # pylint: disable=unused-argument
    """`DATACENTERS=False` restores the scaling, is inherited, and is not cached"""
    reduced = {x:x(STATE,COUNTY,dgen=False)["elec_total_MW"].sum() for x in (Industrial,Agricultural)}
    monkeypatch.setattr(Industrial,"DATACENTERS",False)
    for cls,value in reduced.items():
        full = cls(STATE,COUNTY,dgen=False)["elec_total_MW"].sum()
        assert value == pytest.approx(full*(1-1e7/SALES_MWH),rel=1e-5)
        table = cls.table(STATE,2018).loc[COUNTY,"elec_total_MW"]
        assert table == pytest.approx(full/8760,rel=1e-5)
    monkeypatch.setattr(Industrial,"DATACENTERS",True)
    for cls,value in reduced.items():
        assert cls(STATE,COUNTY,dgen=False)["elec_total_MW"].sum() == pytest.approx(value)

def test_datacenter_table():
    """The checked-in table matches its definition and the Oregon total of #92"""
    module = industry_load._industrial_datacenters
    table = module.read()
    assert list(table.columns) == module.COLUMNS
    assert (table["industrial_MWh"] > 0).all()
    assert not table.duplicated(["year","utility_id"]).any()
    for utility,(state,facility,(first,last),_,method) in module.UTILITIES.items():
        rows = table[table["utility_id"] == utility]
        assert list(rows["year"]) == list(range(first,last+1))
        assert set(rows["state"]) == {state} and set(rows["facility"]) == {facility}
        assert set(rows["method"]) == {method}
    assert industry_load.datacenter_energy(2018)["OR"] == pytest.approx(1.964e9/1e3,rel=1e-3)

@pytest.mark.network
def test_datacenter_table_from_eia(monkeypatch):
    """One year of the table is rebuilt from the EIA-861 sales (downloads one file)"""
    module = industry_load._industrial_datacenters
    monkeypatch.setattr(module,"UTILITIES",{x:(y[0],y[1],(2022,2022),*y[3:])
        for x,y in module.UTILITIES.items() if y[2][0] <= 2022 <= y[2][1]})
    table = module.read()
    expected = table[table["year"] == 2022].set_index("utility_id")["industrial_MWh"].sort_index()
    result = module.compile_table().set_index("utility_id")["industrial_MWh"].sort_index()
    pd.testing.assert_series_equal(result,expected,check_dtype=False)
