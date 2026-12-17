"""Test that agricultural energy is counted once

The NREL county inventory (NLR #97) reports NAICS 11 (agriculture) energy in
the industry file and again in the agriculture file, where each county and
industry has one row per end use plus subtotal rows that repeat the sum of
the end-use rows. `Industry` leaves out NAICS 11 and `Agriculture` leaves out
the subtotal rows, so `Industry + Agriculture` equals the industry file total.

The tests run offline on small synthetic source files written in the same
layout as the NREL files.
"""

import numpy as np
import pandas as pd
import pytest

from loads import industry as industry_module
from loads import agriculture as agriculture_module
from loads.industry import Industry
from loads.agriculture import Agriculture

FIPS = 6001 # Alameda CA
TBTU = 1e12 * 0.2931 / 1e6 / 365.2425 / 24
"""MW per TBtu/y, as converted by `Industry` and `Agriculture`"""

INDUSTRY = pd.DataFrame({
    "fips_matching": [FIPS,FIPS,FIPS],
    "naics": [1111,11212,311421],
    "subsector": [11,11,31],
    "Coal": [0.0,0.0,0.5],
    "Coke_and_breeze": [0.0,0.0,0.0],
    "Diesel": [0.2,0.1,0.0],
    "LPG_NGL": [0.05,0.0,0.0],
    "Natural_gas": [0.0,0.0,1.0],
    "Net_electricity": [0.3,0.1,2.0],
    "Other": [0.0,0.0,0.0],
    "Residual_fuel_oil": [0.0,0.0,0.0],
    })
"""Two NAICS 11 industries and one food manufacturer"""

ENDUSES = {
    # end use: share of each NAICS 11 industry's energy
    "Facility Lighting": 0.25,
    "Machine Drive": 0.5,
    "Other Process Use": 0.25,
    }
SUBTOTALS = {
    "Direct Uses-Total Process": ["Machine Drive","Other Process Use"],
    "Direct Uses-Total Nonprocess": ["Facility Lighting"],
    "Indirect Uses-Boiler Fuel": [],
    }

def _agriculture() -> pd.DataFrame:
    """End-use and subtotal rows for the NAICS 11 rows of `INDUSTRY`"""
    columns = ["Diesel","LPG_NGL","Natural_gas","Net_electricity","Residual_fuel_oil"]
    rows = []
    for _,row in INDUSTRY[INDUSTRY.subsector == 11].iterrows():
        for enduse,share in ENDUSES.items():
            rows.append({"fips_matching":FIPS,"naics":row.naics,"Enduse":enduse,
                **{x:row[x]*share for x in columns}})
        for subtotal,parts in SUBTOTALS.items():
            share = sum(ENDUSES[x] for x in parts)
            rows.append({"fips_matching":FIPS,"naics":row.naics,"Enduse":subtotal,
                **{x:row[x]*share for x in columns}})
    return pd.DataFrame(rows)

def _value(data:pd.DataFrame,column:str) -> float:
    """Value of `column` in a one-county frame (indexed by column name)"""
    return data.loc[column].iloc[0]

@pytest.fixture
def sources(tmp_path,monkeypatch):
    """Synthetic NREL sources and an empty cache"""
    industry = tmp_path / "industry_source.csv"
    agriculture = tmp_path / "agriculture_source.csv"
    INDUSTRY.to_csv(industry,index=False)
    _agriculture().to_csv(agriculture,index=False)
    cachedir = str(tmp_path / "cache")
    for module,cls,source in [(industry_module,Industry,industry),
            (agriculture_module,Agriculture,agriculture)]:
        monkeypatch.setattr(cls,"CACHEDIR",cachedir)
        monkeypatch.setattr(cls,"SOURCE",str(source))
        monkeypatch.setattr(module,"CACHE",None)

def test_industry_excludes_agriculture(sources):
    """`Industry` leaves out NAICS 11"""
    data = Industry("CA","Alameda",refresh=True)
    assert np.isclose(_value(data,"elec_net_MW"),2.0*TBTU)
    assert np.isclose(_value(data,"nonelec_total_MW"),1.5*TBTU)

def test_agriculture_counts_enduses_once(sources):
    """`Agriculture` leaves out the subtotal rows"""
    data = Agriculture("CA","Alameda",refresh=True)
    assert np.isclose(_value(data,"elec_net_MW"),0.4*TBTU)
    assert np.isclose(_value(data,"nonelec_total_MW"),0.35*TBTU)

def test_sectors_sum_to_source(sources):
    """`Industry + Agriculture` equals the industry source total"""
    total = _value(Industry("CA","Alameda",refresh=True),"elec_net_MW") \
        + _value(Agriculture("CA","Alameda",refresh=True),"elec_net_MW")
    assert np.isclose(total,INDUSTRY["Net_electricity"].sum()*TBTU)
