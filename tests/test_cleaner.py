"""Tests für energiewende.data.cleaner (Zahlen, Zeitzone, Anteile)."""

import numpy as np
import pandas as pd
import pytest

from energiewende.data.cleaner import (
    add_derived_columns,
    clean,
    localize_timestamps,
    to_numeric,
)
from energiewende.data.exceptions import InvalidFormatError


def test_to_numeric_german_format():
    values = pd.Series(["1.234,56", "-12,5", "-", "0", ""], name="x")
    numbers, missing = to_numeric(values)
    assert numbers.iloc[0] == pytest.approx(1234.56)
    assert numbers.iloc[1] == pytest.approx(-12.5)
    assert numbers.iloc[3] == 0
    assert np.isnan(numbers.iloc[2]) and np.isnan(numbers.iloc[4])
    assert missing == 2


def test_localize_october_switch_is_unique():
    # Zeitumstellung 27.10.2024: 02:00 kommt zweimal vor
    times = pd.Series([
        "27.10.2024 01:45", "27.10.2024 02:00", "27.10.2024 02:45",
        "27.10.2024 02:00", "27.10.2024 02:15", "27.10.2024 03:00",
    ])
    index = localize_timestamps(times)
    assert index.is_unique
    assert str(index.tz) == "UTC"
    assert index[1] == pd.Timestamp("2024-10-27 00:00", tz="UTC")
    assert index[3] == pd.Timestamp("2024-10-27 01:00", tz="UTC")


def test_localize_march_switch():
    times = pd.Series(["31.03.2024 01:45", "31.03.2024 03:00"])
    index = localize_timestamps(times)
    assert (index[1] - index[0]).total_seconds() == 15 * 60


def test_localize_wrong_format_raises():
    with pytest.raises(InvalidFormatError, match="TT.MM.JJJJ"):
        localize_timestamps(pd.Series(["2024-01-01 00:00"]))


def test_clean_removes_duplicates_and_combines_prices():
    raw = pd.DataFrame({
        "start": ["30.09.2018 23:00", "01.10.2018 00:00", "01.10.2018 00:00"],
        "end": ["01.10.2018 00:00", "01.10.2018 01:00", "01.10.2018 01:00"],
        "price_de_lu": ["-", "50,00", "50,00"],
        "price_de_at_lu": ["40,00", "-", "-"],
    })
    data, missing = clean(raw, "price")
    assert list(data.columns) == ["price_de_lu"]
    assert data.index.is_unique
    assert data["price_de_lu"].tolist() == [40.0, 50.0]
    assert missing == 3


def test_add_derived_columns_by_hand():
    data = pd.DataFrame({
        "solar": [30.0, 0.0],
        "wind_onshore": [20.0, np.nan],
        "lignite": [50.0, np.nan],
    })
    result = add_derived_columns(data)
    assert result["renewable_total"].tolist()[0] == 50
    assert result["generation_total"].tolist()[0] == 100
    assert result["renewable_share"].tolist()[0] == pytest.approx(50.0)
    # Nur Solar = 0 vorhanden: Gesamterzeugung 0 -> Anteil NaN, nicht 0
    assert np.isnan(result["renewable_share"].iloc[1])
