"""Daten direkt von SMARD.de abrufen und lokal speichern.

SMARD stellt dieselben Daten wie im Downloadcenter auch als JSON bereit,
ohne Anmeldung und unter derselben Lizenz (CC BY 4.0). Je Zeitreihe gibt
es eine Indexdatei mit den Startzeitpunkten aller Wochenblöcke und je
Woche eine Datei mit den Stundenwerten::

    /chart_data/{filter}/{region}/index_{aufloesung}.json
    /chart_data/{filter}/{region}/{filter}_{region}_{aufloesung}_{zeit}.json

Erzeugung und Verbrauch werden viertelstündlich abgerufen, Preise
stündlich (siehe ``config.SMARD_RESOLUTION``).

Dieses Modul lädt die Wochenblöcke parallel, speichert sie in einem
Zwischenspeicher und schreibt daraus CSV-Dateien im Format des
Downloadcenters. Dadurch verarbeiten Loader, Parser und Cleaner die
abgerufenen Daten genauso wie einen manuellen Download.

Beim ersten Abruf werden alle Wochen seit ``SMARD_START_YEAR`` geladen
(einige Minuten). Danach lädt jede Aktualisierung nur die beiden
neuesten Wochen je Zeitreihe neu (wenige Sekunden).

Verantwortlich: Rolle 1 (Daten)
"""

import json
import logging
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests

from energiewende import config
from energiewende.data.exceptions import SmardConnectionError

logger = logging.getLogger(__name__)

STATUS_FILE = "stand.json"
CACHE_DIR = "cache"
STAGING_DIR = "neu"           # hier entstehen neue Dateien bis zum Tausch
# Länge eines Werts und Kennung im Dateinamen des Downloadcenters
STEPS = {"quarterhour": (timedelta(minutes=15), "Viertelstunde"),
         "hour": (timedelta(hours=1), "Stunde")}
REFRESH_LATEST = 2            # so viele neueste Wochen immer neu laden
_thread_local = threading.local()

Progress = Callable[[int, int], None]


@dataclass
class UpdateResult:
    """Ergebnis einer Aktualisierung.

    Attributes:
        files: Geschriebene CSV-Dateien.
        downloads: Anzahl tatsächlich geladener Wochenblöcke.
        last: Letzter Zeitpunkt mit Erzeugungsdaten (UTC) oder ``None``.
        seconds: Dauer der Aktualisierung.
        missing: Zeitreihen, die SMARD nicht liefern konnte.
    """

    files: list[Path] = field(default_factory=list)
    downloads: int = 0
    last: pd.Timestamp | None = None
    seconds: float = 0.0
    missing: list[str] = field(default_factory=list)


def _session() -> requests.Session:
    """Eine HTTP-Sitzung je Thread (Verbindungen werden wiederverwendet)."""
    if not hasattr(_thread_local, "session"):
        session = requests.Session()
        session.headers["User-Agent"] = f"{config.APP_NAME} (Uniprojekt)"
        _thread_local.session = session
    return _thread_local.session


def fetch_json(url: str) -> dict | None:
    """Lädt eine JSON-Datei von SMARD.

    Args:
        url: Vollständige Adresse.

    Returns:
        Inhalt als Dictionary oder ``None``, wenn SMARD für diese
        Kombination keine Daten hat (HTTP 404).

    Raises:
        SmardConnectionError: Keine Verbindung, Zeitüberschreitung oder
            unerwartete Antwort.
    """
    try:
        response = _session().get(url, timeout=config.SMARD_TIMEOUT)
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return response.json()
    except requests.RequestException as err:
        raise SmardConnectionError(
            "SMARD.de ist gerade nicht erreichbar. Besteht eine "
            f"Internetverbindung? ({type(err).__name__})"
        ) from err
    except ValueError as err:
        raise SmardConnectionError(
            "SMARD.de hat keine gültigen Daten geliefert."
        ) from err


def index_url(filter_id: int, region: str, resolution: str) -> str:
    """Adresse der Indexdatei einer Zeitreihe."""
    return (f"{config.SMARD_API_URL}/{filter_id}/{region}/"
            f"index_{resolution}.json")


def chunk_url(filter_id: int, region: str, resolution: str,
              timestamp: int) -> str:
    """Adresse eines Wochenblocks."""
    return (f"{config.SMARD_API_URL}/{filter_id}/{region}/"
            f"{filter_id}_{region}_{resolution}_{timestamp}.json")


def available_weeks(filter_id: int, region: str, resolution: str,
                    start_year: int) -> list[int]:
    """Startzeitpunkte (ms seit 1970, UTC) aller Wochen ab ``start_year``.

    Returns:
        Sortierte Liste, leer wenn SMARD die Zeitreihe nicht kennt.
    """
    index = fetch_json(index_url(filter_id, region, resolution))
    if index is None:
        return []
    # Eine Woche vor Jahresbeginn mitnehmen, damit der 1. Januar
    # vollständig ist, auch wenn die Woche schon im Dezember beginnt.
    first = datetime(start_year, 1, 1, tzinfo=timezone.utc)
    limit = int(first.timestamp() * 1000) - 7 * 24 * 3_600_000
    return sorted(ts for ts in index.get("timestamps", []) if ts >= limit)


def load_week(filter_id: int, region: str, resolution: str,
              timestamp: int, cache_dir: Path,
              refresh: bool) -> tuple[list, bool]:
    """Liefert einen Wochenblock aus dem Zwischenspeicher oder von SMARD.

    Args:
        filter_id: SMARD-Filter, z. B. 4068 für Photovoltaik.
        region: z. B. ``"DE"``.
        resolution: ``"quarterhour"`` oder ``"hour"``.
        timestamp: Wochenbeginn in ms (aus der Indexdatei).
        cache_dir: Ordner für die JSON-Dateien.
        refresh: ``True`` lädt neu, auch wenn die Datei schon da ist.

    Returns:
        Liste von ``[ms, Wert]``-Paaren und ob geladen wurde.
    """
    path = cache_dir / f"{filter_id}_{region}_{resolution}_{timestamp}.json"
    if path.exists() and not refresh:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle), False
    data = fetch_json(chunk_url(filter_id, region, resolution, timestamp))
    series = (data or {}).get("series", [])
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(series, handle)
    return series, True


def _german(value: float) -> str:
    """1234.5 -> ``"1.234,50"`` (Zahlenformat des Downloadcenters)."""
    return f"{value:,.2f}".replace(",", "#").replace(".", ",").replace(
        "#", ".")


def to_smard_frame(series: dict[str, pd.Series], unit: str,
                   step: timedelta) -> pd.DataFrame:
    """Baut aus Zeitreihen eine Tabelle im Format des Downloadcenters.

    Args:
        series: Spaltenname -> Werte mit Index in ms (UTC).
        unit: Einheit für die Spaltenüberschrift, z. B. ``"MWh"``.
        step: Länge eines Werts (15 Minuten oder 1 Stunde).

    Returns:
        Tabelle mit ``Datum von``, ``Datum bis`` (deutsche Ortszeit) und
        einer Spalte je Zeitreihe als Text. Fehlende Werte sind ``-``.
        Stunden ohne einen einzigen Wert (z. B. die Zukunft) fehlen.
    """
    values = pd.DataFrame(series).sort_index().dropna(how="all")
    start = pd.to_datetime(values.index, unit="ms", utc=True)
    local = start.tz_convert(config.LOCAL_TIMEZONE)
    end = (start + step).tz_convert(config.LOCAL_TIMEZONE)
    frame = pd.DataFrame({
        "Datum von": local.strftime(config.DATE_FORMAT),
        "Datum bis": end.strftime(config.DATE_FORMAT),
    })
    for name in values.columns:
        column = values[name].to_numpy()
        frame[f"{name} [{unit}] Berechnete Auflösungen"] = [
            config.MISSING_VALUE if pd.isna(v) else _german(v)
            for v in column
        ]
    return frame


def write_csv(category: str, frame: pd.DataFrame, target: Path,
              suffix: str) -> Path:
    """Schreibt eine Kategorie als CSV.

    Der Dateiname folgt dem Downloadcenter, z. B.
    ``Realisierte_Erzeugung_201501010000_202612091300_Viertelstunde.csv``.
    """
    prefix = config.SMARD_FILE_PREFIX[category]
    first = pd.to_datetime(frame["Datum von"].iloc[0],
                           format=config.DATE_FORMAT)
    last = pd.to_datetime(frame["Datum von"].iloc[-1],
                          format=config.DATE_FORMAT)
    path = target / (f"{prefix}_{first:%Y%m%d%H%M}_{last:%Y%m%d%H%M}"
                     f"_{suffix}.csv")
    frame.to_csv(path, sep=";", index=False, encoding="utf-8-sig")
    return path


def _swap_in(category: str, new: Path, target: Path) -> Path:
    """Ersetzt den alten Stand einer Kategorie durch die neue Datei."""
    path = target / new.name
    new.replace(path)
    for old in target.glob(f"{config.SMARD_FILE_PREFIX[category]}_*.csv"):
        if old != path:
            old.unlink()
    return path


def _plan(start_year: int) -> tuple[list[tuple], list[str]]:
    """Ermittelt alle Wochenblöcke, die geladen werden müssen.

    Returns:
        Aufgaben ``(Kategorie, Name, Filter, Region, Auflösung, ms,
        neu laden)`` und die Namen der Zeitreihen ohne Daten.
    """
    tasks, missing = [], []
    for category, entries in config.SMARD_SERIES.items():
        resolution = config.SMARD_RESOLUTION[category]
        for name, filter_id, region in entries:
            weeks = available_weeks(filter_id, region, resolution,
                                    start_year)
            if not weeks:
                missing.append(name)
            newest = set(weeks[-REFRESH_LATEST:])
            tasks += [(category, name, filter_id, region, resolution, ts,
                       ts in newest) for ts in weeks]
    return tasks, missing


def update(target: Path | None = None, start_year: int | None = None,
           progress: Progress | None = None) -> UpdateResult:
    """Aktualisiert die lokalen SMARD-Daten.

    Args:
        target: Zielordner, Standard ``config.SMARD_LIVE_DIR``.
        start_year: Erstes Jahr, Standard ``config.SMARD_START_YEAR``.
        progress: Wird nach jedem Wochenblock mit ``(fertig, gesamt)``
            aufgerufen, z. B. für einen Fortschrittsbalken.

    Returns:
        Zusammenfassung der Aktualisierung.

    Raises:
        SmardConnectionError: SMARD ist nicht erreichbar. Bereits
            gespeicherte Daten bleiben dann unverändert erhalten.
    """
    began = time.perf_counter()
    target = Path(target or config.SMARD_LIVE_DIR)
    cache = target / CACHE_DIR
    cache.mkdir(parents=True, exist_ok=True)
    tasks, missing = _plan(start_year or config.SMARD_START_YEAR)
    collected: dict[tuple[str, str], list] = {}
    downloads = 0
    with ThreadPoolExecutor(max_workers=config.SMARD_WORKERS) as pool:
        futures = {pool.submit(load_week, *task[2:6], cache, task[6]): task
                   for task in tasks}
        for done, future in enumerate(as_completed(futures), start=1):
            category, name = futures[future][:2]
            values, fetched = future.result()
            collected.setdefault((category, name), []).extend(values)
            downloads += fetched
            if progress:
                progress(done, len(tasks))

    result = UpdateResult(downloads=downloads, missing=missing)
    staging = target / STAGING_DIR
    staging.mkdir(exist_ok=True)
    written: dict[str, Path] = {}
    for category in config.SMARD_SERIES:
        series = {
            name: pd.Series(dict(pairs), dtype="float64")
            for (cat, name), pairs in collected.items()
            if cat == category and pairs
        }
        if not series:
            continue
        step, suffix = STEPS[config.SMARD_RESOLUTION[category]]
        frame = to_smard_frame(series, config.SMARD_UNITS[category], step)
        written[category] = write_csv(category, frame, staging, suffix)
        if category == "generation":
            result.last = pd.to_datetime(
                max(max(s.dropna().index, default=0)
                    for s in series.values()), unit="ms", utc=True)
    # Erst wenn alles fertig ist, wird auf einmal getauscht. So ist immer
    # ein vollständiger Stand da, und die App lädt nur einmal neu.
    result.files = [_swap_in(category, path, target)
                    for category, path in written.items()]
    result.seconds = time.perf_counter() - began
    _save_status(target, result)
    logger.info("SMARD aktualisiert: %d Blöcke geladen, %d Dateien, "
                "%.1f s", downloads, len(result.files), result.seconds)
    return result


def _save_status(target: Path, result: UpdateResult) -> None:
    status = {
        "updated": datetime.now(timezone.utc).isoformat(),
        "last": result.last.isoformat() if result.last is not None else None,
    }
    with open(target / STATUS_FILE, "w", encoding="utf-8") as handle:
        json.dump(status, handle)


def last_update(target: Path | None = None) -> datetime | None:
    """Zeitpunkt der letzten erfolgreichen Aktualisierung (UTC)."""
    path = Path(target or config.SMARD_LIVE_DIR) / STATUS_FILE
    try:
        with open(path, encoding="utf-8") as handle:
            return datetime.fromisoformat(json.load(handle)["updated"])
    except (OSError, ValueError, KeyError):
        return None


def needs_update(target: Path | None = None,
                 interval: int | None = None) -> bool:
    """``True``, wenn die letzte Aktualisierung länger her ist als
    ``interval`` Sekunden (Standard ``SMARD_UPDATE_INTERVAL``)."""
    updated = last_update(target)
    if updated is None:
        return True
    age = datetime.now(timezone.utc) - updated
    return age.total_seconds() > (interval or config.SMARD_UPDATE_INTERVAL)
