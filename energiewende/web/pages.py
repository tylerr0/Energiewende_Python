"""Seiten der Web-Oberfläche: „Jetzt“ plus eine Seite je Forschungsfrage.

Jede Seite folgt demselben Aufbau wie eine Zeitungsseite: nummerierte
Abschnitte, die wichtigste Zahl oder Aussage zuerst, dann das Diagramm,
darunter immer die Quellenzeile mit Link zur Datenbank.

Verantwortlich: Rolle 3 (GUI & Visualisierung)
"""

import tempfile
from html import escape
from pathlib import Path

import pandas as pd
import streamlit as st

from energiewende import config
from energiewende.analysis import live
from energiewende.analysis.correlation import (
    describe_correlation,
    price_vs_renewables,
)
from energiewende.analysis.export import export_table
from energiewende.analysis.forecast import yearly_share
from energiewende.analysis.statistics import (
    daily_profile,
    german_number,
    group_generation,
    negative_price_stats,
    renewable_share,
    season_profiles,
    summary_table,
)
from energiewende.data.exceptions import AnalyzerError
from energiewende.data.filters import resample
from energiewende.data.models import AnalysisResult
from energiewende.web import charts
from energiewende.web.components import (
    SMARD_DOWNLOAD,
    SMARD_HOME,
    Figure,
    colophon,
    figures,
    live_band,
    local,
    note,
    section,
    source_line,
    text_columns,
    verdict,
)
from energiewende.web.state import (
    Context,
    PartialYear,
    current,
    forecast_result,
    partial_year,
    period_data,
    yearly_overview,
)

GREEN = "#008a17"
RED = "#b42324"
RESOLUTIONS = {"Tag": "1D", "Woche": "1W", "Monat": "1MS", "Jahr": "1YS"}
PROFILE_MEASURES = {
    "Ökostrom-Anteil": ("renewable_share", "%"),
    "Sonnenstrom": ("solar", "MWh"),
    "Windstrom (an Land)": ("wind_onshore", "MWh"),
    "Börsenstrompreis": ("price_de_lu", "€/MWh"),
    "Stromverbrauch": ("load", "MWh"),
}
BEST_WINDOW_HOURS = 3
EEG_URL = "https://www.gesetze-im-internet.de/eeg_2014/__1.html"


def _chart(figure) -> None:
    """Zeigt ein Diagramm in voller Breite mit dem eigenen Layout.

    ``theme=None`` verhindert, dass Streamlit Farben und Schriften des
    Diagramms überschreibt.
    """
    st.plotly_chart(figure, use_container_width=True, theme=None,
                    config={"displaylogo": False})


def _period_text(ctx: Context) -> str:
    return f"{ctx.start:%d.%m.%Y} bis {ctx.end:%d.%m.%Y}"


def _ct(price_mwh: float, decimals: int = 1) -> str:
    """€/MWh in Cent pro Kilowattstunde (verständlicher für Laien)."""
    return german_number(price_mwh / 10, decimals)


def _show_error(err: AnalyzerError) -> None:
    note(str(err), warn=True, title="Nicht verfügbar")


def _hour_text(moment: pd.Timestamp, hours: int = 1) -> str:
    """„heute, 11–12 Uhr“, „morgen, 3–6 Uhr“ oder „07.12., 11–12 Uhr“."""
    start = local(moment)
    end = local(moment + pd.Timedelta(hours=hours))
    today = local(pd.Timestamp.now(tz="UTC")).date()
    names = {0: "heute", 1: "morgen", -1: "gestern"}
    day = names.get((start.date() - today).days, f"{start:%d.%m.}")
    return f"{day}, {start.hour}–{end.hour or 24} Uhr"


# --------------------------------------------------------------------------
# Jetzt (Startseite)
# --------------------------------------------------------------------------
def page_now() -> None:
    """Die aktuelle Lage: letzte Stunde, Preis-Uhr, Mix, Jahreszahlen."""
    ctx = current()
    data = period_data(ctx.key, ctx.first, ctx.last)
    try:
        snap = live.snapshot(data)
    except AnalyzerError as err:
        _show_error(err)
        snap = None
    if snap is not None:
        _live(snap)
    _price_clock(data, snap)
    if snap is not None:
        _mix_now(data, snap)
    _year_figures(ctx)
    _explore()
    colophon()


def _live(snap: live.Snapshot) -> None:
    others = snap.mix.drop(snap.top_source).sort_values(ascending=False)
    second = others.index[0] if len(others) else ""
    cells = [(
        "Ökostrom-Anteil",
        f"{german_number(snap.share, 0)}<small> %</small>",
        f"{escape(snap.top_source)} {german_number(snap.top_share, 0)} % · "
        f"{escape(second)} {german_number(others.iloc[0], 0)} %"
        if second else "",
    )]
    if snap.price is not None:
        cells.append(("Börsenstrompreis",
                      f"{_ct(snap.price)}<small> ct/kWh</small>",
                      f'<span class="sl-chip">{escape(snap.level)}</span> '
                      "verglichen mit 30 Tagen"))
    if snap.load is not None:
        cells.append(("Stromverbrauch",
                      f"{german_number(snap.load, 0)}<small> GW</small>",
                      "Netzlast in Deutschland"))
    live_band(_hour_text(snap.time), cells)
    source_line("Realisierte Erzeugung und Day-Ahead-Preis, letzte "
                "vollständige Stunde")


def _price_clock(data: pd.DataFrame, snap: live.Snapshot | None) -> None:
    section(1, "Wann ist Strom heute und morgen am günstigsten?",
            "Börsenpreis je Stunde. Die Preise für morgen werden schon am "
            "Mittag davor an der Strombörse festgelegt.")
    try:
        prices = live.price_outlook(data)
        now = pd.Timestamp.now(tz="UTC")
        after = min(now, prices.index[-BEST_WINDOW_HOURS])
        best = live.cheapest_window(prices, BEST_WINDOW_HOURS, after=after)
    except AnalyzerError as err:
        _show_error(err)
        return
    upcoming = prices.loc[prices.index >= after.floor("h")]
    peak_time = upcoming.idxmax()
    verdict(
        f"Am günstigsten: <mark>{escape(_hour_text(best.start, 3))}</mark> "
        f"mit im Schnitt <b>{_ct(best.mean_price)} ct/kWh</b>. Am "
        f"teuersten wird es {escape(_hour_text(peak_time))} mit "
        f"{_ct(upcoming.max())} ct.")
    _chart(charts.price_clock(prices, best.start, best.end,
                              now=snap.time if snap else None))
    note("Mit einem dynamischen Stromtarif zahlen Sie diesen Börsenpreis "
         "plus Netzentgelte, Steuern und Abgaben (zusammen meist 20 bis "
         "30 ct/kWh). Waschmaschine, Spülmaschine oder E-Auto in den "
         "günstigen Stunden laufen zu lassen, spart dann Geld. Mit festem "
         "Tarif nützt es dem Netz, weil dann meist viel Ökostrom da ist.",
         title="Was heißt das für mich?")
    source_line("Day-Ahead-Großhandelspreis Deutschland/Luxemburg",
                link_text="Preise bei SMARD ansehen")


def _mix_now(data: pd.DataFrame, snap: live.Snapshot) -> None:
    section(2, "Woraus der Strom gerade besteht",
            f"Strommix {_hour_text(snap.time)} und in den sieben Tagen "
            "davor, Stundenwerte.")
    _chart(charts.mix_strip(snap.mix))
    week = data.loc[(data.index > snap.time - pd.Timedelta(days=7))
                    & (data.index < snap.time + pd.Timedelta(hours=1))]
    groups = group_generation(resample(week, "1h"))
    if not groups.empty:
        _chart(charts.stacked_mix(groups, 1_000, "GWh", height=340,
                                  margin={"l": 10, "r": 20, "t": 40,
                                          "b": 40}))
    source_line("Realisierte Stromerzeugung nach Energieträger",
                link_text="Erzeugung bei SMARD ansehen")


def _year_figures(ctx: Context) -> None:
    section(3, "Das Jahr in vier Zahlen",
            "Vollständige Kalenderjahre und das laufende Jahr im Vergleich "
            "zum selben Zeitraum des Vorjahres.")
    overview = yearly_overview(ctx.key, ctx.first, ctx.last, ctx.threshold)
    partial = partial_year(ctx.key, ctx.first, ctx.last, ctx.threshold)
    items = [_share_figure(overview), _negative_figure(overview, partial),
             _price_figure(overview, partial), _trend_figure(ctx)]
    figures([item for item in items if item is not None])
    source_line("Eigene Berechnung aus Erzeugung und Day-Ahead-Preisen")


def _share_figure(overview: pd.DataFrame) -> Figure | None:
    share = overview["share"].dropna() if "share" in overview else None
    if share is None or share.empty:
        return None
    change = share.iloc[-1] - share.iloc[0]
    delta = (f"{german_number(abs(change), 0)} Prozentpunkte "
             f"{'mehr' if change >= 0 else 'weniger'} als {share.index[0]}"
             if len(share) > 1 else "")
    many = len(share) > 1
    return Figure(f"Ökostrom-Anteil {share.index[-1]}",
                  german_number(share.iloc[-1], 0), "%", delta,
                  good=(change >= 0) if many else None,
                  rising=(change >= 0) if many else None)


def _comparison(values: pd.Series, partial: PartialYear | None,
                field: str) -> tuple[str, float | None, str]:
    """Jahr für die Überschrift, Vergleichswert und Vergleichstext.

    Bei einem laufenden Jahr wird mit demselben Zeitraum des Vorjahres
    verglichen, sonst mit dem ganzen Vorjahr.
    """
    year = values.index[-1]
    if partial is not None and partial.until.year == year:
        return (f"{year} bis {partial.until:%d.%m.}",
                getattr(partial, field), f"im selben Zeitraum {year - 1}")
    if len(values) > 1:
        return str(year), values.iloc[-2], str(values.index[-2])
    return str(year), None, ""


def _negative_figure(overview: pd.DataFrame,
                     partial: PartialYear | None) -> Figure | None:
    if "negative_hours" not in overview:
        return None
    hours = overview["negative_hours"].dropna()
    title, reference, versus = _comparison(hours, partial,
                                           "negative_hours")
    delta, rising = "", None
    if reference is not None:
        diff = hours.iloc[-1] - reference
        rising = diff >= 0
        delta = (f"{german_number(abs(diff), 0)} "
                 f"{'mehr' if diff >= 0 else 'weniger'} als {versus}")
    return Figure(f"Std. mit negativem Preis {title}",
                  german_number(hours.iloc[-1], 0), "", delta,
                  rising=rising)


def _price_figure(overview: pd.DataFrame,
                  partial: PartialYear | None) -> Figure | None:
    if "price" not in overview:
        return None
    prices = overview["price"].dropna()
    title, reference, versus = _comparison(prices, partial, "price")
    delta, good, rising = "", None, None
    if reference is not None:
        diff = prices.iloc[-1] - reference
        delta = (f"{_ct(abs(diff))} ct {'teurer' if diff > 0 else 'günstiger'}"
                 f" als {versus}")
        good, rising = diff <= 0, diff > 0
    return Figure(f"Ø Börsenpreis {title}", _ct(prices.iloc[-1]),
                  "ct/kWh", delta, good, rising)


def _trend_figure(ctx: Context) -> Figure:
    result = forecast_result(ctx.key, ctx.first, ctx.last, None)
    if isinstance(result, AnalysisResult):
        return Figure(f"Ökostrom {config.FORECAST_TARGET_YEAR}, wenn der "
                      "Trend anhält",
                      german_number(result.metrics["prognose"], 0), "%",
                      "lineare Fortschreibung, keine Prognose")
    return Figure(f"Ökostrom {config.FORECAST_TARGET_YEAR}", "–", "",
                  "zu wenige vollständige Jahre")


def _explore() -> None:
    section(4, "Weiterlesen")
    columns = st.columns(4)
    links = [
        ("strommix", "Woher kommt der Strom?", ":material/bolt:"),
        ("preise", "Wann ist Strom gratis?", ":material/euro:"),
        ("ausblick", "Wo stehen wir 2030?", ":material/trending_up:"),
        ("daten", "Rohdaten und Quellen", ":material/table:"),
    ]
    for column, (path, label, icon) in zip(columns, links):
        with column:
            st.page_link(_page(path), label=label,
                         icon=icon)


def _page(path: str):
    """Seite zu einem URL-Pfad (für Links zwischen den Seiten)."""
    return st.session_state["pages"][path]


# --------------------------------------------------------------------------
# Strommix und Tagesverlauf (F1, F3)
# --------------------------------------------------------------------------
def page_mix() -> None:
    """Woher kommt unser Strom? Mix, Ökostrom-Anteil und Tagesverlauf."""
    ctx = current()
    data = period_data(ctx.key, ctx.start, ctx.end)
    section(1, "Woher kommt unser Strom?",
            f"Stromerzeugung in Deutschland nach Energieträgern, "
            f"{_period_text(ctx)}.")
    left, right = st.columns([1, 2])
    days = (ctx.end - ctx.start).days
    default = "Monat" if days > 365 else ("Tag" if days > 14 else "Tag")
    with left:
        choice = st.segmented_control(
            "Auflösung", list(RESOLUTIONS), default=default,
            key="mix_resolution") or default
    coarse = resample(data, RESOLUTIONS[choice])
    groups = group_generation(coarse)
    if groups.empty:
        _show_error(AnalyzerError("Keine Erzeugungsdaten geladen."))
        return
    with right:
        shown = st.pills("Energieträger", list(groups.columns),
                         selection_mode="multi", default=list(groups.columns),
                         key="mix_sources") or list(groups.columns)
    totals = groups.sum()
    share = coarse["renewable_total"].sum() / coarse[
        "generation_total"].sum() * 100
    top = totals.idxmax()
    figures([
        Figure("Ökostrom-Anteil im Zeitraum", german_number(share, 0), "%"),
        Figure("Größte Quelle", top,
               delta=f"{german_number(totals[top] / totals.sum() * 100, 0)}"
                     " % der Erzeugung"),
        Figure("Erzeugung gesamt",
               german_number(totals.sum() / 1_000_000, 1), "TWh"),
        Figure("Davon Kohle",
               german_number(totals.get("Kohle", 0) / totals.sum() * 100, 0),
               "%"),
    ])
    unit, divisor = (("TWh", 1_000_000) if choice in ("Monat", "Jahr")
                     else ("GWh", 1_000))
    _chart(charts.stacked_mix(groups[[c for c in groups if c in shown]],
                              divisor, unit, height=440,
                              title=f"Erzeugung je {choice}, {unit}"))
    source_line("Realisierte Stromerzeugung",
                link_text="Erzeugung bei SMARD ansehen")

    section(2, "Wie grün ist der Strom?",
            "Anteil erneuerbarer Energien an der Erzeugung und Anteile der "
            "Energieträger im gewählten Zeitraum.")
    left, right = st.columns([3, 2])
    with left:
        series = coarse["renewable_share"].to_frame("Ökostrom-Anteil")
        _chart(charts.line_chart(series, "%", {"Ökostrom-Anteil": GREEN},
                                 yaxis_range=[0, 100], yaxis_title="%",
                                 height=360, title="Ökostrom-Anteil"))
    with right:
        _chart(charts.share_bars(totals / totals.sum() * 100, height=360,
                                 title="Anteile im Zeitraum"))
    source_line("Eigene Berechnung aus der realisierten Erzeugung")
    _daily(ctx, data)
    colophon()


def _daily(ctx: Context, data: pd.DataFrame) -> None:
    section(3, "Ein typischer Tag: Sommer gegen Winter",
            "Durchschnitt je Uhrzeit. Die Heatmap zeigt jede Stunde in jedem "
            "Monat: je dunkler, desto mehr.")
    measure = st.segmented_control("Was möchten Sie sehen?",
                                   list(PROFILE_MEASURES),
                                   default="Ökostrom-Anteil",
                                   key="profile_measure") or "Ökostrom-Anteil"
    column, unit = PROFILE_MEASURES[measure]
    try:
        profiles = season_profiles(data, column)
        pivot = daily_profile(data, column)
    except AnalyzerError as err:
        _show_error(err)
        return
    left, right = st.columns([2, 3])
    with left:
        _chart(charts.line_chart(
            profiles.dropna(axis=1, how="all"), unit, charts.SEASON_COLORS,
            xaxis_title="Uhrzeit", yaxis_title=unit, xaxis_dtick=6,
            height=440, title=f"{measure} je Uhrzeit"))
    with right:
        _chart(charts.heatmap(pivot, unit,
                              diverging=column == "price_de_lu",
                              title="Uhrzeit × Monat", height=440))
    source_line(f"{measure}, Durchschnitt {_period_text(ctx)}")


# --------------------------------------------------------------------------
# Preise und negative Preise (F2)
# --------------------------------------------------------------------------
def page_prices() -> None:
    """Wann ist Strom gratis? Negative Preise und ihr Zusammenhang mit EE."""
    ctx = current()
    data = period_data(ctx.key, ctx.start, ctx.end)
    section(1, "Wann ist Strom an der Börse gratis?",
            "In manchen Stunden ist der Preis negativ: Wer Strom abnimmt, "
            "bekommt Geld. Das passiert, wenn viel Wind- und Sonnenstrom auf "
            "wenig Verbrauch trifft.")
    left, _ = st.columns([1, 3])
    with left:
        st.number_input("Preisschwelle in €/MWh (0 = negative Preise)",
                        step=10.0, format="%.0f", key="threshold",
                        help="Zählt alle Stunden unter diesem Preis. "
                             "Mit Tastatur oder den Pfeilen ändern.")
    try:
        stats = negative_price_stats(data, ctx.threshold)
        corr = price_vs_renewables(data)
    except AnalyzerError as err:
        _show_error(err)
        return
    metrics = stats.metrics
    label = ("negativem Preis" if ctx.threshold == 0 else
             f"Preis unter {german_number(ctx.threshold, 0)} €/MWh")
    figures([
        Figure(f"Stunden mit {label}",
               german_number(metrics["stunden_gesamt"], 0),
               delta=_period_text(ctx)),
        Figure("Tiefster Preis", _ct(metrics["tiefster_preis"]), "ct/kWh",
               f"{german_number(metrics['tiefster_preis'])} €/MWh"),
        _low_price_share(metrics),
    ])
    _chart(charts.bars_by_year(stats.table.iloc[:, 0], "Std.", color=RED,
                               title=f"Stunden mit {label}, je Jahr",
                               height=380))
    source_line("Day-Ahead-Großhandelspreis Deutschland/Luxemburg",
                link_text="Preise bei SMARD ansehen")

    section(2, "Mehr Ökostrom, niedrigerer Preis?",
            "Jeder Punkt ist eine Stunde: links wenig, rechts viel "
            "Ökostrom.")
    pearson = corr.metrics["pearson"]
    summary = describe_correlation(pearson)
    verdict(f"<mark>{escape(summary[:1].upper() + summary[1:])}</mark>: "
            "je mehr "
            "Wind- und Sonnenstrom, desto günstiger ist der Strom meist "
            f"(r = {german_number(pearson, 2)}, "
            f"{german_number(corr.metrics['anzahl'], 0)} Stunden).")
    _chart(charts.scatter_trend(
        corr.table.iloc[:, 0], corr.table.iloc[:, 1],
        corr.metrics["steigung"], corr.metrics["achsenabschnitt"],
        ctx.threshold, height=440))
    note("Ein Zusammenhang ist noch kein Beweis für die Ursache. Auch "
         "Verbrauch, Gaspreis und Stromhandel mit den Nachbarländern "
         "bewegen den Preis.", title="Vorsicht")
    source_line("Eigene Berechnung: Pearson- und Spearman-Korrelation")
    colophon()


def _low_price_share(metrics: dict) -> Figure:
    """Ökostrom-Anteil in den billigen Stunden (falls es welche gibt)."""
    label = "Ökostrom in diesen Stunden"
    below = metrics["ee_anteil_unter_schwelle"]
    other = metrics["ee_anteil_uebrige"]
    if pd.isna(below):
        return Figure(label, "–", delta="keine solche Stunde im Zeitraum")
    return Figure(label, german_number(below, 0), "%",
                  "" if pd.isna(other) else
                  f"sonst {german_number(other, 0)} %")


# --------------------------------------------------------------------------
# Ausblick 2030 (F4)
# --------------------------------------------------------------------------
def page_outlook() -> None:
    """Wo stehen wir 2030, wenn es so weitergeht?"""
    ctx = current()
    section(1, f"Wo stehen wir {config.FORECAST_TARGET_YEAR}, wenn es so "
               "weitergeht?",
            "Die bisherige Entwicklung des Ökostrom-Anteils, mit einer "
            "Geraden in die Zukunft verlängert.")
    data = period_data(ctx.key, ctx.start, ctx.end)
    years = list(yearly_share(data).index)
    start_year = None
    if len(years) > config.MIN_YEARS_FOR_TREND:
        left, _ = st.columns([2, 3])
        with left:
            start_year = st.select_slider(
                "Trend berechnen ab Jahr", options=years[:-2],
                value=years[0])
    result = forecast_result(ctx.key, ctx.start, ctx.end, start_year)
    if not isinstance(result, AnalysisResult):
        note(result, warn=True, title="Nicht verfügbar")
        colophon()
        return
    metrics = result.metrics
    verdict(f"Bleibt das Tempo wie seit {result.table.index[0]}, kommt "
            f"Deutschland {config.FORECAST_TARGET_YEAR} auf "
            f"<mark>{german_number(metrics['prognose'], 0)} % "
            "Ökostrom</mark>. Gesetzliches Ziel sind mindestens 80 %.")
    figures([
        Figure(f"Ökostrom {config.FORECAST_TARGET_YEAR}",
               german_number(metrics["prognose"], 0), "%",
               "lineare Fortschreibung"),
        Figure("Zuwachs pro Jahr", german_number(metrics["steigung"]),
               "Pp.", "Prozentpunkte im Durchschnitt"),
        Figure("Passt die Gerade?", german_number(metrics["r2"], 2),
               "R²", f"Ø Abweichung {german_number(metrics['mae'])} Pp."),
    ])
    _chart(charts.trend_chart(result.table, height=460))
    note("Das ist keine Vorhersage. Politik, Wetter, Speicher und neue "
         "Kraftwerke können die Entwicklung stark verändern. R² nahe 1 "
         "heißt nur, dass die Gerade die Vergangenheit gut beschreibt.",
         warn=True, title="Wichtig")
    source_line("Eigene Berechnung (lineare Regression, scikit-learn) aus "
                "der realisierten Erzeugung")
    note("Mindestens 80 % Erneuerbare am Bruttostromverbrauch bis 2030 "
         "laut § 1 Abs. 2 Erneuerbare-Energien-Gesetz (EEG 2023). Das Gesetz "
         "misst am Verbrauch, diese App an der Erzeugung.", title="Ziel")
    source_line("§ 1 Abs. 2 EEG 2023, gesetze-im-internet.de", link=EEG_URL,
                link_text="Gesetzestext ansehen", smard=False)
    colophon()


# --------------------------------------------------------------------------
# Daten & Quellen
# --------------------------------------------------------------------------
TABLES = {
    "Ökostrom-Anteil je Jahr": lambda d, c: renewable_share(d),
    "Ökostrom-Anteil je Monat": lambda d, c: renewable_share(d, "1MS"),
    "Negative Preise je Jahr": lambda d, c: negative_price_stats(
        d, c.threshold),
    "Statistik je Energieträger": lambda d, c: summary_table(d),
}


def page_data() -> None:
    """Tabellen, Download, Datenquelle, Quellen und Methodik."""
    ctx = current()
    section(1, "Alle Zahlen als Tabelle",
            "Sortieren per Klick auf die Spalte, Download als Excel oder "
            f"CSV. Zeitraum {_period_text(ctx)}.")
    choice = st.segmented_control("Tabelle", list(TABLES),
                                  default=list(TABLES)[0],
                                  key="table_choice") or list(TABLES)[0]
    data = period_data(ctx.key, ctx.start, ctx.end)
    try:
        result = TABLES[choice](data, ctx)
    except AnalyzerError as err:
        _show_error(err)
    else:
        styled = result.table.style.format(precision=1, thousands=".",
                                           decimal=",", na_rep="–")
        st.dataframe(styled, use_container_width=True, height=420)
        columns = st.columns([1, 1, 3])
        for column, suffix, mime in (
            (columns[0], ".xlsx", "application/vnd.openxmlformats-"
                                  "officedocument.spreadsheetml.sheet"),
            (columns[1], ".csv", "text/csv"),
        ):
            with column:
                st.download_button(
                    "Excel-Datei" if suffix == ".xlsx" else "CSV-Datei",
                    _export_bytes(result.table, suffix),
                    file_name=choice.replace(" ", "_") + suffix, mime=mime,
                    icon=":material/download:")
        source_line("Eigene Berechnung")

    section(2, "Woher die Daten kommen",
            "Alle Werte stammen aus der Strommarktdatenbank SMARD der "
            "Bundesnetzagentur.")
    st.html(_sources_html(ctx))
    with st.expander("Eigene SMARD-CSV-Dateien verwenden"):
        uploads = st.file_uploader(
            "CSV-Dateien aus dem SMARD-Downloadcenter", type="csv",
            accept_multiple_files=True, key="uploader")
        if uploads and st.button("Diese Dateien verwenden"):
            from energiewende.web.state import save_uploads
            st.session_state["upload_paths"] = [
                str(path) for path in save_uploads(uploads)]
            st.rerun()
        if st.session_state.get("upload_paths") and st.button(
                "Wieder die Live-Daten verwenden"):
            del st.session_state["upload_paths"]
            st.rerun()

    section(3, "Wie gerechnet wird")
    text_columns([
        ("Zeit", "SMARD liefert deutsche Ortszeit. Bei der Zeitumstellung "
                 "gibt es eine Stunde doppelt oder gar nicht. Die App rechnet "
                 "deshalb intern alles in UTC um."),
        ("Preise", "Day-Ahead-Preise sind bis 30.09.2025 stündlich, danach "
                   "viertelstündlich. Preisvergleiche laufen auf Stunden: "
                   "Erzeugung wird summiert, Preise gemittelt. Bis "
                   "30.09.2018 gilt das Marktgebiet DE/AT/LU."),
        ("Ökostrom-Anteil", "Wind, Sonne, Biomasse, Wasserkraft und sonstige "
                            "Erneuerbare geteilt durch die gesamte "
                            "Erzeugung. Gemessen an der Erzeugung, nicht am "
                            "Verbrauch."),
        ("Statistik", "Zusammenhänge mit Pearson- und Spearman-Korrelation, "
                      "Trend mit linearer Regression (scikit-learn) auf "
                      "vollständige Kalenderjahre, begrenzt auf 0 bis "
                      "100 %."),
        ("Grenzen", "Eine Korrelation zeigt keinen Grund. Die "
                    "Trend-Fortschreibung ist keine Prognose. SMARD "
                    "veröffentlicht Erzeugungsdaten mit einigen Stunden "
                    "Verzögerung."),
        ("Projekt", "EnergieWende-Analyzer, Fach Python-Erweiterung an der "
                    "TH Lübeck. Rolle 1: Daten. Rolle 2: Analyse. Rolle 3: "
                    "Oberfläche."),
    ])
    colophon()


def _sources_html(ctx: Context) -> str:
    rows = [
        ("Datenbank", f'<a href="{SMARD_HOME}" target="_blank">SMARD.de '
                      "Strommarktdaten ↗</a> der Bundesnetzagentur"),
        ("Rohdaten", f'<a href="{SMARD_DOWNLOAD}" target="_blank">'
                     "SMARD-Downloadcenter ↗</a> (CSV, deutsche "
                     "Einstellungen)"),
        ("Schnittstelle", '<a href="https://github.com/bundesAPI/smard-api" '
                          'target="_blank">SMARD-JSON-API, dokumentiert von '
                          "bundesAPI ↗</a>"),
        ("Lizenz", '<a href="https://creativecommons.org/licenses/by/4.0/'
                   'deed.de" target="_blank">CC BY 4.0 ↗</a>, Nennung '
                   "„Bundesnetzagentur | SMARD.de“"),
        ("Geladen", f"{escape(ctx.source)} · {ctx.first:%d.%m.%Y} bis "
                    f"{ctx.last:%d.%m.%Y} · abgerufen am "
                    f"{config.data_retrieved()}"),
    ]
    body = "".join(f'<div class="sl-k">{key}</div><div>{value}</div>'
                   for key, value in rows)
    return ('<div style="display:grid;grid-template-columns:9rem 1fr;'
            'row-gap:.55rem;column-gap:1rem;align-items:baseline;'
            'border-top:1px solid #16150f;padding-top:.7rem">'
            f"{body}</div>"
            "<style>.sl-k{font-family:'IBM Plex Mono',monospace;"
            "font-size:.72rem;letter-spacing:.08em;text-transform:uppercase;"
            "color:#5b574d}</style>")


def _export_bytes(table: pd.DataFrame, suffix: str) -> bytes:
    """Exportiert über die Analyseschicht in eine temporäre Datei."""
    with tempfile.TemporaryDirectory() as folder:
        path = export_table(table, Path(folder) / f"export{suffix}")
        return path.read_bytes()
