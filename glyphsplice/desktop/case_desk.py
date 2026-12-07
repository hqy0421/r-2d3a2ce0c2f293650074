"""Collect press observations and reopen a local sidecar."""

from dataclasses import replace
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from glyphsplice.design import review_case
from glyphsplice.design.fields import text
from glyphsplice.inspection.report import review_summary
from glyphsplice.proofing.specimens import typeset
from .controls import DataTable, action, choose_save, field, line, scroll_text


class CaseDesk(ttk.Frame):
    def __init__(self, parent, room):
        super().__init__(parent, padding=12)
        self.room = room
        self.caption = tk.StringVar(self)
        self.file_note = tk.StringVar(self, "Untitled press case")
        self.glyph = tk.StringVar(self)
        self.at = tk.StringVar(self, f"{room.weight * 100:g}")
        self.category = tk.StringVar(self, review_case.KINDS[0])
        self.stage = tk.StringVar(self, "Checked")
        self.reviewer = tk.StringVar(self)
        self.query = tk.StringVar(self)
        self.filter = tk.StringVar(self, "All")
        self.contents = tk.StringVar(self)
        self.identity = tk.StringVar(self)
        self._build()
        self.load(room.case)

    def _build(self):
        bar = line(self)
        field(bar, "Case heading", self.caption, 32)
        action(bar, "Open case…", self.open)
        action(bar, "Save case…", self.save)
        action(bar, "Export handoff…", self.export)
        ttk.Label(self, textvariable=self.file_note).pack(anchor="w")
        draft = ttk.LabelFrame(self, text="Observation", padding=8)
        draft.pack(fill="x", pady=5)
        controls = line(draft)
        self.glyphs = field(controls, "Glyph (optional)", self.glyph, 16, ("", *self.room.project.glyphs))
        field(controls, "Weight (%)", self.at, 10)
        field(controls, "Category", self.category, 13, review_case.KINDS)
        action(controls, "Use current glyph and weight", self.inherit)
        frame, self.new_note = scroll_text(draft, 3)
        frame.pack(fill="x")
        action(line(draft), "Record observation", self.add)
        find = line(self)
        field(find, "Find", self.query, 22, command=self.refresh)
        field(find, "Status", self.filter, 12, ("All", *review_case.STATES), self.refresh)
        action(find, "Find observations", self.refresh)
        self.notes = DataTable(self, (("ID", 78), ("Status", 83), ("Glyph", 95), ("Weight", 67),
                                      ("Category", 98), ("Reviewer", 108)), height=6, selected=self.describe)
        self.notes.pack(fill="both", expand=True)
        ttk.Label(self, textvariable=self.identity).pack(anchor="w", pady=(4, 0))
        ttk.Label(self, textvariable=self.contents, wraplength=800, justify="left").pack(anchor="w")
        review = line(self)
        field(review, "Reviewer", self.reviewer, 20)
        field(review, "New status", self.stage, 12, review_case.STATES)
        action(review, "Update selected observation", self.update)
        action(review, "Inspect glyph", self.goto)

    def inherit(self):
        self.glyph.set(self.room.studio.glyph_key.get())
        self.at.set(f"{100*self.room.weight:g}")

    def load(self, case):
        self.caption.set(case.caption)
        self.glyphs.configure(values=("", *self.room.project.glyphs))
        self.refresh()

    def refresh(self):
        view = review_case.find(self.room.case, self.filter.get(), self.query.get())
        self.notes.update_rows((note, (note.id, note.state, note.glyph, f"{note.weight:.0%}",
                                      note.kind, note.reviewer), note.state == "Revisit") for note in view)
        title = self.room.path.name if self.room.path is not None else "Unsaved press case"
        mark = " • unsaved edits" if self.room.dirty else ""
        self.file_note.set(f"{title}{mark} · {len(self.room.case.notes)} observations")
        if not view:
            self.describe(None)

    def describe(self, note):
        self.contents.set(note.remark if note else "No observation selected.")
        if note:
            line = f"Observed {note.created}"
            if note.checked:
                line += f" · reviewed {note.checked} by {note.reviewer}"
            self.identity.set(line)
        else:
            self.identity.set("")

    def add(self):
        def run():
            case = review_case.add(self.room.case, self.room.project, self.glyph.get(),
                                   float(self.at.get()) / 100, self.category.get(),
                                   self.new_note.get("1.0", "end-1c").strip())
            self.room.update_case(case)
            self.new_note.delete("1.0", "end")
            self.room.say(f"Recorded {case.notes[-1].id}.")

        self.room.run(run)

    def update(self):
        note = self.notes.current()
        if note:
            def run():
                changed = review_case.review(self.room.case, note.id, self.stage.get(), self.reviewer.get())
                self.room.update_case(changed)
                self.room.say(f"Updated {note.id}.")

            self.room.run(run)

    def goto(self):
        note = self.notes.current()
        if note and note.glyph:
            self.room.goto(note.glyph, weight=note.weight)

    def own_case(self):
        title = text(self.caption.get(), "Case heading", 85).strip()
        return replace(self.room.case, caption=title)

    def open(self):
        if self.room.pending() and not messagebox.askyesno("Press case", "Replace the current unsaved press case?",
                                                           parent=self):
            return
        selection = filedialog.askopenfilename(parent=self, filetypes=[("Press case", "*.json")])
        if selection:
            def run():
                path = Path(selection)
                case = review_case.load_case(path, self.room.project)
                self.room.install(case, path)
                self.room.say(f"Opened {path.name}.")

            self.room.run(run)

    def save(self):
        selection = filedialog.asksaveasfilename(parent=self, initialfile="press-case.json", defaultextension=".json",
                                                 filetypes=[("Press case", "*.json")])
        if selection:
            def run():
                path, case = Path(selection), self.own_case()
                review_case.save_case(path, case, self.room.project)
                self.room.install(case, path)
                self.room.say(f"Saved {path.name}.")

            self.room.run(run)

    def export(self):
        def run():
            case = self.own_case()
            sheet = typeset(self.room.project, case.proof)
            report = review_summary(self.room.project, case, sheet)
            choose_save(self, "press-handoff.html", report, ".html")

        self.room.run(run)
