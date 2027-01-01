"""@private Site loads in `Total` (DESIGN decision 22)

A site is one large load whose energy is known from the site itself (an
operator report or a utility with one customer), such as the Morenci copper
mine in Greenlee County AZ. The `industry` inventory spreads such a load over
the state by establishment count, so the site's county gets too little and the
other counties too much. `Total.add_site()` records a site, and `apply()`
corrects every later `Total` of the site's state:

  - every county gives up the energy that the sites in it replace
    (`replaces`: a share of the county's inventory energy of the site's NAICS
    code, or a number of MWh), in proportion to its hourly load of the sector;

  - the remaining load of the sector in every county of the state is then
    scaled by one factor, so that it and the site energy add up to the state
    total of the sector before the correction;

  - the site's county gets the site's hourly load.

The state total of the sector, and thus its match to EIA-861 sales, does not
change. This is the rule the inventory scaling would follow if the site
energy were taken out of the state's sales first (DESIGN decision 22). For
county $c$, with $L_c$ its hourly load of the sector, $E_c$ its annual energy
and $R_c$ the energy that the sites in it replace, $S$ the state's annual
energy of the sector, and $E_k$, $R_k$ and $p_k$ the energy, replaced
energy and hourly load of site $k$,

$$
    L'_c(t) = f\\,L_c(t)\\Big(1 - \\frac{R_c}{E_c}\\Big) + \\sum_{k \\in c} p_k(t),
    \\qquad f = \\frac{S - \\sum_k E_k}{S - \\sum_k R_k}.
$$
"""

import logging
import warnings

import numpy as np
import pandas as pd

from fips import Counties

_logger = logging.getLogger(__file__)

SECTORS = ["residential","commercial","industrial","agricultural","transportation"]
"""Sectors a site can be in"""

COLUMNS = ["name","state","county","sector","energy_MWh","replaces","share","source","origin"]
"""Columns of the site table (`Total.sites()`), besides `shape`"""

def default_sites(year:int) -> list[dict]:
    """@private Sites of the `industry` site data (`industry.Sites`) for a year

    Each row becomes an industrial site (agricultural for NAICS 11) that
    replaces `naics_share` of its county's inventory energy of `naics`. An
    `industry` version without `Sites` gives no sites and a warning.
    """
    try:
        from industry import Sites # pylint: disable=import-outside-toplevel
    except ImportError:
        warnings.warn("this version of industry has no site data (industry.Sites); "
            "Total(...,sites=True) uses only the sites registered with Total.add_site()")
        return []
    return default_rows(Sites(year),year)

def default_rows(table:pd.DataFrame,year:int) -> list[dict]:
    """@private Sites of a table in the format of the `industry` site data, for a year"""
    result = []
    for row in table[table["year"] == year].to_dict("records"):
        naics = row["naics"] if isinstance(row["naics"],str) and row["naics"] else None
        result.append({"name":row["site"],"state":row["state"],"county":row["county"],
            "sector":"agricultural" if naics and naics.startswith("11") else "industrial",
            "energy_MWh":float(row["energy_GWh"]) * 1000,"replaces":naics,
            "share":float(row["naics_share"]) if naics else 1.0,"shape":None,
            "source":row["source"],"origin":"industry"})
    return result

def counties(state:str) -> list[str]:
    """@private Names of the counties of a state"""
    table = Counties()
    return sorted(table.loc[table["ST"] == state,"COUNTY"].tolist())

def check(state:str,county:str,energy_MWh:float,sector:str,replaces,shape,share:float=1.0) -> None:
    """@private Check the arguments of `Total.add_site()`"""
    assert county in counties(state), f"{state=} {county=} is not a valid county"
    if sector not in SECTORS:
        raise ValueError(f"{sector=} must be one of {SECTORS}")
    if not np.isfinite(energy_MWh) or energy_MWh <= 0:
        raise ValueError(f"{energy_MWh=} must be positive")
    if replaces is not None and not isinstance(replaces,str):
        if not np.isfinite(replaces) or replaces < 0:
            raise ValueError(f"{replaces=} must be a NAICS code, a nonnegative MWh value or None")
    if not 0 <= share <= 1:
        raise ValueError(f"{share=} must be between 0 and 1")
    if isinstance(shape,str) and shape not in ["flat","sector"]:
        raise ValueError(f"{shape=} must be 'flat', 'sector', 12 monthly values or an hourly pd.Series")
    if not isinstance(shape,(str,pd.Series,type(None))):
        values = np.asarray(shape,dtype=float)
        if values.shape != (12,) or (values < 0).any() or values.sum() <= 0:
            raise ValueError("a monthly shape must be 12 nonnegative values with a positive sum")

def profile(site:dict,index:pd.DatetimeIndex,sector_load:pd.Series) -> pd.Series:
    """@private Hourly load (MW) of a site on `index`, with energy `energy_MWh`

    The shape is flat (`None` or `"flat"`), the county's own load of the
    sector (`"sector"`), 12 monthly energy weights (January first, by UTC
    month, flat inside each month) or an hourly `pd.Series` (reindexed to
    `index`, missing hours zero).
    """
    shape = site["shape"]
    if shape is None or (isinstance(shape,str) and shape == "flat"):
        values = pd.Series(1.0,index=index)
    elif isinstance(shape,str): # "sector"
        values = sector_load.clip(lower=0.0)
    elif isinstance(shape,pd.Series):
        values = shape.reindex(index).fillna(0.0).clip(lower=0.0)
    else:
        weights = np.asarray(shape,dtype=float)
        months = index.month.values
        hours = np.bincount(months,minlength=13)[months]
        values = pd.Series(weights[months - 1] / hours,index=index)
    total = values.sum()
    if not total > 0:
        raise ValueError(f"site {site['name']!r}: its shape has no energy in the hours of Total")
    return values * (site["energy_MWh"] / total)

def replaced_energy(site:dict,naics_energy) -> float:
    """@private Energy (MWh) that a site replaces in its county

    `naics_energy(state,county,sector)` returns the county's inventory energy
    (MWh) by NAICS code for an industrial or agricultural site.
    """
    replaces = site["replaces"]
    if replaces is None:
        return 0.0
    if not isinstance(replaces,str):
        return float(replaces)
    if site["sector"] not in ["industrial","agricultural"]:
        raise ValueError(f"site {site['name']!r}: a NAICS code can only be replaced "
            "in the industrial or agricultural sector")
    rows = naics_energy(site["state"],site["county"],site["sector"])
    rows = rows[rows.index.astype(str).str.startswith(replaces)]
    share = float(site.get("share",1.0))
    _logger.debug(f"site {site['name']!r}: NAICS {replaces} is {rows.sum():.0f} MWh "
        f"in {site['county']}; {share:.2f} of it is replaced")
    return float(rows.sum()) * share

def apply(
    data:pd.DataFrame,
    state:str,
    county:str,
    sites:list[dict],
    state_energy,
    naics_energy,
    ) -> tuple[pd.DataFrame,list[dict]]:
    """@private Apply the sites of `state` to the `Total` frame of `county`

    Arguments
    ---------

      - `data`: `Total` electric frame of the county, without sites

      - `state`, `county`: the county

      - `sites`: the registered sites (all states)

      - `state_energy(state,sector)`: annual energy (MWh) of the sector of
        every county of the state, without sites (`pd.Series` by county)

      - `naics_energy(state,county,sector)`: annual inventory energy (MWh)
        of a county by NAICS code

    Returns
    -------

      - `pd.DataFrame`: the corrected frame

      - `list[dict]`: one record for each site of the state: its name,
        county, sector, energy, replaced energy, source, the state's
        scaling `factor` of the remaining load and the change of this
        county's sector energy (MWh)
    """
    found = [x for x in sites if x["state"] == state]
    records = []
    for sector in [x for x in SECTORS if any(y["sector"] == x for y in found)]:
        column = f"elec_{sector}_MW"
        energy = state_energy(state,sector)
        total = float(energy.sum())
        load = data[column]
        own = float(load.sum())
        group = [x for x in found if x["sector"] == sector]
        replaced = [replaced_energy(x,naics_energy) for x in group]
        for site,value in zip(group,replaced):
            available = float(energy.get(site["county"],0.0))
            if value > available * (1 + 1e-9):
                raise ValueError(f"site {site['name']!r} replaces {value:.0f} MWh, more than "
                    f"the {available:.0f} MWh of {sector} load in {site['county']} {state}")
        site_energy = sum(x["energy_MWh"] for x in group)
        remaining = total - sum(replaced)
        if site_energy > total * (1 + 1e-9):
            raise ValueError(f"the {sector} sites of {state} use {site_energy:.0f} MWh, more than "
                f"the state's {total:.0f} MWh; check the site energy and sector")
        factor = (total - site_energy) / remaining if remaining > 0 else 0.0
        here = sum(y for x,y in zip(group,replaced) if x["county"] == county)
        scale = factor * (1 - here / own) if own > 0 else 0.0
        added = pd.Series(0.0,index=data.index)
        for site,value in zip(group,replaced):
            if site["county"] == county:
                added += profile(site,data.index,load)
            records.append({"name":site["name"],"county":site["county"],"sector":sector,
                "energy_MWh":site["energy_MWh"],"replaced_MWh":value,"source":site["source"],
                "origin":site.get("origin","registered")})
        new = load * max(scale,0.0) + added
        change = float(new.sum()) - own
        for record in records:
            if record["sector"] == sector:
                record["factor"] = factor
                record["county_change_MWh"] = change
        data["elec_total_MW"] += new - load
        data[column] = new
        _logger.debug(f"{state=} {county=} {sector=}: factor {factor:.4f}, "
            f"site load {added.sum():.0f} MWh, change {change:.0f} MWh")
    return data,records
