"""@private Fixed load shared by the `loads.calibrate` classes"""

import numpy as np
import pandas as pd

from loads._calibrate_error import CalibrationError

TOLERANCE = 1.0e-6
"""Tolerance (MW) on a fixed load that exceeds the load it is part of"""


def fixed_load(fixed:pd.DataFrame|None,load:pd.DataFrame) -> pd.DataFrame:
    """@private Check a fixed load and align it with the load that includes it

    Arguments
    ---------

      - `fixed`: fixed load (MW, nonnegative), columns a subset of those of
        `load` (missing columns have none), or `None`

      - `load`: gross load (MW), which includes the fixed load

    Returns
    -------

      - `pandas.DataFrame`: fixed load with the index and columns of `load`

    Raises
    ------

      - `CalibrationError`: invalid fixed load, or more than the load
    """
    if fixed is None:
        return pd.DataFrame(0.0,index=load.index,columns=load.columns)
    F = pd.DataFrame(fixed).copy()
    F.columns = [str(x) for x in F.columns]
    try:
        F = F.astype(float)
    except (TypeError,ValueError) as err:
        raise CalibrationError("fixed load must be numeric") from err
    unknown = set(F.columns) - set(load.columns)
    if unknown:
        raise CalibrationError(f"fixed load has columns not in load: {sorted(unknown)[:5]}")
    present = set(F.columns)
    F = F.reindex(index=load.index,columns=load.columns)
    F[[x for x in load.columns if x not in present]] = 0.0
    if not np.isfinite(F.values).all():
        raise CalibrationError("fixed load contains missing or infinite values (or is misaligned)")
    if (F.values < 0).any():
        raise CalibrationError("fixed load must be nonnegative")
    if (F.values > load.values + TOLERANCE).any():
        raise CalibrationError("fixed load is part of the load and can't exceed it")
    return F.clip(upper=load)
