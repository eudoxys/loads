"""Commercial building load data accessor


The commercial load data frame collects and consolidates `COMstock` data.
Floor areas are obtained from `Floorarea` data to scale loads to actual
floor area of the county rather than the floor area in Comstock's samples.

Examples
--------

To get the commercial building load data for Alameda County CA, use the following command

    from loads import Commercial
    print(Commercial(state="CA",county="Alameda"))

which outputs the following

                               elec_baseload_MW  ...  nonelec_total_MW
    timestamp                                    ...
    2018-01-01 00:00:00+00:00          505.9863  ...          268.0865
    2018-01-01 01:00:00+00:00          496.7731  ...          303.7559
    2018-01-01 02:00:00+00:00          461.2793  ...          341.7431
    2018-01-01 03:00:00+00:00          426.6381  ...          341.9671
    2018-01-01 04:00:00+00:00          396.9553  ...          313.6436
    ...                                     ...  ...               ...
    2018-12-31 19:00:00+00:00          625.5482  ...          428.7999
    2018-12-31 20:00:00+00:00          629.2924  ...          380.3583
    2018-12-31 21:00:00+00:00          617.5640  ...          335.5169
    2018-12-31 22:00:00+00:00          588.1233  ...          295.2137
    2018-12-31 23:00:00+00:00          536.0410  ...          256.5368

    [8760 rows x 10 columns]

The 2018 electric energy (GWh) of the default frame and of the frame with
the ComStock PV (`dgen=False`) is

    columns          dgen=True  dgen=False
    elec_total_MW       3477.4      3477.4
    elec_dg_MW          -150.1         0.0
    elec_net_MW         3327.3      3477.4

Without the CBECS scaling (`cbecs=False`), `elec_total_MW` is 5967.5 GWh.

Caveats
-------

1. Loads are scaled by the `Floorarea` total of the commercial building
   types only. The `apartment` floor area is excluded because apartment
   loads are already included in `Residential` through the Census housing
   unit counts, and the `no_match` floor area is excluded because
   Comstock has no building type for it (see
   [issue #17](https://github.com/eudoxys/loads/issues/17)).

2. Per-building-type floor areas are not used yet, so the remaining
   commercial floor area is distributed pro rata to the Comstock building
   types in proportion to their Comstock floor areas.

3. The electric load of the non-public buildings in the unmatched floor
   area (CBECS service, other and vacant buildings, about 92 TWh/yr
   nationally) is added with the county's ComStock shape unless
   `unmatched=False` (see `Commercial.unmatched_energy()` and
   [issue #79](https://github.com/eudoxys/loads/issues/79)). In Alameda
   County CA it adds 544 GWh/yr (10.0%). The public buildings in that floor
   area (public assembly, public order and safety, religious worship) are
   supplied by the `public_services` package and are not included.
   Non-electric loads of the unmatched floor area are not added.

4. ComStock `elec_total` is gross of on-site PV, and ComStock models its own
   PV, which does not match the small-scale solar EIA reports, while EIA-861
   retail sales are net of it. Unless `dgen=False`, `elec_dg_MW` is the
   county's EIA-861M commercial small-scale solar from the `dgen` package
   instead (see [issue #76](https://github.com/eudoxys/loads/issues/76)),
   so `elec_net_MW` is comparable with EIA commercial retail sales.
   `elec_total_MW` stays gross. Behind-the-meter exports are not modeled.

5. Unless `cbecs=False`, the electric load is multiplied by one factor for
   the county's state, so that the commercial buildings of the state use
   its part of the CBECS 2018 electricity of its census division (split by
   EIA-861 commercial sales less the listed data centers in them), less the
   public buildings that `public_services` adds and, while
   `Datacenter.UNLISTED` is `True`, the computing that the unlisted data
   centers replace (DESIGN decisions 3e and 3f, `loads._commercial_cbecs`).
   Alameda County CA uses 0.583. With `Commercial.CBECS_BY_STATE = False`
   the factor of the census division is used instead (Pacific 0.699). The
   hourly shape and the non-electric load are not changed.
"""

import logging

import numpy as np
import pandas as pd

from fips import States, Counties, County
from loads.floorarea import Floorarea
from loads.comstock import COMstock
from loads.datacenter import Datacenter
from loads._sector_dg import replace_dg
from loads import _commercial_cbecs
from cache import Cache

_logger = logging.getLogger(__file__)

class Commercial(pd.DataFrame):
    """Commercial building data frame class

    The `Commercial` class is a data frame that contains the collected
    building loads for each commercial building types, aggregated by load
    category, i.e., `baseload`,`cooling`, `heating`, `dg`, and `total` for
    both electric and non-electric loads.  Values are delivered in MW.

    By default (`dgen=True`), `elec_dg_MW` is the county's commercial
    small-scale solar from the `dgen` package (EIA-861M, $\\leq 0$) in
    place of the COMstock PV (issue #76). With `dgen=False` it keeps the
    sign of the COMstock PV data. In both cases `elec_net_MW` is
    `elec_total_MW` less the magnitude of `elec_dg_MW`.
    """
    COLLECT = {
            "elec_baseload": [
                "elec_exteriorlights",
                "elec_fans",
                "elec_heatrejection",
                "elec_equipment",
                "elec_interiorlights",
                "elec_pumps",
                "elec_refrigeration",
                "elec_watersystems",
                ],
            "elec_cooling": [
                "elec_cooling",
                ],
            "elec_heating": [
                "elec_heating",
                "elec_heatrecovery",
                ],
            "elec_dg":[
                ],
            "elec_total": [
                "elec_total",
                ],
            "nonelec_baseload": [
                "district_hotwater",
                "gas_equipment",
                "gas_watersystems",
                "other_watersystems",
                ],
            "nonelec_cooling": [
                "district_cooling",
                ],
            "nonelec_heating": [
                "other_heating",
                "gas_heating",
                "district_heating",
                ],
            "nonelec_dg": [
                ],
            "nonelec_total": [
                "other_total",
                "gas_total",
                "district_totalcooling",
                "district_totalheating",
                ],
            }
    """Mapping of COMstock data columns to Commercial data columns"""

    CACHEDIR = None
    """Cache folder"""

    EXCLUDED_FLOORAREA = ["apartment","no_match"]
    """`Floorarea` building types excluded from the floor area used to scale
    Comstock loads (apartments are included in `Residential` and unmatched
    floor area has no Comstock building type)"""

    UNMATCHED = True
    """Default of the `unmatched` argument"""

    DGEN = True
    """Default of the `dgen` argument"""

    CBECS = True
    """Default of the `cbecs` argument"""

    CBECS_BY_STATE = True
    """Use the CBECS factor of the state (DESIGN decision 3f) instead of the
    factor of its census division (decision 3e)"""

    CENSUS_REGIONS = {
        **{x:"Northeast" for x in ["CT","ME","MA","NH","RI","VT","NJ","NY","PA"]},
        **{x:"Midwest" for x in ["IL","IN","MI","OH","WI","IA","KS","MN","MO","NE","ND","SD"]},
        **{x:"South" for x in ["DE","DC","FL","GA","MD","NC","SC","VA","WV",
            "AL","KY","MS","TN","AR","LA","OK","TX"]},
        **{x:"West" for x in ["AZ","CO","ID","MT","NV","NM","UT","WY",
            "AK","CA","HI","OR","WA"]},
        }
    """Census region of each state (used to allocate `UNMATCHED_BKWH`)"""

    UNMATCHED_BKWH = pd.DataFrame({
        "service": [9,12,15,8],
        "other": [23,14,20,12],
        "vacant": [np.nan,2,2,np.nan],
        },index=["Northeast","Midwest","South","West"])
    """CBECS 2018 Table C15 electricity consumption (billion kWh) of the
    non-public building activities that have no ComStock building type, by
    census region (NaN is a suppressed cell, filled from
    `UNMATCHED_NATIONAL_TBTU`)"""

    UNMATCHED_NATIONAL_TBTU = {"service":153,"other":239,"vacant":16}
    """CBECS 2018 Table C13 national site electricity (trillion Btu) of the
    activities in `UNMATCHED_BKWH`"""

    OTHER_BKWH = {"total":70,"computing":21,"cooling":8,"ventilation":5}
    """CBECS 2018 Table E5 electricity of the "other" activity (billion kWh).
    Its computing, with that end use's part of the cooling and ventilation, is
    taken out of `other` in `UNMATCHED_BKWH` when
    `loads.datacenter.Datacenter.UNLISTED` is `True` (DESIGN decision 3d)"""

    _unmatched = {}
    """@private County unmatched energy (MWh/yr) by FIPS code, by `Datacenter.UNLISTED`"""

    _states = None
    """States database"""

    _counties = None
    """Counties database"""

    def __init__(self,
        # pylint: disable=too-many-arguments,too-many-positional-arguments
        state:str,
        county:str,
        *,
        collect:dict[str,list[str]]=None,
        unmatched:bool=None,
        dgen:bool=None,
        cbecs:bool=None,
        refresh:bool=False,
        ):
        """Construct building types data frame

        Arguments
        ---------

          - `state`: specify the state abbreviation (required)

          - `county`: specify the county name (required)

          - `collect`: specify how COMstock columns are collected (default is `COLLECT`)

          - `unmatched`: add the electric load of the non-public buildings
            that have no ComStock building type (default is `UNMATCHED`,
            i.e., `True`; see `unmatched_energy()`)

          - `dgen`: replace the COMstock PV in `elec_dg_MW` with the
            county's 2018 commercial DG from the `dgen` package (default
            is `DGEN`, i.e., `True`)

          - `cbecs`: scale the electric load by the CBECS 2018 factor of
            the county's state (default is `CBECS`, i.e., `True`; see
            `loads._commercial_cbecs` and DESIGN decisions 3e and 3f;
            `CBECS_BY_STATE = False` uses the factor of the census
            division).
            The factor is calculated with the unmatched buildings, so use
            it with `unmatched=True`.

          - `refresh`: force cache refresh from source data

        Description
        -----------

        This class compiles the building type data for a county by collecting
        COMstock columns, scaling by the floor area, and computing total
        electric and non-electric loads in MW.

        When `unmatched` is `True`, the annual electric energy of the
        service, other and vacant buildings that ComStock does not model
        (`unmatched_energy()`) is added to `elec_baseload_MW`,
        `elec_cooling_MW` and `elec_heating_MW` in proportion to the
        county's ComStock electric load in each hour, i.e., with the
        county's mean ComStock shape, and `elec_total_MW` and `elec_net_MW`
        are updated. If the county has no ComStock electric load, the energy
        is added to `elec_baseload_MW` as a flat load. Non-electric columns
        are not changed.

        When `dgen` is `True`, `elec_dg_MW` is then replaced by
        `dgen.DG(state,county,2018)["elec_dg_commercial_MW"]`: the state's
        monthly EIA-861M commercial small-scale PV generation allocated to
        the county and shaped hourly by PVWatts with the county's NSRDB
        weather (see https://www.eudoxys.com/dgen), and `elec_net_MW` is
        updated. This DG covers all commercial customers, including the
        buildings outside ComStock.

        With the default `collect`, the result is cached as `C.csv.gz`. When
        the file is not in the local cache, it is downloaded from the `cache`
        package archive (the Eudoxys WECC data archive,
        https://github.com/eudoxys/wecc) if the archive has it, and is only
        built from COMstock data if it does not (or if the download fails,
        e.g., offline).

        Caveats
        -------

          - A custom `collect` is never cached or downloaded; it is always
            built from COMstock data.

          - `refresh=True` always rebuilds the result from COMstock data and
            never downloads it from the archive.

          - The cache (`C.csv.gz`) holds the ComStock load only; the
            unmatched load is added after the cache is read, so the cached
            and archived files are the same with either `unmatched` value.

          - The cache also holds the COMstock PV; the `dgen` DG is applied
            after the cache is read and is cached by `dgen`
            (`dgen/2/ST/COUNTY/DG_2018.csv.gz`). `refresh=True` does not
            refresh the `dgen` cache.

          - With `dgen=True`, a county whose 2018 weather is not in the
            Eudoxys data archive needs NSRDB credentials (see
            https://www.eudoxys.com/weather).

          - The archive holds only the latest version of each file, so an
            archived file is assumed to match this cache version.
        """
        # pylint: disable=too-many-locals,too-many-branches,too-many-statements

        # load state database
        if Commercial._states is None:
            Commercial._states = States()
        if not state in Commercial._states["ST"].values:
            raise ValueError(f"{state=} is not valid")

        # load county database
        if Commercial._counties is None:
            Commercial._counties = Counties().set_index(["ST","COUNTY"])
        if not county in Commercial._counties.loc[state].index.values:
            raise ValueError(f"{state=} {county=} is not valid")

        # load data from cache if default collection is desired
        data = None
        cache = None
        if collect is None:
            collect = self.COLLECT
            if self.CACHEDIR:

                # Note: this update to cachedir needs to be done through
                #       a future change to Cache that cannot be overwritten
                #       by similar actions in other classes that use Cache
                Cache.CACHEDIR = self.CACHEDIR
            cache = Cache(package="loads",version=2,path=[state,county,"C.csv.gz"])
            # download the cache file from the cache archive (the
            # eudoxys/wecc repository) if it is not in the local cache yet
            if not refresh and cache.download():
                if cache.archive:
                    _logger.debug(f"{cache=} downloaded from {cache.archive}")
                try:
                    data = pd.read_csv(cache.pathname,index_col=[0],parse_dates=[0])
                    _logger.debug(f"{cache=} ok")
                except Exception as err:
                    data = None
                    cache.delete()
                    _logger.debug(f"{cache=} {err}")
            else:
                data = None
                _logger.debug(f"{cache=} (re)generation required")

        # load data from Comstock if cache not used
        if data is None:

            # split floor areas by building type
            actual_areas = Floorarea(state=state,county=county)\
                .set_index("BUILDING_TYPE")\
                .sort_index()

            # exclude floor area that is not modeled by Comstock, i.e.,
            # apartments (included in residential loads) and unmatched
            # building types (see issue #17)
            excluded = {"+".join(Floorarea.BUILDING_TYPES[x]) for x in self.EXCLUDED_FLOORAREA}
            total_actual_area = actual_areas.loc[
                ~actual_areas.index.isin(excluded),"FLOORAREA"].sum()

            # read commercial building type data
            data = None
            total_stock_area = 0.0
            for btype in COMstock.BUILDING_TYPES:

                bdata = COMstock(
                    state=state,
                    county=county,
                    building_type=btype,
                    )

                stock_area = bdata["floor_area"]
                total_stock_area += stock_area
                bdata.drop("floor_area",inplace=True,axis=1)

                # convert from W/sf to MW
                bdata = bdata.mul(stock_area,axis=0) / 1e6
                if data is None:
                    data = bdata
                else:
                    data = data.add(bdata,fill_value=0.0)

            # Note: per-building-type areas are not used for now
            #       this will be addressed in a future update

            # construct the reverse mapping of collections
            rmap = {item: key for key, items in collect.items() for item in items}
            if len(rmap) != sum(len(v) for v in collect.values()):
                raise ValueError(f"{collect=} has duplicate entries")

            # group columns to collections
            data.drop([x for x in data.columns if not x in rmap],axis=1,inplace=True)
            data.columns = pd.MultiIndex.from_tuples([(f"{rmap[x]}_MW",x) for x in data.columns])
            data = data.T.groupby(level=0).sum().T
            data = data.reindex(columns=[f"{k}_MW" for k in collect], fill_value=0.0)

            # rescale from stock total area to actual total area
            data = data.div(total_stock_area,axis=0) * total_actual_area

            # update totals (overwrite old values to guarantee consistency)
            data["elec_total_MW"] = sum(data[f"elec_{x}_MW"] for x in ["baseload","cooling","heating"] if f"elec_{x}_MW" in data.columns)
            if "elec_dg_MW" in data.columns:
                data["elec_net_MW"] = data["elec_total_MW"] - data["elec_dg_MW"].abs() # ignore the DG sign from Comstock
            else:
                data["elec_dg_MW"] = 0.0
                data["elec_net_MW"] = data["elec_total_MW"]
            data["nonelec_total_MW"] = sum(data[f"nonelec_{x}_MW"] for x in ["baseload","cooling","heating"] if f"nonelec_{x}_MW" in data.columns)

            # no such thing as non-electric DG
            if "nonelec_dg_MW" in data.columns:
                data.drop("nonelec_dg_MW",axis=1,inplace=True)

            # truncate non-significant digits
            data = data.fillna(0).round(4)

            # save to cache
            if not cache is None:

                # Note: this write is not atomic, this will
                #       be fixed in a future update
                data.to_csv(cache.pathname,
                    index=True,
                    header=True,
                    compression="gzip" if cache.pathname.endswith(".gz") else None,
                    )

        # add the load of the non-public buildings that ComStock does not
        # model (see issue #79)
        if unmatched is None:
            unmatched = self.UNMATCHED
        if unmatched:
            data = self._add_unmatched(data,self.unmatched_energy(state,county))

        # scale the electric load to CBECS 2018 by state (decisions 3e, 3f)
        if cbecs is None:
            cbecs = self.CBECS
        if cbecs:
            data = self._scale_cbecs(data,state)

        # replace the COMstock PV with the EIA-based DG (issue #76)
        if dgen is None:
            dgen = self.DGEN
        if dgen:
            data = replace_dg(data,state,county,"commercial")

        # name the date/time index
        data.index.name = "timestamp"

        # all done
        super().__init__(data[sorted(data.columns)])

    @classmethod
    def unmatched_energy(cls,state:str,county:str) -> float:
        """Get the annual electric energy of buildings outside ComStock

        Arguments
        ---------

          - `state`: the state abbreviation

          - `county`: the county name

        Returns
        -------

          - `float`: annual electric energy (MWh/yr, 2018 basis) of the
            non-public building activities that have no ComStock building
            type in the county

        Description
        -----------

        The OpenEI floor area inventory (`Floorarea`) has a `no_match`
        building type for floor area that has no DOE prototype, and hence
        no ComStock building type. CBECS 2018 lists the activities in that
        floor area: public assembly, public order and safety, religious
        worship, service, other and vacant. The public activities are
        supplied by the `public_services` package
        (https://github.com/eudoxys/public_services). This method supplies
        the others.

        The CBECS 2018 electricity of the service, other and vacant
        activities in each census region (`UNMATCHED_BKWH`) is allocated to the counties of the region in
        proportion to their `no_match` floor area. Suppressed regional
        values are filled from the national total
        (`UNMATCHED_NATIONAL_TBTU`) less the published regions, split among
        the suppressed regions by `no_match` floor area. A county with no
        `no_match` floor area gets zero.

        The CBECS "other" activity includes data centers. Its computing, with
        a proportional part of its cooling and ventilation (`OTHER_BKWH`, 26
        of 70 TWh/yr), is therefore left out, in the same proportion in every
        region. `loads.total.Total` and `loads.estimator.Estimator` add the
        data centers that are not in the inventory instead (DESIGN decision
        3d); `Commercial` alone does not have them. With
        `loads.datacenter.Datacenter.UNLISTED = False` the computing is
        included. The total is then about 119 TWh/yr, otherwise 92.

        Caveats
        -------

          - The `no_match` floor area also holds the public activities, so
            the allocation key assumes the non-public share of that floor
            area is the same in every county of a census region.

          - The CBECS regional values are rounded to the nearest billion
            kWh.

          - The CBECS "other" activity also includes laboratories, so a part
            of the computing that is left out is not in data centers.

        Examples
        --------

            from loads.commercial import Commercial
            print(Commercial.unmatched_energy("CA","Alameda"))

        References
        ----------

          - https://www.eia.gov/consumption/commercial/data/2018/ (Tables
            C13 and C15)

          - https://data.openei.org/submissions/906
        """
        unlisted = Datacenter.UNLISTED
        if unlisted not in cls._unmatched:
            if cls.CACHEDIR:
                Cache.CACHEDIR = cls.CACHEDIR
            data = Floorarea()
            data = data[data.BUILDING_TYPE == "+".join(Floorarea.BUILDING_TYPES["no_match"])]
            data = data.assign(REGION=data.ST.map(cls.CENSUS_REGIONS)).dropna(subset=["REGION"])
            area = data.groupby("REGION").FLOORAREA.sum().reindex(cls.UNMATCHED_BKWH.index,fill_value=0.0)

            # fill suppressed regional values from the national total
            energy = cls.UNMATCHED_BKWH.copy()
            for activity,tbtu in cls.UNMATCHED_NATIONAL_TBTU.items():
                missing = energy[activity].isna()
                if missing.any():
                    rest = max(tbtu / 3.412 - energy.loc[~missing,activity].sum(),0.0)
                    energy.loc[missing,activity] = rest * area[missing] / area[missing].sum()

            # the unlisted data centers replace the "other" computing (decision 3d)
            if unlisted:
                energy["other"] *= 1 - cls._computing_fraction()

            # allocate regional energy (billion kWh -> MWh) by floor area share
            region_mwh = energy.sum(axis=1) * 1e6
            mwh = data.FLOORAREA / data.REGION.map(area) * data.REGION.map(region_mwh)
            cls._unmatched[unlisted] = mwh.groupby(data.FIPS).sum()

        fips = County(ST=state,COUNTY=county).FIPS
        return float(cls._unmatched[unlisted].get(fips,0.0))

    @classmethod
    def _computing_fraction(cls) -> float:
        """@private Fraction of the CBECS "other" electricity that is computing and its HVAC"""
        other = cls.OTHER_BKWH
        hvac = other["cooling"] + other["ventilation"]
        return other["computing"] * (1 + hvac / (other["total"] - hvac)) / other["total"]

    @staticmethod
    def _add_unmatched(data:pd.DataFrame,mwh:float) -> pd.DataFrame:
        """@private Add annual energy `mwh` to the electric columns with the frame's shape"""
        columns = [f"elec_{x}_MW" for x in ["baseload","cooling","heating"] if f"elec_{x}_MW" in data.columns]
        if mwh <= 0 or not columns:
            _logger.debug(f"no unmatched load added ({mwh=}, {columns=})")
            return data
        data = data.copy()
        modeled = data[columns].sum().sum() # MWh, since rows are hourly
        if modeled > 0:
            data[columns] = data[columns] * (1 + mwh / modeled)
        else:
            _logger.debug(f"no ComStock electric load; {mwh=} added as a flat load")
            data["elec_baseload_MW"] = data.get("elec_baseload_MW",0.0) + mwh / len(data)
            columns = [f"elec_{x}_MW" for x in ["baseload","cooling","heating"] if f"elec_{x}_MW" in data.columns]
        data["elec_total_MW"] = data[columns].sum(axis=1)
        dg = data["elec_dg_MW"].abs() if "elec_dg_MW" in data.columns else 0.0
        data["elec_net_MW"] = data["elec_total_MW"] - dg
        return data[sorted(data.columns)].round(4)

    @staticmethod
    def _scale_cbecs(data:pd.DataFrame,state:str) -> pd.DataFrame:
        """@private Multiply the electric load by the CBECS factor of the state's division"""
        scale = _commercial_cbecs.factor(state,Datacenter.UNLISTED,Commercial.CBECS_BY_STATE)
        columns = [f"elec_{x}_MW" for x in ["baseload","cooling","heating"] if f"elec_{x}_MW" in data.columns]
        if scale == 1.0 or not columns:
            return data
        data = data.copy()
        data[columns] = data[columns] * scale
        data["elec_total_MW"] = data[columns].sum(axis=1)
        dg = data["elec_dg_MW"].abs() if "elec_dg_MW" in data.columns else 0.0
        data["elec_net_MW"] = data["elec_total_MW"] - dg
        return data[sorted(data.columns)].round(4)

    @classmethod
    def makeargs(cls,**kwargs):
        """@private Return dict of accepted kwargs by this class constructor"""
        return {x:y for x,y in kwargs.items()
            if x in cls.__init__.__annotations__}

if __name__ == "__main__":
    """Main script

    The main script refreshes the cache with debugging enabled.
    """

    pd.options.display.width = None
    pd.options.display.max_columns = None

    import sys
    refresh = "--refresh" in sys.argv
    debug = "--debug" in sys.argv
    logging.basicConfig(level=logging.DEBUG if debug else logging.INFO)

    from fips.counties import Counties

    for state,county in Counties(use_index=["RO","ST","COUNTY"]).loc["WECC"].index.values:
        try:
            df = Commercial(state,county,refresh=refresh)
            if (df.sum()==0).all():
                _logger.warning(f"{state} {county} no data")
            else:
                _logger.info(f"{state} {county} ok")
        except Exception as err:
            (_logger.exception if debug else _logger.error)(f"{state} {county} {err}")
