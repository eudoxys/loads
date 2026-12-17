"""Floorarea county selection tests (offline)"""

import os

import pandas as pd
from cache import Cache

from loads.floorarea import Floorarea

def _synthetic_floorarea(tmp_path,monkeypatch):
    """Write a synthetic floor area cache file into a temporary cache folder"""
    monkeypatch.setattr(Floorarea,"CACHEDIR",str(tmp_path))
    monkeypatch.setattr(Cache,"CACHEDIR",str(tmp_path))
    cache = Cache(f"floorarea_{Floorarea.YEAR}.csv.gz",package="loads",version=0)
    os.makedirs(os.path.dirname(cache.pathname),exist_ok=True)
    pd.DataFrame({
        "ST": ["MS","MS","MS"],
        "FIPS": [28001,28001,28055],
        "BUILDING_TYPE": ["office","retail","no_match"],
        "FLOORAREA": [1000.0,2000.0,1400.0],
        }).to_csv(cache.pathname,index=False,header=True,compression="gzip")

def test_single_row_county(tmp_path,monkeypatch):
    """A county with one floor area row returns a frame (issue #72)"""
    _synthetic_floorarea(tmp_path,monkeypatch)
    data = Floorarea("MS","Issaquena")
    assert isinstance(data,pd.DataFrame)
    assert list(data.columns) == ["BUILDING_TYPE","FLOORAREA"]
    assert list(data.index) == [("MS","28055")]
    assert data.BUILDING_TYPE.tolist() == [""]
    assert data.FLOORAREA.tolist() == [1400.0]
    assert data.set_index("BUILDING_TYPE").FLOORAREA.sum() == 1400.0

def test_multi_row_county(tmp_path,monkeypatch):
    """A county with several floor area rows keeps the same shape"""
    _synthetic_floorarea(tmp_path,monkeypatch)
    data = Floorarea("MS","Adams")
    assert list(data.columns) == ["BUILDING_TYPE","FLOORAREA"]
    assert list(data.index) == [("MS","28001")]*2
    assert data.FLOORAREA.sum() == 3000.0
