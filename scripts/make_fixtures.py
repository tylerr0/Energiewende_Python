"""Erzeugt kleine Test-Dateien im SMARD-CSV-Format unter tests/fixtures/.

Die Werte sind **künstlich erzeugt** (plausible Größenordnungen, fester
Zufalls-Seed), das Dateiformat entspricht dem SMARD-Downloadcenter:
Semikolon, deutsches Zahlenformat, „-“ für fehlende Werte, Zeitstempel in
deutscher Ortszeit. Enthalten ist die Zeitumstellung am 27.10.2024 und der
Wechsel der Preisauflösung am 01.10.2025.

Sobald echte SMARD-Daten vorliegen, sollte zusätzlich ein echter
Ausschnitt als Fixture abgelegt werden (siehe README).

Aufruf: python scripts/make_fixtures.py

Verantwortlich: Rolle 1 (Daten)
"""

from pathlib import Path

import numpy as np
import pandas as pd

FIXTURE_DIR = Path(__file__).resolve().parent.parent / "tests" / "fixtures"
TZ = "Europe/Berlin"
FMT = "%d.%m.%Y %H:%M"
SUFFIX = " [MWh] Originalauflösungen"
PRICE_SUFFIX = " [€/MWh] Originalauflösungen"

GENERATION = [
    "Biomasse", "Wasserkraft", "Wind Offshore", "Wind Onshore",
    "Photovoltaik", "Sonstige Erneuerbare", "Kernenergie", "Braunkohle",
    "Steinkohle", "Erdgas", "Pumpspeicher", "Sonstige Konventionelle",
]
CONSUMPTION = [
    "Netzlast", "Netzlast inkl. Pumpspeicher", "Pumpspeicher",
    "Residuallast",
]
PRICE_ZONES = [
    "Deutschland/Luxemburg", "∅ Anrainer DE/LU", "Belgien", "Dänemark 1",
    "Frankreich", "Niederlande", "Österreich",
    "Deutschland/Österreich/Luxemburg",
]


def german(value: float) -> str:
    """Formatiert eine Zahl im SMARD-Format, z. B. 1.234,56."""
    text = f"{value:,.2f}"
    return text.replace(",", "X").replace(".", ",").replace("X", ".")


def time_columns(start: str, end: str, freq: str) -> pd.DataFrame:
    """Erzeugt die Spalten „Datum von“/„Datum bis“ in Ortszeit."""
    index = pd.date_range(start, end, freq=freq, tz=TZ)
    step = pd.tseries.frequencies.to_offset(freq)
    return pd.DataFrame({
        "Datum von": index.strftime(FMT),
        "Datum bis": (index + step).strftime(FMT),
        "_utc": index.tz_convert("UTC"),
    })


def write(frame: pd.DataFrame, name: str) -> None:
    """Schreibt eine Fixture-Datei mit BOM wie das SMARD-Original."""
    path = FIXTURE_DIR / name
    frame.drop(columns="_utc").to_csv(
        path, sep=";", index=False, encoding="utf-8-sig"
    )
    print(f"{path.name}: {len(frame)} Zeilen")


def make_week(rng: np.random.Generator) -> None:
    """Eine Woche Viertelstunden-Daten inklusive Zeitumstellung."""
    frame = time_columns("2024-10-21 00:00", "2024-10-27 23:45", "15min")
    local = frame["_utc"].dt.tz_convert(TZ)
    hour = local.dt.hour + local.dt.minute / 60
    sun = np.clip(np.sin((hour - 7) / 11 * np.pi), 0, None)
    sunday = (local.dt.dayofweek == 6).to_numpy()
    wind = 3000 + 1500 * np.cumsum(rng.normal(0, 0.05, len(frame)))
    wind = np.clip(wind + np.where(sunday, 4000, 0), 200, None)

    values = {
        "Biomasse": 1050 + rng.normal(0, 10, len(frame)),
        "Wasserkraft": 330 + rng.normal(0, 8, len(frame)),
        "Wind Offshore": wind * 0.25,
        "Wind Onshore": wind,
        "Photovoltaik": 5200 * sun * np.where(sunday, 1.3, 1.0),
        "Sonstige Erneuerbare": 30 + rng.normal(0, 1, len(frame)),
        "Kernenergie": np.full(len(frame), np.nan),  # seit 2023 „-“
        "Braunkohle": 2800 - 0.3 * wind,
        "Steinkohle": 900 - 0.1 * wind,
        "Erdgas": 1600 - 1000 * sun,
        "Pumpspeicher": 150 + 200 * (1 - sun),
        "Sonstige Konventionelle": 300 + rng.normal(0, 5, len(frame)),
    }
    generation = frame.copy()
    for name in GENERATION:
        series = pd.Series(np.clip(values[name], 0, None))
        generation[name + SUFFIX] = [
            "-" if np.isnan(v) else german(v) for v in series
        ]
    write(generation,
          "Realisierte_Erzeugung_202410210000_202410272359_Viertelstunde.csv")

    load = 14500 + 2500 * np.sin((hour - 6) / 24 * 2 * np.pi)
    load = load - np.where(sunday, 2500, 0)
    renewable = sum(values[n] for n in GENERATION[:6])
    consumption = frame.copy()
    consumption["Netzlast" + SUFFIX] = [german(v) for v in load]
    consumption["Netzlast inkl. Pumpspeicher" + SUFFIX] = [
        german(v + 200) for v in load
    ]
    consumption["Pumpspeicher" + SUFFIX] = [german(200.0)] * len(frame)
    consumption["Residuallast" + SUFFIX] = [
        german(v) for v in load - renewable
    ]
    write(consumption,
          "Realisierter_Stromverbrauch_202410210000_202410272359_"
          "Viertelstunde.csv")

    hourly = time_columns("2024-10-21 00:00", "2024-10-27 23:00", "1h")
    h_local = hourly["_utc"].dt.tz_convert(TZ)
    h_hour = h_local.dt.hour.to_numpy()
    h_sunday = (h_local.dt.dayofweek == 6).to_numpy()
    base = 95 + 30 * np.sin((h_hour - 12) / 24 * 2 * np.pi)
    price = base - np.where(h_sunday & (h_hour >= 10) & (h_hour <= 16),
                            120, 0) + rng.normal(0, 5, len(hourly))
    prices = hourly.copy()
    for zone in PRICE_ZONES:
        if zone == "Deutschland/Luxemburg":
            prices[zone + PRICE_SUFFIX] = [german(v) for v in price]
        elif zone == "Deutschland/Österreich/Luxemburg":
            prices[zone + PRICE_SUFFIX] = ["-"] * len(hourly)
        else:
            prices[zone + PRICE_SUFFIX] = [german(v + 3) for v in price]
    write(prices, "Gro_handelspreise_202410210000_202410272359_Stunde.csv")


def make_price_switch(rng: np.random.Generator) -> None:
    """Preise um den 01.10.2025: erst stündlich, dann viertelstündlich."""
    frame = time_columns("2025-09-30 00:00", "2025-10-01 23:45", "15min")
    local = frame["_utc"].dt.tz_convert(TZ)
    before = (local < pd.Timestamp("2025-10-01", tz=TZ)).to_numpy()
    full_hour = (local.dt.minute == 0).to_numpy()
    price = 80 + rng.normal(0, 10, len(frame))
    # Vor dem Wechsel gibt es nur einen Preis je Stunde
    column = [
        "-" if is_before and not is_full else german(value)
        for value, is_before, is_full in zip(price, before, full_hour)
    ]
    frame["Deutschland/Luxemburg" + PRICE_SUFFIX] = column
    write(frame,
          "Gro_handelspreise_202509300000_202510012359_Viertelstunde.csv")


def make_broken_files() -> None:
    """Dateien für die Fehlerfall-Tests."""
    (FIXTURE_DIR / "leer.csv").write_text("", encoding="utf-8")
    (FIXTURE_DIR / "falsches_trennzeichen.csv").write_text(
        "Datum von,Datum bis,Photovoltaik [MWh] Originalauflösungen\n"
        "01.01.2024 00:00,01.01.2024 00:15,0\n",
        encoding="utf-8",
    )
    (FIXTURE_DIR / "Realisierte_Erzeugung_falsches_datum.csv").write_text(
        "Datum von;Datum bis;Photovoltaik [MWh] Originalauflösungen\n"
        "2024-01-01 00:00;2024-01-01 00:15;0\n",
        encoding="utf-8",
    )
    (FIXTURE_DIR / "wetterdaten.csv").write_text(
        "Datum;Temperatur\n01.01.2024;3,5\n", encoding="utf-8"
    )


def main() -> None:
    """Erzeugt alle Fixtures."""
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed=2024)
    make_week(rng)
    make_price_switch(rng)
    make_broken_files()


if __name__ == "__main__":
    main()
