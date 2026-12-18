"""@private Sector DG from the `dgen` package

`Residential` and `Commercial` use `replace_dg()` to replace the ResStock and
ComStock rooftop PV in `elec_dg_MW` with the county's EIA-861M small-scale
solar of the same sector from `dgen` (https://github.com/eudoxys/dgen), so
that `elec_net_MW` is net of the behind-the-meter generation EIA reports
(issue #76).

`dgen` is the `eudoxys/dgen` package, not the `loads.dgen` module.
"""

import logging

import numpy as np
import pandas as pd

import dgen

_logger = logging.getLogger(__file__)

SECTORS = ["residential","commercial"]
"""Sectors whose DG `replace_dg()` can use"""

def replace_dg(
    data:pd.DataFrame,
    state:str,
    county:str,
    sector:str,
    ) -> pd.DataFrame:
    """@private Replace `elec_dg_MW` by the `dgen` DG of a sector

    Arguments
    ---------

      - `data`: hourly sector frame with `elec_total_MW` (UTC index)

      - `state`: state abbreviation

      - `county`: county name

      - `sector`: `residential` or `commercial`

    Returns
    -------

      - `pd.DataFrame`: a copy of `data` in which `elec_dg_MW` is the
        `elec_dg_{sector}_MW` column of `dgen.DG` for the years of the index
        ($\\leq 0$) and `elec_net_MW = elec_total_MW - |elec_dg_MW|`

    Caveats
    -------

      - Hours without EIA data are `NaN` in `elec_dg_MW` and `elec_net_MW`
        (logged as a warning); 2018 has none.
    """
    if sector not in SECTORS:
        raise ValueError(f"{sector=} is not one of {SECTORS}")
    result = dgen.DG.merge(data,state,county,sector=sector)
    dg = -np.abs(result["elec_dg_MW"]) + 0.0 # no negative zeros
    result["elec_dg_MW"] = dg.round(4)
    result["elec_net_MW"] = (result["elec_total_MW"] - np.abs(dg)).round(4)
    missing = int(dg.isna().sum())
    if missing:
        _logger.warning(f"{state=} {county=} {sector=}: {missing} hours without dgen DG")
    _logger.debug(f"{state=} {county=} {sector=}: dgen DG {dg.sum():.0f} MWh")
    return result
