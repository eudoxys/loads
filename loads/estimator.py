"""Load estimator

Estimates loads for target years based on sector-level load data for 2018.

The list of allowed values for `EstimatorConfig.weather` is given by the
keys of `WEATHER_CONFIG`, which are columns of [`weather.Weather`](https://www.eudoxys.com/weather/weather/weather.html#Weather.__init__).

The training data is the sum of the `EstimatorConfig.sectors` loads for
2018. With the default `EstimatorConfig.public_services=True` and an
`EstimatorConfig.enduse` in `PUBLIC_SERVICES_ENDUSES`, `commercial` includes
the county's `public_services` load except transit and `transportation` is
the `public_services` electric transit, the same sectors as
`loads.total.Total` (DESIGN decision 3c), so the default `elec_total_MW`
training data equals `Total`'s `elec_total_MW` less its data centers (below). `public_services` has no
non-electric load and no end-use breakdown, so it is not added to the other
enduses, where `transportation` is zero.

The `datacenter` sector is the county's large data center load
(`loads.datacenter.Datacenter`, DESIGN decision 21). It is not trained on or
predicted, because it follows the build-out of the sites and not the weather.
The load of each target year is added to
the prediction (or to every sample), with cooling that follows that year's
weather, and is also returned in the column `elec_datacenter_MW` (or
`nonelec_datacenter_MW`, zero, for a non-electric `enduse`). To leave data
centers out, leave `datacenter` out of `EstimatorConfig.sectors`. The holdout
test does not include it.

The data centers that are not in that inventory are in `commercial` (DESIGN
decision 3d). They are not trained on either: the load of each target year is
added to the prediction (or to every sample) when `commercial` is one of the
sectors. It has no column of its own; use
`loads.datacenter.Datacenter.table(year=year,unlisted=True)` to get it, and
`Datacenter.UNLISTED = False` to leave it out.

When `EstimatorConfig.log` is `True`, the fit and predict operations use the
logarithm of the specified `EstimatorConfig.enduse` field.

For information on `EstimatorConfig.ar`, `EstimatorConfig.solver`, and
`EstimatorConfig.harmonics` see [TSGAM estimator](https://github.com/cvxgrp/tsgam).

When `EstimatorConfig.outlier_regularizer` is positive, the TSGAM outlier
component (with regularization weight `EstimatorConfig.outlier_regularizer`)
is included in the model. 

When `EstimatorConfig.keep_actuals` is `True`, then the reference data is kept
instead of predicted data for the reference year. This is the default.

When `EstimatorConfig.samples` is a positive integer, the target years are
sampled from the TSGAM model instead of predicted (the method `loads.total.Total`
used before `DESIGN.md` decision 20):
- `samples=1` puts one sample in the `EstimatorConfig.enduse` column.
- `samples>1` puts the `EstimatorConfig.percentile` of that many samples in
  the `EstimatorConfig.enduse` column or, when `percentile=None`, every
  sample in the columns `sample_0`, `sample_1`, etc. instead.
Samples are temporally correlated when `EstimatorConfig.ar` is enabled;
without it (the default), TSGAM only adds independent Laplace noise (scale 0.1, in log
space when `EstimatorConfig.log` is `True`) to the prediction. Samples are
repeatable for a given `EstimatorConfig.random_state` (default `42`); use
`random_state=None` to draw new samples on every run. Sampling is only
available when `years` is given. With `keep_actuals`, the reference year
holds the reference data in every sample column.

If no years are specified, then holdout data is withheld from training and an
additional column `status` is created with the following values to
indicate whether data is used for training or holdout testing.
- `T`: training data
- `H`: holdout data

The columns `actual` and `prediction` then contain the reference and
predictions, respectively. The `EstimatorConfig.holdout` value must identify a
frequency, e.g., `6h` for every 6th hour, `5d` for every 5th day, `4w` for
every 4th week, `3m` for every 3rd month. Any positive value is permitted for
the number, and one of `h`, `d`, `w`, and `m` are allowed for the frequency.
Alternatively `EstimatorConfig.holdout` may be a function that takes the
training data frame and returns the index of the holdout rows.

A frequency holdout divides the training data into `N` groups (folds) of
intervals, where `N` is the number in the holdout frequency, and
`EstimatorConfig.fold` selects which group is withheld. With the zero-based
interval index `ndx`, the group is `(ndx + 1) % N` and the holdout is the
group equal to `fold`, which is equivalent to `(ndx - fold) % N == N - 1`.
- `fold=0` (or `False`): every `N`th interval is held out (the default).
- `fold=k` for `0 < k < N`: the holdout is shifted by `k` intervals.
- `fold=True`: the estimator is fit `N` times, once for each fold. Every
  valid row is then held out exactly once, so `prediction` contains the
  out-of-fold prediction for each row, the additional column `fold` gives
  the fold that held it out, and `attrs["folds"]` contains the per-fold
  holdout error statistics (`MAE`, `RMSE`, and `MAPE` in percent) with their
  average over all folds in the row `mean`.

A nonzero `fold` cannot be used with a callable `EstimatorConfig.holdout`.

Examples
--------

The following estimates the 2025 total load for Alameda county in California

    from loads.estimator import Estimator
    Estimator("Alameda CA",[2025])

which returns the data frame

                               temperature_degF  humidity_pc  elec_datacenter_MW  elec_total_MW
    timestamp
    2025-01-01 00:00:00+00:00              48.2         79.7                 0.0            NaN
    2025-01-01 01:00:00+00:00              45.7         80.4                 0.0            NaN
    2025-01-01 02:00:00+00:00              43.9         85.2                 0.0            NaN
    2025-01-01 03:00:00+00:00              43.9         87.2                 0.0    1812.297094
    2025-01-01 04:00:00+00:00              44.6         87.1                 0.0    1746.935166
    ...                                     ...          ...                 ...            ...
    2025-12-31 19:00:00+00:00              50.9         92.1                 0.0    1983.280599
    2025-12-31 20:00:00+00:00              51.4         93.8                 0.0    1990.398377
    2025-12-31 21:00:00+00:00              51.6         95.6                 0.0    1943.447641
    2025-12-31 22:00:00+00:00              51.1         98.1                 0.0    1847.063113
    2025-12-31 23:00:00+00:00              50.7         98.3                 0.0    1777.119680

The following obtains only the residential and commercial building loads

    from loads.estimator import Estimator, EstimatorConfig
    config = EstimatorConfig(sectors=["residential","commercial"])
    Estimator("Alameda CA",[2025],config=config)

which returns the data frame

                               temperature_degF  humidity_pc  elec_total_MW
    timestamp
    2025-01-01 00:00:00+00:00              48.2         79.7            NaN
    2025-01-01 01:00:00+00:00              45.7         80.4            NaN
    2025-01-01 02:00:00+00:00              43.9         85.2            NaN
    2025-01-01 03:00:00+00:00              43.9         87.2    1627.343553
    2025-01-01 04:00:00+00:00              44.6         87.1    1574.822324
    ...                                     ...          ...            ...
    2025-12-31 19:00:00+00:00              50.9         92.1    1731.104547
    2025-12-31 20:00:00+00:00              51.4         93.8    1732.898315
    2025-12-31 21:00:00+00:00              51.6         95.6    1683.788920
    2025-12-31 22:00:00+00:00              51.1         98.1    1595.498208
    2025-12-31 23:00:00+00:00              50.7         98.3    1534.006597

The following generates the default 5-week holdout test

    from loads.estimator import Estimator
    df = Estimator("Alameda CA")
    df[df.status=="H"]

which outputs the data frame

                               temperature_degF  humidity_pc     actual   prediction status
    timestamp
    2018-01-28 00:00:00+00:00              50.0         84.3  1448.6502  1459.035704      H
    2018-01-28 01:00:00+00:00              46.6         91.6  1514.8129  1523.581610      H
    2018-01-28 02:00:00+00:00              45.5         97.6  1549.3212  1568.741729      H
    2018-01-28 03:00:00+00:00              44.4        100.0  1514.2079  1566.953100      H
    2018-01-28 04:00:00+00:00              43.5        100.0  1475.6738  1530.047760      H
    ...                                     ...          ...        ...          ...    ...
    2018-12-15 19:00:00+00:00              61.2         65.2  1605.4138  1538.936184      H
    2018-12-15 20:00:00+00:00              62.8         59.0  1595.1604  1541.143588      H
    2018-12-15 21:00:00+00:00              63.3         57.4  1543.0320  1541.824256      H
    2018-12-15 22:00:00+00:00              62.4         59.6  1483.9009  1498.603585      H
    2018-12-15 23:00:00+00:00              59.7         70.1  1420.9338  1453.325404      H

The first hours of each prediction are NaN because of the exogenous variable
lags in `WEATHER_CONFIG`.

The following runs the 5-day holdout test over all 5 folds and reports the
holdout errors averaged over the folds

    from loads.estimator import Estimator, EstimatorConfig
    df = Estimator("Alameda CA",config=EstimatorConfig(fold=True))
    df.attrs["folds"].loc["mean"]

The following gets the 95th percentile of 100 autoregressive samples of the
2025 total load

    from loads.estimator import Estimator, EstimatorConfig
    Estimator("Alameda CA",[2025],config=EstimatorConfig(ar=True,samples=100,percentile=95))

Caveats
-------

1. Years without weather data cannot be estimated (an `EstimatorError` is
raised).

2. Load growth is not considered. The model is trained on the 2018 sector
loads (residential and commercial loads scaled to the housing units and floor
area used by `loads.residential` and `loads.commercial`, and the
`eudoxys/industry` industrial and agricultural inventory scaled to EIA-861
2018 industrial sales and shaped by NAICS code, and the `public_services` load
in commercial and transportation, as `loads.total.Total` has it), so
predictions for other years only reflect differences in weather, the
calendar and the data centers operating in the year.

3. `EstimatorConfig.outlier_regularizer` is a class attribute rather than
`NamedTuple` fields, so they cannot be changed with the `EstimatorConfig`
constructor. 

See also
--------
- [TSGAM estimator](https://github.com/cvxgrp/tsgam)
- [Eudoxys weather](https://www.eudoxys.com/weather)
- `loads.residential.Residential`
- `loads.commercial.Commercial`
- `loads.industrial.Industrial`
- `loads.agricultural.Agricultural`
- `loads.datacenter.Datacenter`
"""

# python imports
import sys
from typing import NamedTuple, Callable
from collections import namedtuple
import requests
import re

# third-party imports
import pandas as pd
import numpy as np
import tsgam

# eudoxys imports
from weather import Weather
from loads.residential import Residential
from loads.commercial import Commercial
from loads.industrial import Industrial
from loads.agricultural import Agricultural
from loads.datacenter import Datacenter
from loads._datacenter_remainder import county_load
from loads.total import Total

VERBOSE = False
"""Enables verbose output from this submodule"""

REFERENCE_YEAR = 2018
"""Reference year for training data"""

WEATHER_CONFIG = {
    'temperature_degF': tsgam.SplineConfig(
        n_knots=10,
        lags=[-3, -2, -1, 0],  # Current and 1-3 hours back
        reg_weight=1e-4,
        diff_reg_weight=1e0,
        whiten=True,
    ),
    'humidity_pc': tsgam.SplineConfig(
        n_knots=8,
        lags=[-2, -1, 0],  # Current and 1-2 hours back
        reg_weight=1e-4,
        diff_reg_weight=1e0,
        whiten=True,
    ),
    'global_Wpms': tsgam.SplineConfig(
        n_knots=8,
        lags=[-1, 0],
        reg_weight=1e-4,
        diff_reg_weight=1e0,
        whiten=True,
    ),
    'direct_Wpms': tsgam.SplineConfig(
        n_knots=8,
        lags=[-1, 0],
        reg_weight=1e-4,
        diff_reg_weight=1e0,
        whiten=True,
    ),
    'diffuse_Wpms': tsgam.SplineConfig(
        n_knots=8,
        lags=[-1, 0],
        reg_weight=1e-4,
        diff_reg_weight=1e0,
        whiten=True,
    ),
}
"""Default configuration for exogenous weather variables"""

SECTORS = ["residential","commercial","industrial","agricultural","transportation","datacenter"]
"""Valid load sectors (`EstimatorConfig.sectors`), the sectors of
`loads.total.Total`"""

PUBLIC_SERVICES_ENDUSES = ["elec_total_MW","elec_net_MW"]
"""Enduses to which `public_services` load is added when
`EstimatorConfig.public_services` is `True` (DESIGN decision 3c)"""

class EstimatorConfig(NamedTuple):
    """Estimator top-level configuration"""

    verbose:bool = False
    """Enable verbose output"""

    debug:bool = False
    """Enable TSGAM debugging (includes `decomposition` in `attrs`)"""

    log:bool = True
    """Enable use of log values"""

    ar:bool|int = False
    """Enable autoregression model (`True` uses lags 1 to 9, as
    `loads.total.Total` did before `DESIGN.md` decision 20, an integer `n`
    uses lags 1 to `n`, and `False` or `0` disables it)"""

    outlier_regularizer = None
    """Outlier regularizer, use `None` to disable outlier model component"""

    solver:str = "SCS"
    """Solver selection"""

    harmonics:list[int]=(3,3,8) # year, week, day
    """Yearly, weekly, and daily harmonics to use"""

    sectors:list[str] = ["residential","commercial","industrial","agricultural","transportation","datacenter"]
    """Load sectors to include (see `SECTORS`); `commercial` and
    `transportation` include the `public_services` load when
    `public_services` is `True`; `datacenter` is added to the prediction
    instead of being trained on"""

    enduse:str = "elec_total_MW" # output variable
    """Enduse aggregate to use"""

    weather:str = ["temperature_degF","humidity_pc"] # input variables
    """Weather variables to use"""

    keep_actuals:bool = True
    """Flag to keep actual data in reference year"""

    holdout:str|Callable = "5w"
    """Holdout frequency for testing, e.g., `'6h'`, `'5d'`, `'4w'`, `'3m'`, or a
    function returning the holdout index of a training data frame"""

    fold:int|bool = 0
    """Holdout fold to withhold (`0` or `False` for every `N`th interval of
    the holdout frequency, `0 < k < N` to shift the holdout by `k` intervals,
    or `True` to run the holdout test on all `N` folds)"""

    samples:int|None = None
    """Number of AR samples to draw (`None` or `0` for the prediction, `1`
    for one sample, `>1` for the `percentile` of that many samples)"""

    percentile:float|None = 96
    """Percentile of the samples when `samples > 1` (`None` returns every
    sample in the columns `sample_0`, `sample_1`, etc.)"""

    random_state:int|None = 42
    """Random seed of the TSGAM model and its samples (`None` for a
    different set of samples on every run)"""

    public_services:bool = True
    """Include the `public_services` load in the `commercial` (all but
    transit) and `transportation` (transit) sectors, as `loads.total.Total`
    does (DESIGN decision 3c); only for the `PUBLIC_SERVICES_ENDUSES`"""

def _verbose(*args,**kwargs):
    """Verbose output"""
    if VERBOSE:
        if not "file" in kwargs:
            kwargs["file"] = sys.stderr
        if not "flush" in kwargs:
            kwargs["flush"] = True
        print("VERBOSE [loads.estimator]:",*args,**kwargs)

class EstimatorError(Exception):
    """Estimator exception"""

def _parse_holdout(freq:str) -> tuple[int,str]:
    """Parse a holdout frequency

    Arguments
    ---------
    - `freq`: holdout frequency of the form `<N><F>`

    Returns
    -------
    - `tuple[int,str]`: the number of folds `N` and the interval `F`
    """
    try:
        n,m = re.match("([0-9]+)([mwdh])",freq).groups()
    except Exception as err:
        raise EstimatorError(f"{freq=} is not valid") from err
    count = int(n)
    if count <= 0:
        raise EstimatorError(f"{freq=} count must be positive")
    return count,m

def _get_holdout(
        df:pd.DataFrame,
        freq:str,
        fold:int=0,
        ) -> pd.DatetimeIndex:
    """Holdout index function

    Arguments
    ---------
    - `df`: data frame to collect holdout from
    - `freq`: holdout frequency
    - `fold`: holdout fold to withhold, from `0` to `N-1` (default `0`)

    Returns
    -------
    - `pd.DatetimeIndex`: index of holdout date/times

    Holdout frequencies are of the form `<N><F>`. Valid interval frequencies
    `<F>` are over one year, i.e., `h` for hourly, `d` for daily, `w` for
    weekly, and `m` for monthly. The intervals are divided into `N` groups
    with `group = (ndx + 1) % N`, and the resulting holdout extracts the
    intervals in the group equal to `fold`. With `fold=0` this is every
    $N$th interval.
    """
    count,m = _parse_holdout(freq)
    if isinstance(fold,bool) or not isinstance(fold,(int,np.integer)) \
            or not 0 <= fold < count:
        raise EstimatorError(f"{fold=} must be an integer from 0 to {count-1} for {freq=}")

    training = df.dropna()

    match m:
        case "m": # every `count` months of the year
            ndx = training.index.month
        case "w": # week `count` weeks of the year (starting on the first day of year)
            ndx = training.index.day_of_year // 7
        case "d": # every `count` days of the year
            ndx = training.index.day_of_year
        case "h": # every count` hours of the year
            ndx = training.index.day_of_year * 24 + training.index.hour
        case _:
            raise EstimatorError(f"{freq=} '{m}' is invalid")

    holdout = (ndx + 1) % count == fold

    return training.index[holdout]

def _holdout_errors(
        actual:pd.Series,
        prediction:pd.Series,
        ) -> dict[str,float]:
    """Holdout error statistics

    Arguments
    ---------
    - `actual`: actual values
    - `prediction`: predicted values

    Returns
    -------
    - `dict[str,float]`: `MAE`, `RMSE`, and `MAPE` (percent) of the valid
      rows
    """
    error = (prediction - actual).dropna()
    actual = actual[error.index]
    return {
        "MAE": float(error.abs().mean()),
        "RMSE": float(np.sqrt((error**2).mean())),
        "MAPE": float((error/actual).abs().mean()*100),
        }

def _as_dict(info):
    return {
        attr: getattr(info, attr) 
        for attr in dir(info) 
        if not attr.startswith('_') and not callable(getattr(info, attr))
    }

class Estimator(pd.DataFrame):
    """Load estimator results"""

    def __init__(self,
        county_st:str,
        years:list[int]=None,
        *,
        config:EstimatorConfig=None,
        ):
        """Construct a load estimation for target county and years

        Arguments
        ---------
        - `county_st`: county name and state abbreviation, e.g.,
          `"Alameda CA"`
        - `years`: list of years (default None for holdout test)
        - `config`: estimator configuration (default None for default
          configuration)

        Returns
        -------
        The data frame contains the `EstimatorConfig.weather` columns and the
        `EstimatorConfig.enduse` column for every hour of the requested years,
        and the part of it that is data center load in `elec_datacenter_MW`
        when `EstimatorConfig.sectors` has `datacenter`,
        (or the `sample_0`, `sample_1`, etc. columns instead of `enduse` when
        `EstimatorConfig.samples > 1` and `EstimatorConfig.percentile` is
        `None`) or, when `years` is `None`, the 2018 weather columns with the
        `actual`, `prediction`, and `status` columns (and the `fold` column
        and `attrs["folds"]` summary when `EstimatorConfig.fold` is `True`).
        """

        assert isinstance(county_st,str), f"{county_st=} must be valid county name"

        county = " ".join(county_st.split()[:-1])
        state = county_st.split()[-1]

        if config is None:
            config = EstimatorConfig()
        samples = self._check_samples(config,years)
        if set(config.sectors) == {"datacenter"}:
            raise EstimatorError("data center load is not predicted: use loads.datacenter.Datacenter")

        # make TSGAM configuration from config
        _config = self._estimator_config(config)

        # forward/backward functions
        def forward(Y):
            return np.log(Y) if config.log else Y
        def backward(Y):
            return np.exp(Y) if config.log else Y

        # collect training data
        X = Weather(state,county,REFERENCE_YEAR)[config.weather]
        Y = forward(self._load_sectors(
            sectors=config.sectors,
            state=state,
            county=county,
            enduse=config.enduse,
            public_services=config.public_services,
            ))

        attrs = {}

        # isolate valid training data
        reference = pd.concat([X,Y],axis=1)
        training = reference.dropna()
        if years is None: # perform holdout test

            fold = config.fold
            if not isinstance(fold,(bool,int,np.integer)):
                raise EstimatorError(f"{fold=} must be an integer or boolean")
            if isinstance(config.holdout,str):
                count,_ = _parse_holdout(config.holdout)
                folds = list(range(count)) if fold is True else [int(fold)]
                holdouts = [_get_holdout(training,config.holdout,k) for k in folds]
            elif callable(config.holdout):
                if fold is True or fold != 0:
                    raise EstimatorError(f"{fold=} is not supported with a callable holdout")
                folds = [0]
                holdouts = [config.holdout(training)]
            else:
                raise EstimatorError(f"holdout={config.holdout!r} is not valid")

            inputs = X[config.weather].copy()
            data = X
            data["actual"] = backward(Y)
            data["prediction"] = float("nan")
            data["status"] = "T"
            if fold is True:
                data["fold"] = pd.Series(pd.NA,index=data.index,dtype="Int64")
                summary = {}

            for k,holdout in zip(folds,holdouts):

                _verbose(f"fitting fold {k} with {len(holdout)} holdout rows")

                # get estimator
                fit = training.drop(holdout)
                model = self._get_model(
                    X=fit[config.weather],
                    Y=fit[config.enduse],
                    config=_config)
                estimator = lambda x:model.predict(x)
                if config.debug:
                    attrs["decomposition"] = _as_dict(model.decomposition_)

                # generate predictions
                prediction = pd.Series(backward(estimator(inputs)),index=inputs.index)
                if fold is True: # keep only out-of-fold predictions
                    data.loc[holdout,"prediction"] = prediction[holdout]
                    data.loc[holdout,"fold"] = k
                    summary[k] = _holdout_errors(
                        data.loc[holdout,"actual"],
                        data.loc[holdout,"prediction"])
                else:
                    data["prediction"] = prediction
                data.loc[holdout,"status"] = "H"

            if fold is True:
                summary = pd.DataFrame(summary).T
                summary.index.name = "fold"
                summary.loc["mean"] = summary.mean()
                attrs["folds"] = summary

        else: # predict for specified

            assert hasattr(years,"__iter__"), f"{years=} must be iterable"
            years = sorted(set(years)) # make sure years are unique and ordered

            model = self._get_model(
                X=reference[config.weather],
                Y=reference[config.enduse],
                config=_config)
            estimator = lambda x:model.predict(x)
            if config.debug:
                attrs["decomposition"] = _as_dict(model.decomposition_)

            # assemble inputs
            X = []
            for year in range(min(years),max(years)+1): # don't leave gaps in X
                try:
                    X.append(Weather(
                            state=state,
                            county=county,
                            year=year,
                            )[config.weather])
                except requests.exceptions.HTTPError:
                    _,error,_ = sys.exc_info()
                    raise EstimatorError(f"weather data is not available for {year=} ({error=})") from None
            X = pd.concat(X)

            # generate outputs
            if samples == 0: # prediction
                outputs = {config.enduse: backward(estimator(X))}
            else: # AR samples
                draws = backward(model.sample(X,n_samples=samples))
                if samples == 1: # one sample does not use percentile
                    outputs = {config.enduse: draws[0]}
                elif config.percentile is None: # all samples
                    outputs = {f"sample_{n}": draw for n,draw in enumerate(draws)}
                else: # percentile of samples
                    outputs = {config.enduse: np.percentile(draws,config.percentile,axis=0)}
            Y = pd.DataFrame(data=outputs,index=X.index).sort_index()

            # remove unwanted years
            unwanted = X[~X.index.year.isin(years)].index
            X.drop(unwanted,inplace=True)
            Y.drop(unwanted,inplace=True)

            # replace with actuals
            if REFERENCE_YEAR in years and config.keep_actuals:
                for column in Y.columns:
                    Y.loc[reference.index,column] = backward(reference[config.enduse])

            # add the unlisted data centers of each year (DESIGN decision 3d)
            if "commercial" in config.sectors and Datacenter.UNLISTED:
                load = self._unlisted_datacenters(state,county,years,config.enduse)
                Y = Y.add(load.reindex(Y.index),axis=0)

            # add the data center load of each year (DESIGN decision 21)
            if "datacenter" in config.sectors:
                load = self._datacenters(state,county,years,config.enduse).reindex(Y.index)
                Y = Y.add(load,axis=0)
                Y.insert(0,f"{config.enduse.split('_',maxsplit=1)[0]}_datacenter_MW",load)

            # compile final dataframe
            data = pd.concat([X,Y],axis=1)

        # construct dataframe
        super().__init__(data)
        self.attrs.update(attrs)

    @classmethod
    def _check_samples(cls,
        config:EstimatorConfig,
        years:list[int]|None,
        ) -> int:
        """Check the sampling configuration

        Arguments
        ---------
        - `config`: top-level estimator configuration
        - `years`: target years (`None` for holdout test)

        Returns
        -------
        - `int`: number of samples to draw (`0` for the prediction)
        """
        samples = config.samples
        if samples is None:
            return 0
        if isinstance(samples,bool) or not isinstance(samples,(int,np.integer)) or samples < 0:
            raise EstimatorError(f"{samples=} must be None or a non-negative integer")
        if samples > 0 and years is None:
            raise EstimatorError(f"{samples=} requires target years (sampling is not supported by the holdout test)")
        percentile = config.percentile
        if samples > 1 and percentile is not None and not 0 <= percentile <= 100:
            raise EstimatorError(f"{percentile=} must be between 0 and 100 or None")
        return int(samples)

    @classmethod
    def _estimator_config(cls,
        config:EstimatorConfig,
        ):
        """Create the TSGAM config

        Arguments
        ---------
        - `config`: top-level estimator configuration

        Returns
        -------
        - `tsgam.EstimatorConfig`: TSGAM estimator configuration
        """

        # construct harmonics configuration
        multi_periodic_config = tsgam.MultiPeriodicConfig(
            num_harmonics=config.harmonics,
            periods=[
                tsgam.PERIOD_HOURLY_YEARLY,
                tsgam.PERIOD_HOURLY_WEEKLY,
                tsgam.PERIOD_HOURLY_DAILY,
                ],
            reg_weight=1e-4,
        )

        # construct exogenous variables configuration
        exog_config = []
        for var_name in config.weather:
            exog_config.append(WEATHER_CONFIG[var_name])

        # autoregression configuration
        ar_config = tsgam.ArConfig(
            # bool is a subclass of int, so check for True first
            lags=list(range(1,10)) if config.ar is True else list(range(1,int(config.ar)+1)),
            l1_constraint=0.97
        ) if config.ar else None

        # outlier configuration
        outlier_config = tsgam.OutlierConfig(
            reg_weight=config.outlier_regularizer,
            period_hours=24.0  # Daily outliers
        ) if config.outlier_regularizer else None

        # solver configuration
        solver_config = tsgam.SolverConfig(
            solver=config.solver,
            verbose=config.verbose
        )

        # main TSGAM config
        return tsgam.EstimatorConfig(
            multi_periodic_config=multi_periodic_config,
            exog_config=exog_config,
            ar_config=ar_config,
            outlier_config=outlier_config,
            solver_config=solver_config,
            random_state=config.random_state,
            debug=config.debug,
        )

    @classmethod
    def _get_model(cls,
        X:pd.DataFrame,
        Y:pd.DataFrame,
        config:tsgam.EstimatorConfig,
        debug:bool=False,
        ) -> tsgam.Estimator:
        """Run training

        Arguments
        ---------
        - `X`: input values (1 or more columns)
        - `Y`: output values (only 1 column)
        - `config`: TSGAM configuration to use

        Returns
        -------
        - `tsgam.Estimator`: estimator object
        """

        model = tsgam.Estimator(config)
        model.fit(X,Y.values.ravel())
        return model

    @classmethod
    def _load_sectors(cls,
        sectors:list[str],
        state:str,
        county:str,
        enduse:str,
        public_services:bool=True,
        ) -> pd.DataFrame:
        """Load sectors

        Arguments
        ---------
        - `sectors`: list of sectors to load (see `SECTORS`)
        - `state`: state abbrevation
        - `county`: county name
        - `enduse`: enduse
        - `public_services`: add the `public_services` load to the
          `commercial` and `transportation` sectors when `enduse` is in
          `PUBLIC_SERVICES_ENDUSES` (DESIGN decision 3c)

        Returns
        -------
        - `pd.DataFrame`: data frame of load data
        """
        assert isinstance(sectors,list), f"{sectors=} must be list of sector names"
        assert len(sectors) > 0, f"{sectors=} must contain at least one sector name"
        sector = sectors[0]
        dgen = enduse in ("elec_dg_MW","elec_net_MW") # sector DG only when used (issue #76)
        public = public_services and enduse in PUBLIC_SERVICES_ENDUSES
        match sector:
            case "residential":
                data = Residential(state,county,dgen=dgen)[[enduse]]
            case "commercial":
                data = Commercial(state,county,dgen=dgen)[[enduse]]
                if public: # public_services except transit (decision 3c)
                    load = cls._public_services(state,county,data.index)
                    data[enduse] += load["elec_commercial_MW"]
            case "industrial":
                data = Industrial(state,county,year=REFERENCE_YEAR,dgen=dgen)[[enduse]]
            case "agricultural":
                data = Agricultural(state,county,year=REFERENCE_YEAR,dgen=dgen)[[enduse]]
            case "transportation": # public_services transit only (decision 3c)
                index = pd.date_range(f"{REFERENCE_YEAR}-01-01",f"{REFERENCE_YEAR+1}-01-01",
                    freq="1h",inclusive="left",tz="UTC",name="timestamp")
                data = pd.DataFrame({enduse:0.0},index=index)
                if public:
                    load = cls._public_services(state,county,index)
                    data[enduse] += load["elec_transportation_MW"]
            case "datacenter": # added to the prediction, not trained on (decision 21)
                index = pd.date_range(f"{REFERENCE_YEAR}-01-01",f"{REFERENCE_YEAR+1}-01-01",
                    freq="1h",inclusive="left",tz="UTC",name="timestamp")
                data = pd.DataFrame({enduse:0.0},index=index)
            case _:
                raise EstimatorError(f"{sector=} is not a valid load sector")

        if len(sectors) > 1:
            data += cls._load_sectors(sectors[1:],state,county,enduse,public_services)

        return data

    @classmethod
    def _public_services(cls,
        state:str,
        county:str,
        index:pd.DatetimeIndex,
        ) -> pd.DataFrame:
        """@private `public_services` load of the county on `index`

        Returns the `elec_commercial_MW` and `elec_transportation_MW` columns
        that `loads.total.Total` adds to its sectors (zero for counties that
        `public_services` does not cover).
        """
        return Total._public_services(state,county,index) # pylint: disable=protected-access

    @classmethod
    def _datacenters(cls,
        state:str,
        county:str,
        years:list[int],
        enduse:str,
        ) -> pd.Series:
        """@private Hourly `enduse` load of the county's data centers

        The cooling uses the NSRDB weather of each year, as the prediction
        does. Enduses that `loads.datacenter.Datacenter` doesn't have are zero.
        """
        data = pd.concat([Datacenter(state,county,year=year,weather=year) for year in years])
        return data[enduse] if enduse in data.columns else pd.Series(0.0,index=data.index)

    @classmethod
    def _unlisted_datacenters(cls,
        state:str,
        county:str,
        years:list[int],
        enduse:str,
        ) -> pd.Series:
        """@private Hourly `enduse` load of the county's unlisted data centers

        The cooling uses the reference weather in 2018, as
        `loads.total.Total` does, and the NSRDB weather of the other years.
        """
        data = pd.concat([county_load(state,county,year) for year in years])
        return data[enduse] if enduse in data.columns else pd.Series(0.0,index=data.index)

if __name__ == '__main__':

    VERBOSE = True
    pd.options.display.width = None

    print("Example 1")
    print("---------")
    config = EstimatorConfig(verbose=True)
    result = Estimator("Alameda CA",[2025],config=config)
    print(result)

    print("Example 2")
    print("---------")
    config = EstimatorConfig(sectors=["residential","commercial"])
    print(Estimator("Alameda CA",[2025],config=config))

    print("Example 3")
    print("---------")
    df = Estimator("Alameda CA")
    print(df[df.status=="H"])

    print("Example 4")
    print("---------")
    df = Estimator("Alameda CA",config=EstimatorConfig(fold=True))
    print(df.attrs["folds"])
