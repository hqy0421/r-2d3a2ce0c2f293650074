"""Apply the shop's proof and production checks without editing the source font."""

from collections import Counter
import tkinter as tk
from tkinter import ttk

from glyphsplice.inspection import readiness
from glyphsplice.proofing.exports import csv_text, html_table, report_html
from .controls import DataTable, action, choose_save, field, line, scroll_text


class PreflightDesk(ttk.Frame):
    RULES = ("Any rule", "Required character", "Outline", "Overhang", "Print size", "Source master")

    def __init__(self, parent, room):
        super().__init__(parent, padding=12)
        self.room = room
        self.findings = ()
        self.checked = False
        settings = readiness.default_policy(room.project)
        self.minimum = tk.StringVar(self, settings["minimum_points"])
        self.limit = tk.StringVar(self, settings["maximum_overhang"])
        self.scope = tk.StringVar(self, settings["selected"])
        self.source = tk.StringVar(self, "Current specimen")
        self.state = tk.StringVar(self, "Any result")
        self.rule = tk.StringVar(self, self.RULES[0])
        self.query = tk.StringVar(self)
        self.summary = tk.StringVar(self, "Run a check to list the findings.")
        self.details = tk.StringVar(self)
        self._build()
        self.requires.insert("1.0", settings["required"])

    def _build(self):
        knobs = line(self)
        field(knobs, "Proof settings", self.source, 16, ("Current specimen", "Press case"))
        field(knobs, "Minimum size (pt)", self.minimum, 11)
        field(knobs, "Overhang (units)", self.limit, 11)
        field(knobs, "Check glyphs", self.scope, 15, ("Specimen letters", "Mapped glyphs"))
        action(knobs, "Check press readiness", self.refresh)
        ttk.Label(self, text="Required characters").pack(anchor="w")
        frame, self.requires = scroll_text(self, 2)
        frame.pack(fill="x", pady=(0, 6))
        ttk.Label(self, textvariable=self.summary, wraplength=800).pack(anchor="w")
        filters = line(self)
        field(filters, "Filter result", self.state, 12, ("Any result", "Failed", "Review"), self.fill)
        field(filters, "Filter rule", self.rule, 17, self.RULES, self.fill)
        field(filters, "Search findings", self.query, 18, command=self.fill)
        action(filters, "Filter", self.fill)
        self.table = DataTable(self, (("Result", 75), ("Rule", 112), ("Finding", 115),
                                      ("Weight", 66), ("Evidence", 290)), height=12, selected=self.select)
        self.table.pack(fill="both", expand=True)
        ttk.Label(self, textvariable=self.details, wraplength=840, justify="left").pack(fill="x", pady=7)
        buttons = line(self)
        action(buttons, "Open affected glyph", self.goto)
        action(buttons, "Export filtered CSV…", self.export_csv)
        action(buttons, "Print complete report…", self.export_html)

    def options(self):
        return readiness.policy({"required": self.requires.get("1.0", "end-1c"),
                                 "minimum_points": float(self.minimum.get()),
                                 "maximum_overhang": float(self.limit.get()), "selected": self.scope.get()})

    def refresh(self):
        def run():
            prior = self.room.case.proof if self.source.get() == "Press case" else self.room.press.read()
            options = self.options()
            self.findings = readiness.review(self.room.project, prior, options)
            stats = Counter(item.result for item in self.findings)
            self.checked = True
            self.title = f"{prior.title} · {len(prior.weights)} test weights"
            self.summary.set(f"{self.title} · {stats['Failed']} blocked · {stats['Review']} for review")
            self.fill()
            self.room.say("Readiness uses the live font and selected press settings.")

        self.room.run(run)

    def visible(self):
        return list(readiness.filter_rows(self.findings, self.state.get(), self.rule.get(), self.query.get()))

    @staticmethod
    def fields(item):
        return (item.result, item.rule, item.label,
                "—" if item.weight is None else f"{item.weight:.0%}", item.evidence)

    def fill(self):
        values = self.visible()
        self.table.update_rows((r, self.fields(r), r.result == "Failed") for r in values)
        if not values:
            self.details.set("No findings match.")

    def select(self, item):
        self.details.set(item.evidence if item else "")

    def goto(self):
        current = self.table.current()
        if current is not None and current.glyph:
            self.room.goto(current.glyph, weight=current.weight)

    def export_csv(self):
        if self.checked:
            keys = ("result", "rule", "label", "weight", "evidence", "glyph")
            self.room.run(lambda: choose_save(self, "press-readiness.csv", csv_text(keys, self.visible()), ".csv"))

    def export_html(self):
        if self.checked:
            def run():
                main = html_table(("Result", "Rule", "Finding", "Weight", "Evidence"),
                                  [self.fields(item) for item in self.findings])
                content = report_html(self.title, self.room.project.name, main)
                choose_save(self, "press-readiness.html", content, ".html")

            self.room.run(run)
