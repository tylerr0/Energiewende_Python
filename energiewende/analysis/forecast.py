"""Lineare Trendfortschreibung des EE-Anteils bis 2030 (F4).

Wichtig: Das ist eine Trendfortschreibung, keine wissenschaftliche
Prognose. Sie beantwortet nur die Frage „Wo landen wir, wenn es so
weitergeht wie bisher?“. Die App kennzeichnet das ausdrücklich.

Verantwortlich: Rolle 2 (Analyse)
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, r2_score

from energiewende import config
from energiewende.analysis.statistics import to_hourly
from energiewende.data.exceptions import AnalysisError
from energiewende.data.models import AnalysisResult


@dataclass
class TrendModel:
    """Trainiertes Regressionsmodell mit Gütemaßen.

    Attributes:
        model: Trainiertes ``LinearRegression``-Objekt.
        history: EE-Anteil je vollständigem Jahr (Trainingsdaten).
        r2: Bestimmtheitsmaß auf den Trainingsdaten.
        mae: Mittlerer absoluter Fehler in Prozentpunkten.
    """

    model: LinearRegression
    history: pd.Series
    r2: float
    mae: float

    @property
    def slope(self) -> float:
        """Zuwachs des EE-Anteils in Prozentpunkten pro Jahr."""
        return float(self.model.coef_[0])


def yearly_share(data: pd.DataFrame,
                 min_coverage: float = config.MIN_YEAR_COVERAGE
                 ) -> pd.Series:
    """EE-Anteil je Kalenderjahr, nur für ausreichend vollständige Jahre.

    Ein angefangenes Jahr (z. B. Januar bis März) hätte wegen der
    Jahreszeiten einen verzerrten Anteil und würde die Regression
    verfälschen. Deshalb zählen nur Jahre, für die mindestens
    ``min_coverage`` der Stunden Erzeugungsdaten haben.

    Returns:
        Serie mit dem Jahr als Index und dem EE-Anteil in Prozent.

    Raises:
        AnalysisError: Es sind keine Erzeugungsdaten geladen.
    """
    if "generation_total" not in data.columns:
        raise AnalysisError("Für die Prognose fehlen Erzeugungsdaten.")
    hourly = to_hourly(data)[["renewable_total", "generation_total"]]
    hourly = hourly.dropna()
    year = hourly.index.tz_convert(config.LOCAL_TIMEZONE).year
    grouped = hourly.groupby(year)
    hours_in_year = {
        y: 8784 if pd.Timestamp(year=y, month=1, day=1).is_leap_year
        else 8760
        for y in grouped.groups
    }
    coverage = grouped.size() / pd.Series(hours_in_year)
    sums = grouped.sum()
    share = sums["renewable_total"] / sums["generation_total"] * 100
    complete = share[coverage >= min_coverage]
    complete.index.name = "Jahr"
    return complete


def fit_trend(history: pd.Series, start_year: int | None = None
              ) -> TrendModel:
    """Trainiert eine lineare Regression EE-Anteil ~ Jahr.

    Args:
        history: EE-Anteil je Jahr (aus ``yearly_share``).
        start_year: Erstes Jahr für das Training (z. B. 2018), ``None``
            für alle Jahre.

    Raises:
        AnalysisError: Weniger als ``MIN_YEARS_FOR_TREND`` Jahre.
    """
    if start_year is not None:
        history = history[history.index >= start_year]
    if len(history) < config.MIN_YEARS_FOR_TREND:
        raise AnalysisError(
            f"Für die Trendberechnung werden mindestens "
            f"{config.MIN_YEARS_FOR_TREND} vollständige Jahre benötigt, "
            f"im Filter sind es {len(history)}."
        )
    years = history.index.to_numpy().reshape(-1, 1)
    values = history.to_numpy()
    model = LinearRegression().fit(years, values)
    fitted = model.predict(years)
    return TrendModel(
        model=model,
        history=history,
        r2=float(r2_score(values, fitted)),
        mae=float(mean_absolute_error(values, fitted)),
    )


def forecast(trend: TrendModel,
             until: int = config.FORECAST_TARGET_YEAR) -> pd.DataFrame:
    """Schreibt den Trend bis zum Zieljahr fort.

    Die Werte werden auf 0 bis 100 % begrenzt, weil ein Anteil über 100 %
    physikalisch unmöglich ist.

    Returns:
        DataFrame mit Index Jahr und den Spalten ``Ist [%]``,
        ``Trend [%]`` und ``Prognose``.
    """
    first = int(trend.history.index.min())
    years = np.arange(first, until + 1)
    predicted = np.clip(trend.model.predict(years.reshape(-1, 1)), 0, 100)
    table = pd.DataFrame(
        {
            "Ist [%]": trend.history.reindex(years).to_numpy(),
            "Trend [%]": predicted,
        },
        index=pd.Index(years, name="Jahr"),
    )
    table["Prognose"] = [year > trend.history.index.max() for year in years]
    return table


def run_forecast(data: pd.DataFrame, start_year: int | None = None,
                 until: int = config.FORECAST_TARGET_YEAR
                 ) -> AnalysisResult:
    """Kompletter Ablauf für den Trend-Tab: Jahreswerte, Modell, Prognose.

    Returns:
        Ergebnis mit Tabelle aus ``forecast`` und den Kennzahlen ``r2``,
        ``mae``, ``steigung`` und ``prognose`` (Wert im Zieljahr).

    Raises:
        AnalysisError: Zu wenige vollständige Jahre.
    """
    trend = fit_trend(yearly_share(data), start_year)
    table = forecast(trend, until)
    return AnalysisResult(
        f"Trendfortschreibung EE-Anteil bis {until}",
        table,
        {
            "r2": trend.r2,
            "mae": trend.mae,
            "steigung": trend.slope,
            "prognose": float(table["Trend [%]"].iloc[-1]),
        },
    )
