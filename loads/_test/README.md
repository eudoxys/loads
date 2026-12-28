Load Testing
------------

To run the tests do the following from the repository root folder

	python3 -m venv .venv
	. .venv/bin/activate
	python3 -m pip install --upgrade pip
	pip install -e . pytest
	pytest loads/_test

Weather data requires NSRDB credentials in `~/.nsrdb/credentials.json` (see
https://www.eudoxys.com/weather). The first run downloads the building,
census, and weather data needed by the tests, which can take several minutes.

Estimator tests
---------------

`test_estimator.py` checks the row counts of `loads.estimator.Estimator`
results for Alameda County CA, for the holdout test, the reference year, and
contiguous and non-contiguous target years.

	pytest test_estimator.py

Calibration tests
-----------------

`test_calibrate_config.py` checks that `loads.calibrate.CalibrateConfig`
chooses the calibration from the data it is given (and rejects data that
supports none), that it holds and validates the options of that
calibration, and that `loads.calibrate.Calibrate` returns a synthetic
`Total`-like frame with the same columns calibrated by each method: the
basis matches the data, the DG and weather are unchanged, the sectors sum to
the total and the net load is the total less the DG. `test_calibrate_energy.py`
checks `CalibrateEnergy` on synthetic counties with whole-period and monthly
energy targets, with and without DG. `test_calibrate_panel.py` checks
`CalibrateTotal` and `CalibrateNet` on synthetic county and geohash panels
with each method, including coupled targets (state energy and regional
peak, panel peaks, demand by balancing authority with factors) and DG of
either sign and scale. All three are offline and run in seconds.

`test_calibrate.py` calibrates August 2020 county loads for all 407 WECC
counties to the state energy and CAISO/WECC peak targets in `data/`
(`energy_target.csv`, `peak_target.csv`, `state_groups.csv`) using the
predeclared 88-point weight search of `loads.calibrate.CalibrateEnergyPeak`.

County loads are `Estimator` TSGAM estimates from the local `cache`
package files (2018 sector loads and 2018 and 2020 weather), so nothing is
downloaded when the cache is populated. The first run builds and caches the 744 x 407 load matrix
in parallel (`LOADS_TEST_WORKERS` processes, default all cores); later runs
read it from the cache. Running `python test_calibrate.py` (optionally with
`--refresh`) builds the load matrix without running the tests. The weight
search itself takes several minutes. Set `LOADS_CACHEDIR` to use a cache
folder other than the default. Reports are written to the gitignored
`loads/tests/calibrate/` folder.

Because building the inputs from an empty cache downloads data for every
WECC county and takes hours, the test is skipped (e.g., in CI) unless the
cache already holds them; set `LOADS_TEST_BUILD=1` to build them anyway.
`test_calibrate_synthetic.py` checks the formulation on a small synthetic
system in seconds and always runs. `test_calibrate_peaks.py` checks
`CalibratePeaks` on synthetic hourly load and daily peaks and troughs,
including the `basis` and `columns` options, their `_MW` defaults and
calibration of net load to a BA report with fixed DG, also
offline and in seconds.

	pytest -s test_calibrate.py

`test_calibrate_hourly.py` checks `loads.calibrate.CalibrateHourly` on
six synthetic counties and three balancing authorities in seconds (offline;
the EIA-930 download is stubbed): agreement with a direct loop, BA shares
summing to demand, zero-estimate and missing-demand hours, unassigned
counties, invalid inputs, and node allocation. It always runs.
`test_validate_calibrate_hourly.py` runs the checks of
`loads/_validate/validate_calibrate_hourly.py` (BA shares, WECC total, US
only, nonnegative, `wecc240` comparison) on the same synthetic system and
checks that each passes on correct data and fails when the data is
perturbed. It is offline and always runs.

Cache archive test
------------------

`test_archive.py` checks that missing cache files are downloaded from the
`cache` package archive (the Eudoxys WECC data archive,
https://github.com/eudoxys/wecc) instead of being built.

  - The `Residential` and `Commercial` tests also check that `refresh=True`
    rebuilds instead of downloading and that a file missing from the archive
    is built. They run offline in seconds: the archive is a temporary folder
    served by a `file://` URL and the RESstock/COMstock builders are stubbed.

  - The `network` tests read the real archive for Alameda County CA into an
    empty temporary cache (`RESstock`, `COMstock`, `Units`, `Floorarea`,
    the deprecated `Industry` and `Agriculture`, `Total`'s own cache file,
    and the `Total` sector sum built from the archived sector files with
    `Total`'s own file kept out of reach), with every original source
    pointed at an invalid host so a rebuild fails. `Industrial` and
    `Agricultural` files are not archived yet, so the `Total` tests build
    them from the `industry` sources (NLR, EIA, Census). They
    download about 25 MB and take about 20 seconds.

	pytest test_archive.py

Data center test
----------------

`test_datacenter.py` checks, offline, `Datacenter` against the inventory of
the `datacenters` package (with synthetic weather for the cooling), that a
county without an operating facility reads no weather, that `Total` adds the
sector to cached files, that `Estimator` adds the load of each year to its
prediction and samples, and that each calibration method holds the data
centers fixed while the whole meets its targets (issue #49).

	pytest test_datacenter.py

Unlisted data center test
-------------------------

`test_datacenter_remainder.py` checks, offline, the data centers that are not in
the inventory (#92): the energy balance with the national total in each year, a
site added to the inventory, `FLOORAREA_SHARE`, the atlas without the listed
sites, and the load that `Total` and `Estimator` add to commercial, with
`Datacenter.UNLISTED` on and off. Use the command

	pytest test_datacenter_remainder.py

Housing units test
------------------

`test_units.py` checks that `Units` gives each county its own Census housing
units (issue #89): counties whose name starts another county's name,
independent cities, Connecticut (by county, not planning region), and an
error when a county has no Census row. These run offline on synthetic
tables. The `network` test downloads the Census table of every state (51
small files, about 30 seconds) and checks that the counties `fips` lists add
up to each state's total.

	pytest test_units.py

Commercial unmatched load test
------------------------------

`test_commercial_unmatched.py` checks, offline on a synthetic floor area
file, that `Commercial.unmatched_energy()` allocates the CBECS 2018 regional
electricity of the service, other and vacant buildings by `no_match` floor
area (filling suppressed regions from the national total), and that the
added load follows the county's ComStock shape and keeps
`elec_total_MW = baseload + cooling + heating` (issue #79).

	pytest test_commercial_unmatched.py

Sector overlap test
-------------------

`test_sector_overlap.py` checks, offline on synthetic source files, that the
NREL NAICS 11 (agriculture) energy is counted once by the deprecated
modules: `Industry` leaves out NAICS 11 and `Agriculture` leaves out the
end-use subtotal rows, so their sum equals the industry source total.

	pytest test_sector_overlap.py

Industrial and agricultural sector test
---------------------------------------

`test_industrial_sectors.py` checks, offline, `Industrial` and
`Agricultural` (issue #82): `industry.Inventory` and `industry.QPC` are
synthetic, the deprecated modules read a synthetic national table, the cache
archives are disabled, and `dgen.DG` is the synthetic DG of
`test_sector_dg.py`. It checks the columns and index, that NAICS 11 goes to
`Agricultural` and every other code to `Industrial` once, the QPC schedule in
local standard time, the non-electric columns from the deprecated modules,
the deduction of the industrial-billed `public_services` water from the
EIA industrial sales and the `WATER_SHARE` setting, the same for the
industrial-billed data centers (`DATACENTERS`, the year used, a deduction
larger than the sales, the energy from `eudoxys/datacenters`; issue #92), the
split of the `dgen` industrial DG by energy, that the `other` DG is in
neither, that net load is not clipped, cache reads, `refresh`, the
state-wide and national `table()` and the CLI that prints it, and the
`DeprecationWarning` of the deprecated modules. It takes a few seconds. The
tests of the data center table are in `eudoxys/datacenters`.

	pytest test_industrial_sectors.py

Agent skill tests
-----------------

The `test_skill_*.py` files test `loads.skill` (see `loads/skill/SKILL.md`).
They run offline in seconds, except `test_skill_network.py`.

  - `test_skill_loads_api.py` checks, without network, the `loads` behaviors
    that the skill documents (signatures, `Total` columns, `CalibrateEnergyPeak` input
    rules, DG sign conventions). A failure means `loads` changed: update
    `loads/skill/SKILL.md` and `loads/skill/reference/` to match.

  - `test_skill_fetch_offline.py` exercises the `Total` and `Estimator`
    front ends against stand-ins that reproduce their output contracts.

  - `test_skill_validate.py`, `test_skill_summarize_calibrate_aggregate.py`
    and `test_skill_locations_export.py` test the frame helpers on synthetic
    county frames (`skill_synthetic.py`) and the bundled `fips` data;
    `test_skill_examples.py` runs `loads/skill/examples/offline_demo.py`.

  - `test_skill_wecc.py` reads the precomputed files in `loads/wecc/`
    (skipped when they are not installed).

  - `test_skill_network.py` builds Alameda County CA end to end (2018
    sector sum, a 2020 estimate, and the sector frame). It downloads the
    national commercial, industrial and agricultural inventories and fits
    three TSGAM models, so it only runs when `LOADS_TEST_SKILL=1` is set.

	pytest loads/_test -k skill -m "not network"
	LOADS_TEST_SKILL=1 pytest loads/_test/test_skill_network.py
