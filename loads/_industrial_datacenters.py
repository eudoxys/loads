"""@private Data centers that utilities report as industrial in EIA-861

`industrial_datacenters.csv` holds the annual electricity (MWh) of the data
centers found in the EIA-861 **industrial** retail sales of six utilities with
one dominant data center customer (issue #92, DESIGN decision 4e).
`loads._industry_load` takes it out of the state's industrial sales before
the inventory is scaled, because `loads.datacenter` supplies the same load.

The energy is the utility's sales less those of its other customers
(`UTILITIES`). Five of the six moved the customer to the commercial class
later, which shows the size of the other industrial sales. Years without a
row have no data center in the industrial class of these utilities. Other
utilities may have some, so the table is a lower limit.

To rebuild the table from EIA-861 (`eia.Form861Sales`) use

    python3 -m loads._industrial_datacenters
"""

import os
import logging

import pandas as pd

_logger = logging.getLogger(__file__)

FILE = os.path.join(os.path.dirname(__file__),"industrial_datacenters.csv")
"""Table of industrial-billed data center energy"""

UTILITIES = {
    # EIA number: state, facility, years, other customers (MWh), basis of the other customers
    7490: ("OK","Google Pryor",(2018,2025),940000,
        "commercial + industrial sales less other customers (from Google's part of the utility's revenue)"),
    13788: ("OR","Google The Dalles",(2018,2024),93554,
        "industrial sales less those of 2005 (before the campus opened)"),
    19325: ("OR","Amazon Morrow and Umatilla Counties",(2018,2022),722797,
        "industrial sales less those of 2023 (after the class change)"),
    1613: ("SC","Google Berkeley County",(2018,2021),37030,
        "industrial sales less those of 2022 (after the class change)"),
    12260: ("VA","Microsoft Mecklenburg County",(2022,2022),112072,
        "industrial sales less those of 2023 (after the class change)"),
    3461: ("WY","Microsoft Cheyenne",(2018,2022),206751,
        "industrial sales less those of 2023 (after the class change)"),
    }
"""Utilities with a dominant data center customer in the industrial class"""

COLUMNS = ["year","state","utility_id","utility","facility","industrial_MWh","method"]
"""Columns of the table"""

def read() -> pd.DataFrame:
    """@private Read the table"""
    return pd.read_csv(FILE)

def compile_table() -> pd.DataFrame:
    """@private Build the table from the EIA-861 sales of each utility"""
    from eia import Form861Sales # pylint: disable=import-outside-toplevel
    sales = {}
    rows = []
    for utility,(state,facility,(first,last),others,method) in UTILITIES.items():
        for year in range(first,last+1):
            if year not in sales:
                sales[year] = Form861Sales(year).reset_index()
            data = sales[year]
            data = data[(data["utility"] == utility) & (data["state"] == state)]
            if data.empty:
                raise RuntimeError(f"no EIA-861 sales of {utility=} in {state} for {year}")
            energy = data["ind_energy_mwh"].sum()
            if method.startswith("commercial + industrial"):
                energy += data["com_energy_mwh"].sum()
            rows.append([year,state,utility,data["utility_name"].iloc[0],facility,round(energy-others),method])
    return pd.DataFrame(rows,columns=COLUMNS).sort_values(["year","state","utility_id"])

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    compile_table().to_csv(FILE,index=False,lineterminator="\n")
    _logger.info(f"wrote {FILE}")
