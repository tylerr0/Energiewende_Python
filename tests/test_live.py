"""Tests für die aktuelle Lage (analysis/live.py) und ihre Diagramme."""

import pandas as pd
import pytest

from energiewende.analysis import live
from energiewende.data.exceptions import AnalysisError


def _prices(values, start="2026-12-09 00:00"):
    index = pd.date_range(start, periods=len(values), freq="1h",
                          tz="Europe/Berlin").tz_convert("UTC")
    return pd.Series(values, index=index, dtype="float64")


def test_cheapest_window_finds_lowest_block():
    prices = _prices([50, 40, 10, -5, 0, 60, 70, 20])
    window = live.cheapest_window(prices, hours=3)
    assert window.start == prices.index[2]
    assert window.end == prices.index[5]
    assert window.mean_price == pytest.approx(5 / 3)


def test_cheapest_window_ignores_past_hours():
    prices = _prices([-50, -50, -50, 30, 20, 10, 40])
    window = live.cheapest_window(prices, hours=2, after=prices.index[3])
    assert window.start == prices.index[4]


def test_cheapest_window_needs_enough_hours():
    with pytest.raises(AnalysisError):
        live.cheapest_window(_prices([1, 2]), hours=3)


@pytest.mark.parametrize("price, level", [(5, "günstig"), (50, "mittel"),
                                          (95, "teuer")])
def test_price_level(price, level):
    history = pd.Series(range(100), dtype="float64")
    assert live.price_level(price, history) == level


def test_snapshot_uses_last_complete_hour(week_data):
    snap = live.snapshot(week_data)
    assert snap.time <= week_data.index.max()
    assert 0 <= snap.share <= 100
    assert snap.mix.sum() == pytest.approx(100)
    assert snap.top_source in snap.mix.index


def test_snapshot_without_generation_fails():
    data = pd.DataFrame({"price_de_lu": [1.0]},
                        index=pd.DatetimeIndex(["2026-01-01"], tz="UTC"))
    with pytest.raises(AnalysisError):
        live.snapshot(data)


def test_price_outlook_starts_at_midnight_of_last_day(week_data):
    outlook = live.price_outlook(week_data,
                                 now=pd.Timestamp("2030-01-01", tz="UTC"))
    first = outlook.index[0].tz_convert("Europe/Berlin")
    assert (first.hour, first.minute) == (0, 0)
    assert len(outlook) <= 25  # 27.10.2024: Zeitumstellung, 25 Stunden


def test_price_clock_highlights_window():
    pytest.importorskip("plotly")
    from energiewende.web import charts

    prices = _prices([50, 40, 10, -5, 0, 60])
    window = live.cheapest_window(prices, 3)
    fig = charts.price_clock(prices, window.start, window.end)
    colors = list(fig.data[0].marker.color)
    assert colors.count(charts.INK) == 3
    assert colors[3] == charts.INK  # negativ, aber im Fenster


def _quarters(load_values):
    """Zwei Stunden Viertelstundenwerte, Verbrauch evtl. unvollständig."""
    index = pd.date_range("2026-12-10 13:00", periods=8, freq="15min",
                          tz="UTC")
    return pd.DataFrame({
        "wind_onshore": 10.0, "generation_total": 10.0,
        "renewable_total": 10.0, "load": load_values}, index=index)


def test_snapshot_waits_for_complete_load():
    snap = live.snapshot(_quarters([15_000.0] * 7 + [None]))
    assert snap.time == pd.Timestamp("2026-12-10 13:00", tz="UTC")
    assert snap.load == pytest.approx(60)


def test_snapshot_omits_load_when_missing():
    snap = live.snapshot(_quarters([None] * 8))
    assert snap.time == pd.Timestamp("2026-12-10 14:00", tz="UTC")
    assert snap.load is None
