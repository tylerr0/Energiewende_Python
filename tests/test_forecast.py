"""Tests für energiewende.analysis.forecast und export."""

import pandas as pd
import pytest
from openpyxl import load_workbook

from energiewende import config
from energiewende.analysis.export import (
    export_table,
    format_table,
)
from energiewende.analysis.forecast import (
    fit_trend,
    forecast,
    run_forecast,
    yearly_share,
)
from energiewende.data.exceptions import AnalysisError, InvalidInputError


def test_yearly_share_by_hand(yearly_data):
    share = yearly_share(yearly_data)
    assert list(share.index) == list(range(2015, 2021))
    assert share.tolist() == pytest.approx([30, 35, 40, 45, 50, 55])


def test_yearly_share_drops_incomplete_year(yearly_data):
    partial = yearly_data.loc[:"2020-03-31"]
    assert 2020 not in yearly_share(partial).index


def test_fit_trend_perfect_line(yearly_data):
    trend = fit_trend(yearly_share(yearly_data))
    assert trend.slope == pytest.approx(5.0)
    assert trend.r2 == pytest.approx(1.0)
    assert trend.mae == pytest.approx(0.0, abs=1e-9)


def test_forecast_until_2030_is_clipped(yearly_data):
    table = forecast(fit_trend(yearly_share(yearly_data)), until=2030)
    assert table.index[-1] == 2030
    # 55 % im Jahr 2020 + 10 * 5 = 105 % -> auf 100 % begrenzt
    assert table["Trend [%]"].iloc[-1] == 100
    assert table["Prognose"].tolist() == [False] * 6 + [True] * 10


def test_fit_trend_start_year(yearly_data):
    trend = fit_trend(yearly_share(yearly_data), start_year=2018)
    assert list(trend.history.index) == [2018, 2019, 2020]


def test_fit_trend_too_few_years(yearly_data):
    with pytest.raises(AnalysisError, match="mindestens 3"):
        fit_trend(yearly_share(yearly_data), start_year=2019)


def test_run_forecast_metrics(yearly_data):
    result = run_forecast(yearly_data, until=2025)
    assert result.metrics["prognose"] == pytest.approx(80)
    assert "Trendfortschreibung" in result.title


def test_week_is_too_short_for_trend(week_data):
    with pytest.raises(AnalysisError):
        run_forecast(week_data)


@pytest.fixture
def small_table() -> pd.DataFrame:
    return pd.DataFrame({"Wert [MWh]": [1.5, 2.25]},
                        index=pd.Index(["a", "b"], name="Größe"))


def test_export_csv_contains_source(tmp_path, small_table):
    path = export_table(small_table, tmp_path / "tabelle.csv")
    text = path.read_text(encoding="utf-8-sig")
    assert "1,50" in text and "Größe;Wert [MWh]" in text
    assert config.SOURCE_NOTE in text


def test_export_excel_contains_source(tmp_path, small_table):
    path = export_table(small_table, tmp_path / "tabelle.xlsx")
    sheet = load_workbook(path).active
    values = [cell.value for row in sheet.iter_rows() for cell in row]
    assert 2.25 in values
    assert config.SOURCE_NOTE in values


def test_export_wrong_suffix(tmp_path, small_table):
    with pytest.raises(InvalidInputError, match=".txt"):
        export_table(small_table, tmp_path / "tabelle.txt")


def test_format_table(small_table):
    text = format_table(small_table, "Titel")
    assert text.startswith("Titel\n=====")
    assert "2.2" in text and config.SOURCE_NOTE in text
