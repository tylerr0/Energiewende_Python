"""Tabellenanzeige in der GUI mit sortierbaren Spalten.

Ein Klick auf einen Spaltenkopf sortiert die Tabelle. Der Sortierschlüssel
ist ein **Lambda**, das leere Werte immer ans Ende stellt.

Verantwortlich: Rolle 3 (GUI & Visualisierung)
"""

import math
from tkinter import ttk

import customtkinter as ctk
import pandas as pd

from energiewende.analysis.statistics import german_number, sort_key


def format_cell(value: object) -> str:
    """Formatiert einen Zellwert für die Anzeige (deutsche Zahlen)."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "–"
    if isinstance(value, bool):
        return "ja" if value else "nein"
    if isinstance(value, int):
        return german_number(value, 0)
    if isinstance(value, float):
        return german_number(value, 2 if abs(value) < 100 else 1)
    return str(value)


class TableView(ctk.CTkFrame):
    """Zeigt einen DataFrame in einem ``ttk.Treeview`` an."""

    def __init__(self, master, **kwargs) -> None:
        super().__init__(master, **kwargs)
        self.table = pd.DataFrame()
        self._descending: dict[str, bool] = {}
        style = ttk.Style(self)
        style.configure("Treeview", rowheight=24)
        self.tree = ttk.Treeview(self, show="headings")
        y_scroll = ttk.Scrollbar(self, orient="vertical",
                                 command=self.tree.yview)
        x_scroll = ttk.Scrollbar(self, orient="horizontal",
                                 command=self.tree.xview)
        self.tree.configure(yscrollcommand=y_scroll.set,
                            xscrollcommand=x_scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        y_scroll.grid(row=0, column=1, sticky="ns")
        x_scroll.grid(row=1, column=0, sticky="ew")
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

    def show(self, table: pd.DataFrame) -> None:
        """Zeigt eine neue Tabelle an; der Index wird zur ersten Spalte."""
        self.table = table.reset_index()
        columns = [str(column) for column in self.table.columns]
        self.tree.configure(columns=columns)
        for column in columns:
            self.tree.heading(
                column, text=column,
                command=lambda c=column: self.sort_by(c),
            )
            self.tree.column(column, width=max(90, len(column) * 8),
                             anchor="e", stretch=True)
        self.tree.column(columns[0], anchor="w", width=240)
        self._fill(self.table.itertuples(index=False))

    def _fill(self, rows) -> None:
        """Schreibt Zeilen in den Treeview (alte Zeilen werden entfernt)."""
        self.tree.delete(*self.tree.get_children())
        for row in rows:
            self.tree.insert("", "end",
                             values=[format_cell(value) for value in row])

    def sort_by(self, column: str) -> None:
        """Sortiert nach einer Spalte; jeder weitere Klick dreht um."""
        descending = self._descending.get(column, False)
        position = [str(c) for c in self.table.columns].index(column)
        rows = list(self.table.itertuples(index=False))
        filled = sorted(
            (row for row in rows if not pd.isna(row[position])),
            key=lambda row: sort_key(row[position]),
            reverse=descending,
        )
        empty = [row for row in rows if pd.isna(row[position])]
        rows = filled + empty
        self._fill(rows)
        self._descending[column] = not descending
