"""Entry point for press tools attached to the real desktop editor."""

import tkinter as tk
from tkinter import messagebox, ttk

from dataclasses import replace

from glyphsplice.design import review_case
from glyphsplice.proofing.specimens import defaults
from .attachments import LinkDesk
from .case_desk import CaseDesk
from .coverage_desk import CoverageDesk
from .ink_desk import InkDesk
from .metrics_desk import MetricsDesk
from .preflight import PreflightDesk
from .press import PressView


class Workroom:
    def __init__(self, studio):
        self.studio = studio
        self.project = studio.project
        self.path = None
        self.dirty = False
        self.window = tk.Toplevel(studio.root)
        self.window.title("GlyphSplice press room")
        self.window.geometry("960x715")
        self.window.minsize(740, 575)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.case = review_case.new(self.project, defaults(self.project, self.weight))
        bar = ttk.Frame(self.window, padding=(12, 8))
        bar.pack(fill="x")
        ttk.Label(bar, text="Press room", style="Title.TLabel").pack(side="left")
        ttk.Label(bar, text=self.project.name).pack(side="right")
        self.status = tk.StringVar(self.window)
        self.tabs = ttk.Notebook(self.window)
        self.tabs.pack(fill="both", expand=True, padx=9, pady=3)
        self.press = PressView(self.tabs, self)
        self.metrics = MetricsDesk(self.tabs, self)
        self.coverage = CoverageDesk(self.tabs, self)
        self.links = LinkDesk(self.tabs, self)
        self.preflight = PreflightDesk(self.tabs, self)
        self.ink = InkDesk(self.tabs, self)
        self.cases = CaseDesk(self.tabs, self)
        for tab, caption in ((self.press, "Specimen sheet"), (self.metrics, "Outline metrics"),
                             (self.coverage, "Characters and pairs"), (self.links, "Component paths"),
                             (self.ink, "Ink bands"),
                             (self.preflight, "Readiness"),
                             (self.cases, "Press case")):
            self.tabs.add(tab, text=caption)
        self.tabs.bind("<<NotebookTabChanged>>", self.enter)
        ttk.Label(self.window, textvariable=self.status, padding=8, wraplength=810).pack(fill="x")

    @property
    def weight(self):
        return self.studio.weight.get()

    def enter(self, _=None):
        selected = self.tabs.nametowidget(self.tabs.select())
        if selected in (self.press, self.metrics, self.coverage, self.links, self.ink):
            selected.refresh()
        elif selected is self.cases:
            self.cases.refresh()

    def say(self, note):
        self.status.set(note)

    def run(self, effect):
        try:
            if self.studio.project is not self.project:
                raise ValueError("The studio switched fonts. Reopen the press room from the current project.")
            return effect()
        except (OSError, ValueError) as problem:
            self.say(str(problem))
            return None

    def goto(self, key, master=None, weight=None):
        if key not in self.project.glyphs:
            self.say(f"The current font does not have {key}.")
            return
        if self.studio.project is not self.project:
            self.say("Reopen the press room for the current font.")
            return
        self.studio.glyph_key.set(key)
        if master is not None:
            self.studio.master_key.set(master)
        if weight is not None:
            self.studio.set_weight(weight)
        self.studio.select_glyph()
        self.studio.root.lift()

    def update_case(self, case):
        self.case = case
        self.dirty = True
        self.cases.refresh()

    def use_settings(self, settings):
        self.update_case(replace(self.case, proof=settings))
        self.tabs.select(self.cases)
        self.say("This press case will now use the composed page settings.")

    def install(self, case, path):
        self.case, self.path, self.dirty = case, path, False
        self.press.load(case.proof)
        self.cases.load(case)

    def pending(self):
        return self.dirty or self.cases.caption.get().strip() != self.case.caption

    def close(self):
        if self.pending() and not messagebox.askyesno("Press room", "Close without saving the press case?",
                                                      parent=self.window):
            return
        self.window.destroy()


def open_room(studio):
    prior = getattr(studio, "press_room", None)
    if prior is not None and prior.window.winfo_exists():
        return prior.window.lift()
    studio.press_room = Workroom(studio)
