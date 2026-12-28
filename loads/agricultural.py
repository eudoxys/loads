"""Agricultural load data

`Agricultural` returns the hourly agricultural load of a county for a year:
the NAICS 11 (agriculture, forestry, fishing and hunting) electricity of the
[`industry`](https://www.eudoxys.com/industry) inventory
(`industry.Inventory`, NREL #97 scaled so that each state's total over all
NAICS codes equals the year's EIA-861 industrial retail sales less the
industrial-billed water, wastewater and data centers, see
`loads.industrial`), shaped with
the `industry.LoadShape` of each code (continuous operation). It is the
complement of `loads.industrial.Industrial`, which leaves NAICS 11 out
(DESIGN decision 4b), and replaces the deprecated
`loads.agriculture.Agriculture`.

`Agricultural` has the same arguments, columns and caveats as
`loads.industrial.Industrial`; its cache file code is `A`. Its `elec_dg_MW` is
its share of the county's `dgen` industrial DG (issue #82, DESIGN decision
10d): EIA reports agricultural accounts (e.g., irrigation) as commercial or
industrial depending on the utility, and `dgen` has no agricultural sector.

Example
-------

Get the 2018 agricultural load of Fresno County CA:

    from loads.agricultural import Agricultural
    data = Agricultural("CA","Fresno")
    print((data[["elec_total_MW","elec_dg_MW","elec_net_MW"]].sum()/1000).round(1))

which outputs the 2018 energy (GWh)

    elec_total_MW    499.6
    elec_dg_MW       -24.7
    elec_net_MW      474.9
    dtype: float64

Caveats
-------

  - Agriculture is flat: no openly licensed hourly or seasonal schedule was
    found for it (`industry` decision 18d), so irrigation pumping has no
    summer peak.

  - The non-electric columns are the 2014 NREL non-electric energy of the
    deprecated `loads.agriculture.Agriculture` (not scaled), shaped like
    the electric load (DESIGN decision 4c).
"""

import logging

from loads.industrial import Industrial

_logger = logging.getLogger(__file__)

class Agricultural(Industrial):
    """Hourly agricultural load of a county (NAICS 11)

    Same columns as `loads.industrial.Industrial`.
    """

    AGRICULTURAL = True
    """@private Whether the sector holds the NAICS 11 codes"""

    CODE = "A"
    """@private Cache file code"""

if __name__ == "__main__":
    """Main script

    The main script builds the 2018 cache of every WECC county.
    """
    import sys
    from fips import Counties
    refresh = "--refresh" in sys.argv
    debug = "--debug" in sys.argv
    logging.basicConfig(level=logging.DEBUG if debug else logging.INFO)

    for _state,_county in Counties(use_index="SYSTEM",selection="WECC")[["ST","COUNTY"]].values:
        try:
            Agricultural(_state,_county,dgen=False,refresh=refresh)
            _logger.info(f"{_county} {_state} ok")
        except Exception as err: # pylint: disable=broad-exception-caught
            (_logger.exception if debug else _logger.error)(f"{_county} {_state}: {err}")
