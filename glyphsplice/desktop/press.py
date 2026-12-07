"""Configure a physical press comparison and preview the actual positioned glyphs."""

import tkinter as tk
from tkinter import ttk

from glyphsplice.proofing.exports import csv_text
from glyphsplice.proofing.press_svg import sheet_svg
from glyphsplice.proofing.specimens import FORMATS, defaults, settings, tile_readings, typeset
from .controls import DataTable, action, choose_save, field, line, number, scroll_text
from .drawing import press_page


class PressView(ttk.Frame):
    def __init__(self, parent, room):
        super().__init__(parent, padding=12)
        self.room = room
        self.sheet = None
        self.selected = None
        self.heading = tk.StringVar(self)
        self.weights = tk.StringVar(self)
        self.format = tk.StringVar(self)
        self.orientation = tk.StringVar(self)
        self.columns = tk.StringVar(self)
        self.margin = tk.StringVar(self)
        self.size = tk.StringVar(self)
        self.guides = tk.BooleanVar(self)
        self._build()
        self.load(defaults(room.project, room.weight))

    def _build(self):
        first = line(self)
        field(first, "Page heading", self.heading, 24)
        field(first, "Weights in percent", self.weights, 21, command=self.refresh)
        field(first, "Sheet", self.format, 8, tuple(FORMATS))
        field(first, "Orientation", self.orientation, 10, ("Landscape", "Portrait"))
        second = line(self)
        field(second, "Columns", self.columns, 6, ("1", "2", "3", "4"))
        field(second, "Margin (mm)", self.margin, 8, command=self.refresh)
        field(second, "Target size (pt)", self.size, 8, command=self.refresh)
        toggle = ttk.Checkbutton(second, text="Show baselines", variable=self.guides, command=self.refresh)
        toggle.pack(side="left", padx=(0, 14), pady=(11, 0))
        action(second, "Compose page", self.refresh)
        action(second, "Use studio specimen", self.inherit)
        ttk.Label(self, text="Specimen").pack(anchor="w")
        group, self.body = scroll_text(self, 3)
        group.pack(fill="x")
        work = ttk.Panedwindow(self, orient="horizontal")
        work.pack(fill="both", expand=True, pady=9)
        self.canvas = tk.Canvas(work, height=300, width=620, background="#dce8e1", highlightthickness=0)
        self.canvas.bind("<Configure>", lambda _: self.draw())
        self.canvas.bind("<Button-1>", self.choose_tile)
        work.add(self.canvas, weight=3)
        right = ttk.Frame(work, padding=(10, 0))
        work.add(right, weight=2)
        self.table = DataTable(right, (("Tile", 50), ("Weight", 65), ("Pt", 55), ("Issues", 62)),
                               height=9, selected=self.highlight)
        self.table.pack(fill="x")
        self.detail = tk.StringVar(self, "")
        ttk.Label(right, textvariable=self.detail, wraplength=310, justify="left").pack(fill="x", pady=8)
        actions = line(self)
        action(actions, "Export page SVG…", self.export)
        action(actions, "Export tile sizes CSV…", self.export_csv)
        action(actions, "Inspect weight in studio", self.go_to_studio)
        action(actions, "Use settings in case", self.stage)

    def read(self):
        raw = self.weights.get()
        try:
            weights = [float(v.strip()) / 100 for v in raw.split(",") if v.strip()]
            margin, size = float(self.margin.get()), float(self.size.get())
            columns = int(self.columns.get())
        except ValueError as error:
            raise ValueError("Use numbers for weights, margin, columns and point size.") from error
        return settings({"title": self.heading.get(), "body": self.body.get("1.0", "end-1c"),
                         "weights": weights, "size": size, "paper": self.format.get(),
                         "orientation": self.orientation.get(), "columns": columns, "margin": margin,
                         "guides": self.guides.get()})

    def load(self, value):
        for var, entry in ((self.heading, value.title), (self.weights, ", ".join(f"{w*100:g}" for w in value.weights)),
                           (self.size, value.size), (self.format, value.paper), (self.orientation, value.orientation),
                           (self.columns, value.columns), (self.margin, value.margin), (self.guides, value.guides)):
            var.set(entry)
        self.body.delete("1.0", "end")
        self.body.insert("1.0", value.body)
        self.refresh()

    def inherit(self):
        body = self.room.project.sample_text
        self.body.delete("1.0", "end")
        self.body.insert("1.0", body)
        self.refresh()

    def calculate(self):
        return typeset(self.room.project, self.read())

    def refresh(self):
        def run():
            self.sheet = self.calculate()
            self.selected = None
            self.table.update_rows((idx, (r["label"], f"{r['weight']:.0%}",
                                          number(r["actual_points"], 1), r["unavailable"]), bool(r["unavailable"]))
                                   for idx, r in enumerate(tile_readings(self.sheet)))
            self.draw()
            self.room.say(f"Composed {len(self.sheet.tiles)} live specimens on one sheet.")

        self.room.run(run)

    def draw(self):
        if self.sheet:
            press_page(self.canvas, self.sheet, self.selected)

    def choose_tile(self, _):
        tags = self.canvas.gettags("current")
        tag = next((v for v in tags if v.startswith("tile:")), None)
        if tag is None:
            return
        index = int(tag.split(":")[1])
        key = next((key for key, value in self.table.items.items() if value == index), None)
        if key:
            self.table.tree.selection_set(key)
            self.table.tree.see(key)

    def highlight(self, value):
        if value is None or self.sheet is None:
            return
        self.selected = value
        tile = self.sheet.tiles[value]
        facts = f"{len(tile.proof.placements)} placed glyphs · {tile.proof.line_count} lines"
        if tile.printed_size < tile.requested_scale * tile.proof.units / (25.4 / 72):
            facts += " · Scale reduced to fit this tile."
        if tile.errors:
            failures = ", ".join(f"U+{ord(p.char):04X}" for p in tile.proof.placements if p.problem)
            facts += f" Unresolved: {failures}."
        self.detail.set(facts)
        self.draw()

    def export(self):
        def run():
            sheet = self.calculate()
            path = choose_save(self, "press-sheet.svg", sheet_svg(sheet), ".svg")
            if path:
                self.room.say(f"Wrote {path}. Print at 100% and check the 20 mm rule.")

        self.room.run(run)

    def export_csv(self):
        def run():
            rows = tuple(tile_readings(self.calculate()))
            name = choose_save(self, "press-tile-sizes.csv", csv_text(tuple(rows[0]), rows), ".csv")
            if name:
                self.room.say(f"Wrote {name}.")

        self.room.run(run)

    def stage(self):
        self.room.run(lambda: self.room.use_settings(self.read()))

    def go_to_studio(self):
        if self.sheet is None or self.selected is None:
            self.room.say("Choose a displayed specimen tile first.")
            return
        selected = self.sheet.tiles[self.selected]
        self.room.goto(self.room.studio.glyph_key.get(), weight=selected.proof.weight)
        self.room.say(f"Studio shows the {selected.proof.weight:.0%} specimen weight.")
