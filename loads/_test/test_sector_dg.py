"""Sector DG from the `dgen` package (issue #76)

`Residential` and `Commercial` replace the ResStock/ComStock PV in
`elec_dg_MW` with the `dgen` DG of their sector unless `dgen=False`. These
tests run offline: the sector cache files are synthetic and `dgen.DG` is
replaced by a subclass that returns a synthetic DG frame, so the real
`dgen.DG.merge` is exercised.
"""
# pylint: disable=redefined-outer-name

import os

import numpy as np
import pandas as pd
import pytest

import dgen
from cache import Cache

import loads._sector_dg as sector_dg
import loads.estimator as estimator_module
from loads.residential import Residential
from loads.commercial import Commercial
from loads.estimator import Estimator

STATE,COUNTY = "CA","Alameda"

COLUMNS = [
    "elec_baseload_MW","elec_cooling_MW","elec_heating_MW","elec_dg_MW",
    "elec_total_MW","elec_net_MW","nonelec_baseload_MW","nonelec_cooling_MW",
    "nonelec_heating_MW","nonelec_total_MW",
    ]

INDEX = pd.date_range("2018-01-01",periods=8760,freq="1h",tz="UTC",name="timestamp")

DG_MW = {"residential":-2.0,"commercial":-1.0,"industrial":-0.5,"other":0.0}
"""Synthetic sector DG (MW) during daylight hours"""

def _sector_frame(seed:int) -> pd.DataFrame:
    """Synthetic sector frame with a positive stock PV, as ResStock/ComStock give it"""
    rng = np.random.default_rng(seed)
    data = pd.DataFrame(rng.uniform(10,100,(len(INDEX),len(COLUMNS))).round(4),
        index=INDEX,columns=COLUMNS)
    data["elec_dg_MW"] = rng.uniform(0,5,len(INDEX)).round(4)
    data["elec_total_MW"] = data[["elec_baseload_MW","elec_cooling_MW","elec_heating_MW"]].sum(axis=1)
    data["elec_net_MW"] = data["elec_total_MW"] - data["elec_dg_MW"]
    return data

class _FakeDG(dgen.DG): # pylint: disable=too-many-ancestors
    """`dgen.DG` that returns a synthetic DG frame instead of simulating it"""
    calls = []
    def __init__(self,state,county,year=2018,**kwargs): # pylint: disable=super-init-not-called
        _FakeDG.calls.append((state,county,year,kwargs))
        years = [year] if isinstance(year,int) else list(year)
        index = pd.DatetimeIndex([],tz="UTC")
        for y in years:
            index = index.append(pd.date_range(f"{y}-01-01",periods=8760,freq="1h",tz="UTC"))
        daylight = ((index.hour >= 16) & (index.hour < 24)).astype(float)
        data = {f"elec_dg_{x}_MW":y * daylight for x,y in DG_MW.items()}
        data["elec_dg_MW"] = sum(data.values())
        pd.DataFrame.__init__(self,data,index=index.rename("timestamp"))

@pytest.fixture
def caches(tmp_path,monkeypatch):
    """Local cache with synthetic `R.csv.gz` and `C.csv.gz`, and a synthetic `dgen.DG`"""
    cachedir = str(tmp_path)
    expected = {}
    for name,version,seed in [("R",1,1),("C",2,2)]:
        folder = os.path.join(cachedir,"loads",str(version),STATE,COUNTY)
        os.makedirs(folder)
        expected[name] = _sector_frame(seed)
        expected[name].to_csv(os.path.join(folder,f"{name}.csv.gz"),index=True,header=True)
    monkeypatch.setattr(Cache,"CACHEDIR",cachedir)
    monkeypatch.setattr(Residential,"CACHEDIR",cachedir)
    monkeypatch.setattr(Commercial,"CACHEDIR",cachedir)
    monkeypatch.setattr(Commercial,"UNMATCHED",False)
    monkeypatch.setattr(Commercial,"CBECS",False) # tested in test_commercial_cbecs.py
    monkeypatch.setattr(dgen,"DG",_FakeDG)
    _FakeDG.calls = []
    return expected

@pytest.mark.parametrize("cls,name,sector",[
    (Residential,"R","residential"),
    (Commercial,"C","commercial"),
    ])
def test_dgen_replaces_stock_pv(caches,cls,name,sector):
    """By default `elec_dg_MW` is the sector's `dgen` DG and net load follows it"""
    stock = caches[name]
    data = pd.DataFrame(cls(STATE,COUNTY))

    assert _FakeDG.calls and _FakeDG.calls[0][:3] == (STATE,COUNTY,[2018])
    assert data.index.name == "timestamp" and len(data) == 8760
    expected_dg = _FakeDG(STATE,COUNTY,2018)[f"elec_dg_{sector}_MW"].values
    np.testing.assert_allclose(data["elec_dg_MW"],expected_dg)
    assert (data["elec_dg_MW"] <= 0).all()
    np.testing.assert_allclose(data["elec_net_MW"],data["elec_total_MW"] + data["elec_dg_MW"],atol=1e-4)
    assert data["elec_dg_MW"].sum() == pytest.approx(DG_MW[sector] * 8 * 365)

    # the gross load and the other columns are those of the cache file
    other = [x for x in COLUMNS if x not in ("elec_dg_MW","elec_net_MW")]
    pd.testing.assert_frame_equal(data[other],stock[other],check_freq=False)

@pytest.mark.parametrize("cls,name",[(Residential,"R"),(Commercial,"C")])
@pytest.mark.parametrize("how",["argument","attribute"])
def test_stock_pv_kept(caches,monkeypatch,cls,name,how):
    """`dgen=False` (or `DGEN=False`) keeps the ResStock/ComStock PV and never calls `dgen`"""
    if how == "argument":
        data = pd.DataFrame(cls(STATE,COUNTY,dgen=False))
    else:
        monkeypatch.setattr(cls,"DGEN",False)
        data = pd.DataFrame(cls(STATE,COUNTY))
    assert not _FakeDG.calls
    pd.testing.assert_frame_equal(data[COLUMNS],caches[name][COLUMNS],check_freq=False)

def test_cache_file_not_changed(caches,tmp_path):
    """The DG replacement is not written to the sector cache files"""
    path = os.path.join(str(tmp_path),"loads","1",STATE,COUNTY,"R.csv.gz")
    before = pd.read_csv(path,index_col=[0])
    Residential(STATE,COUNTY)
    pd.testing.assert_frame_equal(pd.read_csv(path,index_col=[0]),before)

def test_replace_dg_sign_and_sector(caches,monkeypatch):
    """`replace_dg` makes DG nonpositive whatever the sign `dgen` gives, and checks the sector"""
    data = caches["R"]
    with pytest.raises(ValueError,match="sector"):
        sector_dg.replace_dg(data,STATE,COUNTY,"other") # not in any sector frame (#82)
    with pytest.raises(ValueError,match="share"):
        sector_dg.replace_dg(data,STATE,COUNTY,"industrial",share=1.5)

    class _PositiveDG(_FakeDG): # pylint: disable=too-many-ancestors
        """DG with the wrong sign"""
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs)
            for column in self.columns:
                self[column] = -self[column]
    monkeypatch.setattr(dgen,"DG",_PositiveDG)
    out = sector_dg.replace_dg(data,STATE,COUNTY,"residential")
    assert (out["elec_dg_MW"] <= 0).all() and out["elec_dg_MW"].min() == -2.0
    np.testing.assert_allclose(out["elec_net_MW"],out["elec_total_MW"] - 2.0 * (out.index.hour >= 16),atol=1e-4)

@pytest.mark.parametrize("enduse,expected",[
    ("elec_total_MW",False),
    ("nonelec_total_MW",False),
    ("elec_net_MW",True),
    ("elec_dg_MW",True),
    ])
def test_estimator_uses_dgen_only_for_dg(monkeypatch,enduse,expected):
    """`Estimator` asks for the sector DG only when its `enduse` depends on it"""
    seen = []
    def sector(state,county,*,dgen=None,**kwargs): # pylint: disable=unused-argument
        seen.append(dgen)
        return pd.DataFrame({enduse:1.0},index=INDEX)
    monkeypatch.setattr(estimator_module,"Residential",sector)
    monkeypatch.setattr(estimator_module,"Commercial",sector)
    data = Estimator._load_sectors(["residential","commercial"],STATE,COUNTY,enduse, # pylint: disable=protected-access
        public_services=False)
    assert seen == [expected,expected]
    assert np.allclose(data[enduse],2.0)
