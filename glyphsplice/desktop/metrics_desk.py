"""View outline dimensions across the current weight axis."""

import tkinter as tk
from tkinter import ttk

from glyphsplice.instances import survey
from glyphsplice.instances.renderer import Instance, Unavailable
from glyphsplice.proofing.exports import csv_text
from .controls import DataTable, PAPER, action, choose_save, field, line, number
from .drawing import metric_chart, metric_shape


class MetricsDesk(ttk.Frame):
    STEPS = {"Ends and midpoint": (0, .5, 1), "Quarter points": (0, .25, .5, .75, 1),
             "Every tenth": tuple(n / 10 for n in range(11))}

    def __init__(self, parent, room):
        super().__init__(parent, padding=12)
        self.room = room
        self.readings = ()
        self.active = None
        self.key = tk.StringVar(self, room.studio.glyph_key.get())
        self.mode = tk.StringVar(self, "Quarter points")
        self.anchors = tk.BooleanVar(self, True)
        self.info = tk.StringVar(self)
        self._build()

    def _build(self):
        bar = line(self)
        self.glyph_menu = field(bar, "Glyph", self.key, 15, tuple(self.room.project.glyphs), self.refresh)
        field(bar, "Sample weights", self.mode, 19, tuple(self.STEPS), self.refresh)
        action(bar, "Measure", self.refresh)
        action(bar, "Use studio glyph", self.inherit)
        action(bar, "Inspect row in studio", self.inspect)
        action(bar, "Export metric readings CSV…", self.export)
        pane = ttk.Panedwindow(self, orient="horizontal")
        pane.pack(fill="both", expand=True, pady=(4, 6))
        left, right = ttk.Frame(pane), ttk.Frame(pane, padding=(9, 0, 0, 0))
        pane.add(left, weight=2)
        pane.add(right, weight=3)
        self.display = tk.Canvas(left, background=PAPER, height=265, width=330, highlightthickness=0)
        self.display.pack(fill="both", expand=True)
        self.display.bind("<Configure>", lambda _: self.draw_glyph())
        ttk.Checkbutton(left, text="Show anchors", variable=self.anchors, command=self.draw_glyph).pack(anchor="w")
        ttk.Label(right, text="Advance (green), left (brown), right (violet)").pack(anchor="w")
        self.graph = tk.Canvas(right, background=PAPER, height=165, width=415, highlightthickness=0)
        self.graph.pack(fill="x")
        self.graph.bind("<Configure>", lambda _: self.draw_chart())
        self.table = DataTable(right, (("Weight", 65), ("Advance", 67), ("Left", 60), ("Right", 60),
                                       ("Contour size", 112), ("Resolved", 82)), height=8, selected=self.select)
        self.table.pack(fill="both", expand=True, pady=(8, 0))
        ttk.Label(self, textvariable=self.info, wraplength=850).pack(fill="x")

    def inherit(self):
        self.key.set(self.room.studio.glyph_key.get())
        self.refresh()

    def refresh(self):
        def run():
            self.glyph_menu.configure(values=tuple(self.room.project.glyphs))
            key = self.key.get()
            self.readings = survey.survey(self.room.project, key, self.STEPS[self.mode.get()])
            self.table.update_rows((r, (f"{r.weight:.0%}", number(r.advance), number(r.left), number(r.right),
                                        self.dimensions(r), "No" if r.issue else "Yes"), bool(r.issue))
                                   for r in self.readings)
            self.draw_chart()
            self.room.say(f"Measured {key} at {len(self.readings)} weights.")

        self.room.run(run)

    @staticmethod
    def dimensions(row):
        return "—" if row.bounds is None else f"{row.bounds.width:.1f} × {row.bounds.height:.1f}"

    def draw_chart(self):
        metric_chart(self.graph, self.readings, self.room.project.units)

    def select(self, row):
        self.active = row
        if row is not None:
            self.info.set(row.issue or f"{self.key.get()} · {row.contours} contours · "
                          f"approximate perimeter {row.perimeter:.2f} units")
            self.draw_glyph()

    def draw_glyph(self):
        if self.active is None:
            return
        instance = Instance(self.room.project, self.active.weight)
        try:
            outline = instance.resolve(self.key.get())
        except Unavailable:
            outline = None
        metric_shape(self.display, instance.project.units, self.active, outline, self.anchors.get())

    def export(self):
        def run():
            records = [{"weight": r.weight, "advance": r.advance, "left": r.left, "right": r.right,
                        "width": r.bounds.width if r.bounds else None, "height": r.bounds.height if r.bounds else None,
                        "perimeter": r.perimeter, "contours": r.contours, "issue": r.issue}
                       for r in self.readings]
            if records:
                choose_save(self, f"glyph-{self.key.get()}-metrics.csv", csv_text(tuple(records[0]), records), ".csv")

        self.room.run(run)

    def inspect(self):
        row = self.table.current()
        if row is None:
            self.room.say("Select a measured position first.")
            return
        self.room.goto(self.key.get(), weight=row.weight)
        if row.issue:
            self.room.say(f"The studio is at the unresolved weight: {row.issue}")
