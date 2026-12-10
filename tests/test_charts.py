"""Tests für die Plotfunktionen (ohne Fenster, nur Matplotlib).

Geprüft wird, dass jede Funktion zeichnet und **kwargs wirklich an
Matplotlib weitergereicht werden.
"""

import pytest

pytest.importorskip("tkinter")

from matplotlib.figure import Figure  # noqa: E402

from energiewende.analysis.correlation import (  # noqa: E402
    correlation_matrix,
    price_vs_renewables,
)
from energiewende.analysis.forecast import run_forecast  # noqa: E402
from energiewende.analysis.statistics import (  # noqa: E402
    daily_profile,
    negative_price_stats,
    season_profiles,
)
from energiewende.gui.charts import (  # noqa: E402
    add_source_note,
    plot_bars,
    plot_heatmap,
    plot_profiles,
    plot_scatter,
    plot_timeseries,
    plot_trend,
    show_placeholder,
)
from energiewende import config  # noqa: E402


@pytest.fixture
def ax():
    return Figure().add_subplot(1, 1, 1)


def test_plot_timeseries_kwargs(ax, week_data):
    share_ax = plot_timeseries(ax, week_data, ["solar", "wind_onshore"],
                               title="Testtitel", alpha=0.5)
    assert ax.get_title(loc="left") == "Testtitel"
    assert all(c.get_alpha() == 0.5 for c in ax.collections)
    assert share_ax.get_ylim() == (0, 100)


def test_plot_bars(ax, week_data):
    table = negative_price_stats(week_data).table
    plot_bars(ax, table.iloc[:, 0], color="green", ylabel="Stunden")
    assert ax.get_ylabel() == "Stunden"
    assert len(ax.patches) == len(table)


def test_plot_scatter_labels(ax, yearly_data):
    corr = price_vs_renewables(yearly_data)
    plot_scatter(ax, corr.table.iloc[:, 0], corr.table.iloc[:, 1],
                 line=(corr.metrics["steigung"],
                       corr.metrics["achsenabschnitt"]),
                 xlabel="EE", ylabel="Preis", threshold=0)
    assert ax.get_xlabel() == "EE" and ax.get_ylabel() == "Preis"
    # Stichprobe statt 52.608 Punkte
    assert len(ax.collections[0].get_offsets()) <= 20_000


def test_plot_heatmap(ax, yearly_data):
    plot_heatmap(ax, daily_profile(yearly_data, "solar"), cmap="magma",
                 title="Heatmap")
    assert ax.get_title(loc="left") == "Heatmap"
    assert ax.collections[0].get_cmap().name == "magma"


def test_plot_heatmap_correlation(ax, week_data):
    plot_heatmap(ax, correlation_matrix(week_data), annot=True, center=0)
    assert ax.texts


def test_plot_profiles(ax, yearly_data):
    plot_profiles(ax, season_profiles(yearly_data, "solar"), linewidth=4)
    assert [line.get_linewidth() for line in ax.lines] == [4, 4]


def test_plot_trend(ax, yearly_data):
    plot_trend(ax, run_forecast(yearly_data).table, color="red")
    assert ax.lines[0].get_color() == "red"


def test_placeholder_and_source(ax):
    show_placeholder(ax, "keine Daten")
    add_source_note(ax.figure)
    texts = [t.get_text() for t in ax.texts + ax.figure.texts]
    assert "keine Daten" in texts and config.SOURCE_NOTE in texts
