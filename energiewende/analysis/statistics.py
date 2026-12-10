"""Kennzahlen, Anteile und Aggregationen (Forschungsfragen F1 bis F3).

Verantwortlich: Rolle 2 (Analyse)
"""

import pandas as pd

from energiewende import config
from energiewende.data.exceptions import AnalysisError
from energiewende.data.filters import resample
from energiewende.data.models import AnalysisResult

WIND_COLUMNS = ("wind_onshore", "wind_offshore")
MONTH_NAMES = (
    "Jan", "Feb", "Mär", "Apr", "Mai", "Jun",
    "Jul", "Aug", "Sep", "Okt", "Nov", "Dez",
)


def label(column: str) -> str:
    """Deutscher Anzeigename mit Einheit, z. B. ``"Photovoltaik [MWh]"``."""
    unit = config.UNITS.get(column, config.DEFAULT_UNIT)
    return f"{config.LABELS.get(column, column)} [{unit}]"


def available(data: pd.DataFrame, columns: tuple[str, ...]) -> list[str]:
    """Gibt die Spalten zurück, die im DataFrame vorhanden sind."""
    return [column for column in columns if column in data.columns]


def to_hourly(data: pd.DataFrame) -> pd.DataFrame:
    """Rechnet den Datenbestand auf Stundenwerte um.

    Preise gibt es bis 30.09.2025 nur stündlich. Für jeden Vergleich von
    Preis und Erzeugung wird deshalb die Erzeugung auf Stunden summiert
    (statt den Preis künstlich auf Viertelstunden zu verteilen). Ab dem
    01.10.2025 werden die vier Viertelstundenpreise gemittelt.
    """
    return resample(data, "1h")


def _require(data: pd.DataFrame, column: str, purpose: str) -> None:
    """Prüft, ob eine benötigte Spalte vorhanden ist und Werte enthält."""
    if column not in data.columns or data[column].notna().sum() == 0:
        raise AnalysisError(
            f"Für {purpose} fehlen Daten zu „{config.LABELS[column]}“. "
            "Bitte die passende SMARD-Datei laden."
        )


def renewable_share(data: pd.DataFrame, frequency: str = "1YS"
                    ) -> AnalysisResult:
    """Anteil der Erneuerbaren, von Wind und von Solar je Zeitraum (F1).

    Args:
        data: Zentraler DataFrame.
        frequency: ``"1YS"`` für Jahre, ``"1MS"`` für Monate.

    Returns:
        Tabelle mit Erzeugung in GWh und Anteilen in Prozent.

    Raises:
        AnalysisError: Es sind keine Erzeugungsdaten geladen.
    """
    _require(data, "generation_total", "den EE-Anteil")
    period = resample(data, frequency)
    total = period["generation_total"]
    wind = period[available(period, WIND_COLUMNS)].sum(axis=1, min_count=1)
    solar = period["solar"] if "solar" in period else 0.0
    index_format = "%Y" if frequency == "1YS" else "%m.%Y"
    table = pd.DataFrame(
        {
            "Erzeugung gesamt [GWh]": total / 1000,
            "Erneuerbare [GWh]": period["renewable_total"] / 1000,
            "EE-Anteil [%]": period["renewable_share"],
            "Wind-Anteil [%]": wind / total * 100,
            "Solar-Anteil [%]": solar / total * 100,
        }
    )
    table.index = period.index.tz_convert(config.LOCAL_TIMEZONE).strftime(
        index_format
    )
    table.index.name = "Jahr" if frequency == "1YS" else "Monat"
    metrics = {
        "ee_anteil_erstes": float(table["EE-Anteil [%]"].iloc[0]),
        "ee_anteil_letztes": float(table["EE-Anteil [%]"].iloc[-1]),
    }
    return AnalysisResult("Anteil erneuerbarer Energien", table, metrics)


def summary_table(data: pd.DataFrame, columns: list[str] | None = None
                  ) -> AnalysisResult:
    """Min, Max, Mittelwert, Median und Summe je Spalte (M10).

    Für Preise und Anteile ist eine Summe sinnlos und bleibt leer.

    Args:
        data: (Gefilterter) DataFrame.
        columns: Spalten, standardmäßig alle Energieträger plus Last,
            Preis und EE-Anteil.

    Raises:
        AnalysisError: Keine der Spalten ist vorhanden.
    """
    default = config.ENERGY_SOURCES + (
        "load", "price_de_lu", "renewable_share"
    )
    selected = [
        column for column in (columns or default)
        if column in data.columns and data[column].notna().any()
    ]
    if not selected:
        raise AnalysisError("Keine auswertbaren Spalten vorhanden.")
    not_summable = {"price_de_lu", "renewable_share"}
    rows = [
        {
            "Größe": label(column),
            "Minimum": data[column].min(),
            "Maximum": data[column].max(),
            "Mittelwert": data[column].mean(),
            "Median": data[column].median(),
            "Summe": (None if column in not_summable
                      else data[column].sum()),
        }
        for column in selected
    ]
    table = pd.DataFrame(rows).set_index("Größe")
    return AnalysisResult("Statistik je Größe", table)


def negative_price_stats(data: pd.DataFrame, threshold: float = 0.0
                         ) -> AnalysisResult:
    """Stunden mit Preis unter dem Schwellwert je Jahr (F2).

    Gerechnet wird auf Stundenbasis, damit die Werte vor und nach dem
    Wechsel auf Viertelstundenpreise (01.10.2025) vergleichbar sind und
    nichts doppelt gezählt wird.

    Args:
        data: Zentraler DataFrame mit Preisen.
        threshold: Schwellwert in €/MWh (0 = negative Preise).

    Returns:
        Tabelle je Jahr und Kennzahlen für den ganzen Zeitraum.

    Raises:
        AnalysisError: Es sind keine Preisdaten geladen.
    """
    _require(data, "price_de_lu", "die Preisanalyse")
    hourly = to_hourly(data).dropna(subset=["price_de_lu"])
    below = hourly["price_de_lu"] < threshold
    year = hourly.index.tz_convert(config.LOCAL_TIMEZONE).year
    has_share = "renewable_share" in hourly.columns
    grouped = pd.DataFrame({
        "below": below,
        "price": hourly["price_de_lu"],
        "share_below": (hourly["renewable_share"].where(below)
                        if has_share else float("nan")),
        "share_other": (hourly["renewable_share"].where(~below)
                        if has_share else float("nan")),
    }).groupby(year)
    table = pd.DataFrame({
        f"Stunden < {threshold:g} €/MWh": grouped["below"].sum(),
        "Anteil der Stunden [%]": grouped["below"].mean() * 100,
        "Tiefster Preis [€/MWh]": grouped["price"].min(),
        "Ø EE-Anteil in diesen Stunden [%]": grouped["share_below"].mean(),
        "Ø EE-Anteil übrige Stunden [%]": grouped["share_other"].mean(),
    })
    table.index.name = "Jahr"
    metrics = {
        "stunden_gesamt": float(below.sum()),
        "tiefster_preis": float(hourly["price_de_lu"].min()),
    }
    if has_share:
        metrics["ee_anteil_unter_schwelle"] = float(
            hourly["renewable_share"][below].mean())
        metrics["ee_anteil_uebrige"] = float(
            hourly["renewable_share"][~below].mean())
    return AnalysisResult(
        f"Stunden mit Strompreis unter {threshold:g} €/MWh", table, metrics
    )


def daily_profile(data: pd.DataFrame, column: str = "renewable_share"
                  ) -> pd.DataFrame:
    """Mittelwert je Stunde (Zeilen) und Monat (Spalten) für die Heatmap (F3).

    Die Stunde bezieht sich auf deutsche Ortszeit, damit „12 Uhr“ auch im
    Sommer Mittag bedeutet.

    Raises:
        AnalysisError: Die Spalte fehlt.
    """
    _require(data, column, "das Tagesprofil")
    hourly = to_hourly(data)[column]
    local = hourly.index.tz_convert(config.LOCAL_TIMEZONE)
    pivot = hourly.groupby([local.hour, local.month]).mean().unstack()
    pivot.index.name = "Stunde"
    pivot.columns = [MONTH_NAMES[month - 1] for month in pivot.columns]
    return pivot


def season_profiles(data: pd.DataFrame, column: str = "renewable_share"
                    ) -> pd.DataFrame:
    """Durchschnittlicher Tagesverlauf im Sommer und im Winter (F3).

    Returns:
        DataFrame mit Index Stunde (0 bis 23) und Spalten ``Sommer`` und
        ``Winter``. Fehlt eine Jahreszeit im Filter, bleibt sie leer.
    """
    _require(data, column, "das Tagesprofil")
    hourly = to_hourly(data)[column]
    local = hourly.index.tz_convert(config.LOCAL_TIMEZONE)
    seasons = {
        "Sommer": config.SUMMER_MONTHS,
        "Winter": config.WINTER_MONTHS,
    }
    profiles = {
        name: hourly[local.month.isin(months)]
        .groupby(local.hour[local.month.isin(months)]).mean()
        for name, months in seasons.items()
    }
    result = pd.DataFrame(profiles).reindex(range(24))
    result.index.name = "Stunde"
    return result


def sort_table(table: pd.DataFrame, column: str, descending: bool = False
               ) -> pd.DataFrame:
    """Sortiert eine Ergebnistabelle nach einer Spalte.

    Der Sortierschlüssel ist ein Lambda: Leere Werte landen immer am Ende,
    Texte werden ohne Groß-/Kleinschreibung verglichen.
    """
    rows = sorted(
        table.iterrows(),
        key=lambda item: sort_key(item[1][column]),
        reverse=descending,
    )
    return pd.DataFrame(
        [row for _, row in rows], index=[key for key, _ in rows]
    ).rename_axis(table.index.name)


def sort_key(value: object) -> tuple[int, object]:
    """Vergleichbarer Sortierschlüssel: (Gruppe, Wert).

    Die Gruppe trennt Zahlen (0), Texte (1) und leere Werte (2), damit
    gemischte Spalten sortierbar bleiben.
    """
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return (2, 0)
    if isinstance(value, str):
        return (1, value.lower())
    return (0, value)


def key_figures(data: pd.DataFrame, threshold: float = 0.0
                ) -> dict[str, str]:
    """Kennzahlen-Kacheln für den Übersichts-Tab (S6).

    Returns:
        Dictionary ``{Beschriftung: formatierter Wert}``.
    """
    figures: dict[str, str] = {}
    if "renewable_share" in data and data["renewable_share"].notna().any():
        share = data["renewable_total"].sum() / data["generation_total"].sum()
        figures["EE-Anteil im Zeitraum"] = f"{german_number(share * 100)} %"
    if "price_de_lu" in data and data["price_de_lu"].notna().any():
        hourly = to_hourly(data)["price_de_lu"].dropna()
        hours = int((hourly < threshold).sum())
        figures[f"Stunden < {threshold:g} €/MWh"] = german_number(hours, 0)
        figures["Ø Day-Ahead-Preis"] = (
            f"{german_number(hourly.mean())} €/MWh"
        )
    if "generation_total" in data:
        total = data["generation_total"].sum() / 1_000_000
        figures["Erzeugung"] = f"{german_number(total)} TWh"
    return figures


def german_number(value: float, decimals: int = 1) -> str:
    """Formatiert eine Zahl deutsch, z. B. ``12345.6`` -> ``"12.345,6"``."""
    text = f"{value:,.{decimals}f}"
    return text.replace(",", "X").replace(".", ",").replace("X", ".")


def group_generation(data: pd.DataFrame) -> pd.DataFrame:
    """Fasst die Energieträger zu laienverständlichen Gruppen zusammen.

    Die Gruppen stehen in ``config.SOURCE_GROUPS`` (z. B. „Kohle“ =
    Braunkohle + Steinkohle). Gruppen ohne Daten werden weggelassen.

    Returns:
        DataFrame mit einer Spalte je Gruppe (MWh), gleicher Index.
    """
    groups = {
        name: data[available(data, members)].sum(axis=1, min_count=1)
        for name, members in config.SOURCE_GROUPS.items()
        if available(data, members)
    }
    result = pd.DataFrame(groups, index=data.index)
    return result.dropna(axis=1, how="all")


def price_by_year(data: pd.DataFrame) -> pd.Series:
    """Durchschnittlicher Day-Ahead-Preis je Kalenderjahr (Stundenbasis).

    Raises:
        AnalysisError: Es sind keine Preisdaten geladen.
    """
    _require(data, "price_de_lu", "den Jahresdurchschnittspreis")
    hourly = to_hourly(data)["price_de_lu"].dropna()
    year = hourly.index.tz_convert(config.LOCAL_TIMEZONE).year
    result = hourly.groupby(year).mean()
    result.index.name = "Jahr"
    return result
