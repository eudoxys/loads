"""Guard the facts the agent skill (`loads/skill/`) documents about `loads`

These tests import `loads` but touch no network. Each one pins a behavior
that `loads/skill/SKILL.md` or `loads/skill/reference/` describes. If one
fails after a change to `loads`, update the skill documentation (and
`loads.skill.schema`) in the same change to describe the new behavior; do not
just relax the test.
"""

import inspect
import os

import numpy as np
import pandas as pd
import pytest

import loads
from loads.skill import schema


def params(fn):
    return inspect.signature(fn).parameters


# --- Total ---------------------------------------------------------------------

def test_total_signature():
    # DESIGN.md decision 20: Total only sums the sectors
    p = params(loads.Total.__init__)
    assert list(p) == ["self", "state", "county", "fuel", "refresh", "sites"]
    for name in ("fuel", "refresh", "sites"):
        assert p[name].kind is inspect.Parameter.KEYWORD_ONLY
    assert p["fuel"].default == "elec" and p["refresh"].default is False
    assert p["sites"].default is True  # api.md: industry site data + registered sites (decision 22)
    assert "year" not in p  # footguns.md #1: no year argument
    for gone in ("Y", "X", "dg", "date_range", "samples", "percentile", "holdout"):
        assert gone not in p
    for gone in ("TSGAM_CONFIG", "EXOGENOUS_VARIABLES", "test", "cache"):
        assert not hasattr(loads.Total, gone)


def test_cli_year_is_dropped_for_total():
    # footguns.md #3: makeargs keeps only annotated __init__ args; Total has no `year`
    assert "year" not in loads.Total.makeargs(state="CA", county="Alameda", year=2020)


def test_total_constants_match_schema():
    assert loads.Total.TRAINING_YEAR == schema.TRAINING_YEAR
    assert tuple(loads.Total.SECTORS) == schema.SECTORS
    assert tuple(loads.Total.COLUMNS) == schema.TOTAL_COLUMNS


def test_total_sums_sectors_only(monkeypatch, tmp_path):
    import loads.total as total
    from cache import Cache

    idx = pd.date_range("2018-01-01", periods=48, freq="1h", tz="UTC", name="timestamp")

    def stock(value):
        class Stock(pd.DataFrame):
            CBECS = False  # DESIGN.md decision 3e: tested in test_commercial_cbecs.py

            def __init__(self, state, county, *, dgen=None, cbecs=None, refresh=False):
                assert dgen is False  # Total needs no sector DG (#76)
                super().__init__({"elec_total_MW": value, "nonelec_total_MW": value / 2,
                                  "elec_dg_MW": -1.0}, index=idx)
        return Stock

    def inventory(value):
        # DESIGN.md decision 4b: Industrial/Agricultural for the training year, no DG
        class Sector(pd.DataFrame):
            def __init__(self, state, county, *, year=None, dgen=None, refresh=False):
                assert year == loads.Total.TRAINING_YEAR and dgen is False
                super().__init__({"elec_total_MW": value, "nonelec_total_MW": value / 2,
                                  "elec_dg_MW": -1.0}, index=idx)
        return Sector

    class Public(pd.DataFrame):
        # DESIGN.md decision 3c: public_services folded into commercial and transportation
        SECTORS = {"elec_commercial": [], "elec_transportation": []}

        def __init__(self, state, county, year=2018, *, collect=None):
            assert year == loads.Total.TRAINING_YEAR and collect is self.SECTORS
            super().__init__({"elec_commercial_MW": 2.0, "elec_transportation_MW": 1.0}, index=idx)

    monkeypatch.setattr(Cache, "CACHEDIR", str(tmp_path))
    monkeypatch.setattr(total, "Residential", stock(10.0))
    monkeypatch.setattr(total, "Commercial", stock(20.0))
    monkeypatch.setattr(total, "Industrial", inventory(3.0))
    monkeypatch.setattr(total, "Agricultural", inventory(1.0))
    monkeypatch.setattr(total, "PublicServices", Public)
    # DESIGN.md decision 3d: unlisted data centers folded into commercial
    monkeypatch.setattr(total, "county_load",
                        lambda state, county, year: pd.DataFrame({"elec_total_MW": 4.0}, index=idx))
    out = loads.Total("CA", "Alameda", refresh=True)
    assert tuple(out.columns) == schema.TOTAL_COLUMNS  # no weather, DG or net load
    assert out.index.name == "timestamp" and str(out.index.tz) == "UTC"
    assert np.allclose(out["elec_total_MW"], 41.0) and np.allclose(out["elec_commercial_MW"], 26.0)
    assert np.allclose(out["elec_transportation_MW"], 1.0)
    non = loads.Total("CA", "Alameda", fuel="nonelec", refresh=True)
    assert list(non.columns) == [c.replace("elec_", "nonelec_") for c in schema.TOTAL_COLUMNS]
    assert np.allclose(non["nonelec_total_MW"], 17.0)  # public_services has no non-electric load
    assert (non["nonelec_transportation_MW"] == 0).all()
    # DESIGN.md decision 21: data centers are a sector, none listed in Alameda CA
    assert (out["elec_datacenter_MW"] == 0).all() and (non["nonelec_datacenter_MW"] == 0).all()
    with pytest.raises(ValueError, match="fuel"):
        loads.Total("CA", "Alameda", fuel="gas")


def test_total_without_public_services(monkeypatch, tmp_path):
    # public_services covers CONUS and DC only: elsewhere its loads are zero
    import loads.total as total
    idx = pd.date_range("2018-01-01", periods=24, freq="1h", tz="UTC", name="timestamp")

    class Missing:
        SECTORS = {}

        def __init__(self, *args, **kwargs):
            raise KeyError("state='AK' is not covered (CONUS states and DC only)")

    monkeypatch.setattr(total, "PublicServices", Missing)
    out = total.Total._public_services("AK", "Anchorage", idx)
    assert list(out.columns) == ["elec_commercial_MW", "elec_transportation_MW"]
    assert (out == 0).all().all() and out.index.equals(idx)


def test_total_legacy_loadshape_warns(monkeypatch, tmp_path):
    # the deprecated Total.INDUSTRY_LOADSHAPE uses the deprecated loads.industry.Industry
    import loads.total as total
    from cache import Cache

    idx = pd.date_range("2018-01-01", periods=24, freq="1h", tz="UTC", name="timestamp")

    def stock(*args, **kwargs):
        return pd.DataFrame({"elec_total_MW": 1.0, "nonelec_total_MW": 1.0}, index=idx)
    stock.CBECS = False  # DESIGN.md decision 3e: tested in test_commercial_cbecs.py

    def legacy(state, county, loadshape, refresh=False):
        return pd.DataFrame({"elec_total_MW": 5.0 * loadshape[0], "nonelec_total_MW": 0.0}, index=idx)

    monkeypatch.setattr(Cache, "CACHEDIR", str(tmp_path))
    monkeypatch.setattr(loads.Datacenter, "UNLISTED", False)
    for name in ("Residential", "Commercial", "Industrial", "Agricultural"):
        monkeypatch.setattr(total, name, stock)
    monkeypatch.setattr(total, "Industry", legacy)
    class Missing:
        SECTORS = {}

        def __init__(self, *args, **kwargs):
            raise KeyError("not covered")

    monkeypatch.setattr(total, "PublicServices", Missing)
    monkeypatch.setattr(total.Total, "INDUSTRY_LOADSHAPE", pd.DataFrame({0: 2.0}, index=idx))
    with pytest.warns(DeprecationWarning, match="INDUSTRY_LOADSHAPE"):
        out = total.Total("CA", "Alameda", refresh=True)
    assert np.allclose(out["elec_industrial_MW"], 10.0)
    assert np.allclose(out["elec_agricultural_MW"], 1.0)


def test_estimator_constants_match_schema():
    import loads.estimator as est
    cfg = est.EstimatorConfig()
    assert tuple(cfg.weather) == schema.ESTIMATOR_WEATHER
    assert schema.PREDICTABLE_TARGETS["elec_total_MW"] == (tuple(cfg.sectors), cfg.enduse)
    lags = sorted({l for w in cfg.weather for l in est.WEATHER_CONFIG[w].lags})
    assert tuple(lags) == schema.ESTIMATOR_LAGS
    assert est.REFERENCE_YEAR == schema.TRAINING_YEAR
    p = params(est.Estimator.__init__)
    assert list(p) == ["self", "county_st", "years", "config"]
    # api.md sampling options (tested in test_estimator.py)
    assert (cfg.samples, cfg.percentile, cfg.random_state, cfg.ar, cfg.solver) == (None, 96, 42, False, "SCS")


def test_total_positional_year_raises():
    with pytest.raises(TypeError):
        loads.Total("CA", "Alameda", 2020)


# --- sector models --------------------------------------------------------------

def test_building_types_match_schema():
    assert set(loads.RESstock.BUILDING_TYPES) == set(schema.RESIDENTIAL_BUILDING_TYPES)
    assert set(loads.COMstock.BUILDING_TYPES) == set(schema.COMMERCIAL_BUILDING_TYPES)


def test_sector_models_keyword_only_after_county():
    for cls in (loads.Residential, loads.Commercial):
        p = params(cls.__init__)
        assert p["refresh"].kind is inspect.Parameter.KEYWORD_ONLY
        assert "year" not in p  # 2018 only


def test_sector_dgen_documented():
    # api.md: `dgen` is keyword-only and on by default; the sector frames
    # report the eudoxys/dgen DG of their sector (#76)
    for cls in (loads.Residential, loads.Commercial):
        p = params(cls.__init__)
        assert p["dgen"].kind is inspect.Parameter.KEYWORD_ONLY
        assert p["dgen"].default is None and cls.DGEN is True
    for cls in (loads.Industrial, loads.Agricultural):
        p = params(cls.__init__)
        assert list(p) == ["self", "state", "county", "year", "dgen", "refresh"]
        assert all(p[x].kind is inspect.Parameter.KEYWORD_ONLY for x in ("year", "dgen", "refresh"))
        assert p["year"].default is None and cls.YEAR == schema.TRAINING_YEAR
        assert p["dgen"].default is None and cls.DGEN is True
    from loads._sector_dg import SECTORS
    assert SECTORS == ["residential", "commercial", "industrial"]  # no `other` (#82)


def test_commercial_unmatched_documented():
    # api.md: `unmatched` is keyword-only and on by default; the added load
    # changes only the electric columns (issue #79)
    p = params(loads.Commercial.__init__)
    assert p["unmatched"].kind is inspect.Parameter.KEYWORD_ONLY
    assert p["unmatched"].default is None and loads.Commercial.UNMATCHED is True
    idx = pd.date_range("2018-01-01", periods=48, freq="1h", tz="UTC")
    frame = pd.DataFrame({"elec_baseload_MW": 1.0, "elec_cooling_MW": 0.5, "elec_heating_MW": 0.5,
                          "elec_dg_MW": 0.0, "nonelec_total_MW": 3.0}, index=idx)
    out = loads.Commercial._add_unmatched(frame, 48.0)
    assert np.allclose(out["elec_total_MW"], 3.0) and np.allclose(out["elec_net_MW"], 3.0)
    assert np.allclose(out["nonelec_total_MW"], 3.0)


def test_total_sites_documented():
    # api.md: Total.add_site and its registry (DESIGN.md decision 22, issue #77)
    p = params(loads.Total.add_site)
    assert list(p) == ["state", "county", "energy_MWh", "sector", "name", "replaces", "share",
                       "shape", "source"]
    assert p["sector"].default == "industrial" and p["share"].default == 1.0
    for name in ("replaces", "shape", "name", "source"):
        assert p[name].default is None
    for name in ("remove_sites", "sites", "read_sites"):
        assert callable(getattr(loads.Total, name))
    assert params(loads.Total.sites)["default"].default is True
    loads.Total.remove_sites()
    assert list(loads.Total.sites(default=False).columns) == [
        "name", "state", "county", "sector", "energy_MWh", "replaces", "share", "source", "origin"]


def test_commercial_cbecs_documented():
    # api.md: `cbecs` is keyword-only and on by default (DESIGN.md decision 3e)
    p = params(loads.Commercial.__init__)
    assert p["cbecs"].kind is inspect.Parameter.KEYWORD_ONLY
    assert p["cbecs"].default is None and loads.Commercial.CBECS is True
    # api.md: one factor per state by default (DESIGN.md decision 3f)
    assert loads.Commercial.CBECS_BY_STATE is True


# --- CalibrateEnergyPeak -----------------------------------------------------------

def _panel(months=("2020-07",), units=("Alameda CA", "Kern CA", "Washoe NV")):
    idx = pd.DatetimeIndex([], tz="UTC")
    for m in months:
        start = pd.Timestamp(f"{m}-01", tz="UTC")
        idx = idx.append(pd.date_range(start, start + pd.offsets.MonthEnd(0) + pd.Timedelta(hours=23),
                                       freq="1h"))
    h = np.arange(len(idx))
    X = pd.DataFrame({u: 100 * (k + 1) * (1.5 + np.sin(2 * np.pi * (h % 24) / 24))
                      for k, u in enumerate(units)}, index=idx.rename("timestamp"))
    D = pd.DataFrame({u: 10 * (k + 1) * np.clip(np.sin(2 * np.pi * ((h - 14) % 24) / 24), 0, None)
                      for k, u in enumerate(units)}, index=X.index)
    net = X - D
    energy = {st: float(net[[u for u in units if u.endswith(st)]].sum().sum()) * 1.03 for st in ("CA", "NV")}
    peak = {"ALL": float(net.sum(axis=1).max()) * 1.01}
    return X, D, energy, peak


def test_calibrate_signature():
    p = params(loads.CalibrateEnergyPeak.__init__)
    for name in ("energy", "peak"):
        assert p[name].kind is inspect.Parameter.KEYWORD_ONLY
        assert p[name].default is inspect.Parameter.empty  # both required
    assert {"dg", "states", "regions", "search", "progress"} <= set(p)
    from loads.calibrate import CalibrationError  # noqa: F401
    import loads.calibrate as cal
    assert not hasattr(cal, "fit_load") and not hasattr(loads.CalibrateEnergyPeak, "load")


def test_calibrate_dg_must_be_positive_output():
    from loads.calibrate import CalibrationError
    X, D, energy, peak = _panel()
    with pytest.raises(CalibrationError, match="nonnegative"):
        loads.CalibrateEnergyPeak(X, energy=energy, peak=peak, dg=-D)  # elec_dg_MW convention is rejected
    out = loads.CalibrateEnergyPeak(X, energy=energy, peak=peak, dg=D)
    assert out.shape == X.shape and np.allclose(out.net, out - D)


def test_calibrate_rejects_nan_edges():
    from loads.calibrate import CalibrationError
    X, D, energy, peak = _panel()
    X.iloc[:3] = np.nan  # Estimator's lag window
    with pytest.raises(CalibrationError, match="missing"):
        loads.CalibrateEnergyPeak(X, energy=energy, peak=peak, dg=D)


def test_calibrate_without_peak_regions_raises():
    # footguns.md #13: CalibrateEnergyPeak does no energy-only shaping (peak={}) ...
    X, D, energy, _ = _panel()
    with pytest.raises(KeyError):
        loads.CalibrateEnergyPeak(X, energy=energy, peak={}, dg=D)
    # ... CalibrateEnergy does, per unit, with DG fixed and either sign
    targets = {u: 1.1 * float((X[u] - D[u]).sum()) for u in X.columns}
    out = loads.CalibrateEnergy(X, targets, dg=-D)
    assert np.allclose(out.net.sum(), pd.Series(targets))
    assert np.allclose(out / X, out.scale)  # proportional: shape kept


def test_calibrate_is_affine_per_utc_month():
    X, D, energy, peak = _panel(months=("2020-07", "2020-08"))
    out = loads.CalibrateEnergyPeak(X, energy=energy, peak=peak, dg=D)  # same targets for both months
    assert len(out.summary) == 2  # one block per UTC calendar month
    par = out.parameters.reset_index()
    for (block, unit), row in out.parameters.iterrows():
        rows = X.index.tz_convert("UTC").tz_localize(None).to_period("M") == block.tz_localize(None).to_period("M")
        assert np.allclose(out.loc[rows, unit], row.scale * X.loc[rows, unit] + row.offset_MW)
    assert par.offset_MW.abs().max() > 0  # an offset, not a proportional rescale


# --- CalibratePeaks ----------------------------------------------------------------

def test_calibrate_peaks_signature():
    p = params(loads.CalibratePeaks.__init__)
    assert list(p)[:3] == ["self", "load", "peaks"]
    assert p["peak"].kind is inspect.Parameter.KEYWORD_ONLY and p["peak"].default == 1.0
    assert p["trough"].kind is inspect.Parameter.KEYWORD_ONLY and p["trough"].default == 0.0
    for name in ("basis", "columns"):
        assert p[name].kind is inspect.Parameter.KEYWORD_ONLY and p[name].default is None


def _peaks_case():
    X, _, _, _ = _panel()
    X = X.add_suffix("_MW")  # the default basis and columns are the _MW columns
    days = pd.date_range("2020-07-01", periods=31, freq="D", tz="UTC", name="timestamp")
    daily = X.sum(axis=1).resample("D")
    peaks = pd.DataFrame({"max": daily.max().values * 1.2, "min": daily.min().values * 0.8}, index=days)
    return X, peaks


def test_calibrate_peaks_percentiles_leave_hours_above_peak():
    # footguns.md #34: percentiles, not extremes; matched on the column sum
    X, peaks = _peaks_case()
    out = loads.CalibratePeaks(X, peaks, peak=0.9, trough=0.1)
    assert out.calibrated.all()
    assert (out.parameters.fraction_above <= 0.1).all() and (out.parameters.fraction_above > 0).any()
    total = out.sum(axis=1).resample("D").max().values
    assert (total > peaks["max"].values).any()
    exact = loads.CalibratePeaks(X, peaks).sum(axis=1).resample("D")
    assert np.allclose(exact.max().values, peaks["max"].values)
    assert np.allclose(exact.min().values, peaks["min"].values)


def test_calibrate_peaks_basis_and_columns():
    # api.md: percentiles of the basis sum; only `columns` change, offset shared by mean / basis mean
    X, peaks = _peaks_case()
    parts = list(X.columns)
    X["Total"] = X.sum(axis=1)
    out = loads.CalibratePeaks(X, peaks, basis="Total", columns=parts + ["Total"])
    assert np.allclose(out[parts].sum(axis=1), out["Total"])
    assert np.allclose(out["Total"].resample("D").max().values, peaks["max"].values)
    one = loads.CalibratePeaks(X, peaks, basis="Total", columns="Kern CA_MW")
    assert np.allclose(one.drop(columns="Kern CA_MW"), X.drop(columns="Kern CA_MW"))


def test_calibrate_peaks_default_is_mw_columns():
    # api.md / footguns.md #34: defaults are the _MW columns; none raises
    from loads.calibrate import CalibrationError
    X, peaks = _peaks_case()
    X["temperature_degF"] = 70.0
    out = loads.CalibratePeaks(X, peaks)
    assert out.basis == out.calibrated_columns == [c for c in X if c.endswith("_MW")]
    assert (out["temperature_degF"] == 70.0).all()
    with pytest.raises(CalibrationError, match="_MW"):
        loads.CalibratePeaks(X[["temperature_degF"]], peaks)


def test_calibrate_peaks_ba_net_basis_keeps_dg_fixed():
    # footguns.md #34 / workflows.md: BA demand is net load; NSRDB/dGen DG is not calibrated
    X, peaks = _peaks_case()
    h = np.arange(len(X))
    X = pd.DataFrame({"elec_total_MW": X.sum(axis=1)})
    X["elec_dg_MW"] = -50 * np.clip(np.sin(2 * np.pi * ((h - 14) % 24) / 24), 0, None)
    X["elec_net_MW"] = X["elec_total_MW"] - np.abs(X["elec_dg_MW"])
    out = loads.CalibratePeaks(X, peaks, basis="elec_net_MW", columns="elec_net_MW")
    assert np.allclose(out["elec_dg_MW"], X["elec_dg_MW"])
    assert np.allclose(out["elec_net_MW"].resample("D").max().values, peaks["max"].values)
    both = loads.CalibratePeaks(X, peaks, basis="elec_net_MW", columns=["elec_total_MW", "elec_net_MW"])
    assert not np.allclose(both["elec_total_MW"] - np.abs(both["elec_dg_MW"]), both["elec_net_MW"])


def test_calibrate_peaks_outside_intervals_unchanged():
    X, peaks = _peaks_case()
    out = loads.CalibratePeaks(X, peaks.iloc[:10])
    assert out.calibrated.sum() == 10 * 24
    assert np.allclose(out[~out.calibrated], X[~out.calibrated])


def test_cast_module_removed():
    with pytest.raises(ModuleNotFoundError):
        __import__("loads.cast")


# --- Calibrate / CalibrateConfig ---------------------------------------------------

def _total_frame(months=("2020-07",)):
    X, D, _, _ = _panel(months=months, units=("Alameda CA", "Kern CA"))
    frame = pd.DataFrame({"elec_residential_MW": X["Alameda CA"], "elec_commercial_MW": X["Kern CA"]})
    frame["elec_total_MW"] = frame.sum(axis=1)
    frame["elec_dg_MW"] = -D.sum(axis=1)
    frame["elec_net_MW"] = frame["elec_total_MW"] + frame["elec_dg_MW"]
    frame["temperature_degF"] = 70.0
    return frame


def test_calibrate_signatures():
    # api.md: Calibrate(data, config); CalibrateConfig(*, energy, peak, peaks, demand, basis, **options)
    p = params(loads.Calibrate.__init__)
    assert list(p)[1:] == ["data", "config"]
    p = params(loads.CalibrateConfig.__init__)
    assert [n for n in p if p[n].kind is inspect.Parameter.KEYWORD_ONLY] == \
        ["energy", "peak", "peaks", "demand", "dg", "fixed", "factors", "basis"]
    assert p["options"].kind is inspect.Parameter.VAR_KEYWORD
    p = params(loads.CalibrateEnergy.__init__)
    assert list(p)[1:3] == ["load", "energy"] and p["dg"].kind is inspect.Parameter.KEYWORD_ONLY
    p = params(loads.CalibrateHourly.__init__)
    assert list(p)[1:4] == ["load", "factors", "demand"]
    assert {"dg", "fixed", "missing", "refresh"} <= set(p)
    for cls in (loads.CalibrateEnergy, loads.CalibrateEnergyPeak):
        assert params(cls.__init__)["fixed"].default is None
    import loads.calibrate as cal
    assert not hasattr(cal, "CalibrateForm930")


def test_calibrate_config_chooses_method():
    # footguns.md #35, api.md table
    from loads.calibrate import CalibrationError
    frame = _total_frame()
    peaks = frame["elec_net_MW"].resample("D").agg(["max", "min"])
    assert loads.CalibrateConfig(energy=1.0).method is loads.CalibrateEnergy
    assert loads.CalibrateConfig(energy=1.0, peak=2.0).method is loads.CalibrateEnergyPeak
    assert loads.CalibrateConfig(peaks=peaks, peak=0.95).method is loads.CalibratePeaks
    assert loads.CalibrateConfig(demand=frame["elec_net_MW"]).method is loads.CalibrateHourly
    for data in ({}, {"peak": 1.0}, {"energy": 1.0, "demand": frame["elec_net_MW"]},
                 {"energy": 1.0, "peaks": peaks}):
        with pytest.raises(CalibrationError):
            loads.CalibrateConfig(**data)
    with pytest.raises(CalibrationError, match="not an option"):
        loads.CalibrateConfig(energy=1.0, search=True)
    config = loads.CalibrateConfig(energy=1.0, peak=2.0, search=True)
    assert config.shape_weight == 1.0
    config.shape_weight = 2.0
    assert config.options == {"search": True, "shape_weight": 2.0}
    assert "CalibrateEnergyPeak" in repr(config)


def test_calibrate_keeps_columns_and_dg():
    # api.md: same columns; net matched; DG and weather unchanged; total and sectors rebuilt
    frame = _total_frame()
    target = 1.1 * frame["elec_net_MW"].sum()
    out = loads.Calibrate(frame, loads.CalibrateConfig(energy=target))
    assert list(out.columns) == list(frame.columns) and out.basis == "elec_net_MW"
    assert np.isclose(out["elec_net_MW"].sum(), target)
    assert np.allclose(out["elec_dg_MW"], frame["elec_dg_MW"])
    assert (out["temperature_degF"] == 70.0).all()
    assert np.allclose(out[["elec_residential_MW", "elec_commercial_MW"]].sum(axis=1), out["elec_total_MW"])
    assert np.allclose(out["elec_net_MW"], out["elec_total_MW"] - np.abs(out["elec_dg_MW"]))


def test_calibrate_peaks_through_calibrate_rebuilds_total():
    # footguns.md #34: Calibrate matches elec_net_MW with fixed DG and rebuilds the rest
    frame = _total_frame()
    daily = frame["elec_net_MW"].resample("D")
    peaks = pd.DataFrame({"max": daily.max() * 1.2, "min": daily.min() * 0.8})
    out = loads.Calibrate(frame, loads.CalibrateConfig(peaks=peaks))
    assert np.allclose(out["elec_net_MW"].resample("D").max(), peaks["max"])
    assert np.allclose(out["elec_total_MW"], out["elec_net_MW"] + np.abs(frame["elec_dg_MW"]))


def test_calibrate_number_targets_and_missing_demand():
    # footguns.md #35: a number is refused for CalibrateEnergyPeak across months;
    # missing demand is NaN unless missing="keep"; NaN edges are rejected
    from loads.calibrate import CalibrationError
    frame = _total_frame(months=("2020-07", "2020-08"))
    with pytest.raises(CalibrationError, match="every month"):
        loads.Calibrate(frame, loads.CalibrateConfig(energy=1.0e6, peak=1.0e3))
    demand = frame["elec_net_MW"] * 1.1
    demand.iloc[0] = np.nan
    assert loads.Calibrate(frame, loads.CalibrateConfig(demand=demand))["elec_net_MW"].isna().sum() == 1
    keep = loads.Calibrate(frame, loads.CalibrateConfig(demand=demand, missing="keep"))
    assert not keep["elec_net_MW"].isna().any()
    edges = frame.copy()
    edges.iloc[:2, edges.columns.get_loc("elec_net_MW")] = np.nan
    with pytest.raises(CalibrationError, match="lag-window"):
        loads.Calibrate(edges, loads.CalibrateConfig(energy=1.0e6))


def test_calibrate_panels():
    # api.md CalibrateTotal/CalibrateNet; footguns.md #36, #37
    from loads.calibrate import CalibrationError
    X, D, _, _ = _panel(units=("Alameda CA", "Kern CA", "Washoe NV"))
    net = X - D
    targets = {u: 1.05 * float(net[u].sum()) for u in X.columns}
    for dg in (D, -D, 1.5 * D):  # either sign, any scale: held fixed
        out = loads.CalibrateNet(X - dg.abs(), loads.CalibrateConfig(energy=targets, dg=dg))
        assert np.allclose(out.sum(), pd.Series(targets)) and np.allclose(out.total - out, dg.abs())
    tot = loads.CalibrateTotal(X, loads.CalibrateConfig(demand=1.1 * net.sum(axis=1), dg=D))
    assert np.allclose(tot.net.sum(axis=1), 1.1 * net.sum(axis=1))
    no_dg = loads.CalibrateTotal(X, loads.CalibrateConfig(demand=1.1 * net.sum(axis=1)))
    assert np.allclose(no_dg.sum(axis=1), 1.1 * net.sum(axis=1))  # without dg the total matches
    with pytest.raises(CalibrationError, match="County ST"):
        loads.CalibrateTotal(X.rename(columns={"Kern CA": "Kern"}), loads.CalibrateConfig(energy=targets))
    nodes = X.set_axis(["9q9p1x", "9q5ctr", "9r4e2u"], axis=1)
    with pytest.raises(CalibrationError, match="states"):
        loads.CalibrateTotal(nodes, loads.CalibrateConfig(energy={"CA": 1.0}, peak={"ALL": 1.0}))
    daily = net.sum(axis=1).resample("D")
    peaks = pd.DataFrame({"max": daily.max() * 1.1, "min": daily.min() * 0.9})
    out = loads.CalibrateNet(net, loads.CalibrateConfig(peaks=peaks, dg=D))
    assert np.allclose(out.sum(axis=1).resample("D").max(), peaks["max"])  # the panel sum
    frame = pd.DataFrame({"elec_total_MW": X["Alameda CA"]})
    with pytest.raises(CalibrationError, match="config.dg"):
        loads.Calibrate(frame, loads.CalibrateConfig(energy=1.0, dg=D))


# --- Estimator, Energy, DG ---------------------------------------------------------

def test_estimator_uses_county_st():
    p = params(loads.Estimator.__init__)
    assert list(p)[1] == "county_st"
    from loads.estimator import EstimatorConfig
    assert EstimatorConfig().log is True and EstimatorConfig().holdout == "5w"
    assert EstimatorConfig().solver == "SCS" and tuple(EstimatorConfig().harmonics) == (3, 3, 8)
    assert EstimatorConfig.outlier_regularizer is None and "outlier_regularizer" not in EstimatorConfig._fields
    assert EstimatorConfig().fold == 0 and "fold" in EstimatorConfig._fields  # #38 folds


def test_estimator_trains_with_public_services(monkeypatch):
    # DESIGN.md decision 3c: Estimator trains on Total's sectors, public_services included
    import loads.estimator as est
    idx = pd.date_range("2018-01-01", "2019-01-01", freq="1h", inclusive="left", tz="UTC", name="timestamp")

    def sector(value):
        def build(state, county, **kwargs):
            return pd.DataFrame({"elec_total_MW": value, "elec_net_MW": value - 0.5,
                                 "nonelec_total_MW": value / 2}, index=idx)
        return build

    def public(state, county, index):
        return pd.DataFrame({"elec_commercial_MW": 2.0, "elec_transportation_MW": 1.0}, index=index)

    for name, value in [("Residential", 10.0), ("Commercial", 20.0), ("Industrial", 3.0), ("Agricultural", 1.0)]:
        monkeypatch.setattr(est, name, sector(value))
    monkeypatch.setattr(est.Estimator, "_public_services", classmethod(lambda cls, *a: public(*a)))
    cfg = est.EstimatorConfig()
    assert cfg.public_services is True and list(cfg.sectors) == list(schema.SECTORS) == est.SECTORS
    load = lambda **kw: est.Estimator._load_sectors(list(cfg.sectors), "CA", "Alameda", **kw)
    out = load(enduse="elec_total_MW")
    assert len(out) == 8760 and np.allclose(out["elec_total_MW"], 37.0)  # as Total's elec_total_MW
    assert np.allclose(load(enduse="elec_net_MW")["elec_net_MW"], 37.0 - 4 * 0.5)
    assert np.allclose(load(enduse="elec_total_MW", public_services=False)["elec_total_MW"], 34.0)
    assert np.allclose(load(enduse="nonelec_total_MW")["nonelec_total_MW"], 17.0)  # no non-electric load
    commercial = est.Estimator._load_sectors(["commercial"], "CA", "Alameda", "elec_total_MW")
    assert np.allclose(commercial["elec_total_MW"], 22.0)  # as Total's elec_commercial_MW, without the unlisted data centers
    transit = est.Estimator._load_sectors(["transportation"], "CA", "Alameda", "elec_total_MW")
    assert transit.index.equals(idx) and np.allclose(transit["elec_total_MW"], 1.0)
    with pytest.raises(est.EstimatorError):
        est.Estimator._load_sectors(["water"], "CA", "Alameda", "elec_total_MW")


def test_datacenter_signature():
    # DESIGN.md decision 21: api.md "Datacenter"
    p = params(loads.Datacenter.__init__)
    assert list(p)[1:] == ["state", "county", "year", "weather"]
    assert p["year"].default is None and p["weather"].default is None
    assert loads.Datacenter.YEAR == 2018 and loads.Datacenter.LOAD_FACTOR == 1.0
    # DESIGN.md decision 3d: unlisted data centers
    assert loads.Datacenter.UNLISTED is True and loads.Datacenter.FLOORAREA_SHARE == 1.0
    assert params(loads.Datacenter.table)["unlisted"].default is False
    data = loads.Datacenter("CA", "Alameda", year=2025)  # no facility: zero, no weather read
    assert list(data.columns) == loads.Datacenter.COLUMNS and len(data) == 8760 and (data == 0).all().all()


def test_estimator_fold_groups():
    # #38: fold=0 is the old every-Nth-interval holdout; fold=k shifts it by k
    from loads.estimator import EstimatorError, _get_holdout
    idx = pd.date_range("2018-01-01", "2018-01-10 23:00", freq="1h", tz="UTC")
    frame = pd.DataFrame({"x": 0.0}, index=idx)
    days = lambda k: sorted({t.day for t in _get_holdout(frame, "5d", k)})
    assert days(0) == [4, 9] and days(1) == [5, 10]  # ndx is the 1-based day of year
    with pytest.raises(EstimatorError):
        _get_holdout(frame, "5d", 5)


# --- Normalize ---------------------------------------------------------------------

def _meters():
    t = pd.date_range("2020-01-01", periods=8, freq="15min")  # two hours of 15-min kWh
    return pd.DataFrame({"t": list(t) * 2, "m": ["a"] * 8 + ["b"] * 8, "kwh": [1.0] * 8 + [3.0] * 8})


def test_normalize_signature_and_required_args():
    p = params(loads.Normalize.__init__)
    assert list(p)[1] == "source"
    assert all(p[k].kind is inspect.Parameter.KEYWORD_ONLY
               for k in ("timestamps", "timezone", "scales", "mapping", "groups", "weather"))
    with pytest.raises(ValueError):
        loads.Normalize(_meters(), mapping={"elec_net_MW": "kwh"})
    with pytest.raises(ValueError):
        loads.Normalize(_meters(), timestamps={"t": pd.DatetimeIndex})


def test_normalize_sums_rows_within_an_hour():
    # footguns.md #31/#32: rows in the same hour (and group) are summed, so
    # values must be energy per interval
    args = dict(timestamps={"t": pd.DatetimeIndex}, mapping={"elec_net_MW": "kwh"}, scales={"kwh": 1e-3})
    flat = loads.Normalize(_meters(), **args)
    assert str(flat.index.tz) == "UTC" and len(flat) == 2
    assert np.allclose(flat.elec_net_MW, 0.016)        # 4 x 1 kWh + 4 x 3 kWh per hour
    grouped = loads.Normalize(_meters(), groups={"kwh": "m"}, **args)
    assert grouped.index.names == ["m", "timestamp"]
    assert np.allclose(grouped.xs("a").elec_net_MW, 0.004)
    assert np.allclose(grouped.groupby(level="timestamp").sum().elec_net_MW, flat.elec_net_MW)


def test_energy_needs_year_sequence():
    p = params(loads.Energy.__init__)
    assert list(p)[1:4] == ["state", "counties", "year"]


def test_energy_int_year_fails(tmp_path, monkeypatch):
    from cache import Cache
    monkeypatch.setattr(Cache, "CACHEDIR", str(tmp_path))
    with pytest.raises(TypeError):
        loads.Energy("NV", "Esmeralda", 2019)


def _stub_dg(monkeypatch, tmp_path, state="CA", tot_mwh=1000.0):
    """Stub the EIA download and the NSRDB profile of `loads.dgen.DG`"""
    import loads.dgen as dgen
    from cache import Cache
    monkeypatch.setattr(Cache, "CACHEDIR", str(tmp_path))
    monkeypatch.setattr(dgen.SmallScaleSolar, "_data", {})

    def eia(cls, year, refresh):
        months = pd.period_range(f"{year}-01", f"{year}-12", freq="M")
        index = pd.MultiIndex.from_product([months, [state]], names=["month", "state"])
        frame = pd.DataFrame(0.0, index=index, columns=dgen.SmallScaleSolar.COLUMNS)
        frame["tot_mwh"] = tot_mwh
        return frame

    def profile(cls, state, county, year, profile):
        index = dgen.DG._year_range(year)
        hour = index.hour.to_numpy()
        return pd.Series(np.clip(np.sin(np.pi * (hour - 14) / 12), 0, None), index=index)

    monkeypatch.setattr(dgen.SmallScaleSolar, "_get_eia", classmethod(eia))
    monkeypatch.setattr(dgen.DG, "_get_profile", classmethod(profile))
    return dgen


def test_dg_is_eudoxys_dgen():
    # DESIGN decision 10c: loads.DG, the CLI -G and county_loads(dg=True) use
    # eudoxys/dgen; loads.dgen is kept but not used
    import dgen
    import loads.cli as cli
    import loads.dgen as legacy
    assert loads.DG is dgen.DG and cli.DG is dgen.DG and loads.DG is not legacy.DG
    p = params(loads.DG.__init__)
    assert list(p)[1:4] == ["state", "county", "year"]
    assert p["year"].default == 2018
    assert list(loads.DG.COLUMNS) == ["elec_dg_residential_MW", "elec_dg_commercial_MW",
                                      "elec_dg_industrial_MW", "elec_dg_other_MW", "elec_dg_MW"]
    assert list(params(loads.DG.merge))[:4] == ["data", "state", "county", "sector"]
    assert "not used by `loads`" in legacy.__doc__


# --- legacy loads.dgen (kept in place, not used by loads; decision 10c) ---------

def test_legacy_dg_signature():
    import loads.dgen as legacy
    p = params(legacy.DG.__init__)
    assert list(p)[1:4] == ["state", "county", "date_range"]
    assert p["profile"].default == "weather" and p["source"].default is None
    assert legacy.DG.PROFILES == ["weather", "dgen"]


def test_dg_data_is_package_data():
    # DG reads these at run time, so they must be installed by any install
    import loads.dgen
    assert os.path.exists(loads.dgen.COUNTY_MWH)
    assert os.path.exists(loads.dgen.DGEN_PROFILES)  # DG(profile="dgen")


def test_dg_is_eia_allocated_negative_load(monkeypatch, tmp_path):
    # #43: DG allocates EIA-861M state small-scale PV by county share of state energy use
    dgen = _stub_dg(monkeypatch, tmp_path)
    july = pd.date_range("2020-07-01", "2020-07-31 23:00", freq="1h", tz="UTC")
    dg = dgen.DG("CA", "Alameda", date_range=july)
    assert list(dg.columns) == ["elec_dg_MW"] and len(dg) == len(july)
    assert (dg.elec_dg_MW <= 0).all() and dg.elec_dg_MW.min() < 0
    share = dgen.DG._get_share("CA", "Alameda", pd.PeriodIndex(["2020-07"], freq="M")).iloc[0]
    assert np.isclose(-dg.elec_dg_MW.sum(), 1000.0 * share, rtol=1e-4)


def test_dg_outside_county_mwh_is_zero(monkeypatch, tmp_path):
    dgen = _stub_dg(monkeypatch, tmp_path, state="IL")
    with pytest.warns(UserWarning, match="no DG allocated"):
        dg = dgen.DG("IL", "Cook", date_range=pd.date_range("2020-07-01", periods=48, freq="1h", tz="UTC"))
    assert (dg.elec_dg_MW == 0).all()


def test_total_has_no_dg_option():
    # DG is added with DG.merge (CLI -G does this for the total dataset)
    assert "dg" not in loads.Total.makeargs(state="CA", county="Alameda", dg=True)
    import loads.cli as cli
    assert "DG.merge(data,args.state,args.county)" in inspect.getsource(cli._getdata)


def test_growth_not_wired_into_sector_models():
    # #19: Units/Floorarea grow outside their data years, but the sector models
    # still ask for the 2018/2019 base, so Estimator predictions carry no growth
    import loads.residential as res
    import loads.commercial as com
    assert "year=2018)" in inspect.getsource(res.Residential.__init__)
    assert "backcast" not in inspect.getsource(res.Residential.__init__)
    assert "Floorarea(state=state,county=county)" in inspect.getsource(com.Commercial.__init__)
    assert loads.Units.GROWTH_RATE == 0.01 and loads.Floorarea.GROWTH_RATE == 0.0175
    assert params(loads.Units.__new__)["backcast"].default is False


def test_bundled_dg_files_are_positive_output():
    source = os.path.join(os.path.dirname(loads.__file__), "wecc", "county_dg.csv.gz")
    head = pd.read_csv(source, index_col=0, nrows=24 * 200)
    assert (head.values >= 0).all() and head.values.max() > 0  # opposite to elec_dg_MW <= 0
