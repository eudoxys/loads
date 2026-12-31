"""Scale commercial building electricity to CBECS 2018 by census division

DESIGN decision 3e. `loads.commercial.Commercial` multiplies its electric load
by one factor for the census division of the county:

$$
    f_D = \\frac{c_D \\left(E_D - P_D - K_D\\right)}{M_D}
$$

where, for division $D$ (all values for 2018, GWh):

  - $E_D$ is the CBECS 2018 electricity of all commercial buildings
    (Table C13, `CBECS_BKWH`);

  - $P_D$ is the electricity of the public buildings that `public_services`
    adds to the commercial sector of `Total` (`PUBLIC_BUILDINGS`), which
    CBECS also counts;

  - $K_D$ is the CBECS "other" computing that the unlisted data centers of
    `Total` replace when `loads.datacenter.Datacenter.UNLISTED` is `True`
    (DESIGN decision 3d), and zero otherwise;

  - $c_D$ is the share of the division's EIA-861 commercial sales in states
    that have ComStock buildings (1.0 for every division in the 2018 data);

  - $M_D$ is the modeled building electricity of the division: the ComStock
    county intensity times the OpenEI floor area without apartments and
    unmatched buildings, plus `Commercial.unmatched_energy`, summed over the
    counties of the division.

$M_D$ is calculated from the ComStock AMY2018 release 1 building metadata,
which gives the same county energy as `Commercial` without the hourly
data. The factors are kept in `loads/commercial_cbecs.csv`. Run

    python3 -m loads._commercial_cbecs

to calculate them again (downloads the 83 MB ComStock metadata and the 2018
EIA-861 sales).

The factor corrects both the floor area and the intensity of the division
at once: it does not tell which of the two is wrong. It scales the electric
load of every hour, so the shape of each county is unchanged. Non-electric
load is not scaled.
"""

import os
import sys
import logging

import pandas as pd

_logger = logging.getLogger(__file__)

FACTORS = os.path.join(os.path.dirname(__file__),"commercial_cbecs.csv")
"""Division factors (see the module docstring)"""

YEAR = 2018
"""Year of CBECS and of the model"""

DIVISIONS = {
    **{x:"New England" for x in ["CT","ME","MA","NH","RI","VT"]},
    **{x:"Middle Atlantic" for x in ["NJ","NY","PA"]},
    **{x:"East North Central" for x in ["IL","IN","MI","OH","WI"]},
    **{x:"West North Central" for x in ["IA","KS","MN","MO","NE","ND","SD"]},
    **{x:"South Atlantic" for x in ["DE","DC","FL","GA","MD","NC","SC","VA","WV"]},
    **{x:"East South Central" for x in ["AL","KY","MS","TN"]},
    **{x:"West South Central" for x in ["AR","LA","OK","TX"]},
    **{x:"Mountain" for x in ["AZ","CO","ID","MT","NV","NM","UT","WY"]},
    **{x:"Pacific" for x in ["AK","CA","HI","OR","WA"]},
    }
"""Census division of each state"""

CBECS_BKWH = {
    "New England": 43,
    "Middle Atlantic": 146,
    "East North Central": 203,
    "West North Central": 94,
    "South Atlantic": 256,
    "East South Central": 65,
    "West South Central": 156,
    "Mountain": 95,
    "Pacific": 137,
    }
"""CBECS 2018 Table C13 electricity consumption (billion kWh) by census division"""

PUBLIC_BUILDINGS = ["public_assembly","public_order_safety","religious_worship"]
"""`public_services` categories that are CBECS building activities"""

COMSTOCK_METADATA = "https://oedi-data-lake.s3.amazonaws.com/nrel-pds-building-stock/"\
    "end-use-load-profiles-for-us-building-stock/2021/comstock_amy2018_release_1/"\
    "metadata/metadata.parquet"
"""ComStock AMY2018 release 1 building metadata"""

_factors = None
"""@private Factors read from `FACTORS`"""

def factor(state:str,unlisted:bool) -> float:
    """Get the CBECS factor of the census division of a state

    Arguments
    ---------

      - `state`: the state abbreviation

      - `unlisted`: the value of `loads.datacenter.Datacenter.UNLISTED`

    Returns
    -------

      - `float`: the factor $f_D$, or 1.0 for a state outside the divisions
    """
    global _factors # pylint: disable=global-statement
    if _factors is None:
        _factors = pd.read_csv(FACTORS,index_col=0)
    division = DIVISIONS.get(state)
    if division is None or division not in _factors.index:
        _logger.debug(f"{state=} has no CBECS division factor")
        return 1.0
    return float(_factors.loc[division,"factor_unlisted" if unlisted else "factor_listed"])

def _comstock_energy() -> pd.Series:
    """@private ComStock county building electricity (GWh), OpenEI floor area"""
    from loads.floorarea import Floorarea # pylint: disable=import-outside-toplevel
    data = pd.read_parquet(COMSTOCK_METADATA,columns=["in.nhgis_county_gisjoin",
        "in.sqft","weight","out.electricity.total.energy_consumption"])
    data.columns = ["gisjoin","sqft","weight","kwh"]
    data = data.dropna(subset=["gisjoin"])
    data["fips"] = data.gisjoin.str[1:3] + data.gisjoin.str[4:7]
    data = data.assign(area=data.sqft*data.weight,energy=data.kwh*data.weight)
    stock = data.groupby("fips")[["area","energy"]].sum()
    area = Floorarea()
    excluded = {"+".join(Floorarea.BUILDING_TYPES[x]) for x in ["apartment","no_match"]}
    area = area[~area.BUILDING_TYPE.isin(excluded)].groupby("FIPS").FLOORAREA.sum()
    return (stock.energy / stock.area * area.reindex(stock.index).fillna(0.0) / 1e6).rename("comstock_GWh")

def _unmatched_energy(unlisted:bool) -> pd.Series:
    """@private `Commercial.unmatched_energy` of every county (GWh)"""
    from loads.commercial import Commercial # pylint: disable=import-outside-toplevel
    from loads.datacenter import Datacenter # pylint: disable=import-outside-toplevel
    saved = Datacenter.UNLISTED
    try:
        Datacenter.UNLISTED = unlisted
        Commercial.unmatched_energy("CA","Alameda") # fills the table of all counties
        return Commercial._unmatched[unlisted] / 1000 # pylint: disable=protected-access
    finally:
        Datacenter.UNLISTED = saved

def _public_buildings() -> pd.Series:
    """@private `public_services` public building electricity by state (GWh)"""
    import public_services # pylint: disable=import-outside-toplevel
    path = os.path.join(os.path.dirname(public_services.__file__),"data","county_public_loads.csv")
    data = pd.read_csv(path,dtype={"fips":str})
    return data.groupby("ST")[[f"{x}_GWh" for x in PUBLIC_BUILDINGS]].sum().sum(axis=1)

def _commercial_sales() -> pd.Series:
    """@private EIA-861 commercial retail sales by state (GWh)"""
    from eia import Form861Sales # pylint: disable=import-outside-toplevel
    data = Form861Sales(YEAR)
    data = data[data.index.get_level_values("part").isin(["A","B","D"])]
    return data.groupby(level="state").com_energy_mwh.sum() / 1000

def calculate() -> pd.DataFrame:
    """Calculate the division factors

    Returns
    -------

      - `pd.DataFrame`: by division, the CBECS energy, public buildings,
        computing, ComStock coverage, modeled energy (GWh) and the factors
        with and without the unlisted data centers
    """
    comstock = _comstock_energy()
    unmatched = {x:_unmatched_energy(x) for x in [True,False]}
    public = _public_buildings()
    sales = _commercial_sales()
    from fips import Counties # pylint: disable=import-outside-toplevel
    counties = Counties()
    division = counties.set_index("FIPS").ST.map(DIVISIONS)
    rows = {}
    for name,bkwh in CBECS_BKWH.items():
        fips = division[division == name].index
        members = [x for x,y in DIVISIONS.items() if y == name]
        modeled = comstock.reindex(fips).fillna(0.0)
        covered = sorted(set(counties[counties.FIPS.isin(modeled[modeled > 0].index)].ST))
        total = sales.reindex(members).sum()
        coverage = sales.reindex(covered).sum() / total if total > 0 else 1.0
        row = {
            "cbecs_GWh": bkwh * 1000.0,
            "public_buildings_GWh": public.reindex(members).sum(),
            "computing_GWh": (unmatched[False] - unmatched[True]).reindex(fips).fillna(0.0).sum(),
            "coverage": coverage,
            "comstock_GWh": modeled.sum(),
            }
        for key,unlisted in [("unlisted",True),("listed",False)]:
            model = row["comstock_GWh"] + unmatched[unlisted].reindex(fips).fillna(0.0).sum()
            target = row["cbecs_GWh"] - row["public_buildings_GWh"] \
                - (row["computing_GWh"] if unlisted else 0.0)
            row[f"model_{key}_GWh"] = model
            row[f"factor_{key}"] = coverage * target / model if model > 0 else 1.0
        rows[name] = row
    result = pd.DataFrame(rows).T
    result.index.name = "division"
    return result

if __name__ == "__main__":

    if "--debug" in sys.argv:
        logging.basicConfig(level=logging.DEBUG)
    result = calculate()
    result.round(4).to_csv(FACTORS)
    print(result.round(3).to_string())
