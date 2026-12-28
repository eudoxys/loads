"""Commercial unmatched (non-ComStock) building load tests (offline, issue #79)"""

import os

import numpy as np
import pandas as pd
import pytest
from cache import Cache

from loads.commercial import Commercial
from loads.datacenter import Datacenter
from loads.floorarea import Floorarea

def _synthetic_floorarea(tmp_path,monkeypatch):
    """Write a synthetic national floor area cache file into a temporary cache folder"""
    monkeypatch.setattr(Floorarea,"CACHEDIR",str(tmp_path))
    monkeypatch.setattr(Commercial,"CACHEDIR",str(tmp_path))
    monkeypatch.setattr(Cache,"CACHEDIR",str(tmp_path))
    monkeypatch.setattr(Commercial,"_unmatched",{})
    cache = Cache(f"floorarea_{Floorarea.YEAR}.csv.gz",package="loads",version=0)
    os.makedirs(os.path.dirname(cache.pathname),exist_ok=True)
    pd.DataFrame({
        "ST": ["CA","CA","CA","NV","NY","IL","TX"],
        "FIPS": [6001,6001,6037,32031,36061,17031,48201],
        "BUILDING_TYPE": ["office","no_match","no_match","no_match","no_match","no_match","no_match"],
        "FLOORAREA": [1000.0,1.0,3.0,4.0,5.0,6.0,7.0],
        }).to_csv(cache.pathname,index=False,header=True,compression="gzip")

@pytest.mark.parametrize("unlisted",[False,True])
def test_unmatched_energy_allocation(tmp_path,monkeypatch,unlisted):
    """Regional CBECS energy is allocated by `no_match` floor area

    With `Datacenter.UNLISTED` the computing of the "other" activity is left
    out in every region (issue #92, DESIGN decision 3d).
    """
    _synthetic_floorarea(tmp_path,monkeypatch)
    monkeypatch.setattr(Datacenter,"UNLISTED",unlisted)
    other = 1 - Commercial._computing_fraction() if unlisted else 1.0
    west = Commercial.UNMATCHED_BKWH.loc["West"]
    northeast = Commercial.UNMATCHED_BKWH.loc["Northeast"]

    # vacant is suppressed in West and Northeast: national less published,
    # split by no_match floor area (West 8, Northeast 5)
    vacant = Commercial.UNMATCHED_NATIONAL_TBTU["vacant"] / 3.412 \
        - Commercial.UNMATCHED_BKWH.vacant.sum()
    west_mwh = (west.service + west.other * other + vacant * 8 / 13) * 1e6
    ne_mwh = (northeast.service + northeast.other * other + vacant * 5 / 13) * 1e6

    assert Commercial.unmatched_energy("CA","Alameda") == pytest.approx(west_mwh / 8)
    assert Commercial.unmatched_energy("CA","Los Angeles") == pytest.approx(west_mwh * 3 / 8)
    assert Commercial.unmatched_energy("NV","Washoe") == pytest.approx(west_mwh / 2)
    assert Commercial.unmatched_energy("NY","New York") == pytest.approx(ne_mwh)

    # a county with no no_match floor area gets zero
    assert Commercial.unmatched_energy("CA","Kern") == 0.0

    # the national total is the CBECS total (rounded regional values)
    total = Commercial.UNMATCHED_BKWH.service.sum() + Commercial.UNMATCHED_BKWH.other.sum() * other \
        + Commercial.UNMATCHED_NATIONAL_TBTU["vacant"] / 3.412
    assert Commercial._unmatched[unlisted].sum() == pytest.approx(total * 1e6)

def _frame(baseload=2.0,cooling=1.0,heating=1.0):
    """Synthetic 2018 Commercial frame"""
    index = pd.date_range("2018-01-01",periods=8760,freq="1h",tz="UTC")
    shape = 1 + 0.5 * np.sin(np.arange(8760) * 2 * np.pi / 24)
    data = pd.DataFrame({
        "elec_baseload_MW": baseload * shape,
        "elec_cooling_MW": cooling * shape,
        "elec_heating_MW": heating * shape,
        "elec_dg_MW": 0.0,
        "nonelec_total_MW": 1.0,
        },index=index)
    data["elec_total_MW"] = data[["elec_baseload_MW","elec_cooling_MW","elec_heating_MW"]].sum(axis=1)
    data["elec_net_MW"] = data["elec_total_MW"]
    return data

def test_add_unmatched_shape_and_totals():
    """The added energy follows the county shape and keeps the invariants"""
    data = _frame()
    out = Commercial._add_unmatched(data,8760.0) # 1 MW average
    assert out["elec_total_MW"].sum() == pytest.approx(data["elec_total_MW"].sum() + 8760.0,abs=1)
    np.testing.assert_allclose(out["elec_total_MW"] / data["elec_total_MW"],1.25,atol=1e-4)
    np.testing.assert_allclose(out["elec_total_MW"],
        out[["elec_baseload_MW","elec_cooling_MW","elec_heating_MW"]].sum(axis=1),atol=1e-3)
    np.testing.assert_allclose(out["elec_net_MW"],out["elec_total_MW"])
    pd.testing.assert_series_equal(out["nonelec_total_MW"],data["nonelec_total_MW"])

def test_add_unmatched_flat_without_comstock():
    """A county with no ComStock electric load gets a flat baseload"""
    data = _frame(0.0,0.0,0.0)
    out = Commercial._add_unmatched(data,8760.0)
    np.testing.assert_allclose(out["elec_baseload_MW"],1.0)
    np.testing.assert_allclose(out["elec_total_MW"],1.0)
    np.testing.assert_allclose(out["elec_net_MW"],1.0)

def test_add_unmatched_zero():
    """No energy leaves the frame unchanged"""
    data = _frame()
    pd.testing.assert_frame_equal(Commercial._add_unmatched(data,0.0),data)
