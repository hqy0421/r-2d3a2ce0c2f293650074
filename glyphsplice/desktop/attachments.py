"""Trace actual component links and locate source masters."""

import tkinter as tk
from tkinter import ttk

from glyphsplice.inspection import components
from glyphsplice.proofing.exports import html_table, report_html
from .controls import DataTable, action, choose_save, field, line, point


class LinkDesk(ttk.Frame):
    def __init__(self, parent, room):
        super().__init__(parent, padding=12)
        self.room = room
        self.key = tk.StringVar(self, room.studio.glyph_key.get())
        self.master_pick = tk.StringVar(self, room.studio.master_key.get())
        self.outbound = ()
        self.parents = ()
        self.anchor_rows = ()
        self.trail = tk.StringVar(self)
        self._build()

    def _build(self):
        bar = line(self)
        self.keys = field(bar, "Glyph", self.key, 15, tuple(self.room.project.glyphs), self.refresh)
        self.labels = field(bar, "Source master", self.master_pick, 13, self.room.project.masters, self.refresh)
        action(bar, "Use editor selection", self.inherit)
        action(bar, "Refresh attachments", self.refresh)
        action(bar, "Print attachment report…", self.export)
        tables = ttk.Panedwindow(self, orient="vertical")
        tables.pack(fill="both", expand=True, pady=5)
        primary = ttk.Frame(tables)
        secondary = ttk.Frame(tables)
        notes = ttk.Frame(tables)
        tables.add(primary, weight=1)
        tables.add(secondary, weight=1)
        tables.add(notes, weight=1)
        ttk.Label(primary, text="Direct component attachments").pack(anchor="w")
        self.links = DataTable(primary, (("Component", 100), ("Source", 100), ("Owner anchor", 92),
                                         ("Source anchor", 92), ("Offset or issue", 205)), height=4)
        self.links.pack(fill="both", expand=True)
        buttons = line(primary)
        action(buttons, "Open component source in studio", self.follow_source)
        ttk.Label(secondary, text="Where this glyph is used").pack(anchor="w")
        self.owners = DataTable(secondary, (("Owner", 110), ("Part", 100), ("Levels away", 90),
                                           ("Chain", 256)), height=4, selected=self.show_path)
        self.owners.pack(fill="both", expand=True)
        buttons = line(secondary)
        action(buttons, "Open component owner in studio", self.follow_owner)
        ttk.Label(secondary, textvariable=self.trail, wraplength=700).pack(anchor="w")
        ttk.Label(notes, text="Anchor locations in the live instance").pack(anchor="w")
        self.anchors = DataTable(notes, (("Anchor", 105), ("First master", 100), ("Last master", 100),
                                         ("Current weight", 110), ("Issue", 200)), height=4)
        self.anchors.pack(fill="both", expand=True)

    def inherit(self):
        self.key.set(self.room.studio.glyph_key.get())
        self.master_pick.set(self.room.studio.master_key.get())
        self.refresh()

    @staticmethod
    def format_path(record):
        return " → ".join(f"{owner}/{part}" for owner, part, _ in record["trail"]) + " → " + record["trail"][-1][-1]

    @staticmethod
    def row_for(edge):
        return (edge.component, edge.source, edge.owner_anchor, edge.source_anchor, edge.issue or point(edge.offset))

    def refresh(self):
        def run():
            project, key, master = self.room.project, self.key.get(), self.master_pick.get()
            self.keys.configure(values=tuple(project.glyphs))
            self.labels.configure(values=project.masters)
            self.outbound = components.links(project, master, key)
            self.parents = components.owners(project, master, key)
            self.anchor_rows = components.anchor_table(project, key, self.room.weight)
            self.links.update_rows((edge, self.row_for(edge), bool(edge.issue)) for edge in self.outbound)
            self.owners.update_rows((value, (value["glyph"], value["component"], value["distance"],
                                             self.format_path(value)), False) for value in self.parents)
            self.anchors.update_rows((r, (r["anchor"], point(r["a"]), point(r["b"]),
                                          point(r["actual"]), r["status"]), bool(r["status"]))
                                     for r in self.anchor_rows)
            if not self.parents:
                self.trail.set("")
            self.room.say(f"{key} in {master} · {len(self.outbound)} direct parts · {len(self.parents)} owner links")

        self.room.run(run)

    def show_path(self, row):
        self.trail.set(self.format_path(row) if row else "")

    def follow_source(self):
        edge = self.links.current()
        if edge is not None:
            self.room.goto(edge.source, self.master_pick.get())

    def follow_owner(self):
        row = self.owners.current()
        if row is not None:
            self.room.goto(row["glyph"], self.master_pick.get())

    def export(self):
        def run():
            sections = [
                "<h2>Direct component attachments</h2>",
                html_table(("Part", "Source", "Owner point", "Source point", "Offset or issue"),
                           [self.row_for(edge) for edge in self.outbound]),
                "<h2>Used by</h2>",
                html_table(("Owner", "Component", "Chain"),
                           [(row["glyph"], row["component"], self.format_path(row)) for row in self.parents]),
                "<h2>Anchor locations</h2>",
                html_table(("Anchor", "First", "Last", "Current", "Issue"),
                           [(r["anchor"], point(r["a"]), point(r["b"]), point(r["actual"]), r["status"])
                            for r in self.anchor_rows]),
            ]
            page = report_html(f"{self.key.get()} · {self.master_pick.get()} attachments",
                               self.room.project.name, "".join(sections))
            choose_save(self, "attachment-report.html", page, ".html")

        self.room.run(run)
