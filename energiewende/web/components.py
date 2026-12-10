"""Gestaltungselemente der Web-Oberfläche im Stil einer Stromzeitung.

Leitidee: Die App liest sich wie die Datenseite einer Tageszeitung.
Papierton statt Weiß, Tinte statt Grau, Haarlinien statt Schatten,
eine Serifenschrift (Fraunces) für Überschriften und große Zahlen und
eine Monospace-Schrift (IBM Plex Mono) für Messwerte und Quellenzeilen.
Einzige Auszeichnungsfarbe ist ein Signalgelb wie ein Textmarker.

Jedes Element ist schlichtes HTML mit eigenen CSS-Klassen (Präfix
``sl-``). Texte stehen immer in Textfarben, nie in Diagrammfarben, und
jede Aussage hat eine Quellenzeile mit Link zur Datenbank.

Verantwortlich: Rolle 3 (GUI & Visualisierung)
"""

from dataclasses import dataclass
from datetime import datetime
from html import escape
from zoneinfo import ZoneInfo

import streamlit as st

from energiewende import config

PAPER = "#f3efe6"
PAPER_2 = "#e9e3d5"
INK = "#16150f"
INK_2 = "#5b574d"
HAIR = "#cfc7b4"
SIGNAL = "#ffd23f"
LINK = "#1757ac"
GOOD = "#006c10"
BAD = "#b42324"
SERIF = "Fraunces, Georgia, 'Times New Roman', serif"
SANS = "'IBM Plex Sans', 'Segoe UI', system-ui, sans-serif"
MONO = "'IBM Plex Mono', Consolas, ui-monospace, monospace"

SMARD_HOME = "https://www.smard.de/home"
SMARD_DOWNLOAD = ("https://www.smard.de/home/downloadcenter/"
                  "download-marktdaten/")
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/deed.de"

WEEKDAYS = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag",
            "Samstag", "Sonntag")
MONTHS = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli",
          "August", "September", "Oktober", "November", "Dezember")

_CSS = f"""
<style>
/* Grundlagen: ruhiger Papierton, weiße Karten, klare Kanten ----------- */
.stApp {{ background: {PAPER}; }}
.block-container {{ padding-top: 4.6rem; max-width: 1180px; }}
#MainMenu, footer {{ visibility: hidden; }}
.stApp a {{ color: {LINK}; }}

/* Navigation oben als deutliche Reiter --------------------------------- */
header[data-testid="stHeader"] {{ background: {INK}; height: 3.4rem; }}
[data-testid="stTopNav"] {{ gap: .35rem; }}
a[data-testid="stTopNavLink"] {{ border: 1px solid rgba(243, 239, 230, .35);
  border-radius: 6px; padding: .35rem .9rem !important;
  margin-right: .35rem; background: transparent; }}
a[data-testid="stTopNavLink"] span {{ color: {PAPER} !important;
  font-size: .98rem; font-weight: 500; }}
a[data-testid="stTopNavLink"]:hover {{ background: rgba(243,239,230,.12); }}
a[data-testid="stTopNavLink"][aria-current="page"] {{ background: {SIGNAL};
  border-color: {SIGNAL}; }}
a[data-testid="stTopNavLink"][aria-current="page"] span {{
  color: {INK} !important; font-weight: 600; }}

/* Knöpfe: schwarz gefüllt, beim Darüberfahren gelb ---------------------- */
.stButton button, .stDownloadButton button {{ background: {INK};
  color: {PAPER}; border: 1px solid {INK}; border-radius: 6px;
  font-weight: 600; min-height: 2.6rem; }}
.stButton button p, .stDownloadButton button p {{ color: inherit; }}
.stButton button:hover, .stDownloadButton button:hover {{
  background: {SIGNAL}; color: {INK}; border-color: {INK}; }}
div[data-testid="stSegmentedControl"] button {{ min-height: 2.5rem;
  padding: 0 1rem; font-weight: 500; }}

/* Kopf: kompakter Titel ------------------------------------------------- */
.sl-mast {{ padding: 0 0 .7rem 0; margin-bottom: .6rem;
  border-bottom: 2px solid {INK}; display: flex; align-items: flex-end;
  justify-content: space-between; gap: 1.5rem; flex-wrap: wrap; }}
.sl-dateline {{ order: 2; font-size: .85rem; color: {INK_2};
  display: flex; flex-direction: column; align-items: flex-end;
  gap: .1rem; text-align: right; }}
.sl-dateline span:first-child {{ color: {INK}; font-weight: 600; }}
.sl-brand {{ font-family: {SERIF}; font-weight: 800; color: {INK};
  font-size: 2.4rem; line-height: 1; letter-spacing: -.03em; margin: 0; }}
.sl-brand em {{ font-style: italic; font-weight: 600; }}
.sl-brand .sl-badge {{ font-family: {SANS}; font-style: normal;
  font-weight: 600; font-size: .7rem; letter-spacing: .12em;
  vertical-align: middle; background: {INK}; color: {SIGNAL};
  padding: .2rem .45rem; margin-left: .5rem; border-radius: 3px; }}
.sl-tagline {{ font-size: 1rem; color: {INK_2}; max-width: 40rem;
  margin-top: .35rem; }}
.sl-mast.compact .sl-tagline {{ display: none; }}

/* Live-Kennzahlen als vier Karten -------------------------------------- */
.sl-live {{ display: grid; grid-template-columns: repeat(4, 1fr);
  gap: .8rem; margin: .4rem 0 .3rem 0; }}
.sl-live > div {{ background: #fff; border: 1px solid {HAIR};
  border-radius: 8px; padding: 1rem 1.1rem; }}
.sl-live > div:first-child {{ background: {INK}; color: {PAPER};
  border-color: {INK}; }}
.sl-live .sl-k {{ font-size: .9rem; font-weight: 600; color: {INK_2}; }}
.sl-live > div:first-child .sl-k {{ color: {SIGNAL}; }}
.sl-live .sl-v {{ font-family: {SANS}; font-weight: 600; color: {INK};
  font-size: 2.4rem; line-height: 1.1; margin-top: .3rem;
  font-variant-numeric: tabular-nums; }}
.sl-live .sl-v small {{ font-size: 1rem; font-weight: 500;
  color: {INK_2}; }}
.sl-live .sl-s {{ font-size: .9rem; color: {INK_2}; margin-top: .3rem;
  line-height: 1.4; }}
.sl-live .sl-when {{ font-family: {SERIF}; font-size: 1.6rem;
  line-height: 1.15; margin-top: .4rem; }}
.sl-pulse {{ display: inline-block; width: .55rem; height: .55rem;
  border-radius: 50%; background: {SIGNAL}; margin-right: .45rem;
  animation: sl-pulse 1.6s ease-in-out infinite; }}
@keyframes sl-pulse {{ 50% {{ opacity: .25; }} }}
.sl-chip {{ display: inline-block; font-size: .8rem; font-weight: 600;
  padding: .1rem .5rem; border-radius: 99px; background: {SIGNAL};
  color: {INK}; margin-right: .3rem; }}

/* Abschnitte: Nummer als Kreis, klare Überschrift ----------------------- */
.sl-sec {{ margin: 2.6rem 0 .8rem 0; display: grid;
  grid-template-columns: 2.6rem 1fr; column-gap: .8rem;
  align-items: start; }}
.sl-sec .sl-num {{ width: 2.2rem; height: 2.2rem; border-radius: 50%;
  background: {INK}; color: {SIGNAL}; font-weight: 600; font-size: .9rem;
  display: flex; align-items: center; justify-content: center;
  margin-top: .1rem; }}
.sl-sec h2 {{ font-family: {SERIF}; font-weight: 600; font-size: 1.7rem;
  letter-spacing: -.01em; line-height: 1.2; margin: 0; padding: 0;
  color: {INK}; }}
.sl-sec p {{ grid-column: 2; color: {INK_2}; margin: .25rem 0 0 0;
  max-width: 46rem; font-size: 1rem; }}

/* Kennzahlen als Karten -------------------------------------------------- */
.sl-figs {{ display: grid; grid-template-columns: repeat(var(--n), 1fr);
  gap: .8rem; margin: .4rem 0 .3rem 0; }}
.sl-fig {{ background: #fff; border: 1px solid {HAIR}; border-radius: 8px;
  padding: 1rem 1.1rem; }}
.sl-fig .sl-k {{ font-size: .9rem; font-weight: 600; color: {INK_2};
  min-height: 2.5rem; line-height: 1.35; }}
.sl-fig .sl-v {{ font-family: {SANS}; font-weight: 600; color: {INK};
  font-size: 2.4rem; line-height: 1.1; margin: .2rem 0;
  font-variant-numeric: tabular-nums; }}
.sl-fig .sl-v small {{ font-size: 1rem; font-weight: 500; color: {INK_2}; }}
.sl-fig .sl-d {{ font-size: .9rem; color: {INK_2}; line-height: 1.4; }}
.sl-fig .sl-d.good {{ color: {GOOD}; }}
.sl-fig .sl-d.bad {{ color: {BAD}; }}

/* Kernaussage ----------------------------------------------------------- */
.sl-verdict {{ background: #fff; border: 1px solid {HAIR};
  border-left: 6px solid {SIGNAL}; border-radius: 8px;
  padding: .9rem 1.2rem; font-size: 1.25rem; line-height: 1.45;
  color: {INK}; margin: .4rem 0 .8rem 0; }}
.sl-verdict mark {{ background: {SIGNAL}; color: inherit;
  padding: 0 .25rem; border-radius: 3px; font-weight: 600; }}

/* Quellenzeile: klein, aber gut lesbar ---------------------------------- */
.sl-src {{ font-size: .8rem; color: {INK_2}; margin: .3rem 0 .4rem 0;
  line-height: 1.5; }}
.sl-src a {{ color: {LINK}; font-weight: 500; }}

/* Hinweise --------------------------------------------------------------- */
.sl-note {{ background: {PAPER_2}; border-radius: 8px;
  padding: .8rem 1rem; color: {INK}; font-size: .95rem;
  margin: .6rem 0 .8rem 0; line-height: 1.5; }}
.sl-note.warn {{ background: #fbe9e7; border-left: 5px solid {BAD}; }}
.sl-note b {{ display: block; font-size: .95rem; margin-bottom: .2rem; }}

/* Textspalten (Methodik, Über) -------------------------------------------- */
.sl-cols {{ columns: 2 22rem; column-gap: 2.4rem; font-size: .98rem;
  color: {INK}; }}
.sl-cols h4 {{ font-family: {SERIF}; font-size: 1.15rem;
  margin: 0 0 .2rem 0; break-after: avoid; }}
.sl-cols p {{ margin: 0 0 1rem 0; break-inside: avoid; }}

/* Weiterlesen: große Kacheln als Links ------------------------------------ */
div[data-testid="stPageLink"] a {{ background: #fff;
  border: 1px solid {HAIR}; border-radius: 8px; padding: .9rem 1rem;
  min-height: 3.6rem; width: 100%; max-width: none; }}
div[data-testid="stPageLink"] p {{ white-space: normal; }}
div[data-testid="stPageLink"] a:hover {{ border-color: {INK};
  background: {SIGNAL}; }}
div[data-testid="stPageLink"] p {{ font-size: 1rem; font-weight: 600;
  color: {INK}; }}

/* Fuß: Quellenkasten ------------------------------------------------------ */
.sl-colophon {{ border-top: 2px solid {INK}; margin-top: 3rem;
  padding-top: 1rem; display: grid; grid-template-columns: 2fr 1fr 1fr;
  gap: 1.6rem; font-size: .88rem; color: {INK_2}; }}
.sl-colophon h5 {{ font-size: .9rem; color: {INK}; font-weight: 600;
  margin: 0 0 .3rem 0; }}
.sl-colophon p {{ margin: 0 0 .3rem 0; }}

/* Diagramme auf weißer Fläche --------------------------------------------- */
div[data-testid="stPlotlyChart"] {{ background: #fff;
  border: 1px solid {HAIR}; border-radius: 8px; padding: .6rem; }}

@media (max-width: 760px) {{
  .sl-live, .sl-figs {{ grid-template-columns: 1fr 1fr; }}
  .sl-colophon {{ grid-template-columns: 1fr; }}
  .sl-dateline {{ align-items: flex-start; text-align: left; }}
}}
</style>
"""


@dataclass(frozen=True)
class Figure:
    """Eine Kennzahl im Zeitungskasten.

    Attributes:
        label: Kurze Beschriftung (wird in Versalien gesetzt).
        value: Formatierter Wert, z. B. ``"59"``.
        unit: Einheit klein hinter dem Wert, z. B. ``"%"``.
        delta: Satz zur Veränderung, z. B. „25 Prozentpunkte mehr als 2015“.
        good: ``True`` grün, ``False`` rot, ``None`` neutral.
        rising: Pfeil nach oben oder unten. Die Aussage hängt so nie
            allein an der Farbe.
    """

    label: str
    value: str
    unit: str = ""
    delta: str = ""
    good: bool | None = None
    rising: bool | None = None


def inject_css() -> None:
    """Bindet das Stylesheet einmal pro Seitenaufruf ein."""
    st.html(_CSS)


def german_date(moment: datetime, weekday: bool = True) -> str:
    """``Mittwoch, 9. Dezember 2026`` (ohne Abhängigkeit vom System-Locale)."""
    text = f"{moment.day}. {MONTHS[moment.month - 1]} {moment.year}"
    return f"{WEEKDAYS[moment.weekday()]}, {text}" if weekday else text


def local(moment: datetime) -> datetime:
    """Zeitpunkt in deutscher Ortszeit."""
    return moment.astimezone(ZoneInfo(config.LOCAL_TIMEZONE))


def masthead(updated: datetime | None, source: str,
             compact: bool = False) -> None:
    """Zeitungskopf mit Datumszeile, Titel und Unterzeile.

    Args:
        updated: Letzte Aktualisierung (UTC) oder ``None``.
        source: Kurze Beschreibung der Datenquelle.
        compact: Kleiner Kopf für die Unterseiten.
    """
    now = local(datetime.now(ZoneInfo("UTC")))
    edition = (f"Stand {local(updated):%H:%M} Uhr" if updated
               else escape(source))
    st.html(
        f'<header class="sl-mast{" compact" if compact else ""}"><div>'
        '<div class="sl-brand">Energie<em>wende</em>'
        '<span class="sl-badge">ANALYZER</span></div>'
        '<div class="sl-tagline">Woher unser Strom kommt, was er kostet '
        "und wann er am günstigsten ist. Aus den offiziellen Marktdaten, "
        "stündlich aktualisiert.</div></div>"
        '<div class="sl-dateline">'
        f"<span>{german_date(now)}</span><span>{edition}</span>"
        "<span>Daten: Bundesnetzagentur | SMARD.de</span></div></header>")


def live_band(when: str, cells: list[tuple[str, str, str]]) -> None:
    """Schwarzes Band mit den Werten der letzten Stunde.

    Args:
        when: Zeitangabe, z. B. „heute, 11–12 Uhr“.
        cells: Bis zu drei Einträge ``(Beschriftung, Wert-HTML, Zusatz)``.
            Der Wert darf ``<small>`` für die Einheit enthalten.
    """
    parts = [
        f'<div><div class="sl-k"><span class="sl-pulse"></span>Zuletzt '
        f'gemessen</div><div class="sl-when">{escape(when)}</div></div>'
    ]
    parts += [
        f'<div><div class="sl-k">{escape(label)}</div>'
        f'<div class="sl-v">{value}</div><div class="sl-s">{extra}</div>'
        "</div>"
        for label, value, extra in cells
    ]
    st.html(f'<div class="sl-live">{"".join(parts)}</div>')


def section(number: int, title: str, text: str = "") -> None:
    """Nummerierte Abschnittsüberschrift mit dicker Linie darüber."""
    sub = f"<p>{escape(text)}</p>" if text else ""
    st.html(f'<div class="sl-sec"><div class="sl-num">{number:02d}</div>'
            f"<h2>{escape(title)}</h2>{sub}</div>")


def figures(items: list[Figure]) -> None:
    """Kennzahlen nebeneinander, durch Haarlinien getrennt."""
    cells = []
    for item in items:
        css = {True: " good", False: " bad"}.get(item.good, "")
        arrow = {True: "▲ ", False: "▼ "}.get(item.rising, "")
        unit = f" <small>{escape(item.unit)}</small>" if item.unit else ""
        delta = (f'<div class="sl-d{css}">{arrow}{escape(item.delta)}</div>'
                 if item.delta else "")
        cells.append(
            f'<div class="sl-fig"><div class="sl-k">{escape(item.label)}'
            f'</div><div class="sl-v">{escape(item.value)}{unit}</div>'
            f"{delta}</div>")
    st.html(f'<div class="sl-figs" style="--n:{len(items)}">'
            f'{"".join(cells)}</div>')


def verdict(html: str) -> None:
    """Kernaussage in großer Serifenschrift.

    Args:
        html: Text, Hervorhebungen mit ``<mark>`` (Textmarker). Eingesetzte
            Texte müssen vorher mit ``escape`` behandelt sein.
    """
    st.html(f'<div class="sl-verdict">{html}</div>')


def source_line(what: str = "", link: str = SMARD_HOME,
                link_text: str = "Daten bei SMARD ansehen",
                smard: bool = True) -> None:
    """Quellenangabe unter einem Diagramm oder einer Kennzahl.

    Args:
        what: Was genau gezeigt wird, z. B. „Day-Ahead-Preis DE/LU“.
        link: Link zur Datenbank.
        link_text: Linktext.
        smard: ``False`` für Quellen außerhalb von SMARD (ohne Lizenz-
            und Abrufhinweis der Bundesnetzagentur).
    """
    detail = f"{escape(what)} · " if what else ""
    if not smard:
        st.html(f'<div class="sl-src">Quelle: {detail}<a href="{link}" '
                f'target="_blank">{escape(link_text)} ↗</a></div>')
        return
    st.html(
        f'<div class="sl-src">Quelle: {detail}Bundesnetzagentur | '
        f'SMARD.de · <a href="{LICENSE_URL}" target="_blank">CC BY 4.0</a>'
        f" · abgerufen am {config.data_retrieved()} · "
        f'<a href="{link}" target="_blank">{escape(link_text)} ↗</a></div>')


def note(text: str, warn: bool = False, title: str = "") -> None:
    """Randnotiz mit Linie (schwarz) oder Warnung (rot)."""
    css = "sl-note warn" if warn else "sl-note"
    head = f"<b>{escape(title)}</b>" if title else ""
    st.html(f'<div class="{css}">{head}{escape(text)}</div>')


def text_columns(blocks: list[tuple[str, str]]) -> None:
    """Fließtext in Zeitungsspalten, je Block Überschrift und Absatz."""
    body = "".join(f"<h4>{escape(title)}</h4><p>{escape(text)}</p>"
                   for title, text in blocks)
    st.html(f'<div class="sl-cols">{body}</div>')


def colophon() -> None:
    """Fuß jeder Seite: Quellen, Lizenz, Projekt."""
    st.html(
        '<div class="sl-colophon"><div><h5>Quellen</h5>'
        f"<p>Stromerzeugung, Stromverbrauch und Großhandelspreise: "
        f'<a href="{SMARD_HOME}" target="_blank">Bundesnetzagentur | '
        f"SMARD.de</a>, Lizenz "
        f'<a href="{LICENSE_URL}" target="_blank">CC BY 4.0</a>, '
        f"abgerufen am {config.data_retrieved()}. Eigene Berechnungen.</p>"
        f'<p><a href="{SMARD_DOWNLOAD}" target="_blank">SMARD-Downloadcenter'
        " (Rohdaten als CSV) ↗</a></p></div>"
        "<div><h5>Methode</h5><p>Preise auf Stundenbasis, Zeitstempel in "
        "UTC, Trend mit linearer Regression. Details unter „Daten &amp; "
        "Quellen“.</p></div>"
        "<div><h5>Projekt</h5><p>EnergieWende-Analyzer · Fach "
        "Python-Erweiterung, TH Lübeck · Schriften: Fraunces, IBM Plex "
        "(SIL OFL)</p></div></div>")
