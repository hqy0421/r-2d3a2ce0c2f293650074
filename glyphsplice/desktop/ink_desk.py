"""Explore approximate visual occupancy of an instance without changing the editor."""

import tkinter as tk
from tkinter import ttk

from glyphsplice.instances.renderer import Instance
from glyphsplice.outlines.ink import band_table, compare_resolutions, occupancy
from glyphsplice.proofing.exports import csv_text
from .controls import ACCENT, INK, MUTE, PAPER, RULE, DataTable, action, choose_save, field, line, number


class InkDesk(ttk.Frame):
    RESOLUTION = {"Fast": 24, "Normal": 64, "Fine": 128}

    def __init__(self, parent, room):
        super().__init__(parent, padding=12)
        self.room = room
        self.key = tk.StringVar(self, room.studio.glyph_key.get())
        self.at = tk.StringVar(self, f"{room.weight * 100:g}")
        self.resolution = tk.StringVar(self, "Normal")
        self.info = tk.StringVar(self, "Select an instance and read its ink bands.")
        self.reading = None
        self.rows = ()
        self.comparisons = {}
        user = line(self)
        self.menu = field(user, "Glyph", self.key, 14, tuple(room.project.glyphs))
        field(user, "Weight (%)", self.at, 10, command=self.refresh)
        field(user, "Sample resolution", self.resolution, 12, tuple(self.RESOLUTION), self.refresh)
        action(user, "Read ink", self.refresh)
        action(user, "Use studio instance", self.inherit)
        ttk.Label(self, textvariable=self.info, wraplength=810).pack(anchor="w")
        self.canvas = tk.Canvas(self, background=PAPER, height=245, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, pady=7)
        self.canvas.bind("<Configure>", lambda _: self.draw())
        self.table = DataTable(self, (("Bottom", 90), ("Top", 90), ("Ink width", 115), ("Open", 100),
                                      ("Most ink runs", 115)), height=6)
        self.table.pack(fill="x")
        tools = line(self)
        action(tools, "Compare sampling", self.check_sampling)
        action(tools, "Export sampling CSV…", self.export)

    def inherit(self):
        self.key.set(self.room.studio.glyph_key.get())
        self.at.set(f"{self.room.weight*100:g}")
        self.refresh()

    def refresh(self):
        def run():
            self.menu.configure(values=tuple(self.room.project.glyphs))
            instance = Instance(self.room.project, float(self.at.get()) / 100)
            shape = instance.resolve(self.key.get())
            self.reading = occupancy(shape.contours, instance.project.units, self.RESOLUTION[self.resolution.get()])
            self.rows = band_table(self.reading, 18)
            self.table.update_rows((i, tuple(number(r[k], 1) for k in ("from", "to", "average_ink", "average_open")) +
                                    (r["max_runs"],), False) for i, r in enumerate(reversed(self.rows)))
            self.info.set(f"{shape.key} · {instance.weight:.0%} · {self.reading.density:.1%} ink in the outline bounds · "
                          f"approximately {self.reading.area:.1f} square units · sampled every {self.reading.height_step:.2f} units")
            self.draw()
            self.room.say("Ink and internal gaps use the same fill rule as the proof.")

        self.room.run(run)

    def draw(self):
        canvas = self.canvas
        canvas.delete("all")
        if not self.rows:
            canvas.create_text(20, 18, text="No drawable bands.", fill=MUTE, anchor="nw")
            return
        width, height = canvas.winfo_width() - 100, canvas.winfo_height() - 45
        overall = max(r["average_ink"] + r["average_open"] for r in self.rows)
        x = 68
        step = max(1, height / len(self.rows))
        for index, band in enumerate(reversed(self.rows)):
            y = 16 + index * step
            ink = width * band["average_ink"] / overall
            canvas.create_rectangle(x, y, x + width, y + max(1, step - 1), fill=RULE, outline="")
            canvas.create_rectangle(x, y, x + ink, y + max(1, step - 1), fill=ACCENT, outline="")
            if step >= 11 or index in (0, len(self.rows)-1):
                canvas.create_text(x - 5, y + 1, anchor="ne", text=number(band["to"], 1), fill=INK)
        canvas.create_text(x, 16 + height + 6, text="Filled width / open width across the outline", fill=MUTE,
                           anchor="nw")

    def export(self):
        if self.rows:
            self.room.run(lambda: choose_save(self, "ink-bands.csv", csv_text(tuple(self.rows[0]), self.rows), ".csv"))

    def check_sampling(self):
        def run():
            instance = Instance(self.room.project, float(self.at.get()) / 100)
            shape = instance.resolve(self.key.get())
            levels = compare_resolutions(shape.contours, instance.project.units, self.RESOLUTION.values())
            prior = self.comparisons.get(shape.key)
            if prior is not None and prior.winfo_exists():
                prior.destroy()
            box = tk.Toplevel(self)
            self.comparisons[shape.key] = box
            box.title(f"{shape.key} at {instance.weight:.0%} · Sampling comparison")
            box.geometry("700x300")
            ttk.Label(box, text="Increasing detail can change the estimated ink area.", padding=10).pack(anchor="w")
            table = DataTable(box, (("Requested", 70), ("Actual", 65), ("Step", 65), ("Area", 100),
                                    ("Density", 70), ("Area shift", 95), ("Shift %", 80)), height=5)
            table.pack(fill="both", expand=True, padx=10)
            table.update_rows((r["requested"], (r["requested"], r["actual"], number(r["step"], 3),
                                                number(r["area"], 3), f"{r['density']:.2%}",
                                                number(r["delta"], 3), number(r["delta_percent"], 3)),
                               False) for r in levels)
            action(line(box), "Export comparison CSV…",
                   lambda: self.room.run(lambda: choose_save(box, "ink-resolution.csv",
                                       csv_text(tuple(levels[0]), levels), ".csv")))

        self.room.run(run)
