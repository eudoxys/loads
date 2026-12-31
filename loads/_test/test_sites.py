"""Site loads in `Total` (issue #77, DESIGN decision 22)

The tests run offline with synthetic county loads.
"""
# pylint: disable=protected-access,redefined-outer-name

import numpy as np
import pandas as pd
import pytest

import loads._sites as sites
from loads.total import Total

INDEX = pd.date_range("2018-01-01",periods=48,freq="1h",tz="UTC",name="timestamp")

ENERGY = {"A":480.0,"B":960.0,"C":2400.0} # industrial MWh of the three counties

@pytest.fixture
def synthetic(monkeypatch):
    """A state "XX" with three counties and flat industrial loads"""
    def frame(county):
        data = pd.DataFrame({f"elec_{x}_MW":1.0 for x in sites.SECTORS},index=INDEX)
        data["elec_industrial_MW"] = ENERGY[county] / len(INDEX)
        data["elec_total_MW"] = data.sum(axis=1)
        return data
    monkeypatch.setattr(sites,"counties",lambda state: sorted(ENERGY))
    monkeypatch.setattr(Total,"_state_energy",
        classmethod(lambda cls,state,sector: pd.Series({x:frame(x)[f"elec_{sector}_MW"].sum() for x in ENERGY})))
    monkeypatch.setattr(Total,"_naics_energy",
        classmethod(lambda cls,state,county,sector: pd.Series({"212234":ENERGY[county]/4,"331":ENERGY[county]/4})))
    Total.remove_sites()
    yield frame
    Total.remove_sites()

def correct(frame,county):
    """`Total`'s site step on a synthetic county frame"""
    data,records = sites.apply(frame(county),"XX",county,Total._SITES,
        Total._state_energy,Total._naics_energy)
    assert np.allclose(data["elec_total_MW"],data.drop(columns="elec_total_MW").sum(axis=1))
    return data,records

def test_state_total_kept(synthetic):
    """The site's county gets the site; the state total does not change"""
    Total.add_site("XX","A",1200.0,name="mine",replaces="212234",source="test")
    out = {x:correct(synthetic,x)[0]["elec_industrial_MW"].sum() for x in ENERGY}
    assert sum(out.values()) == pytest.approx(sum(ENERGY.values()))
    factor = (3840 - 1200) / (3840 - 120)
    assert out["A"] == pytest.approx(1200 + factor * 360)
    assert out["C"] == pytest.approx(factor * 2400)
    data,records = correct(synthetic,"C")
    assert records[0]["replaced_MWh"] == pytest.approx(120)
    assert records[0]["factor"] == pytest.approx(factor)
    assert records[0]["county_change_MWh"] == pytest.approx(factor * 2400 - 2400)
    assert np.allclose(data["elec_residential_MW"],1.0) # other sectors unchanged

def test_two_sites_and_mwh(synthetic):
    """Several sites, a replaced energy in MWh and a site with nothing replaced"""
    Total.add_site("XX","A",600.0,name="one",replaces=480.0)
    Total.add_site("XX","B",300.0,name="two")
    out = {x:correct(synthetic,x)[0]["elec_industrial_MW"].sum() for x in ENERGY}
    assert sum(out.values()) == pytest.approx(3840)
    factor = (3840 - 900) / (3840 - 480)
    assert out["A"] == pytest.approx(600)
    assert out["B"] == pytest.approx(300 + factor * 960)

def test_shapes(synthetic):
    """Flat, monthly, sector and hourly shapes keep the site energy"""
    load = synthetic("A")["elec_industrial_MW"]
    hourly = pd.Series(np.arange(len(INDEX),dtype=float),index=INDEX)
    for shape in [None,"flat","sector",[1.0] + [0.0] * 11,hourly]:
        site = {"name":"x","energy_MWh":100.0,"shape":shape}
        values = sites.profile(site,INDEX,load)
        assert values.sum() == pytest.approx(100.0)
        assert (values >= 0).all()
    assert sites.profile({"name":"x","energy_MWh":100.0,"shape":hourly},INDEX,load).iloc[0] == 0.0

def test_errors(synthetic):
    """Bad arguments and inconsistent site data are refused"""
    with pytest.raises(ValueError):
        Total.add_site("XX","A",-1.0)
    with pytest.raises(ValueError):
        Total.add_site("XX","A",1.0,sector="datacenter")
    with pytest.raises(ValueError):
        Total.add_site("XX","A",1.0,shape=[1.0,2.0])
    with pytest.raises(AssertionError):
        Total.add_site("XX","Z",1.0)
    Total.add_site("XX","A",5000.0,name="too big")
    with pytest.raises(ValueError,match="more than the state"):
        correct(synthetic,"B")
    Total.remove_sites()
    Total.add_site("XX","A",100.0,name="replaces too much",replaces=1000.0)
    with pytest.raises(ValueError,match="replaces"):
        correct(synthetic,"A")
    Total.remove_sites()
    Total.add_site("XX","A",100.0,sector="commercial",replaces="212234")
    with pytest.raises(ValueError,match="NAICS"):
        correct(synthetic,"A")

def test_registry(synthetic,tmp_path):
    """Names are unique; sites are listed, read from CSV and removed"""
    Total.add_site("XX","A",100.0,name="x")
    Total.add_site("XX","B",200.0,name="x")
    assert len(Total.sites()) == 1 and Total.sites().iloc[0]["county"] == "B"
    csvfile = tmp_path / "sites.csv"
    pd.DataFrame({"state":["XX","XX"],"county":["A","C"],"energy_MWh":[10.0,20.0],
        "name":["a","c"],"replaces_naics":["212234",None],"replaces_MWh":[None,5.0]}).to_csv(csvfile,index=False)
    Total.read_sites(str(csvfile))
    table = Total.sites().set_index("name")
    assert table.loc["a","replaces"] == "212234" and table.loc["c","replaces"] == 5.0
    assert table.loc["a","sector"] == "industrial"
    Total.remove_sites(name="a")
    assert sorted(Total.sites()["name"]) == ["c","x"]
    Total.remove_sites(state="XX")
    assert Total.sites().empty

def test_total_applies_sites(monkeypatch,tmp_path,synthetic):
    """`Total` applies the sites of its state after the cache is read, unless `sites=False`"""
    import loads.total as total_module # pylint: disable=import-outside-toplevel
    from cache import Cache # pylint: disable=import-outside-toplevel
    monkeypatch.setattr(Cache,"CACHEDIR",str(tmp_path))
    def sum_sectors(cls,state,county,fuel,refresh=False):
        data = synthetic(county).drop(columns="elec_datacenter_MW",errors="ignore")
        return data.rename(columns=lambda x: x.replace("elec_",f"{fuel}_"))
    monkeypatch.setattr(Total,"_sum_sectors",classmethod(sum_sectors))
    class Load(pd.DataFrame):
        """No data centers"""
        UNLISTED = False
        def __init__(self,state,county,year):
            super().__init__({"elec_total_MW":0.0,"nonelec_total_MW":0.0},index=INDEX)
    monkeypatch.setattr(total_module,"Datacenter",Load)
    monkeypatch.setattr(total_module.Commercial,"CBECS",False)
    Total.add_site("YY","A",1.0) # another state: no change
    assert Total("XX","A").attrs["sites"] == []
    Total.add_site("XX","A",1200.0,name="mine",replaces="212234")
    data = Total("XX","A")
    assert data["elec_industrial_MW"].sum() == pytest.approx(1200 + 360 * 2640 / 3720)
    assert data.attrs["sites"][0]["name"] == "mine"
    assert Total("XX","A",sites=False)["elec_industrial_MW"].sum() == pytest.approx(480)
    assert Total("XX","A",fuel="nonelec").attrs["sites"] == []
