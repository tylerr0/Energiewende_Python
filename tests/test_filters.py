"""Tests für energiewende.data.filters (Eingaben prüfen, filtern)."""

from datetime import date

import pytest

from conftest import PRICE_SWITCH_FILE
from energiewende.data.exceptions import EmptySelectionError, InvalidInputError
from energiewende.data.filters import (
    apply_filter,
    build_filter_settings,
    parse_date_input,
    parse_threshold,
    resample,
    select_period,
)
from energiewende.data.loader import load_file
from energiewende.data.models import FilterSettings


def test_parse_date_input_valid():
    assert parse_date_input("01.10.2024", "start") == date(2024, 10, 1)
    assert parse_date_input(" 1.2.2020 ", "start") == date(2020, 2, 1)


@pytest.mark.parametrize("text", ["2024-10-01", "31.02.2024", "abc", ""])
def test_parse_date_input_invalid(text):
    with pytest.raises(InvalidInputError) as info:
        parse_date_input(text, "start")
    assert info.value.field == "start"


def test_parse_threshold():
    assert parse_threshold("-50,5") == -50.5
    assert parse_threshold("") is None
    with pytest.raises(InvalidInputError):
        parse_threshold("null")


def test_build_filter_settings_checks_order():
    with pytest.raises(InvalidInputError, match="nach dem Bis") as info:
        build_filter_settings("02.01.2024", "01.01.2024", ("solar",))
    assert info.value.field == "end"


def test_build_filter_settings_needs_source():
    with pytest.raises(InvalidInputError, match="Energieträger"):
        build_filter_settings("01.01.2024", "02.01.2024", ())


def test_build_filter_settings_ok():
    settings = build_filter_settings(
        "21.10.2024", "27.10.2024", ("solar",), "Stunde", "0"
    )
    assert settings.resolution == "1h"
    assert settings.price_threshold == 0.0


def test_select_period_empty(week_data):
    with pytest.raises(EmptySelectionError):
        select_period(week_data, date(2030, 1, 1), date(2030, 1, 2))


def test_select_period_uses_local_days(week_data):
    day = select_period(week_data, date(2024, 10, 27), date(2024, 10, 27))
    # Der 27.10.2024 hat 25 Stunden = 100 Viertelstunden
    assert len(day) == 100


def test_resample_hourly_sums_energy_and_averages_price(week_data):
    hourly = resample(week_data, "1h")
    first_hour = week_data.iloc[:4]
    assert hourly["solar"].iloc[0] == pytest.approx(first_hour["solar"].sum())
    assert hourly["price_de_lu"].iloc[0] == pytest.approx(
        first_hour["price_de_lu"].mean()
    )
    assert len(hourly) == 169


def test_resample_daily_share_is_weighted(week_data):
    daily = resample(week_data, "1D")
    expected = (daily["renewable_total"] / daily["generation_total"] * 100)
    assert daily["renewable_share"].tolist() == pytest.approx(
        expected.tolist()
    )
    assert len(daily) == 7


def test_resample_hourly_price_across_switch():
    data, _, _ = load_file(PRICE_SWITCH_FILE)
    hourly = resample(data, "1h")
    assert len(hourly) == 48
    assert hourly["price_de_lu"].notna().all()


def test_apply_filter_min_share(week_data):
    settings = FilterSettings(
        start=date(2024, 10, 21), end=date(2024, 10, 27),
        sources=("solar",), resolution="1D", min_renewable_share=101,
    )
    with pytest.raises(EmptySelectionError):
        apply_filter(week_data, settings)
