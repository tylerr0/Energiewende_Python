"""Daten direkt von SMARD.de abrufen (JSON, CC BY 4.0) und lokal speichern.

Je Zeitreihe gibt es eine Indexdatei mit allen Wochenblöcken und je Woche
eine JSON-Datei. Die Blöcke werden parallel geladen, zwischengespeichert
und als CSV im Format des Downloadcenters geschrieben, damit Loader,
Parser und Cleaner sie wie einen manuellen Download verarbeiten. Nach dem
ersten Abruf werden nur noch die neuesten Wochen nachgeladen.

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

STATUS_FILE, CACHE_DIR, STAGING_DIR = "stand.json", "cache", "neu"
# Länge eines Werts und Kennung im Dateinamen des Downloadcenters
STEPS = {"quarterhour": (timedelta(minutes=15), "Viertelstunde"),
         "hour": (timedelta(hours=1), "Stunde")}
REFRESH_LATEST = 2  # so viele neueste Wochen immer neu laden
_thread_local = threading.local()
Progress = Callable[[int, int], None]


@dataclass
class UpdateResult:
    """Ergebnis einer Aktualisierung."""

    files: list[Path] = field(default_factory=list)
    downloads: int = 0  # tatsächlich geladene Wochenblöcke
    last: pd.Timestamp | None = None  # letzter Erzeugungswert (UTC)
    seconds: float = 0.0
    missing: list[str] = field(default_factory=list)


def _session() -> requests.Session:
    """Eine wiederverwendete HTTP-Sitzung je Thread."""
    if not hasattr(_thread_local, "session"):
        _thread_local.session = requests.Session()
        _thread_local.session.headers["User-Agent"] = (
            f"{config.APP_NAME} (Uniprojekt)")
    return _thread_local.session


def fetch_json(url: str) -> dict | None:
    """Lädt eine JSON-Datei; ``None`` bei HTTP 404 (keine Daten)."""
    try:
        response = _session().get(url, timeout=config.SMARD_TIMEOUT)
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return response.json()
    except requests.RequestException as err:
        raise SmardConnectionError(
            "SMARD.de ist gerade nicht erreichbar. Besteht eine "
            f"Internetverbindung? ({type(err).__name__})") from err
    except ValueError as err:
        raise SmardConnectionError(
            "SMARD.de hat keine gültigen Daten geliefert.") from err


def _url(filter_id: int, region: str, name: str) -> str:
    """Adresse einer Datei unterhalb einer Zeitreihe."""
    return f"{config.SMARD_API_URL}/{filter_id}/{region}/{name}.json"


def available_weeks(filter_id: int, region: str, resolution: str,
                    start_year: int) -> list[int]:
    """Wochenbeginne (ms, UTC) ab ``start_year``, sortiert."""
    index = fetch_json(_url(filter_id, region, f"index_{resolution}"))
    if index is None:
        return []
    # Eine Woche Vorlauf, damit der 1. Januar vollständig ist
    first = datetime(start_year, 1, 1, tzinfo=timezone.utc)
    limit = int(first.timestamp() * 1000) - 7 * 24 * 3_600_000
    return sorted(ts for ts in index.get("timestamps", []) if ts >= limit)


def load_week(filter_id: int, region: str, resolution: str, timestamp: int,
              cache_dir: Path, refresh: bool) -> tuple[list, bool]:
    """Wochenblock aus dem Cache oder von SMARD; zweiter Wert: geladen?"""
    name = f"{filter_id}_{region}_{resolution}_{timestamp}"
    path = cache_dir / f"{name}.json"
    if path.exists() and not refresh:
        return json.loads(path.read_text(encoding="utf-8")), False
    data = fetch_json(_url(filter_id, region, name)) or {}
    series = data.get("series", [])
    path.write_text(json.dumps(series), encoding="utf-8")
    return series, True


def _german(value: float) -> str:
    """1234.5 -> ``"1.234,50"`` (Zahlenformat des Downloadcenters)."""
    return (f"{value:,.2f}".replace(",", "#").replace(".", ",")
            .replace("#", "."))


def to_smard_frame(series: dict[str, pd.Series], unit: str,
                   step: timedelta) -> pd.DataFrame:
    """Baut aus Zeitreihen (Index in ms) eine Downloadcenter-Tabelle."""
    values = pd.DataFrame(series).sort_index().dropna(how="all")
    start = pd.to_datetime(values.index, unit="ms", utc=True)
    frame = pd.DataFrame({
        "Datum von": start.tz_convert(config.LOCAL_TIMEZONE)
        .strftime(config.DATE_FORMAT),
        "Datum bis": (start + step).tz_convert(config.LOCAL_TIMEZONE)
        .strftime(config.DATE_FORMAT)})
    for name in values.columns:
        frame[f"{name} [{unit}] Berechnete Auflösungen"] = [
            config.MISSING_VALUE if pd.isna(v) else _german(v)
            for v in values[name].to_numpy()]
    return frame


def write_csv(category: str, frame: pd.DataFrame, target: Path,
              suffix: str) -> Path:
    """Schreibt eine Kategorie als CSV mit Downloadcenter-Dateinamen."""
    first, last = (pd.to_datetime(frame["Datum von"].iloc[i],
                                  format=config.DATE_FORMAT) for i in (0, -1))
    path = target / (f"{config.SMARD_FILE_PREFIX[category]}_"
                     f"{first:%Y%m%d%H%M}_{last:%Y%m%d%H%M}_{suffix}.csv")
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
    """Alle zu ladenden Wochenblöcke und Zeitreihen ohne Daten."""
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
    """Aktualisiert die lokalen SMARD-Daten. Ist SMARD nicht erreichbar,
    bleibt der bisherige Stand erhalten (``SmardConnectionError``)."""
    began = time.perf_counter()
    target = Path(target or config.SMARD_LIVE_DIR)
    cache = target / CACHE_DIR
    cache.mkdir(parents=True, exist_ok=True)
    tasks, missing = _plan(start_year or config.SMARD_START_YEAR)
    collected: dict[tuple[str, str], list] = {}
    result = UpdateResult(missing=missing)
    with ThreadPoolExecutor(max_workers=config.SMARD_WORKERS) as pool:
        futures = {pool.submit(load_week, *task[2:6], cache, task[6]): task
                   for task in tasks}
        for done, future in enumerate(as_completed(futures), start=1):
            values, fetched = future.result()
            collected.setdefault(futures[future][:2], []).extend(values)
            result.downloads += fetched
            if progress:
                progress(done, len(tasks))

    staging = target / STAGING_DIR
    staging.mkdir(exist_ok=True)
    written: dict[str, Path] = {}
    for category in config.SMARD_SERIES:
        series = {name: pd.Series(dict(pairs), dtype="float64")
                  for (cat, name), pairs in collected.items()
                  if cat == category and pairs}
        if not series:
            continue
        step, suffix = STEPS[config.SMARD_RESOLUTION[category]]
        frame = to_smard_frame(series, config.SMARD_UNITS[category], step)
        written[category] = write_csv(category, frame, staging, suffix)
        if category == "generation":
            result.last = pd.to_datetime(
                max(max(s.dropna().index, default=0)
                    for s in series.values()), unit="ms", utc=True)
    # Erst ganz am Ende tauschen, damit immer ein vollständiger Stand da ist
    result.files = [_swap_in(category, path, target)
                    for category, path in written.items()]
    result.seconds = time.perf_counter() - began
    status = {"updated": datetime.now(timezone.utc).isoformat(),
              "last": result.last.isoformat() if result.last is not None
              else None}
    (target / STATUS_FILE).write_text(json.dumps(status), encoding="utf-8")
    logger.info("SMARD aktualisiert: %d Blöcke, %d Dateien, %.1f s",
                result.downloads, len(result.files), result.seconds)
    return result


def last_update(target: Path | None = None) -> datetime | None:
    """Zeitpunkt der letzten erfolgreichen Aktualisierung (UTC)."""
    path = Path(target or config.SMARD_LIVE_DIR) / STATUS_FILE
    try:
        return datetime.fromisoformat(
            json.loads(path.read_text(encoding="utf-8"))["updated"])
    except (OSError, ValueError, KeyError):
        return None


def needs_update(target: Path | None = None,
                 interval: int | None = None) -> bool:
    """``True``, wenn die letzte Aktualisierung zu lange her ist."""
    updated = last_update(target)
    if updated is None:
        return True
    age = (datetime.now(timezone.utc) - updated).total_seconds()
    return age > (interval or config.SMARD_UPDATE_INTERVAL)
