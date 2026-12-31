"""Total load aggregation module

The total load module sums the residential, commercial, industrial,
agricultural and transportation loads of a county for the 2018 reference
year, and the county's large data centers. The commercial and transportation sectors include the county's
public-service loads from `public_services`
(https://github.com/eudoxys/public_services): street lighting, traffic
signals, water and wastewater, water conveyance pumping and public buildings
go to commercial, electric transit to transportation (DESIGN decision 3c). It
does nothing else: it adds no weather, distributed generation or net
load columns, and it does not predict or sample other periods. Use
`loads.estimator.Estimator` to estimate loads for other years, and
`loads.DG` (`dgen.DG` from https://github.com/eudoxys/dgen) to get
distributed generation (see `loads.DG.merge` to add it to a load frame).

Data Flow
---------

```mermaid
flowchart TD

    NLR --> RESstock --> Residential
    NLR --> COMstock --> Commercial
    industry[(eudoxys/industry)] --> Industrial
    industry --> Agricultural
    public_services[(eudoxys/public_services)] -->|all but transit| Commercial2[commercial]
    public_services -->|transit| Transportation

    Residential --> Total[2018 sector loads]
    Commercial --> Commercial2 --> Total
    Industrial --> Total
    Agricultural --> Total
    Transportation --> Total
    datacenters[(eudoxys/datacenters)] --> Datacenter --> Total
    Total -->|sum| elec_total_MW
```

Examples
--------

To get the 2018 sector loads of Alameda County CA use

    from loads import Total
    Total("CA","Alameda")

which returns 8760 hourly rows with the columns `elec_residential_MW`,
`elec_commercial_MW`, `elec_industrial_MW`, `elec_agricultural_MW`,
`elec_transportation_MW`, `elec_datacenter_MW` and `elec_total_MW`, the sum of the sector columns.
Their 2018 energy (GWh) is

    print((Total("CA","Alameda").sum()/1000).round(1))

which outputs

    elec_residential_MW        3552.7
    elec_commercial_MW         6691.4
    elec_industrial_MW         1348.7
    elec_agricultural_MW         21.1
    elec_transportation_MW      160.2
    elec_datacenter_MW            0.0
    elec_total_MW             11774.1
    dtype: float64

The commercial column includes 2327.7 GWh of `public_services` load and 191.8
GWh of unlisted data centers, and the transportation column 160.2 GWh of
`public_services` load. The commercial buildings are scaled to CBECS 2018 by
census division (Pacific, ×0.699; DESIGN decision 3e, `Commercial.CBECS`).

To get the non-electric sector loads instead use

    Total("CA","Alameda",fuel="nonelec")

which returns the same columns with the prefix `nonelec_`.

Caveats
-------

  - Industrial and agricultural loads are `loads.industrial.Industrial` and
    `loads.agricultural.Agricultural` for 2018 (DESIGN decision 4b): the
    `industry` inventory scaled to EIA-861 2018 industrial sales and shaped
    by NAICS code. Setting the deprecated `Total.INDUSTRY_LOADSHAPE` or
    `Total.AGRICULTURE_LOADSHAPE` uses the deprecated
    `loads.industry.Industry` or `loads.agriculture.Agriculture` with that
    shape instead (and a `DeprecationWarning`); the cache does not record
    which was used, so use `refresh=True` after changing them.

  - Transportation loads are only the electric transit of
    `public_services`; other transportation load is not modeled.

  - `public_services` covers the contiguous US and DC; elsewhere (AK, HI)
    its loads are zero (logged at DEBUG). Its wholesale water conveyance
    pumping is included, so the commercial sector of the counties with
    SWP, CAP or Colorado River Aqueduct pumping plants exceeds what EIA-861
    retail sales show.

  - `public_services` has no non-electric load, so the `nonelec_` columns
    do not change.

  - `elec_datacenter_MW` is the 2018 load of the large data centers in the
    `datacenters` inventory (`loads.datacenter.Datacenter`, DESIGN decision
    21), zero in counties with none listed. In the others, its cooling needs
    the county's 2018 NSRDB weather. The data centers that utilities report
    as industrial in EIA-861 are taken out of `elec_industrial_MW` where they
    could be found (issue #92, DESIGN decision 4e).

  - The data centers that are not in that inventory are in
    `elec_commercial_MW` (issue #92, DESIGN decision 3d): the national data
    center energy less the listed sites and the server rooms of ComStock
    offices, 31.8 TWh in 2018, spread over the counties by commercial floor
    area. It is an estimate, and a county with large unlisted sites has much
    more. `loads.datacenter.Datacenter.UNLISTED = False` leaves it out, and
    `FLOORAREA_SHARE` changes how it is spread. Other large loads as defined
    by NERC are not included as such.
"""

import logging
import warnings

import pandas as pd

from fips import Counties
from cache import Cache
from public_services import PublicServices
from loads.residential import Residential
from loads.commercial import Commercial
from loads.industrial import Industrial
from loads.agricultural import Agricultural
from loads.datacenter import Datacenter
from loads._datacenter_remainder import county_load
from loads import _commercial_cbecs
from loads.industry import Industry
from loads.agriculture import Agriculture

_logger = logging.getLogger(__file__)

class Total(pd.DataFrame):
    """Total load aggregation class implementation

    Columns
    -------

    With `fuel="elec"` (the default) the data frame contains the following
    columns:

      - `elec_residential_MW`: total residential building loads

      - `elec_commercial_MW`: total commercial building loads, plus every
        `public_services` load except transit, and the data centers that are
        not listed

      - `elec_industrial_MW`: total industrial loads

      - `elec_agricultural_MW`: total agricultural loads

      - `elec_transportation_MW`: total transportation loads (the
        `public_services` electric transit)

      - `elec_datacenter_MW`: loads of the listed data centers

      - `elec_total_MW`: total loads (sum of the sector loads)

    With `fuel="nonelec"` the columns have the prefix `nonelec_` instead.
    """

    CACHEDIR = None
    """Cache folder"""

    FUELS = ["elec","nonelec"]
    """Valid values of the `fuel` argument"""

    SECTORS = ["residential","commercial","industrial","agricultural","transportation","datacenter"]
    """Sectors summed into the total"""

    INDUSTRY_LOADSHAPE = None
    """Deprecated: loadshape of the deprecated `loads.industry.Industry`
    (`None` uses `loads.industrial.Industrial`)"""

    AGRICULTURE_LOADSHAPE = None
    """Deprecated: loadshape of the deprecated `loads.agriculture.Agriculture`
    (`None` uses `loads.agricultural.Agricultural`)"""

    TRAINING_YEAR = 2018
    """Year of the sector loads"""

    COLUMNS = {
        "elec_residential_MW": "Total residential building loads",
        "elec_commercial_MW": "Total commercial building, public service and unlisted data center loads",
        "elec_industrial_MW": "Total industrial loads",
        "elec_agricultural_MW": "Total agricultural loads",
        "elec_transportation_MW": "Total transportation loads",
        "elec_datacenter_MW": "Large data center loads",
        "elec_total_MW": "Total loads",
    }
    """Electric columns and their descriptions"""

    def __init__(self,
        state:str,
        county:str,
        *,
        fuel:str="elec",
        refresh:bool=False,
        ):
        """Total load class constructor

        Arguments
        ---------

          - `state`: state for which to aggregate loads

          - `county`: county for which to aggregate loads

          - `fuel`: `"elec"` (default) or `"nonelec"`

          - `refresh`: refresh cache data

        Returns
        -------

        The data frame is indexed by a UTC `timestamp` in 2018. See `Total`
        for the columns.
        """
        if fuel not in self.FUELS:
            raise ValueError(f"{fuel=} must be one of {self.FUELS}")

        # identify location of cached results
        if self.CACHEDIR:
            Cache.CACHEDIR = self.CACHEDIR
        cache = Cache(package="loads",version=9,path=[state,county,f"T_{fuel}_1h_sectors.csv.gz"])

        # the cached commercial load is without the CBECS "other" computing that
        # the unlisted data centers replace (DESIGN decision 3d)
        default = Datacenter.UNLISTED

        # load from cache
        data = None
        if default and not refresh and cache.download():
            try:
                data = pd.read_csv(cache.pathname,index_col=[0],parse_dates=[0])
                _logger.debug(f"{cache=} ok")
            except Exception as err: # pylint: disable=broad-exception-caught
                cache.delete()
                data = None
                _logger.debug(f"{cache=} {err}")
        else:
            _logger.debug(f"{cache=} (re)generation required")

        if data is None:
            data = self._sum_sectors(state,county,fuel,refresh)
            if default:
                data.to_csv(cache.pathname,
                    index=True,
                    header=True,
                    compression="gzip" if cache.pathname.endswith(".gz") else None,
                    )

        # make index UTC
        if not data.index.tz:
            data.index = data.index.tz_localize("UTC")
        elif not data.index.tz == "UTC":
            data.index = data.index.tz_convert("UTC")

        # the CBECS division scaling of the commercial buildings is applied
        # after the cache is read, so files without it (local or archived)
        # stay valid (DESIGN decision 3e)
        if fuel == "elec" and Commercial.CBECS:
            scale = _commercial_cbecs.factor(state,Datacenter.UNLISTED)
            if scale != 1.0:
                load = Commercial(state,county,dgen=False,cbecs=False)["elec_total_MW"]
                load = load.reindex(data.index).fillna(0.0) * (scale - 1)
                data["elec_commercial_MW"] += load
                data["elec_total_MW"] += load

        # data centers are added after the cache is read, so files without
        # them (local or archived) stay valid (DESIGN decision 21)
        load = Datacenter(state,county,year=self.TRAINING_YEAR)[f"{fuel}_total_MW"]
        load = load.reindex(data.index).fillna(0.0)
        data[f"{fuel}_total_MW"] += load
        data.insert(data.columns.get_loc(f"{fuel}_total_MW"),f"{fuel}_datacenter_MW",load)

        # so are the unlisted ones, in commercial, because their energy
        # changes with the inventory (DESIGN decision 3d)
        if fuel == "elec" and Datacenter.UNLISTED:
            load = county_load(state,county,self.TRAINING_YEAR)["elec_total_MW"]
            load = load.reindex(data.index).fillna(0.0)
            data["elec_commercial_MW"] += load
            data["elec_total_MW"] += load

        super().__init__(data.rename_axis("timestamp"))

    @classmethod
    def _sum_sectors(cls,
        state:str,
        county:str,
        fuel:str,
        refresh:bool=False,
        ) -> pd.DataFrame:
        """Build the cached sector columns (all but data centers) and their sum"""
        # Total uses the gross sector loads only, so the sector DG (issue
        # #76) is not needed
        residential = Residential(state,county,dgen=False,refresh=refresh)
        data = pd.DataFrame(
            data={f"{fuel}_residential_MW":residential[f"{fuel}_total_MW"]},
            index=residential.index,
            )
        data[f"{fuel}_commercial_MW"] = Commercial(state,county,dgen=False,cbecs=False,
            refresh=refresh)[f"{fuel}_total_MW"]

        # industrial and agricultural loads from eudoxys/industry (decision 4b)
        for sector,current,legacy,loadshape in [
                ("industrial",Industrial,Industry,cls.INDUSTRY_LOADSHAPE),
                ("agricultural",Agricultural,Agriculture,cls.AGRICULTURE_LOADSHAPE),
                ]:
            if loadshape is None:
                values = current(state,county,year=cls.TRAINING_YEAR,dgen=False,
                    refresh=refresh)[f"{fuel}_total_MW"]
            else:
                warnings.warn(f"Total.{'INDUSTRY' if legacy is Industry else 'AGRICULTURE'}"
                    f"_LOADSHAPE is deprecated; it uses the deprecated {legacy.__module__}",
                    DeprecationWarning,stacklevel=3)
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore",DeprecationWarning)
                    values = legacy(state,county,loadshape)[f"{fuel}_total_MW"]
            data[f"{fuel}_{sector}_MW"] = values.reindex(data.index).fillna(0.0)

        # public services: transit is transportation, the rest is commercial
        # (DESIGN decision 3c, public_services decision 12)
        data[f"{fuel}_transportation_MW"] = 0.0
        if fuel == "elec":
            public = cls._public_services(state,county,data.index)
            data["elec_commercial_MW"] += public["elec_commercial_MW"]
            data["elec_transportation_MW"] += public["elec_transportation_MW"]

        data[f"{fuel}_total_MW"] = data.sum(axis=1)
        return data

    @classmethod
    def _public_services(cls,state:str,county:str,index:pd.DatetimeIndex) -> pd.DataFrame:
        """@private `public_services` load in the commercial and transportation sectors"""
        try:
            public = PublicServices(state,county,cls.TRAINING_YEAR,collect=PublicServices.SECTORS)
        except KeyError as err:
            _logger.debug(f"{state=} {county=}: no public_services load ({err})")
            return pd.DataFrame(0.0,index=index,
                columns=["elec_commercial_MW","elec_transportation_MW"])
        return public[["elec_commercial_MW","elec_transportation_MW"]].reindex(index).fillna(0.0)

    @classmethod
    def makeargs(cls,**kwargs):
        """@private Return dict of accepted kwargs by this class constructor"""
        return {x:y for x,y in kwargs.items()
            if x in cls.__init__.__annotations__}

if __name__ == "__main__":
    """Main script

    The main script refreshes the cache for every WECC county.
    """

    import sys

    refresh = "--refresh" in sys.argv
    debug = "--debug" in sys.argv
    logging.basicConfig(level=logging.DEBUG if debug else logging.INFO)

    for _state,_county in Counties(use_index="SYSTEM",selection="WECC")[["ST","COUNTY"]].values:
        try:
            Total(_state,_county,refresh=refresh)
            _logger.info(f"{_county} {_state} ok")
        except Exception as err: # pylint: disable=broad-exception-caught
            _logger.error(f"{_county} {_state} failed -- {err}")
