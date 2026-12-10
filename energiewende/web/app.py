"""Aufbau der Web-App: Zeitungskopf, Aktualisierung, Zeitraum, Navigation.

Die Seitenleiste entfällt. Alles Wichtige steht oben: die Navigation, der
Stand der Daten mit Knopf zum Aktualisieren und, wo sinnvoll, die
Auswahl des Zeitraums als Schnellwahl. So ist jede Ansicht mit höchstens
zwei Klicks erreichbar.

Verantwortlich: Rolle 3 (GUI & Visualisierung)
"""

from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

from energiewende import config
from energiewende.data import smard_api
from energiewende.data.exceptions import AnalyzerError
from energiewende.web import pages, updater
from energiewende.web.components import inject_css, local, masthead, note
from energiewende.web.state import (
    Context,
    default_files,
    file_key,
    load_dataset,
)

PAGES = [
    (pages.page_now, "Jetzt", ":material/radio_button_checked:", "jetzt"),
    (pages.page_mix, "Strommix", ":material/bolt:", "strommix"),
    (pages.page_prices, "Preise", ":material/euro:", "preise"),
    (pages.page_outlook, "Ausblick 2030", ":material/trending_up:",
     "ausblick"),
    (pages.page_data, "Daten & Quellen", ":material/table:", "daten"),
]
# Nur hier wird ein Zeitraum gewählt. Der Ausblick braucht immer alle Jahre.
WITH_PERIOD = ("strommix", "preise", "daten")
# Schnellwahl für den Zeitraum: Name -> Tage zurück (None = alles)
PERIODS = {"7 Tage": 7, "30 Tage": 30, "12 Monate": 365, "Alles": None,
           "Eigener": -1}
# Diese Eingaben sollen beim Seitenwechsel erhalten bleiben
PERSISTENT = ("period", "custom_range", "threshold", "smard_auto")


def _keep_widget_state() -> None:
    """Streamlit vergisst Werte von Eingaben, die auf einer Seite nicht
    vorkommen. Neu zuweisen hält sie über Seitenwechsel hinweg fest."""
    for key in PERSISTENT:
        if key in st.session_state:
            st.session_state[key] = st.session_state[key]
    st.session_state.setdefault("threshold",
                                config.DEFAULT_PRICE_THRESHOLD)


def _local_date(timestamp) -> date:
    return pd.Timestamp(timestamp).tz_convert(config.LOCAL_TIMEZONE).date()


def update_bar() -> None:
    """Stand der Live-Daten, Knopf und automatische Aktualisierung.

    Während eines Abrufs prüft die Leiste alle zwei Sekunden den
    Fortschritt, sonst alle zehn Minuten, ob ein neuer Abruf fällig ist.
    """
    every = timedelta(seconds=2) if updater.status().running else timedelta(
        minutes=10)
    st.fragment(_update_bar, run_every=every)()


def _update_bar() -> None:
    """Inhalt der Leiste. Der Abruf selbst läuft im Hintergrund.

    Ist der letzte Abruf älter als eine Stunde, startet er von selbst.
    Der allererste Abruf (einige Minuten) startet nur per Klick.
    """
    job = updater.status()
    seen = st.session_state.setdefault("updates_seen", job.finished)
    if job.finished != seen:
        st.session_state["updates_seen"] = job.finished
        st.rerun()  # neue Daten: ganze Seite neu aufbauen
    updated = smard_api.last_update()
    text, button, auto = st.columns([5, 2, 2],
                                    vertical_alignment="center")
    with auto:
        automatic = st.toggle("automatisch", value=True, key="smard_auto",
                              help="Holt stündlich neue Daten von SMARD.de.")
    with text:
        if updated is None:
            st.caption("Noch keine Live-Daten von SMARD. Der erste Abruf "
                       f"lädt alles seit {config.SMARD_START_YEAR} und "
                       "dauert einige Minuten.")
        else:
            st.caption(f"Live-Daten von SMARD.de · zuletzt abgerufen "
                       f"{local(updated):%d.%m.%Y, %H:%M} Uhr")
    with button:
        clicked = st.button(
            "Echte Daten laden" if updated is None else "Aktualisieren",
            icon=":material/sync:", use_container_width=True,
            disabled=job.running)
    due = (automatic and updated is not None and smard_api.needs_update()
           and updater.may_retry())
    if (clicked or due) and updater.start():
        st.rerun()
    _show_job(job)


def _show_job(job: updater.Status) -> None:
    """Fortschritt oder Fehlermeldung des Abrufs."""
    if job.running:
        share = job.done / job.total if job.total else 0.0
        text = ("Verbinde mit SMARD.de …" if not job.total else
                "Schreibe die neuen Daten …" if job.done == job.total else
                f"Lade neue Daten von SMARD.de … {share:.0%}")
        st.progress(share, text=f"{text} Sie können die App solange normal "
                                "benutzen.")
    elif job.error:
        st.error(f"Aktualisierung fehlgeschlagen: {job.error}")


def _files() -> tuple[list[Path], str, bool]:
    """Hochgeladene Dateien, sonst Live-Daten, sonst Beispieldaten."""
    uploaded = st.session_state.get("upload_paths")
    if uploaded:
        return [Path(path) for path in uploaded], "Eigene Dateien", False
    return default_files()


def _period(first: date, last: date) -> tuple[date, date]:
    """Schnellwahl des Zeitraums, bei „Eigener“ mit Datumsfeld."""
    left, right = st.columns([3, 2], vertical_alignment="bottom")
    with left:
        choice = st.segmented_control("Zeitraum", list(PERIODS),
                                      default="Alles", key="period")
    days = PERIODS.get(choice or "Alles")
    if days == -1:
        with right:
            picked = st.date_input("Von – bis", value=(first, last),
                                   min_value=first, max_value=last,
                                   format="DD.MM.YYYY", key="custom_range")
        if isinstance(picked, tuple) and len(picked) == 2:
            return picked
        return first, last
    if days is None:
        return first, last
    return max(first, last - timedelta(days=days)), last


def main() -> None:
    """Einstiegspunkt der Web-App (wird von ``app.py`` aufgerufen)."""
    st.set_page_config(page_title=config.APP_NAME, page_icon="⚡",
                       layout="wide", initial_sidebar_state="collapsed")
    inject_css()
    _keep_widget_state()
    page_objects = {
        path: st.Page(function, title=title, icon=icon, url_path=path,
                      default=path == "jetzt")
        for function, title, icon, path in PAGES
    }
    st.session_state["pages"] = page_objects
    navigation = st.navigation(list(page_objects.values()), position="top")

    files, source, demo = _files()
    try:
        key = file_key(files)
        _, info = load_dataset(key)
    except (AnalyzerError, OSError) as err:
        masthead(None, "keine Daten")
        note(f"Daten konnten nicht geladen werden: {err}", warn=True)
        st.stop()
    is_home = navigation.url_path in ("", "jetzt")
    masthead(smard_api.last_update(), source, compact=not is_home)
    update_bar()
    for path, message in info.skipped.items():
        note(f"{path.name} übersprungen: {message}", warn=True)
    if demo:
        note("Sie sehen Beispieldaten (eine Woche, künstlich erzeugt). Für "
             "echte Zahlen oben auf „Echte Daten laden“ klicken.", warn=True,
             title="Beispieldaten")

    first, last = _local_date(info.first), _local_date(info.last)
    start, end = first, last
    if navigation.url_path in WITH_PERIOD:
        start, end = _period(first, last)
    st.session_state["context"] = Context(
        key=key, source=source, demo=demo, start=start, end=end,
        first=first, last=last,
        threshold=float(st.session_state["threshold"]))
    navigation.run()
