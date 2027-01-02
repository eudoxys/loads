"""CBECS scaling of the commercial buildings (DESIGN decisions 3e and 3f)

The tests run offline with the checked-in factors and synthetic data.
"""
# pylint: disable=protected-access

import numpy as np
import pandas as pd
import pytest

import loads._commercial_cbecs as cbecs
import loads.total as total_module
from loads.commercial import Commercial
from loads.total import Total

def test_factors_file():
    """Every division has positive, finite factors, and every state a division"""
    data = pd.read_csv(cbecs.FACTORS,index_col=0)
    assert set(data.index) == set(cbecs.CBECS_BKWH)
    for column in ["factor_unlisted","factor_listed"]:
        assert np.isfinite(data[column]).all() and (data[column] > 0).all()
    assert sum(cbecs.CBECS_BKWH.values()) == 1195 # Table C13, national 1,196 rounded
    assert set(Commercial.CENSUS_REGIONS) == set(cbecs.DIVISIONS)

def test_state_factors_file():
    """Every contiguous state has positive, finite factors, and its division's"""
    data = pd.read_csv(cbecs.STATE_FACTORS,index_col=0)
    for column in ["factor_unlisted","factor_listed"]:
        assert np.isfinite(data[column]).all() and (data[column] > 0).all()
    assert set(data.index) >= set(cbecs.DIVISIONS) - {"AK","HI"}
    assert (data.division == data.index.map(cbecs.DIVISIONS)).all()
    for name,group in data.groupby("division"):
        assert group.sales_share.sum() == pytest.approx(1.0,abs=0.05), name
    assert (data.datacenter_GWh <= data.sales_GWh).all()

def test_factor_lookup(monkeypatch):
    """The factor follows the state or the division, and the data center switch"""
    monkeypatch.setattr(cbecs,"_factors",pd.DataFrame(
        {"factor_unlisted":[0.5],"factor_listed":[0.6]},index=["Pacific"]))
    monkeypatch.setattr(cbecs,"_state_factors",pd.DataFrame(
        {"factor_unlisted":[0.4],"factor_listed":[0.45]},index=["CA"]))
    assert cbecs.factor("CA",True) == 0.4
    assert cbecs.factor("CA",False) == 0.45
    assert cbecs.factor("CA",True,by_state=False) == 0.5
    assert cbecs.factor("OR",False) == 0.6 # no state factor: the division's
    assert cbecs.factor("AZ",True) == 1.0 # division not in the table
    assert cbecs.factor("PR",True) == 1.0 # no division

def test_scale(monkeypatch):
    """Only the electric columns are scaled, and the identities hold"""
    monkeypatch.setattr(cbecs,"factor",lambda state,unlisted,by_state=True: 2.0)
    index = pd.date_range("2018-01-01",periods=24,freq="1h",tz="UTC")
    frame = pd.DataFrame({"elec_baseload_MW":1.0,"elec_cooling_MW":0.5,"elec_heating_MW":0.5,
        "elec_total_MW":2.0,"elec_dg_MW":-0.25,"elec_net_MW":1.75,"nonelec_total_MW":3.0},index=index)
    out = Commercial._scale_cbecs(frame,"CA")
    assert np.allclose(out["elec_total_MW"],4.0)
    assert np.allclose(out["elec_net_MW"],3.75)
    assert np.allclose(out["elec_dg_MW"],-0.25)
    assert np.allclose(out["nonelec_total_MW"],3.0)

def test_calculate(monkeypatch):
    """The factor is the CBECS target over the modeled energy"""
    monkeypatch.setattr(cbecs,"_comstock_energy",lambda: pd.Series({"04013":50000.0,"06001":100000.0}))
    monkeypatch.setattr(cbecs,"_unmatched_energy",
        lambda unlisted: pd.Series({"04013":5000.0 - (1000.0 if unlisted else 0.0),"06001":0.0}))
    monkeypatch.setattr(cbecs,"_public_buildings",lambda: pd.Series({"AZ":7000.0,"CA":2000.0}))
    monkeypatch.setattr(cbecs,"_commercial_sales",lambda: pd.Series({"AZ":30000.0,"CA":100000.0}))
    result = cbecs.calculate()
    mountain = result.loc["Mountain"]
    assert mountain.computing_GWh == pytest.approx(1000.0)
    assert mountain.coverage == pytest.approx(1.0) # AZ has all the Mountain sales here
    assert mountain.factor_unlisted == pytest.approx((95000 - 7000 - 1000) / 54000)
    assert mountain.factor_listed == pytest.approx((95000 - 7000) / 55000)
    pacific = result.loc["Pacific"]
    assert pacific.factor_listed == pytest.approx((137000 - 2000) / 100000)
    assert result.loc["New England"].factor_listed == 1.0 # nothing modeled

def test_calculate_states(monkeypatch):
    """The division's CBECS energy is split by sales less listed data centers"""
    monkeypatch.setattr(cbecs,"_comstock_energy",lambda: pd.Series({"04013":50000.0,"32003":10000.0}))
    monkeypatch.setattr(cbecs,"_unmatched_energy",lambda unlisted: pd.Series({"04013":0.0,"32003":0.0}))
    monkeypatch.setattr(cbecs,"_public_buildings",lambda: pd.Series({"AZ":2000.0,"NV":1000.0}))
    monkeypatch.setattr(cbecs,"_commercial_sales",lambda: pd.Series({"AZ":30000.0,"NV":12000.0}))
    monkeypatch.setattr(cbecs,"_datacenter_sales",lambda: pd.Series({"NV":2000.0}))
    result = cbecs.calculate_states()
    assert result.loc["NV","sales_share"] == pytest.approx(10000 / 40000)
    assert result.loc["AZ","cbecs_GWh"] == pytest.approx(95000 * 0.75)
    assert result.loc["NV","factor_listed"] == pytest.approx((95000 * 0.25 - 1000) / 10000)
    assert result.loc["AZ","factor_listed"] == pytest.approx((95000 * 0.75 - 2000) / 50000)
    assert "CO" not in result.index # no ComStock buildings here

def test_total_after_cache(monkeypatch,tmp_path):
    """`Total` scales the commercial buildings after the cache is read"""
    from cache import Cache # pylint: disable=import-outside-toplevel
    monkeypatch.setattr(Cache,"CACHEDIR",str(tmp_path))
    index = pd.date_range("2018-01-01",periods=24,freq="1h",tz="UTC",name="timestamp")
    def sum_sectors(cls,state,county,fuel,refresh=False):
        data = pd.DataFrame({f"{fuel}_{x}_MW":1.0 for x in Total.SECTORS if x != "datacenter"},index=index)
        data[f"{fuel}_commercial_MW"] = 3.0 # 2.0 of buildings and 1.0 of public services
        data[f"{fuel}_total_MW"] = data.sum(axis=1)
        return data
    monkeypatch.setattr(Total,"_sum_sectors",classmethod(sum_sectors))
    class Load(pd.DataFrame):
        """No data centers"""
        UNLISTED = False
        def __init__(self,state,county,year):
            super().__init__({"elec_total_MW":0.0,"nonelec_total_MW":0.0},index=index)
    monkeypatch.setattr(total_module,"Datacenter",Load)
    class Buildings(pd.DataFrame):
        """Synthetic unscaled commercial buildings"""
        CBECS = True
        CBECS_BY_STATE = True
        def __init__(self,state,county,dgen=None,cbecs=None):
            assert cbecs is False
            super().__init__({"elec_total_MW":2.0},index=index)
    monkeypatch.setattr(total_module,"Commercial",Buildings)
    monkeypatch.setattr(cbecs,"factor",lambda state,unlisted,by_state=True: 1.5)
    for refresh in [True,False]: # built, then read from the cache
        data = Total("CA","Alameda",refresh=refresh)
        assert np.allclose(data["elec_commercial_MW"],4.0)
        assert np.allclose(data["elec_total_MW"],data.drop(columns="elec_total_MW").sum(axis=1))
    Buildings.CBECS = False
    assert np.allclose(Total("CA","Alameda")["elec_commercial_MW"],3.0)
