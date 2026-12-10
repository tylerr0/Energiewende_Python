"""Tests für energiewende.analysis.statistics und correlation."""

import numpy as np
import pandas as pd
import pytest

from energiewende.analysis.correlation import (
    correlation_matrix,
    describe_correlation,
    price_vs_renewables,
)
from energiewende.analysis.statistics import (
    daily_profile,
    german_number,
    key_figures,
    negative_price_stats,
    renewable_share,
    season_profiles,
    sort_table,
    summary_table,
)
from energiewende.data.exceptions import AnalysisError


def test_renewable_share_yearly_by_hand(yearly_data):
    result = renewable_share(yearly_data)
    shares = result.table["EE-Anteil [%]"]
    assert list(result.table.index) == [str(y) for y in range(2015, 2021)]
    assert shares.tolist() == pytest.approx([30, 35, 40, 45, 50, 55])
    wind_plus_solar = (result.table["Wind-Anteil [%]"]
                       + result.table["Solar-Anteil [%]"])
    assert wind_plus_solar.tolist() == pytest.approx(shares.tolist())


def test_renewable_share_monthly(yearly_data):
    result = renewable_share(yearly_data, "1MS")
    assert len(result.table) == 72
    assert result.table.index[0] == "01.2015"


def test_renewable_share_without_generation():
    data = pd.DataFrame({"price_de_lu": [1.0]},
                        index=pd.DatetimeIndex(["2024-01-01"], tz="UTC"))
    with pytest.raises(AnalysisError, match="Erzeugung"):
        renewable_share(data)


def test_week_share_plausible(week_data):
    share = renewable_share(week_data).table["EE-Anteil [%]"].iloc[0]
    assert 0 < share < 100


def test_summary_table(week_data):
    table = summary_table(week_data, ["solar", "price_de_lu"]).table
    assert list(table.columns) == [
        "Minimum", "Maximum", "Mittelwert", "Median", "Summe"
    ]
    assert table.loc["Photovoltaik [MWh]", "Summe"] == pytest.approx(
        week_data["solar"].sum()
    )
    assert pd.isna(table.loc["Day-Ahead-Preis DE/LU [€/MWh]", "Summe"])


def test_summary_table_without_columns(week_data):
    with pytest.raises(AnalysisError):
        summary_table(week_data, ["gibt_es_nicht"])


def test_negative_price_stats_counts_hours(week_data):
    result = negative_price_stats(week_data, threshold=0.0)
    hourly = week_data["price_de_lu"].dropna()
    expected = int((hourly < 0).sum())
    assert expected > 0
    assert result.table.iloc[0, 0] == expected
    assert result.metrics["stunden_gesamt"] == expected
    # In Stunden mit negativem Preis ist der EE-Anteil höher
    row = result.table.iloc[0]
    assert row.iloc[3] > row.iloc[4]


def test_negative_price_quarter_hours_not_double_counted():
    index = pd.date_range("2025-10-01", periods=8, freq="15min", tz="UTC")
    data = pd.DataFrame({"price_de_lu": [-1, -2, -3, -4, 5, 5, 5, -1.0]},
                        index=index)
    result = negative_price_stats(data)
    # Stunde 1: Mittel -2,5 -> negativ; Stunde 2: Mittel 3,5 -> positiv
    assert result.table.iloc[0, 0] == 1


def test_negative_price_without_prices(yearly_data):
    with pytest.raises(AnalysisError, match="Preis"):
        negative_price_stats(yearly_data.drop(columns="price_de_lu"))


def test_daily_profile_shape(yearly_data):
    pivot = daily_profile(yearly_data, "solar")
    assert pivot.shape == (24, 12)
    assert pivot.columns[0] == "Jan"
    # Nachts keine Sonne, mittags am meisten
    assert pivot.loc[2].max() == 0
    assert pivot.loc[13].min() > 0


def test_season_profiles(yearly_data):
    profiles = season_profiles(yearly_data, "solar")
    assert list(profiles.columns) == ["Sommer", "Winter"]
    assert len(profiles) == 24


def test_sort_table_lambda_puts_nan_last():
    table = pd.DataFrame({"x": [2.0, np.nan, 1.0]}, index=["a", "b", "c"])
    ascending = sort_table(table, "x")
    descending = sort_table(table, "x", descending=True)
    assert list(ascending.index) == ["c", "a", "b"]
    assert list(descending.index)[1:] == ["a", "c"]


def test_key_figures(week_data):
    figures = key_figures(week_data)
    assert "EE-Anteil im Zeitraum" in figures
    assert figures["Erzeugung"].endswith("TWh")


def test_german_number():
    assert german_number(12345.67) == "12.345,7"
    assert german_number(3, 0) == "3"


def test_price_vs_renewables_negative(yearly_data):
    result = price_vs_renewables(yearly_data)
    assert result.metrics["pearson"] < -0.5
    assert result.metrics["spearman"] < -0.5
    assert result.metrics["steigung"] < 0


def test_price_vs_renewables_needs_prices(yearly_data):
    with pytest.raises(AnalysisError):
        price_vs_renewables(yearly_data.drop(columns="price_de_lu"))


def test_correlation_matrix(week_data):
    matrix = correlation_matrix(week_data)
    assert matrix.shape[0] == matrix.shape[1] >= 4
    assert np.allclose(np.diag(matrix), 1)


@pytest.mark.parametrize(
    ("value", "text"),
    [(-0.8, "starker negativer Zusammenhang"),
     (0.5, "mittelstarker positiver Zusammenhang"),
     (0.1, "kein nennenswerter Zusammenhang")],
)
def test_describe_correlation(value, text):
    assert describe_correlation(value) == text


def test_group_generation_sums_members(week_data):
    from energiewende.analysis.statistics import group_generation

    groups = group_generation(week_data)
    assert "Kernenergie" not in groups  # in der Fixture komplett leer
    assert groups["Wind"].sum() == pytest.approx(
        week_data[["wind_onshore", "wind_offshore"]].sum().sum())
    assert groups.sum(axis=1).sum() == pytest.approx(
        week_data["generation_total"].sum())


def test_price_by_year(yearly_data):
    from energiewende.analysis.statistics import price_by_year

    prices = price_by_year(yearly_data)
    assert list(prices.index) == list(range(2015, 2021))
    assert prices.is_monotonic_decreasing


def test_negative_price_metrics_share(week_data):
    metrics = negative_price_stats(week_data).metrics
    assert metrics["ee_anteil_unter_schwelle"] > metrics["ee_anteil_uebrige"]
