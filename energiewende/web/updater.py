"""SMARD-Abruf im Hintergrund, damit die Web-App bedienbar bleibt.

Ein Abruf kann einige Minuten dauern. Liefe er direkt im Seitenaufbau,
bliebe die Seite so lange leer. Deshalb arbeitet er in einem eigenen
Thread, und die Oberfläche fragt nur den Fortschritt ab. Es läuft immer
höchstens ein Abruf, auch wenn die App in mehreren Tabs offen ist.

Verantwortlich: Rolle 3 (GUI & Visualisierung)
"""

import logging
import threading
import time
from dataclasses import dataclass, replace

from energiewende.data import smard_api
from energiewende.data.exceptions import SmardConnectionError

logger = logging.getLogger(__name__)

RETRY_AFTER = 600  # Sekunden Pause nach einem Fehler (nur Automatik)


@dataclass(frozen=True)
class Status:
    """Stand des Abrufs.

    Attributes:
        running: ``True``, solange ein Abruf läuft.
        done: Bereits verarbeitete Wochenblöcke.
        total: Wochenblöcke insgesamt (0 = noch unbekannt).
        finished: Anzahl erfolgreich beendeter Abrufe.
        error: Meldung des letzten Fehlers, sonst leer.
        failed_at: Zeitpunkt des letzten Fehlers (``time.monotonic``).
    """

    running: bool = False
    done: int = 0
    total: int = 0
    finished: int = 0
    error: str = ""
    failed_at: float | None = None


_lock = threading.Lock()
_status = Status()


def status() -> Status:
    """Aktueller Stand (Momentaufnahme)."""
    return _status


def start() -> bool:
    """Startet einen Abruf im Hintergrund.

    Returns:
        ``False``, wenn schon ein Abruf läuft.
    """
    with _lock:
        if _status.running:
            return False
        _set(running=True, done=0, total=0, error="")
    threading.Thread(target=_work, name="smard-abruf", daemon=True).start()
    return True


def may_retry() -> bool:
    """``False`` kurz nach einem Fehler, damit die Automatik wartet."""
    failed = _status.failed_at
    return failed is None or time.monotonic() - failed > RETRY_AFTER


def _set(**changes) -> None:
    global _status
    _status = replace(_status, **changes)


def _work() -> None:
    try:
        smard_api.update(
            progress=lambda done, total: _set(done=done, total=total))
    except (SmardConnectionError, OSError) as err:
        _set(running=False, error=str(err), failed_at=time.monotonic())
    except Exception as err:  # Thread darf nie „läuft“ stehen lassen
        logger.exception("Abruf unerwartet abgebrochen")
        _set(running=False, failed_at=time.monotonic(),
             error=f"Unerwarteter Fehler ({type(err).__name__})")
    else:
        _set(running=False, failed_at=None, finished=_status.finished + 1)
