"""@private Sector DG from the `dgen` package

`Residential` and `Commercial` use `replace_dg()` to replace the ResStock and
ComStock rooftop PV in `elec_dg_MW` with the county's EIA-861M small-scale
solar of the same sector from `dgen` (https://github.com/eudoxys/dgen), so
that `elec_net_MW` is net of the behind-the-meter generation EIA reports
(issue #76). `Industrial` and `Agricultural` use it to put their share of the
`dgen` industrial DG in `elec_dg_MW` (issue #82, DESIGN decision 10d).

`dgen` is the `eudoxys/dgen` package, not the `loads.dgen` module.
"""

import logging

import numpy as np
import pandas as pd

import dgen

_logger = logging.getLogger(__file__)

SECTORS = ["residential","commercial","industrial"]
"""Sectors whose DG `replace_dg()` can use"""

def replace_dg(
    data:pd.DataFrame,
    state:str,
    county:str,
    sector:str,
    share:float=1.0,
    ) -> pd.DataFrame:
    """@private Replace `elec_dg_MW` by the `dgen` DG of a sector

    Arguments
    ---------

      - `data`: hourly sector frame with `elec_total_MW` (UTC index)

      - `state`: state abbreviation

      - `county`: county name

      - `sector`: `residential`, `commercial` or `industrial`

      - `share`: fraction of the sector DG to use, 0 to 1 (default 1;
        `Industrial` and `Agricultural` split the `industrial` DG by their
        share of the county's industrial electricity)

    Returns
    -------

      - `pd.DataFrame`: a copy of `data` in which `elec_dg_MW` is `share`
        times the `elec_dg_{sector}_MW` column of `dgen.DG` for the years of
        the index ($\\leq 0$) and `elec_net_MW = elec_total_MW - |elec_dg_MW|`

    Caveats
    -------

      - Hours without EIA data are `NaN` in `elec_dg_MW` and `elec_net_MW`
        (logged as a warning); 2018 has none.

      - `elec_net_MW` is not clipped: it is negative in the hours when the
        DG exceeds the load (logged at DEBUG), which happens around midday
        where the sector's flat or nearly flat load is small compared with
        its DG.
    """
    if sector not in SECTORS:
        raise ValueError(f"{sector=} is not one of {SECTORS}")
    if not 0.0 <= share <= 1.0:
        raise ValueError(f"{share=} is not between 0 and 1")
    result = dgen.DG.merge(data,state,county,sector=sector)
    dg = -np.abs(result["elec_dg_MW"])*share + 0.0 # no negative zeros
    result["elec_dg_MW"] = dg.round(4)
    result["elec_net_MW"] = (result["elec_total_MW"] - np.abs(dg)).round(4)
    missing = int(dg.isna().sum())
    if missing:
        _logger.warning(f"{state=} {county=} {sector=}: {missing} hours without dgen DG")
    negative = int((result["elec_net_MW"] < 0).sum())
    if negative:
        _logger.debug(f"{state=} {county=} {sector=}: net load is negative in {negative} hours")
    _logger.debug(f"{state=} {county=} {sector=} {share=:.4f}: dgen DG {dg.sum():.0f} MWh")
    return result
