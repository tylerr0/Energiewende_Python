"""Tests für die Web-Oberfläche: Diagramme und Datenquelle (ohne Browser)."""

import pytest

pytest.importorskip("streamlit")
pytest.importorskip("plotly")

from energiewende import config  # noqa: E402
from energiewende.analysis.forecast import run_forecast  # noqa: E402
from energiewende.analysis.statistics import (  # noqa: E402
    daily_profile,
    group_generation,
    season_profiles,
)
from energiewende.web import charts  # noqa: E402
from energiewende.web.state import default_files, file_key  # noqa: E402


def test_bars_by_year_labels_first_and_last(yearly_data):
    share = run_forecast(yearly_data).table["Ist [%]"].dropna()
    fig = charts.bars_by_year(share, "%", title="Test")
    texts = list(fig.data[0].text)
    assert texts[0] and texts[-1] and not any(texts[1:-1])
    assert fig.layout.title.text == "Test"


def test_stacked_mix_uses_group_colors(week_data):
    groups = group_generation(week_data)
    fig = charts.stacked_mix(groups, 1000, "GWh", height=300)
    assert [t.name for t in fig.data] == list(groups.columns)
    assert all(t.fillcolor == config.GROUP_COLORS[t.name] for t in fig.data)
    assert fig.layout.height == 300


def test_line_chart_direct_labels(yearly_data):
    profiles = season_profiles(yearly_data, "solar")
    fig = charts.line_chart(profiles, "MWh", charts.SEASON_COLORS)
    assert {a.text for a in fig.layout.annotations} == {
        "<b>Sommer</b>", "<b>Winter</b>"}


def test_heatmap_diverging_centered(yearly_data):
    fig = charts.heatmap(daily_profile(yearly_data, "price_de_lu"),
                         "€/MWh", diverging=True)
    assert fig.data[0].zmid == 0


def test_trend_chart(yearly_data):
    fig = charts.trend_chart(run_forecast(yearly_data).table)
    assert len(fig.data) == 2 and fig.layout.yaxis.range == (0, 105)


def test_default_files_falls_back_to_demo(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATA_DIRS", (tmp_path,))
    files, source, demo = default_files()
    assert demo and source == "Beispieldaten"
    assert len(file_key(files)) == 3


def test_group_colors_cover_groups():
    assert set(config.GROUP_COLORS) == set(config.SOURCE_GROUPS)
