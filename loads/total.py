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
    elec_commercial_MW         5996.9
    elec_industrial_MW         1348.7
    elec_agricultural_MW         21.1
    elec_transportation_MW      160.2
    elec_datacenter_MW            0.0
    elec_total_MW             11079.6
    dtype: float64

The commercial column includes 2327.7 GWh of `public_services` load and 191.8
GWh of unlisted data centers, and the transportation column 160.2 GWh of
`public_services` load. The commercial buildings are scaled to CBECS 2018 by
state (California, ×0.583; DESIGN decisions 3e and 3f, `Commercial.CBECS`).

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

  - Large single sites, such as mines, are spread over the state by the
    `industry` inventory's establishment counts unless they are in the
    `industry` site data or registered with `Total.add_site()` (see *Site
    Loads*).

Site Loads
----------

The `industry` inventory allocates the energy of each NAICS code to counties
by establishment counts, so a county with one very large plant gets too
little and the other counties of the state too much. `Total` corrects this
for the sites whose energy is known (DESIGN decision 22):

  - with `sites=True` (the default), the 2018 rows of the `industry` site
    data (`industry.Sites`, `industry/data/sites.csv`) and the sites
    registered with `Total.add_site()`;

  - with `sites=None`, the registered sites only;

  - with `sites=False`, no sites.

For each sector with sites in the state:

  - the energy that each site stands for in its county's inventory (a share
    of a NAICS code's energy, or MWh) is taken out of that county;

  - the remaining load of the sector in every county of the state is scaled
    by one factor, so that it and the site energy add up to the state total;

  - each site's county gets the site's hourly load in the site's sector
    column.

Thus the other counties give up the site energy that the inventory did not
already put in the site's county. The state total of each sector does not
change, so it still matches EIA-861 sales. For example, the site data puts
the Morenci mine (2,391.1 GWh of purchased electricity in 2018,
Freeport-McMoRan, 2022 Climate Report, p. 74) in Greenlee County:

    from loads import Total
    print(round(Total("AZ","Greenlee")["elec_industrial_MW"].sum()/1000,1))
    print(round(Total("AZ","Greenlee",sites=None)["elec_industrial_MW"].sum()/1000,1))

which outputs

    2391.2
    306.4

The five Arizona sites of the site data replace 918.8 GWh of NAICS 212234
inventory energy and add 4,288.7 GWh, so the remaining industrial load of
the state is scaled by 0.692: Maricopa's falls from 6,408.3 to 4,432.2 GWh.
The state's industrial total stays 11,846.8 GWh.

`Total.add_site()` adds a site or replaces a row of the site data with the
same state and name, `Total.read_sites()` registers the sites of a CSV file,
`Total.remove_sites()` removes registered sites and `Total.sites()` lists
the sites applied. `frame.attrs["sites"]` records the sites applied to a
frame and the change of the county's sector energy.

Sites change `Total` only. `Industrial`, `Agricultural`, `Commercial`,
`Estimator` and the WECC files in `loads/wecc/` do not use them, and
registered sites last for the Python session (they are not cached). Before
a site is added, check that its energy is the electricity delivered to the
site at the utility meter, that the utility's other customers are not in it,
and that it is billed in the sector given (see `loads/README.md`, *Site
Loads*).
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
from loads import _sites
from loads._industry_load import electric_load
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

    _SITES = []
    """@private Registered sites (`add_site()`)"""

    _DEFAULT_SITES = None
    """@private Sites of the `industry` site data for `TRAINING_YEAR`, once read"""

    _ENERGY = {}
    """@private Annual sector energy of the counties of a state, without sites"""

    def __init__(self,
        state:str,
        county:str,
        *,
        fuel:str="elec",
        refresh:bool=False,
        sites:bool|None=True,
        ):
        """Total load class constructor

        Arguments
        ---------

          - `state`: state for which to aggregate loads

          - `county`: county for which to aggregate loads

          - `fuel`: `"elec"` (default) or `"nonelec"`

          - `refresh`: refresh cache data

          - `sites`: site loads to apply (electric columns only): `True`
            (default) the `industry` site data of the year
            (`industry/data/sites.csv`) and the sites registered with
            `add_site()`; `None` the registered sites only; `False` none

        Returns
        -------

        The data frame is indexed by a UTC `timestamp` in 2018. See `Total`
        for the columns. `attrs["sites"]` lists the sites applied.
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
        # stay valid (DESIGN decisions 3e and 3f)
        if fuel == "elec" and Commercial.CBECS:
            scale = _commercial_cbecs.factor(state,Datacenter.UNLISTED,Commercial.CBECS_BY_STATE)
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

        # registered sites move sector energy between the counties of the
        # state (DESIGN decision 22)
        records = []
        found = self._active_sites(state,default=sites is True) if fuel == "elec" and sites is not False else []
        if found:
            data,records = _sites.apply(data,state,county,found,
                self._state_energy,self._naics_energy)

        super().__init__(data.rename_axis("timestamp"))
        self.attrs["sites"] = records

    @classmethod
    def add_site(cls,
        state:str,
        county:str,
        energy_MWh:float,
        *,
        sector:str="industrial",
        name:str|None=None,
        replaces:str|float|None=None,
        share:float=1.0,
        shape=None,
        source:str|None=None,
        ) -> None:
        """Register the load of a site for every later `Total` of its state

        Arguments
        ---------

          - `state`: state of the site

          - `county`: county of the site (the site's own location, not its
            utility's)

          - `energy_MWh`: 2018 electricity of the site (MWh)

          - `sector`: sector column of the site, `"industrial"` (default),
            `"agricultural"`, `"commercial"`, `"residential"` or
            `"transportation"`

          - `name`: site name (default `"{county} {state} {sector} site"`)

          - `replaces`: energy that the site stands for in its county's
            sector load: a NAICS code (prefix; industrial and agricultural
            only), whose inventory energy in the county is taken out, a
            number of MWh, or `None` (default, nothing)

          - `share`: fraction of the county's inventory energy of the NAICS
            code in `replaces` that the site stands for (default 1; only
            with a NAICS code)

          - `shape`: hourly shape, `None` or `"flat"` (default), `"sector"`
            (the county's load of the sector), 12 monthly energy weights
            (UTC months) or an hourly `pd.Series` (MW, scaled to
            `energy_MWh`)

          - `source`: citation of the energy

        Description
        -----------

        The energy that the site replaces is taken out of its county, the
        remaining sector load of every county of the state is scaled so that
        it and the site energy add up to the state total, and the site's
        load is added to its county. The state total of the sector does not
        change. A `ValueError` is raised by `Total` when the sites of a
        sector use more than the state total, or a site replaces more than
        its county has. A name that is already registered is replaced, and
        a site of the `industry` site data with the same state and name is
        replaced by it. See *Site Loads* in the module documentation.
        """
        _sites.check(state,county,energy_MWh,sector,replaces,shape,share)
        name = name or f"{county} {state} {sector} site"
        cls.remove_sites(name=name)
        cls._SITES.append({"name":name,"state":state,"county":county,"sector":sector,
            "energy_MWh":float(energy_MWh),"replaces":replaces,"share":float(share),"shape":shape,
            "source":source,"origin":"registered"})
        _logger.debug(f"site {name!r} added: {county} {state} {sector} {energy_MWh:.0f} MWh")

    @classmethod
    def remove_sites(cls,state:str|None=None,name:str|None=None) -> None:
        """Remove registered sites: all of them, those of `state` or the one named `name`"""
        cls._SITES[:] = [x for x in cls._SITES
            if not ((state is None or x["state"] == state) and (name is None or x["name"] == name))]

    @classmethod
    def sites(cls,state:str|None=None,*,default:bool=True) -> pd.DataFrame:
        """Table of the sites that `Total` applies (one row each, without their shapes)

        Arguments
        ---------

          - `state`: only the sites of this state (default all)

          - `default`: include the `industry` site data, as `sites=True`
            does (default `True`); `False` lists the registered sites only,
            as `sites=None` uses them

        Returns
        -------

        `origin` is `"industry"` for the site data and `"registered"` for
        the sites of `add_site()` and `read_sites()`.
        """
        states = sorted({x["state"] for x in cls._SITES + (cls._default_sites() if default else [])})
        rows = [y for x in states if state in (None,x) for y in cls._active_sites(x,default=default)]
        return pd.DataFrame([{x:y.get(x) for x in _sites.COLUMNS} for y in rows],
            columns=_sites.COLUMNS)

    @classmethod
    def _default_sites(cls) -> list[dict]:
        """@private Sites of the `industry` site data for `TRAINING_YEAR`"""
        if cls._DEFAULT_SITES is None:
            cls._DEFAULT_SITES = _sites.default_sites(cls.TRAINING_YEAR)
        return cls._DEFAULT_SITES

    @classmethod
    def _active_sites(cls,state:str,*,default:bool) -> list[dict]:
        """@private Sites of a state: registered ones, and the site data not overridden by name"""
        registered = [x for x in cls._SITES if x["state"] == state]
        names = {x["name"] for x in registered}
        found = [x for x in cls._default_sites() if x["state"] == state and x["name"] not in names] if default else []
        return found + registered

    @classmethod
    def read_sites(cls,csvfile:str) -> None:
        """Register the sites of a CSV file

        The file has the columns `state`, `county` and `energy_MWh`, and may
        have `sector`, `name`, `source` and either `replaces_naics` (a NAICS
        code) or `replaces_MWh`. A file in the format of the `industry` site
        data (`energy_GWh`, `year`, `site`, `naics`, `naics_share`) is read
        too, for `TRAINING_YEAR`. Shapes are flat.
        """
        table = pd.read_csv(csvfile,dtype={"replaces_naics":str,"naics":str})
        if "energy_GWh" in table.columns:
            for site in _sites.default_rows(table,cls.TRAINING_YEAR):
                cls.add_site(site["state"],site["county"],site["energy_MWh"],sector=site["sector"],
                    name=site["name"],replaces=site["replaces"],share=site["share"],source=site["source"])
            return
        for row in table.to_dict("records"):
            kwargs = {x:row[x] for x in ["sector","name","source"]
                if isinstance(row.get(x),str)}
            replaces = None
            if isinstance(row.get("replaces_naics"),str):
                replaces = row["replaces_naics"]
            elif pd.notna(row.get("replaces_MWh",float("nan"))):
                replaces = float(row["replaces_MWh"])
            cls.add_site(row["state"],row["county"],float(row["energy_MWh"]),
                replaces=replaces,**kwargs)

    @classmethod
    def _state_energy(cls,state:str,sector:str) -> pd.Series:
        """@private 2018 energy (MWh) of a sector in every county of a state, without sites"""
        key = (state,sector,Commercial.CBECS,Commercial.CBECS_BY_STATE,Datacenter.UNLISTED,
            repr(cls.INDUSTRY_LOADSHAPE),repr(cls.AGRICULTURE_LOADSHAPE),
            repr(Industrial.WATER_SHARE),Industrial.DATACENTERS,
            repr(Agricultural.WATER_SHARE),Agricultural.DATACENTERS)
        if key not in cls._ENERGY:
            cls._ENERGY[key] = pd.Series({county:cls(state,county,sites=False)[f"elec_{sector}_MW"].sum()
                for county in _sites.counties(state)},dtype=float)
        return cls._ENERGY[key]

    @classmethod
    def _naics_energy(cls,state:str,county:str,sector:str) -> pd.Series:
        """@private 2018 inventory energy (MWh) of a county by NAICS code"""
        source = Agricultural if sector == "agricultural" else Industrial
        _,rows = electric_load(state,county,cls.TRAINING_YEAR,source.AGRICULTURAL,
            share=source.WATER_SHARE,datacenters=source.DATACENTERS)
        return rows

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
