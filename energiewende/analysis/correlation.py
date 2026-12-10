"""Zusammenhang zwischen Strompreis und erneuerbarer Erzeugung (F2).

Hinweis für die Präsentation: Eine Korrelation zeigt einen Zusammenhang,
keinen Beweis für Ursache und Wirkung. Der Merit-Order-Effekt liefert
aber eine plausible Erklärung: Wind und Sonne haben Grenzkosten nahe
null und verdrängen teurere Kraftwerke.

Verantwortlich: Rolle 2 (Analyse)
"""

import numpy as np
import pandas as pd

from energiewende.analysis.statistics import available, to_hourly
from energiewende.data.exceptions import AnalysisError
from energiewende.data.models import AnalysisResult

MIN_PAIRS = 10


def price_vs_renewables(data: pd.DataFrame) -> AnalysisResult:
    """Korrelation von Day-Ahead-Preis und EE-Anteil auf Stundenbasis.

    Berechnet Pearson (linearer Zusammenhang) und Spearman (monotoner
    Zusammenhang, robust gegen Ausreißer wie Preisspitzen) sowie eine
    Regressionsgerade für das Streudiagramm.

    Args:
        data: Zentraler DataFrame mit Preis und Erzeugung.

    Returns:
        Ergebnis mit der Stundentabelle (EE-Anteil, Preis) und den
        Kennzahlen ``pearson``, ``spearman``, ``steigung``,
        ``achsenabschnitt`` und ``anzahl``.

    Raises:
        AnalysisError: Zu wenige Stunden mit Preis und Erzeugung.
    """
    columns = ["renewable_share", "price_de_lu"]
    if not set(columns) <= set(data.columns):
        raise AnalysisError(
            "Für die Korrelation werden Erzeugungs- und Preisdaten benötigt."
        )
    pairs = to_hourly(data)[columns].dropna()
    if len(pairs) < MIN_PAIRS:
        raise AnalysisError(
            f"Nur {len(pairs)} Stunden mit Preis und Erzeugung, mindestens "
            f"{MIN_PAIRS} nötig."
        )
    share = pairs["renewable_share"].to_numpy()
    price = pairs["price_de_lu"].to_numpy()
    pearson = float(np.corrcoef(share, price)[0, 1])
    spearman = float(np.corrcoef(
        pairs["renewable_share"].rank().to_numpy(),
        pairs["price_de_lu"].rank().to_numpy(),
    )[0, 1])
    slope, intercept = np.polyfit(share, price, deg=1)
    table = pairs.rename(columns={
        "renewable_share": "EE-Anteil [%]",
        "price_de_lu": "Preis [€/MWh]",
    })
    return AnalysisResult(
        "Strompreis und Anteil erneuerbarer Energien",
        table,
        {
            "pearson": pearson,
            "spearman": spearman,
            "steigung": float(slope),
            "achsenabschnitt": float(intercept),
            "anzahl": float(len(pairs)),
        },
    )


def correlation_matrix(data: pd.DataFrame) -> pd.DataFrame:
    """Korrelationsmatrix von Preis, EE-Anteil, Wind, Solar und Last.

    Returns:
        Quadratische Matrix mit deutschen Beschriftungen (für die Heatmap).

    Raises:
        AnalysisError: Weniger als zwei auswertbare Größen.
    """
    hourly = to_hourly(data)
    wind = available(hourly, ("wind_onshore", "wind_offshore"))
    frame = pd.DataFrame(index=hourly.index)
    if wind:
        frame["Wind"] = hourly[wind].sum(axis=1, min_count=1)
    candidates = {
        "Solar": "solar",
        "Netzlast": "load",
        "EE-Anteil": "renewable_share",
        "Preis": "price_de_lu",
    }
    for name, column in candidates.items():
        if column in hourly.columns:
            frame[name] = hourly[column]
    frame = frame.dropna(axis=1, how="all")
    if frame.shape[1] < 2:
        raise AnalysisError("Zu wenige Größen für eine Korrelationsmatrix.")
    return frame.corr(method="pearson")


def describe_correlation(value: float) -> str:
    """Beschreibt die Stärke eines Korrelationskoeffizienten in Worten.

    Beispiel: ``-0.55`` -> ``"mittelstarker negativer Zusammenhang"``.
    """
    thresholds = [(0.7, "starker"), (0.4, "mittelstarker"),
                  (0.2, "schwacher")]
    word = next(
        (name for limit, name in thresholds if abs(value) >= limit), None
    )
    if word is None:
        return "kein nennenswerter Zusammenhang"
    direction = "negativer" if value < 0 else "positiver"
    return f"{word} {direction} Zusammenhang"
