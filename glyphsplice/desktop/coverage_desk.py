"""Show which placed text and directed pairs were exercised in the live specimen."""

import tkinter as tk
from tkinter import ttk

from glyphsplice.inspection import coverage
from glyphsplice.proofing.exports import csv_text
from .controls import DataTable, action, choose_save, field, line, number, scroll_text


class CoverageDesk(ttk.Frame):
    def __init__(self, parent, room):
        super().__init__(parent, padding=12)
        self.room = room
        self.usage = None
        self.query = tk.StringVar(self)
        self.filter = tk.StringVar(self, "All")
        self.scope = tk.StringVar(self, "Observed")
        self.summary = tk.StringVar(self)
        self.detail = tk.StringVar(self)
        self.position = tk.StringVar(self)
        self._build()

    def _build(self):
        controls = line(self)
        field(controls, "Find character or glyph", self.query, 19, command=self.refilter)
        field(controls, "Characters", self.filter, 13, ("All", "Missing", "Unresolved"), self.refilter)
        action(controls, "Read current studio", self.refresh)
        ttk.Label(self, textvariable=self.summary).pack(fill="x", pady=(2, 5))
        split = ttk.Panedwindow(self, orient="vertical")
        split.pack(fill="both", expand=True)
        top = ttk.Frame(split)
        split.add(top, weight=2)
        self.characters = DataTable(top, (("Code", 85), ("Mark", 60), ("Glyph", 110), ("Uses", 65),
                                           ("Name or issue", 285)), selected=self.record)
        self.characters.pack(fill="both", expand=True)
        item = line(top)
        self.positions = field(item, "Text occurrence", self.position, 12, (), self.locate)
        action(item, "Open selected glyph in studio", self.open_glyph)
        action(item, "Export characters CSV…", self.export_chars)
        ttk.Label(top, textvariable=self.detail, justify="left", wraplength=650).pack(fill="x")
        bottom = ttk.Frame(split)
        split.add(bottom, weight=1)
        kinds = line(bottom)
        field(kinds, "Directed pairs", self.scope, 16, ("Observed", "Missing from specimen"), self.fill_pairs)
        action(kinds, "Export directed pairs CSV…", self.export_pairs)
        self.pairs = DataTable(bottom, (("Left", 90), ("Right", 90), ("Uses", 65), ("Adjustment", 90),
                                         ("Defined here", 130)), height=5)
        self.pairs.pack(fill="both", expand=True)

    def refresh(self):
        def read():
            self.usage = coverage.specimen(self.room.project, self.room.weight, self.room.project.sample_text)
            proof = self.usage["proof"]
            faults = sum(p.problem is not None for p in proof.placements)
            self.summary.set(f"{proof.weight:.0%} · {self.usage['slots']} placements · "
                             f"{self.usage['glyphs_used']} glyphs used · {faults} unresolved slots")
            self.refilter()
            self.fill_pairs()
            self.room.say("Coverage follows the actual studio specimen and its current weight.")

        self.room.run(read)

    def displayed_characters(self):
        return coverage.filters(self.usage, self.query.get(), self.filter.get())

    def refilter(self):
        if self.usage is None:
            return
        rows = self.displayed_characters()
        self.characters.update_rows((row, (row.codepoint, row.value if row.value != " " else "␠",
                                           row.glyph or "Unmapped", len(row.occur), row.problem or row.label),
                                     bool(row.problem)) for row in rows)
        if not rows:
            self.positions.configure(values=())
            self.detail.set("No characters match this filter.")

    def pair_rows(self):
        if self.scope.get() == "Observed":
            return [{"left": row.left, "right": row.right, "count": row.count,
                     "adjustment": row.adjustment, "defined": row.defined}
                    for row in self.usage["pairs"]]
        return [{"left": left, "right": right, "count": 0, "adjustment": value, "defined": True}
                for left, right, value in self.usage["unexercised"]]

    def fill_pairs(self):
        if self.usage is None:
            return
        records = self.pair_rows()
        self.pairs.update_rows((row, (row["left"], row["right"], row["count"], number(row["adjustment"]),
                                       "Yes" if row["defined"] else "Default"), False) for row in records)

    def record(self, row):
        if row is None:
            return
        positions = tuple(str(index + 1) for index in row.occur)
        self.positions.configure(values=positions)
        self.position.set(positions[0])
        self.locate()

    def locate(self):
        if self.usage is None or not self.position.get():
            return
        placed = coverage.issue_at(self.usage, int(self.position.get()) - 1)
        self.detail.set(f"Slot {placed.index + 1} · origin {placed.x:g}, {placed.y:g} · "
                        f"advance {placed.advance:g} · pair {placed.kern:g}"
                        + (f" · {placed.problem}" if placed.problem else ""))

    def open_glyph(self):
        row = self.characters.current()
        if row and row.glyph:
            self.room.goto(row.glyph)

    def export_chars(self):
        if self.usage is not None:
            keys = ("value", "codepoint", "glyph", "occur", "missing_outline", "problem")
            self.room.run(lambda: choose_save(self, "characters.csv", csv_text(keys, self.displayed_characters()), ".csv"))

    def export_pairs(self):
        if self.usage is not None:
            keys = ("left", "right", "count", "adjustment", "defined")
            self.room.run(lambda: choose_save(self, "pairs.csv", csv_text(keys, self.pair_rows()), ".csv"))
