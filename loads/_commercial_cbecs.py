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

STATE_FACTORS = os.path.join(os.path.dirname(__file__),"commercial_cbecs_states.csv")
"""State factors (see the module docstring, *State factors*)"""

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

_state_factors = None
"""@private Factors read from `STATE_FACTORS`"""

def factor(state:str,unlisted:bool,by_state:bool=True) -> float:
    """Get the CBECS factor of a state

    Arguments
    ---------

      - `state`: the state abbreviation

      - `unlisted`: the value of `loads.datacenter.Datacenter.UNLISTED`

      - `by_state`: the factor $f_s$ of the state (default, DESIGN
        decision 3f), or the factor $f_D$ of its census division (decision
        3e)

    Returns
    -------

      - `float`: the factor, or 1.0 for a state outside the divisions
    """
    global _factors,_state_factors # pylint: disable=global-statement
    if by_state:
        if _state_factors is None:
            _state_factors = pd.read_csv(STATE_FACTORS,index_col=0)
        if state in _state_factors.index:
            return float(_state_factors.loc[state,"factor_unlisted" if unlisted else "factor_listed"])
        _logger.debug(f"{state=} has no CBECS state factor, using its division factor")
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

def _datacenter_sales() -> pd.Series:
    """@private Listed data center energy in the EIA-861 commercial sales by state (GWh)

    The listed data centers of `Total` (`loads.datacenter.Datacenter`) less
    those that utilities bill as industrial
    (`datacenters.Datacenters.industrial_MWh`), not less than zero.
    """
    from loads.datacenter import Datacenter # pylint: disable=import-outside-toplevel
    from datacenters import Datacenters # pylint: disable=import-outside-toplevel
    listed = Datacenter.table(year=YEAR,weather=False)["elec_total_MW"]
    listed = listed.groupby(level="state").sum() * 8.76 # GWh
    industrial = Datacenters.industrial_MWh(YEAR) / 1000
    return (listed - industrial.reindex(listed.index).fillna(0.0)).clip(lower=0.0)

def _inputs() -> tuple:
    """@private Inputs of `calculate` and `calculate_states`"""
    return (_comstock_energy(),{x:_unmatched_energy(x) for x in [True,False]},
        _public_buildings(),_commercial_sales())

def calculate(inputs:tuple=None) -> pd.DataFrame:
    """Calculate the division factors

    Returns
    -------

      - `pd.DataFrame`: by division, the CBECS energy, public buildings,
        computing, ComStock coverage, modeled energy (GWh) and the factors
        with and without the unlisted data centers
    """
    comstock,unmatched,public,sales = inputs or _inputs()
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

def calculate_states(inputs:tuple=None) -> pd.DataFrame:
    """Calculate the state factors (DESIGN decision 3f)

    The CBECS electricity of each division is split over its states in
    proportion to their EIA-861 commercial sales less the listed data
    centers that the sales include ($S_s$, because `Total` adds the listed
    data centers apart from the buildings), and each state's modeled
    buildings are scaled to its part, less its own public buildings and
    computing:

    $$
        f_s = \\frac{c_D \\left(E_D S_s / S_D - P_s - K_s\\right)}{M_s}
    $$

    Returns
    -------

      - `pd.DataFrame`: by state, the division, EIA-861 commercial sales
        and their share of the division, the CBECS part, public buildings,
        computing, modeled energy (GWh) and the factors with and without the
        unlisted data centers
    """
    comstock,unmatched,public,sales = inputs or _inputs()
    from fips import Counties # pylint: disable=import-outside-toplevel
    counties = Counties().drop_duplicates("FIPS").set_index("FIPS")
    divisions = calculate((comstock,unmatched,public,sales))
    datacenters = _datacenter_sales().reindex(sales.index).fillna(0.0)
    buildings = sales - datacenters
    rows = {}
    for state,name in DIVISIONS.items():
        fips = counties[counties.ST == state].index
        members = [x for x,y in DIVISIONS.items() if y == name]
        share = buildings.get(state,0.0) / buildings.reindex(members).sum()
        modeled = comstock.reindex(fips).fillna(0.0).sum()
        if modeled <= 0: # no ComStock buildings (AK, HI): coverage handles them
            continue
        row = {
            "division": name,
            "sales_GWh": sales.get(state,0.0),
            "datacenter_GWh": datacenters.get(state,0.0),
            "sales_share": share,
            "cbecs_GWh": divisions.loc[name,"cbecs_GWh"] * share,
            "public_buildings_GWh": public.get(state,0.0),
            "computing_GWh": (unmatched[False] - unmatched[True]).reindex(fips).fillna(0.0).sum(),
            "comstock_GWh": modeled,
            }
        coverage = divisions.loc[name,"coverage"]
        for key,unlisted in [("unlisted",True),("listed",False)]:
            model = modeled + unmatched[unlisted].reindex(fips).fillna(0.0).sum()
            target = row["cbecs_GWh"] - row["public_buildings_GWh"] \
                - (row["computing_GWh"] if unlisted else 0.0)
            row[f"model_{key}_GWh"] = model
            row[f"factor_{key}"] = coverage * target / model if model > 0 else 1.0
        rows[state] = row
    result = pd.DataFrame(rows).T
    result.index.name = "state"
    return result

if __name__ == "__main__":

    if "--debug" in sys.argv:
        logging.basicConfig(level=logging.DEBUG)
    data = _inputs()
    result = calculate(data)
    result.round(4).to_csv(FACTORS)
    print(result.round(3).to_string())
    states = calculate_states(data)
    states.round(4).to_csv(STATE_FACTORS)
    print(states.round(3).to_string())
