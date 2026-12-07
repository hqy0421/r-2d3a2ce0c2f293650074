"""Small controls for the desktop press room."""

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk

from glyphsplice.proofing.exports import replace_text

PAPER = "#fffdf7"
INK = "#263736"
MUTE = "#5e7973"
RULE = "#c5d4cb"
MARK = "#9e453e"
ACCENT = "#087b70"


def line(parent):
    widget = ttk.Frame(parent)
    widget.pack(fill="x", pady=4)
    return widget


def field(parent, title, var, width=12, values=None, command=None):
    cell = ttk.Frame(parent)
    cell.pack(side="left", padx=(0, 11))
    ttk.Label(cell, text=title).pack(anchor="w")
    if values is None:
        editor = ttk.Entry(cell, textvariable=var, width=width)
        if command is not None:
            editor.bind("<Return>", lambda _: command())
    else:
        editor = ttk.Combobox(cell, textvariable=var, width=width, state="readonly", values=values)
        if command is not None:
            editor.bind("<<ComboboxSelected>>", lambda _: command())
    editor.pack(fill="x", pady=(2, 0))
    return editor


def action(parent, label, callback):
    control = ttk.Button(parent, text=label, command=callback)
    control.pack(side="left", padx=(0, 7), pady=(10, 0))
    return control


class DataTable(ttk.Frame):
    def __init__(self, parent, columns, height=7, selected=None):
        super().__init__(parent)
        self.tree = ttk.Treeview(self, columns=[name for name, _ in columns],
                                 show="headings", height=height, selectmode="browse")
        for name, size in columns:
            self.tree.heading(name, text=name)
            self.tree.column(name, width=size, minwidth=40, stretch=size >= 150, anchor="w")
        bar = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        across = ttk.Scrollbar(self, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=bar.set, xscrollcommand=across.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        bar.grid(row=0, column=1, sticky="ns")
        across.grid(row=1, column=0, sticky="ew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.tree.tag_configure("attention", foreground=MARK)
        self.items = {}
        if selected:
            self.tree.bind("<<TreeviewSelect>>", lambda _: selected(self.current()))

    def update_rows(self, items):
        before = self.current()
        self.tree.delete(*self.tree.get_children())
        self.items.clear()
        key = None
        for entry, values, warn in items:
            node = self.tree.insert("", "end", values=values, tags=("attention",) if warn else ())
            self.items[node] = entry
            if before is not None and entry == before:
                key = node
        if key or self.tree.get_children():
            key = key or self.tree.get_children()[0]
            self.tree.selection_set(key)
            self.tree.see(key)

    def current(self):
        nodes = self.tree.selection()
        return self.items.get(nodes[0]) if nodes else None


def number(value, places=2):
    return "—" if value is None else f"{value:.{places}f}"


def point(value):
    return "—" if value is None else f"{value[0]:.1f}, {value[1]:.1f}"


def choose_save(parent, filename, payload, extension):
    label = {".svg": "Vector sheet", ".csv": "Comma-separated table", ".html": "Print report"}
    chosen = filedialog.asksaveasfilename(parent=parent, initialfile=filename, defaultextension=extension,
                                          filetypes=[(label[extension], "*" + extension)])
    if not chosen:
        return None
    path = Path(chosen)
    replace_text(path, payload)
    return path.name


def scroll_text(parent, height=4):
    frame = ttk.Frame(parent)
    box = tk.Text(frame, height=height, wrap="word", background=PAPER, padx=6, pady=4, undo=True)
    scroll = ttk.Scrollbar(frame, orient="vertical", command=box.yview)
    box.configure(yscrollcommand=scroll.set)
    box.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")
    return frame, box
