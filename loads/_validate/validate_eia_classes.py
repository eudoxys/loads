r"""Compare the model sectors with EIA-861 retail sales by customer class

Runs four checks of the gap between the modeled load and the
EIA-861 commercial retail sales (see *EIA Data and Customer Classes* in
`loads/README.md`):

  1. **Class comparison.** For each state in `STATES`, the 2018 `Total` of
     every county is summed and mapped to the four EIA-861 classes with the
     adjustments of the README (sector DG, water and wastewater billed as
     industrial, wholesale water conveyance pumping, industrial-billed data
     centers), and compared with the state's EIA-861 retail sales.

  2. **Billing reclassification.** Two ways in which EIA classes differ from
     the model sectors are tested:

       - apartments billed as commercial: the EIA-861 residential customers
         are compared with the housing units that scale `Residential`
         (`loads.units.Units`), and the residential excess with the energy of
         the buildings with five or more units (`RMM`);

       - irrigation billed as commercial: the EIA-861 sales of the utilities
         whose names show an irrigation or electrical district.

  3. **CBECS check.** For the census divisions of `STATES`, the OpenEI floor
     area (without apartments) and the modeled commercial electricity
     intensity are compared with the CBECS 2018 floorspace (Table B1) and
     electricity intensity (Table C14), and the CBECS electricity with the
     EIA-861 commercial sales of the division.

  4. **RECS check.** For each state, the `Residential` electricity by end
     use (heating, cooling and the rest, without DG) is compared with the
     RECS 2020 household site electricity by end use (Table CE4.1.EL.ST),
     and the residential total with the EIA-861 residential sales and the
     `dgen` residential DG (issue #103).

The county sums are cached in the output folder, so an interrupted run
continues where it stopped.

Inputs
------

| Input | Source |
| ----- | ------ |
| Model loads | `loads.total.Total`, `loads.commercial.Commercial`, `loads.resstock.RESstock`, `loads.units.Units`, `loads.floorarea.Floorarea` |
| Sector DG | `dgen.DG` (EIA-861M small-scale solar) |
| Water, wastewater and conveyance pumping | `public_services.PublicServices` |
| Industrial-billed data centers | `datacenters.Datacenters.industrial_MWh` |
| Retail sales and customers | `eia.Form861Sales` (parts A, B and D) |
| CBECS 2018 | Tables B1 and C14, https://www.eia.gov/consumption/commercial/data/2018/ |
| RECS 2020 | Table CE4.1.EL.ST, https://www.eia.gov/consumption/residential/data/2020/state/pdf/ce4.1.el.st.pdf |

Usage
-----

    python3 loads/_validate/validate_eia_classes.py [--output FOLDER] [--states AZ,CA,...] [--debug]

Network access is needed on the first run. The weather of the counties
comes from the Eudoxys WECC data archive; the unlisted data centers use the
COMstock reference weather.
"""

import os
import sys
import argparse
import logging

import pandas as pd

from fips import Counties
from cache import Cache
from eia import Form861Sales
import dgen
from public_services import PublicServices
from datacenters import Datacenters

from loads.total import Total
from loads.commercial import Commercial
from loads.resstock import RESstock
from loads.residential import Residential
from loads.units import Units
from loads.floorarea import Floorarea
from loads._industry_load import DEFAULT_WATER_SHARE

_logger = logging.getLogger(__file__)

YEAR = 2018
"""Year of the comparison (the `Total` reference year)"""

STATES = ["AZ","CA","NV","OR","UT"]
"""States compared by default"""

DIVISIONS = {
    "Mountain": ["AZ","CO","ID","MT","NM","NV","UT","WY"],
    "Pacific": ["AK","CA","HI","OR","WA"],
}
"""Census divisions and their states"""

CBECS_FLOORSPACE = {"Mountain":7680,"Pacific":11952}
"""CBECS 2018 Table B1 floorspace (million square feet)"""

CBECS_INTENSITY = {"Mountain":12.8,"Pacific":11.7}
"""CBECS 2018 Table C14 electricity intensity (kWh per square foot)"""

DISTRICTS = r"Irrig|Electrical Dist|Elec Dist|Drain"
"""Utility names that show an irrigation or electrical district"""

RECS_TBTU = pd.DataFrame({
    "households_M": [2.68,13.18,1.14,1.65,1.04],
    "total": [124.2,291.5,43.1,62.8,32.3],
    "heating": [7.1,10.6,2.0,12.1,2.0],
    "water_heating": [12.1,15.0,2.4,13.6,1.6],
    "cooling": [44.4,53.6,13.2,4.4,6.0],
    "refrigerators": [8.4,37.2,3.5,4.6,3.1],
    "other": [52.1,175.1,22.1,28.1,19.7],
    },index=pd.Index(["AZ","CA","NV","OR","UT"],name="state"))
"""RECS 2020 Table CE4.1.EL.ST household site electricity by end use
(trillion Btu; households in millions). Space heating and air conditioning
leave out their air handlers, which RECS counts in "other" (about 15% of
each nationally, Table CE5.1a)"""

TBTU_PER_TWH = 3.412
"""Trillion Btu per TWh"""

def _gwh(data:pd.Series|pd.DataFrame) -> pd.Series|float:
    """@private Annual energy (GWh) of hourly MW"""
    return data.sum() / 1000

def residential_types(state:str,county:str) -> pd.Series:
    """@private Share of the residential electricity by RESstock building type

    Uses the same unit weights as `loads.residential.Residential`.
    """
    columns = [x for key,values in Residential.COLLECT.items()
        if key.startswith("elec_") for x in values]
    energy = {}
    for btype in RESstock.BUILDING_TYPES:
        data = RESstock(state=state,county=county,building_type=btype)
        units = data["units"].max()
        found = [x for x in columns if x in data.columns]
        energy[btype] = data[found].sum().sum() * (units if units == units else 0)
    energy = pd.Series(energy)
    return energy / energy.sum() if energy.sum() > 0 else energy * 0

def county_row(state:str,county:str) -> dict:
    """@private Annual sums (GWh) of one county"""
    total = _gwh(Total(state,county))
    row = {f"model_{x[5:-3]}":total[x] for x in total.index if x.startswith("elec_")}
    dg = _gwh(dgen.DG(state,county,YEAR).filter(like="elec_dg_").abs())
    for sector in ["residential","commercial","industrial"]:
        row[f"dg_{sector}"] = dg.get(f"elec_dg_{sector}_MW",0.0)
    for category in ["water_supply","wastewater","conveyance_wholesale"]:
        row[category] = _gwh(PublicServices(state,county,YEAR,
            categories=[category])["elec_total_MW"])
    row["comstock"] = _gwh(Commercial(state,county,dgen=False,unmatched=False,cbecs=False)["elec_total_MW"])
    row["buildings"] = _gwh(Commercial(state,county,dgen=False)["elec_total_MW"])
    row["units"] = float(Units(state=state,county=county,year=YEAR))
    row["rmm_share"] = residential_types(state,county).get("RMM",0.0)
    area = Floorarea(state,county)
    for name,codes in Floorarea.BUILDING_TYPES.items():
        if name in ["apartment","no_match"]:
            row[f"area_{name}"] = area[area.BUILDING_TYPE == "+".join(codes)].FLOORAREA.sum() / 1e6
    row["area_matched"] = area.FLOORAREA.sum() / 1e6 - row["area_apartment"] - row["area_no_match"]
    return row

def counties(states:list[str],output:str) -> pd.DataFrame:
    """@private County sums of `states`, cached in `output`"""
    data = []
    for state in states:
        file = os.path.join(output,f"counties_{state}_{YEAR}.csv")
        if os.path.exists(file):
            data.append(pd.read_csv(file,index_col=[0,1]))
            continue
        rows = {}
        for county in _county_names(state):
            print(f"{state} {county}",file=sys.stderr,flush=True)
            rows[(state,county)] = county_row(state,county)
        result = pd.DataFrame(rows).T
        result.index.names = ["state","county"]
        result.to_csv(file)
        data.append(result)
    return pd.concat(data)

def _county_names(state:str) -> list[str]:
    """@private Names of the counties of a state, as `Total` takes them"""
    data = Counties()
    return sorted(data[data.ST == state].COUNTY.unique())

def sales(states:list[str]) -> pd.DataFrame:
    """@private EIA-861 retail sales (GWh) and customers by state and class"""
    data = Form861Sales(YEAR,states=states)
    data = data[data.index.get_level_values("part").isin(["A","B","D"])]
    data = data.groupby(level="state")[[f"{x}_{y}" for x in ["res","com","ind","tra"]
        for y in ["energy_mwh","customers_qty"]]].sum()
    for x in ["res","com","ind","tra"]:
        data[f"{x}_energy_mwh"] /= 1000
    return data.rename(columns=lambda x: x.replace("_energy_mwh","_gwh"))

def classes(data:pd.DataFrame,states:list[str]) -> pd.DataFrame:
    """@private Check 1: model mapped to EIA classes, by state"""
    share = DEFAULT_WATER_SHARE
    state = data.groupby(level="state").sum()
    dcind = Datacenters.industrial_MWh(YEAR).reindex(state.index).fillna(0.0) / 1000
    water = share * (state.water_supply + state.wastewater)
    model = pd.DataFrame({
        "residential": state.model_residential - state.dg_residential,
        "commercial": state.model_commercial + state.model_datacenter
            - state.conveyance_wholesale - water - dcind - state.dg_commercial,
        "industrial": state.model_industrial + state.model_agricultural
            + water + dcind - state.dg_industrial,
        "transportation": state.model_transportation,
        })
    eia = sales(states)
    result = []
    for sector,code in [("residential","res"),("commercial","com"),
            ("industrial","ind"),("transportation","tra")]:
        result.append(pd.DataFrame({"class":sector,"model_gwh":model[sector],
            "eia_gwh":eia[f"{code}_gwh"]}))
    result = pd.concat(result).reset_index().set_index(["state","class"])
    totals = result.groupby(level="state").sum()
    totals["class"] = "total"
    result = pd.concat([result,totals.reset_index().set_index(["state","class"])]).sort_index()
    result["ratio"] = result.model_gwh / result.eia_gwh
    result["gap_gwh"] = result.eia_gwh - result.model_gwh
    return result

def billing(data:pd.DataFrame,states:list[str]) -> pd.DataFrame:
    """@private Check 2: apartments and irrigation districts, by state"""
    state = data.groupby(level="state").sum()
    rmm = (data.rmm_share * data.model_residential).groupby(level="state").sum()
    eia = sales(states)
    raw = Form861Sales(YEAR,states=states)
    raw = raw[raw.index.get_level_values("part").isin(["A","B","D"])]
    district = raw[raw.utility_name.str.contains(DISTRICTS,case=False,na=False)]
    district = district.groupby(level="state")[["com_energy_mwh","ind_energy_mwh"]].sum() / 1000
    return pd.DataFrame({
        "housing_units": state.units,
        "res_customers": eia.res_customers_qty,
        "customers_per_unit": eia.res_customers_qty / state.units,
        "res_excess_gwh": (state.model_residential - state.dg_residential) - eia.res_gwh,
        "rmm_gwh": rmm,
        "district_com_gwh": district.com_energy_mwh.reindex(state.index).fillna(0.0),
        "district_ind_gwh": district.ind_energy_mwh.reindex(state.index).fillna(0.0),
        })

def cbecs(data:pd.DataFrame,states:list[str],output:str) -> pd.DataFrame:
    """@private Check 3: floor area and intensity by census division

    GWh per million square feet is kWh per square foot.
    """
    metadata = comstock_metadata(output)
    area = Floorarea()
    apartment = area.BUILDING_TYPE == "+".join(Floorarea.BUILDING_TYPES["apartment"])
    area = area[~apartment].groupby("ST").FLOORAREA.sum() / 1e6
    rows = {}
    for division,members in DIVISIONS.items():
        modeled = [x for x in states if x in members]
        if not modeled:
            continue
        part = data[data.index.get_level_values("state").isin(modeled)]
        floor = (part.area_matched + part.area_no_match).sum()
        eia = sales(members)
        rows[division] = {
            "openei_msf": area.reindex(members).sum(),
            "cbecs_msf": CBECS_FLOORSPACE[division],
            "model_states": ",".join(modeled),
            "model_kwh_sf": part.buildings.sum() / floor if floor else float("nan"),
            "comstock_kwh_sf": part.comstock.sum() / part.area_matched.sum(),
            "comstock_metadata_kwh_sf": metadata.loc[members,"gwh"].sum()
                / metadata.loc[members,"msf"].sum(),
            "cbecs_kwh_sf": CBECS_INTENSITY[division],
            "cbecs_gwh": CBECS_FLOORSPACE[division] * CBECS_INTENSITY[division],
            "eia_com_gwh": eia.com_gwh.sum(),
            }
    result = pd.DataFrame(rows).T
    result["cbecs_over_eia"] = result.cbecs_gwh.astype(float) / result.eia_com_gwh.astype(float)
    return result

COMSTOCK_METADATA = "https://oedi-data-lake.s3.amazonaws.com/nrel-pds-building-stock/"\
    "end-use-load-profiles-for-us-building-stock/2021/comstock_amy2018_release_1/"\
    "metadata/metadata.parquet"
"""ComStock AMY2018 release 1 building metadata (83 MB)"""

def comstock_metadata(output:str) -> pd.DataFrame:
    """@private Weighted ComStock floor area (million sf) and electricity (GWh) by state"""
    file = os.path.join(output,"comstock_metadata_by_state.csv")
    if os.path.exists(file):
        return pd.read_csv(file,index_col=0)
    data = pd.read_parquet(COMSTOCK_METADATA,columns=["in.state_abbreviation","in.sqft",
        "weight","out.electricity.total.energy_consumption"])
    data.columns = ["state","sqft","weight","kwh"]
    data = data.assign(msf=data.sqft*data.weight/1e6,gwh=data.kwh*data.weight/1e6)
    result = data.groupby("state")[["msf","gwh"]].sum()
    result.to_csv(file)
    return result

def residential_enduses(states:list[str],output:str) -> pd.DataFrame:
    """@private `Residential` electricity by end use and state (GWh), cached in `output`"""
    data = []
    for state in states:
        file = os.path.join(output,f"residential_{state}_{YEAR}.csv")
        if os.path.exists(file):
            data.append(pd.read_csv(file,index_col=0))
            continue
        rows = {}
        for county in _county_names(state):
            print(f"{state} {county} residential",file=sys.stderr,flush=True)
            frame = Residential(state,county,dgen=False)
            rows[county] = {x:_gwh(frame[f"elec_{x}_MW"]) for x in ["baseload","cooling","heating","total"]}
            rows[county]["units"] = float(Units(state=state,county=county,year=YEAR))
        result = pd.DataFrame(rows).T
        result.index.name = "county"
        result.insert(0,"state",state)
        result.to_csv(file)
        data.append(result)
    return pd.concat(data)

def recs(data:pd.DataFrame,states:list[str],output:str) -> pd.DataFrame:
    """@private Check 4: residential end uses against RECS 2020 and EIA-861"""
    model = residential_enduses(states,output).groupby("state").sum(numeric_only=True)
    known = [x for x in states if x in RECS_TBTU.index]
    survey = RECS_TBTU.loc[known] / TBTU_PER_TWH * 1000 # GWh
    eia = sales(states)
    dg = data.groupby(level="state").dg_residential.sum()
    result = pd.DataFrame({
        "model_heating_gwh": model.heating,
        "recs_heating_gwh": survey.heating,
        "model_cooling_gwh": model.cooling,
        "recs_cooling_gwh": survey.cooling,
        "model_other_gwh": model.baseload,
        "recs_other_gwh": survey.water_heating + survey.refrigerators + survey.other,
        "model_total_gwh": model.total,
        "recs_total_gwh": survey.total,
        "dg_gwh": dg,
        "eia_gwh": eia.res_gwh,
        "units_M": model.units / 1e6,
        "households_M": RECS_TBTU.households_M,
        }).loc[states]
    for name in ["heating","cooling","other","total"]:
        result[f"{name}_ratio"] = result[f"model_{name}_gwh"] / result[f"recs_{name}_gwh"]
    result["net_eia_ratio"] = (result.model_total_gwh - result.dg_gwh) / result.eia_gwh
    return result

def main(argv:list[str]) -> int:
    """@private Run the checks and print the results"""
    parser = argparse.ArgumentParser(description=__doc__.split("\n",1)[0])
    parser.add_argument("--output",default=None,help="folder for the results")
    parser.add_argument("--states",default=",".join(STATES),help="comma-separated states")
    parser.add_argument("--debug",action="store_true",help="debug logging")
    args = parser.parse_args(argv)
    if args.debug:
        logging.basicConfig(level=logging.DEBUG)
    states = args.states.split(",")
    output = args.output or os.path.join(os.path.dirname(Cache("x",package="loads",version=0).pathname),
        "_validate","eia_classes")
    os.makedirs(output,exist_ok=True)
    data = counties(states,output)
    pd.options.display.width = 200
    for name,func in [("classes",classes),("billing",billing),
            ("cbecs",lambda x,y: cbecs(x,y,output)),("recs",lambda x,y: recs(x,y,output))]:
        result = func(data,states)
        result.to_csv(os.path.join(output,f"{name}_{YEAR}.csv"))
        print(f"\n{name}\n{result.round(3).to_string()}")
    print(f"\nresults in {output}")
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
