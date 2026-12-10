"""Die aktuelle Lage: letzter Messwert, Preise von heute und morgen.

Die Day-Ahead-Preise für morgen stehen schon am Mittag des Vortags fest.
Daraus lässt sich ablesen, wann Strom in den nächsten Stunden am
günstigsten ist, zum Beispiel für Waschmaschine oder E-Auto mit einem
dynamischen Stromtarif. Die Erzeugung veröffentlicht SMARD mit einigen
Stunden Verzögerung, deshalb ist „jetzt“ immer der letzte Messwert.

Verantwortlich: Rolle 2 (Analyse)
"""

from dataclasses import dataclass
from datetime import timedelta

import pandas as pd

from energiewende import config
from energiewende.analysis.statistics import group_generation, to_hourly
from energiewende.data.exceptions import AnalysisError

# Preisstufen der „Stromampel“ im Vergleich zu den letzten 30 Tagen
LEVELS = (("günstig", 1 / 3), ("mittel", 2 / 3), ("teuer", 1.0))

# So weit darf der Verbrauch der Erzeugung hinterherhinken
MAX_LOAD_DELAY = timedelta(hours=6)


@dataclass(frozen=True)
class Snapshot:
    """Letzter vollständiger Messwert.

    Attributes:
        time: Beginn der Stunde (UTC).
        share: Ökostrom-Anteil in Prozent.
        top_source: Größte Quelle (Gruppe) in dieser Stunde.
        top_share: Anteil der größten Quelle in Prozent.
        mix: Anteile aller Gruppen in Prozent.
        price: Börsenpreis dieser Stunde in €/MWh (oder ``None``).
        level: Preisstufe im Vergleich zu den letzten 30 Tagen.
        load: Stromverbrauch (Netzlast) in GW oder ``None``.
    """

    time: pd.Timestamp
    share: float
    top_source: str
    top_share: float
    mix: pd.Series
    price: float | None
    level: str | None
    load: float | None = None


@dataclass(frozen=True)
class Window:
    """Günstigster zusammenhängender Zeitraum."""

    start: pd.Timestamp
    end: pd.Timestamp
    mean_price: float


def price_level(price: float, history: pd.Series) -> str:
    """Ordnet einen Preis in die Stufen günstig, mittel, teuer ein.

    Args:
        price: Preis in €/MWh.
        history: Stundenpreise zum Vergleich (z. B. letzte 30 Tage).
    """
    rank = (history < price).mean()
    return next(name for name, limit in LEVELS if rank <= limit)


def snapshot(data: pd.DataFrame) -> Snapshot:
    """Lage in der letzten Stunde mit vollständigen Erzeugungsdaten.

    Raises:
        AnalysisError: Es sind keine Erzeugungsdaten geladen.
    """
    if "generation_total" not in data:
        raise AnalysisError("Für die aktuelle Lage fehlen Erzeugungsdaten.")
    raw = data.loc[data.index >= data.index.max() - timedelta(days=31)]
    # Nur Stunden mit allen Viertelstunden zählen als vollständig
    counts = raw["generation_total"].notna().resample("1h").sum()
    complete = counts[counts == counts.max()]
    if complete.empty or counts.max() == 0:
        raise AnalysisError("Für die aktuelle Lage fehlen Erzeugungsdaten.")
    time = complete.index[-1]
    load_hours = _complete_load_hours(raw, int(counts.max()))
    both = complete.index.intersection(load_hours)
    # Der Verbrauch hinkt oft etwas hinterher: lieber eine Stunde früher
    # zeigen als eine Stunde, in der Viertelstunden fehlen
    if len(both) and time - both[-1] <= MAX_LOAD_DELAY:
        time = both[-1]
    recent = to_hourly(raw)
    groups = group_generation(recent.loc[[time]]).iloc[0]
    mix = groups / groups.sum() * 100
    price = level = None
    if "price_de_lu" in recent and pd.notna(recent.at[time, "price_de_lu"]):
        price = float(recent.at[time, "price_de_lu"])
        level = price_level(price, recent["price_de_lu"].dropna())
    load = None
    if time in load_hours:
        load = float(recent.at[time, "load"]) / 1000  # MWh je Stunde -> GW
    return Snapshot(time, float(recent.at[time, "renewable_share"]),
                    mix.idxmax(), float(mix.max()), mix, price, level, load)


def _complete_load_hours(raw: pd.DataFrame, expected: int) -> pd.Index:
    """Stunden, in denen alle ``expected`` Verbrauchswerte vorliegen."""
    if "load" not in raw:
        return pd.DatetimeIndex([], tz="UTC")
    counts = raw["load"].notna().resample("1h").sum()
    return counts.index[counts >= expected]


def price_outlook(data: pd.DataFrame,
                  now: pd.Timestamp | None = None) -> pd.Series:
    """Stundenpreise ab heute 0 Uhr bis zum letzten bekannten Preis.

    Args:
        data: Datenbestand mit ``price_de_lu``.
        now: Bezugszeitpunkt, Standard jetzt. Liegen die Daten weiter
            zurück (z. B. Beispieldaten), gilt der Tag des letzten Preises.

    Raises:
        AnalysisError: Es sind keine Preisdaten geladen.
    """
    if "price_de_lu" not in data or data["price_de_lu"].notna().sum() == 0:
        raise AnalysisError("Für die Strompreis-Uhr fehlen Preisdaten.")
    prices = data["price_de_lu"].dropna()
    last = prices.index[-1]
    now = min(now or pd.Timestamp.now(tz="UTC"), last)
    local_day = now.tz_convert(config.LOCAL_TIMEZONE).normalize()
    hourly = prices.loc[prices.index >= local_day.tz_convert("UTC")]
    return hourly.resample("1h").mean().dropna()


def cheapest_window(prices: pd.Series, hours: int = 3,
                    after: pd.Timestamp | None = None) -> Window:
    """Findet die günstigsten ``hours`` zusammenhängenden Stunden.

    Args:
        prices: Stundenpreise mit Zeitindex (UTC).
        hours: Länge des gesuchten Zeitraums.
        after: Nur Zeiträume, die nicht vor diesem Zeitpunkt beginnen.

    Raises:
        AnalysisError: Es gibt nicht genug Stunden.
    """
    if after is not None:
        prices = prices.loc[prices.index >= after.floor("h")]
    if len(prices) < hours:
        raise AnalysisError("Zu wenige Stunden für die Suche.")
    means = prices.rolling(hours).mean().dropna()
    candidates = [(end, value) for end, value in means.items()]
    end, value = min(candidates, key=lambda item: item[1])
    start = end - timedelta(hours=hours - 1)
    return Window(start, end + timedelta(hours=1), float(value))
