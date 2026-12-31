"""Data center load (issue #49, DESIGN decision 21)

The tests run offline. `Datacenter` reads the inventory in the `datacenters`
package with caller-supplied weather; `Estimator` runs a real TSGAM fit on one
synthetic January with a synthetic data center load; the calibrations use a
synthetic frame and panel with a fixed data center load.
"""
# pylint: disable=redefined-outer-name,protected-access,unused-argument

import numpy as np
import pandas as pd
import pytest
from datacenters import Datacenters

import loads.estimator as estimator_module
import loads.total as total_module
from loads.calibrate import (Calibrate, CalibrateConfig, CalibrationError,
    CalibrateNet, CalibrateTotal)
from loads.datacenter import Datacenter
from loads.estimator import Estimator, EstimatorConfig, EstimatorError
from loads.total import Total

# --- Datacenter ------------------------------------------------------------------

def _weather(year=2024):
    """Weather of a year: hot afternoons, cold winters"""
    index = pd.date_range(f"{year}-01-01",f"{year+1}-01-01",freq="1h",inclusive="left",tz="UTC")
    hour = np.arange(len(index))
    return pd.DataFrame({
        "temperature_degF":55-30*np.cos(2*np.pi*hour/8766)+10*np.sin(2*np.pi*(hour-15)/24),
        "humidity_pc":60.0},index=index)

def test_it_load():
    """Without weather the load is the flat IT load of the inventory, by year"""
    data = Datacenter("VA","Prince William",year=[2023,2024],weather=False)
    assert list(data.columns) == Datacenter.COLUMNS
    assert len(data) == 8760+8784 and data.index.name == "timestamp" and str(data.index.tz) == "UTC"
    for year in (2023,2024):
        expected = Datacenters("VA","Prince William",year=year,weather=False).loc["elec_total_MW"].iloc[0]
        assert np.allclose(data.loc[str(year),"elec_total_MW"],expected)
    assert data["elec_total_MW"].iloc[-1] > 0

def test_cooling(monkeypatch):
    """With weather, cooling is added and follows the temperature"""
    monkeypatch.setattr("datacenters.cooling.get_weather",lambda state,county,year:_weather())
    data = Datacenter("VA","Prince William",year=2024)
    it_load = Datacenter("VA","Prince William",year=2024,weather=False)["elec_total_MW"]
    assert (data["elec_baseload_MW"] >= it_load).all()
    assert np.allclose(data["elec_total_MW"],data["elec_baseload_MW"]+data["elec_cooling_MW"])
    assert data.loc["2024-07","elec_cooling_MW"].mean() > data.loc["2024-01","elec_cooling_MW"].mean()

@pytest.mark.parametrize("state,county,year",[
    ("CA","Alameda",2025), # no facility
    ("MS","Madison",2024), # facility not operating yet
    ("VA","Prince William",2015), # before the inventories
    ])
def test_zero(monkeypatch,state,county,year):
    """Zero load reads no weather"""
    def fail(*args,**kwargs):
        raise AssertionError("weather read")
    monkeypatch.setattr("datacenters.cooling.get_weather",fail)
    data = Datacenter(state,county,year=year)
    assert (data == 0).all().all() and len(data) == (8784 if year == 2024 else 8760)

def test_reference_year():
    """The training year has listed data centers, but none in the Alameda CA example"""
    data = Datacenter.table(year=Total.TRAINING_YEAR,weather=False)["elec_total_MW"]
    assert data[("OR","Wasco")] > 0 # Google at The Dalles
    assert ("CA","Alameda") not in data.index

def test_invalid_county():
    """Invalid counties are refused, as by the other sectors"""
    with pytest.raises(AssertionError):
        Datacenter("VA","Nowhere")

# --- Total -----------------------------------------------------------------------

def test_total_adds_datacenters_after_the_cache(monkeypatch,tmp_path):
    """A cached file without data centers is completed when it is read"""
    from cache import Cache # pylint: disable=import-outside-toplevel
    monkeypatch.setattr(Cache,"CACHEDIR",str(tmp_path))
    index = pd.date_range("2018-01-01",periods=24,freq="1h",tz="UTC",name="timestamp")
    others = [f"elec_{x}_MW" for x in Total.SECTORS if x != "datacenter"]
    frame = pd.DataFrame({**{x:1.0 for x in others},"elec_total_MW":float(len(others))},index=index)
    path = Cache(package="loads",version=9,path=["CA","Alameda","T_elec_1h_sectors.csv.gz"]).pathname
    frame.to_csv(path)
    class Load(pd.DataFrame):
        """Synthetic load of the listed data centers"""
        UNLISTED = True
        def __init__(self,state,county,year):
            super().__init__({"elec_total_MW":2.0},index=index)
    monkeypatch.setattr(total_module,"Datacenter",Load)
    monkeypatch.setattr(total_module.Commercial,"CBECS",False) # tested in test_commercial_cbecs.py
    monkeypatch.setattr(total_module,"county_load", # none unlisted
        lambda state,county,year:pd.DataFrame({"elec_total_MW":0.0},index=index))
    data = Total("CA","Alameda")
    assert list(data.columns) == list(Total.COLUMNS)
    assert (data["elec_datacenter_MW"] == 2.0).all()
    assert np.allclose(data["elec_total_MW"],len(others)+2.0)
    assert "elec_datacenter_MW" not in pd.read_csv(path).columns

# --- Estimator -------------------------------------------------------------------

def _january(year):
    index = pd.date_range(f"{year}-01-01",f"{year}-02-01",freq="h",tz="UTC",inclusive="left",name="timestamp")
    hours = np.arange(len(index))
    rng = np.random.default_rng(year)
    return pd.DataFrame({
        "temperature_degF":50+10*np.sin(2*np.pi*(hours-15)/24)+rng.normal(0,1,len(index)),
        "humidity_pc":60+10*np.cos(2*np.pi*hours/24)+rng.normal(0,3,len(index))},index=index)

@pytest.fixture
def offline(monkeypatch):
    """Synthetic weather, training data and data centers (synthetic, zero in 2018)"""
    calls = []
    def sectors(cls,sectors,state,county,enduse,public_services=True):
        x = _january(2018)
        return pd.DataFrame({enduse:300+2*(x["temperature_degF"]-50)},index=x.index)
    def datacenter(state,county,*,year,weather):
        calls.append((year,weather))
        index = _january(year).index
        load = 0.0 if year == 2018 else 100.0*(year-2018)
        return pd.DataFrame({"elec_total_MW":load,"elec_cooling_MW":load/10},index=index)
    datacenter.UNLISTED = False # see test_datacenter_remainder.py
    monkeypatch.setattr(estimator_module,"Weather",lambda state,county,year:_january(year))
    monkeypatch.setattr(Estimator,"_load_sectors",classmethod(sectors))
    monkeypatch.setattr(estimator_module,"Datacenter",datacenter)
    return calls

FIT = {"harmonics":(0,0,2)}
WITHOUT = [x for x in estimator_module.SECTORS if x != "datacenter"]

def test_estimator_adds_datacenters(offline):
    """The load of each year is added to the prediction; leaving the sector out restores it"""
    for year,load in ((2018,0.0),(2020,200.0),(2021,300.0)):
        data = Estimator("Warren IA",[year],config=EstimatorConfig(**FIT))
        base = Estimator("Warren IA",[year],config=EstimatorConfig(**FIT,sectors=WITHOUT))
        assert list(data.columns) == ["temperature_degF","humidity_pc","elec_datacenter_MW","elec_total_MW"]
        assert list(base.columns) == ["temperature_degF","humidity_pc","elec_total_MW"]
        assert (data["elec_datacenter_MW"] == load).all()
        assert np.allclose(data["elec_total_MW"],base["elec_total_MW"]+load,equal_nan=True)
    assert offline == [(x,x) for x in (2018,2020,2021)] # cooling uses the weather year of the prediction

def test_estimator_enduse_and_samples(offline):
    """The part of the enduse is added, zero for others, and to every sample"""
    data = Estimator("Warren IA",[2020],config=EstimatorConfig(**FIT,enduse="elec_cooling_MW"))
    assert (data["elec_datacenter_MW"] == 20.0).all()
    data = Estimator("Warren IA",[2020],config=EstimatorConfig(**FIT,enduse="nonelec_total_MW"))
    assert (data["nonelec_datacenter_MW"] == 0.0).all()
    args = {**FIT,"samples":2,"percentile":None}
    data = Estimator("Warren IA",[2020],config=EstimatorConfig(**args))
    base = Estimator("Warren IA",[2020],config=EstimatorConfig(**args,sectors=WITHOUT))
    for name in ("sample_0","sample_1"):
        assert np.allclose(data[name],base[name]+200.0,equal_nan=True)

def test_estimator_datacenter_only(offline):
    """There is nothing to train on"""
    with pytest.raises(EstimatorError,match="not predicted"):
        Estimator("Warren IA",[2020],config=EstimatorConfig(sectors=["datacenter"]))

# --- calibration -----------------------------------------------------------------

SECTORS = ["elec_residential_MW","elec_commercial_MW","elec_datacenter_MW"]
MONTH = pd.DatetimeIndex(["2020-08-01"],tz="UTC")

@pytest.fixture(scope="module")
def frame():
    """August 2020 frame with DG and a data center load that varies with cooling"""
    index = pd.date_range("2020-08-01","2020-09-01",freq="1h",inclusive="left",tz="UTC",name="timestamp")
    hour = np.arange(len(index))
    data = pd.DataFrame({
        "elec_residential_MW":60*(1.4+np.sin(2*np.pi*(hour-18)/24)),
        "elec_commercial_MW":50*(1.3+np.sin(2*np.pi*(hour-14)/24)),
        "elec_datacenter_MW":80+8*np.sin(2*np.pi*(hour-15)/24)},index=index)
    data["elec_total_MW"] = data[SECTORS].sum(axis=1)
    data["elec_dg_MW"] = -25*np.clip(np.sin(2*np.pi*(hour-14)/24),0,None)
    data["elec_net_MW"] = data["elec_total_MW"]+data["elec_dg_MW"]
    return data

def _targets(net):
    """Calibration data for each method: 10% more than the estimate"""
    day = net.resample("1D")
    return {
        "energy":{"energy":1.1*net.sum()},
        "energypeak":{"energy":1.1*net.sum(),"peak":1.1*net.max()},
        "peaks":{"peaks":pd.DataFrame({"max":1.1*day.max(),"min":1.1*day.min()})},
        "hourly":{"demand":1.1*net},
        }

@pytest.mark.parametrize("method",["energy","energypeak","peaks","hourly"])
def test_calibrate_holds_datacenters(frame,method):
    """The data centers are unchanged and the whole meets the target"""
    net = frame["elec_net_MW"]
    target = _targets(net)[method]
    result = Calibrate(frame,CalibrateConfig(**target))
    assert list(result.columns) == list(frame.columns)
    for name in ("elec_datacenter_MW","elec_dg_MW"):
        assert np.allclose(result[name],frame[name])
    assert np.allclose(result[SECTORS].sum(axis=1),result["elec_total_MW"])
    assert np.allclose(result["elec_net_MW"],result["elec_total_MW"]-np.abs(result["elec_dg_MW"]))
    ratio = result["elec_residential_MW"]/frame["elec_residential_MW"]
    assert np.allclose(ratio,result["elec_commercial_MW"]/frame["elec_commercial_MW"])
    if method == "energy":
        assert np.isclose(result["elec_net_MW"].sum(),target["energy"])
    elif method == "energypeak":
        assert np.isclose(result["elec_net_MW"].sum(),target["energy"],rtol=5e-3)
        assert result["elec_net_MW"].max() <= target["peak"]*(1+1e-6)
    elif method == "peaks":
        assert np.allclose(result["elec_net_MW"].resample("1D").max(),target["peaks"]["max"])
        assert np.allclose(result["elec_net_MW"].resample("1D").min(),target["peaks"]["min"])
    else:
        assert np.allclose(result["elec_net_MW"],target["demand"])

def test_calibrate_target_below_datacenters(frame):
    """A target the data centers alone exceed can't be met"""
    fixed = frame["elec_datacenter_MW"]
    with pytest.raises(CalibrationError):
        Calibrate(frame,CalibrateConfig(energy=0.5*fixed.sum()))
    with pytest.raises(CalibrationError,match="fixed load"):
        Calibrate(frame,CalibrateConfig(demand=0.3*fixed))

COUNTIES = ["Warren IA","Polk IA","Sarpy NE"]

@pytest.fixture(scope="module")
def panel(frame):
    """Net load, PV and data centers of three counties, two with data centers"""
    index = frame.index
    hour = np.arange(len(index))
    rest = pd.DataFrame({x:100*(k+1)*(1.5+np.sin(2*np.pi*(hour+2*k)/24)) for k,x in enumerate(COUNTIES)},index=index)
    pv = pd.DataFrame({"Polk IA":20*np.clip(np.sin(2*np.pi*(hour-14)/24),0,None)},index=index)
    fixed = pd.DataFrame({"Warren IA":90.0+5*np.sin(2*np.pi*hour/24),"Sarpy NE":60.0},index=index)
    total = rest.add(fixed,fill_value=0.0)[COUNTIES]
    return total,pv,fixed

def _panel_targets(net):
    states = pd.DataFrame({"IA":[1.1*net[COUNTIES[:2]].sum().sum()],"NE":[1.1*net["Sarpy NE"].sum()]},index=MONTH)
    whole = net.sum(axis=1)
    return {
        "energy":{"energy":(1.1*net.sum()).to_dict()},
        "energypeak":{"energy":states,"peak":{"ALL":1.1*whole.max()},"energy_weight":1000.0},
        "peaks":_targets(whole)["peaks"],
        "hourly":{"demand":1.1*whole},
        }

@pytest.mark.parametrize("method",["energy","energypeak","peaks","hourly"])
def test_calibrate_panel_holds_fixed(panel,method):
    """`fixed` stays in each county's load; targets are met by the rest; Net agrees with Total"""
    total,pv,fixed = panel
    net = total.sub(pv,fill_value=0.0)[COUNTIES]
    target = _panel_targets(net)[method]
    config = CalibrateConfig(**target,dg=pv,fixed=fixed)
    result = CalibrateTotal(total,config)
    fixed = fixed.reindex(columns=COUNTIES).fillna(0.0)
    assert np.allclose(result.fixed,fixed)
    assert np.allclose(CalibrateNet(net,config),result.net,atol=1e-3)
    assert ((result.total-fixed) >= -1e-6).all().all()
    calibrated = result.net
    if method == "energy":
        assert np.allclose(calibrated.sum(),1.1*net.sum())
        # the rest of each county keeps its shape, so the fixed load did not move
        ratio = (result.total-fixed)/(total-fixed)
        assert np.allclose(ratio,ratio.iloc[0])
        assert np.allclose(result.calibration.parameters["fixed_MWh"],fixed.sum())
    elif method == "energypeak":
        assert np.allclose(calibrated["Sarpy NE"].sum(),target["energy"]["NE"].iloc[0],rtol=5e-3)
        assert calibrated.sum(axis=1).max() <= target["peak"]["ALL"]*(1+1e-6)
        # each county's rest is an affine map of its own estimate
        for name in COUNTIES:
            x,y = (total-fixed)[name],(result.total-fixed)[name]
            assert np.allclose(y,np.polyval(np.polyfit(x,y,1),x),atol=1e-3)
    elif method == "peaks":
        assert np.allclose(calibrated.sum(axis=1).resample("1D").max(),target["peaks"]["max"])
    else:
        assert np.allclose(calibrated.sum(axis=1),target["demand"])

def test_fixed_errors(panel):
    """The fixed load must be a nonnegative part of the load, given to a panel"""
    total,_,fixed = panel
    energy = total.sum().to_dict()
    for bad,match in ((-fixed,"nonnegative"),(10*fixed,"exceed"),(fixed.iloc[1:],"missing"),
            (fixed.rename(columns={"Sarpy NE":"Cass NE"}),"not in load")):
        with pytest.raises(CalibrationError,match=match):
            CalibrateTotal(total,CalibrateConfig(energy=energy,fixed=bad))
    with pytest.raises(CalibrationError,match="panels"):
        Calibrate(total[["Polk IA"]].set_axis(["elec_total_MW"],axis=1),CalibrateConfig(energy=1.0,fixed=fixed))

