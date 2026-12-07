"""Tk editor and live specimen view."""

import argparse
from dataclasses import replace
from pathlib import Path
from math import ceil
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from glyphsplice.inspection import audit
from glyphsplice.inspection.correspondence import apply_plan, find_plans
from glyphsplice.proofing import vector as export
from glyphsplice.design import project as model
from glyphsplice.outlines.curves import Contour, add, filled_strips, sub
from glyphsplice.instances.renderer import Instance
from glyphsplice.proofing.placement import layout
from .workroom import open_room

PAPER = "#fffdf7"
INK = "#243436"
TEAL = "#087b70"
GUIDE = "#ccd8d0"
ALERT = "#a04040"


class Studio:
    def __init__(self, root: tk.Tk, project: model.Project, path: Path | None):
        self.root = root
        self.project = project
        self.path = path
        self.dirty = False
        self.point = None
        self.drag = None
        self.handles = {}
        self.proof = None
        self.issues = []
        self.glyph_key = tk.StringVar(root)
        self.master_key = tk.StringVar(root)
        self.weight = tk.DoubleVar(root, 0.5)
        self.weight_label = tk.StringVar(root)
        self.status = tk.StringVar(root, " ")
        self.advance = tk.StringVar(root)
        self.anchor = tk.StringVar(root)
        self.anchor_x = tk.StringVar(root)
        self.anchor_y = tk.StringVar(root)
        self.component = tk.StringVar(root)
        self.child = tk.StringVar(root)
        self.target = tk.StringVar(root)
        self.source = tk.StringVar(root)
        self.left = tk.StringVar(root)
        self.right = tk.StringVar(root)
        self.kern = tk.StringVar(root)
        self._build()
        self._install(project, path)
        root.protocol("WM_DELETE_WINDOW", self.close)

    def _build(self):
        root = self.root
        root.geometry("1230x830")
        root.minsize(980, 740)
        style = ttk.Style(root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("TButton", padding=(9, 4))
        style.configure("Title.TLabel", font=("TkDefaultFont", 18, "bold"), foreground=INK)

        menu = tk.Menu(root)
        file = tk.Menu(menu, tearoff=False)
        file.add_command(label="Open project…", command=self.open_project)
        file.add_command(label="Open Relay Sans sample", command=self.open_sample)
        file.add_separator()
        file.add_command(label="Save project", command=self.save_project, accelerator="Ctrl+S")
        file.add_command(label="Save project as…", command=self.save_as)
        file.add_command(label="Export specimen SVG…", command=self.export_svg)
        file.add_command(label="Press room…", command=lambda: open_room(self))
        file.add_separator()
        file.add_command(label="Quit", command=self.close)
        menu.add_cascade(label="File", menu=file)
        root.configure(menu=menu)
        root.bind("<Control-s>", lambda event: self.save_project())

        header = ttk.Frame(root, padding=(14, 8))
        header.pack(fill="x")
        self.title = ttk.Label(header, style="Title.TLabel")
        self.title.pack(side="left")
        ttk.Button(header, text="Export SVG…", command=self.export_svg).pack(side="right")
        ttk.Button(header, text="Save", command=self.save_project).pack(side="right", padx=5)
        ttk.Button(header, text="Press room", command=lambda: open_room(self)).pack(side="right")
        panes = ttk.Panedwindow(root, orient="horizontal")
        panes.pack(fill="both", expand=True, padx=12)
        edit = ttk.Frame(panes, padding=5)
        proof = ttk.Frame(panes, padding=5)
        panes.add(edit, weight=1)
        panes.add(proof, weight=1)

        selector = ttk.Frame(edit)
        selector.pack(fill="x", pady=(0, 6))
        self.glyph_box = self._selector(selector, "Glyph", self.glyph_key, self.select_glyph)
        self.master_box = self._selector(selector, "Master", self.master_key, self.select_glyph)
        ttk.Button(selector, text="Set contour start", command=self.rotate_start).pack(side="right")
        ttk.Button(selector, text="Match nodes", command=self.match_nodes).pack(side="right", padx=(0, 6))
        self.outline = tk.Canvas(edit, width=470, height=320, background=PAPER,
                                 highlightthickness=1, highlightbackground=GUIDE)
        self.outline.pack(fill="both", expand=True)
        self.outline.bind("<Configure>", lambda event: self.draw_outline())
        self.outline.bind("<Button-1>", self.pick_point)
        self.outline.bind("<B1-Motion>", self.preview_drag)
        self.outline.bind("<ButtonRelease-1>", self.finish_drag)
        self.selection = ttk.Label(edit, text="Drag a node, a control handle, or an anchor")
        self.selection.pack(fill="x", pady=4)

        self.tabs = ttk.Notebook(edit)
        self.tabs.pack(fill="x")
        metrics = ttk.Frame(self.tabs, padding=6)
        anchors = ttk.Frame(self.tabs, padding=6)
        self.components_tab = ttk.Frame(self.tabs, padding=6)
        components = self.components_tab
        self.tabs.add(metrics, text="Metrics")
        self.tabs.add(anchors, text="Anchors")
        self.tabs.add(components, text="Components")
        self._field(metrics, 0, "Advance", self.advance)
        ttk.Button(metrics, text="Apply advance", command=self.apply_advance).grid(row=0, column=2, padx=6)
        self.left_box = self._field(metrics, 1, "Pair left", self.left, self.read_pair)
        self.right_box = self._field(metrics, 2, "Pair right", self.right, self.read_pair)
        self._field(metrics, 3, "Master value", self.kern)
        ttk.Button(metrics, text="Apply pair", command=self.apply_pair).grid(row=3, column=2, padx=6)
        self.anchor_box = self._field(anchors, 0, "Anchor name", self.anchor, self.read_anchor, editable=True)
        self._field(anchors, 1, "X", self.anchor_x)
        self._field(anchors, 2, "Y", self.anchor_y)
        ttk.Button(anchors, text="Apply anchor", command=self.apply_anchor).grid(row=1, column=2, padx=6)
        ttk.Button(anchors, text="Delete anchor", command=self.delete_anchor).grid(row=2, column=2, padx=6)
        self.component_box = self._field(components, 0, "Component ID", self.component,
                                         self.read_component, editable=True)
        self.child_box = self._field(components, 1, "Source glyph", self.child, lambda: None)
        self._field(components, 2, "Owner anchor", self.target)
        self._field(components, 3, "Source anchor", self.source)
        ttk.Button(components, text="Apply component", command=self.apply_component).grid(row=2, column=2, padx=6)
        ttk.Button(components, text="Delete component", command=self.delete_component).grid(row=3, column=2, padx=6)

        controls = ttk.Frame(proof)
        controls.pack(fill="x")
        ttk.Label(controls, textvariable=self.weight_label).pack(side="left")
        self.scale = ttk.Scale(controls, from_=0, to=1, variable=self.weight,
                               command=lambda value: self.refresh_proof())
        self.scale.pack(side="left", padx=8, fill="x", expand=True)
        ttk.Button(controls, text="0%", width=4, command=lambda: self.set_weight(0)).pack(side="left")
        ttk.Button(controls, text="100%", width=5, command=lambda: self.set_weight(1)).pack(side="left")

        ttk.Label(proof, text="Specimen text").pack(anchor="w", pady=(7, 2))
        self.specimen = tk.Text(proof, height=3, width=38, wrap="char", font="TkDefaultFont",
                                background=PAPER, undo=True, padx=5, pady=4)
        self.specimen.pack(fill="x")
        self.specimen.bind("<<Modified>>", self.specimen_changed)
        frame = ttk.Frame(proof)
        frame.pack(fill="both", expand=True, pady=(6, 7))
        self.run_canvas = tk.Canvas(frame, height=220, width=420, background=PAPER,
                                    highlightthickness=1, highlightbackground=GUIDE)
        self.run_canvas.grid(row=0, column=0, sticky="nsew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        for axis, row, column, sticky in (("x", 1, 0, "ew"), ("y", 0, 1, "ns")):
            scroll = ttk.Scrollbar(frame, orient="horizontal" if axis == "x" else "vertical",
                                   command=getattr(self.run_canvas, axis + "view"))
            scroll.grid(row=row, column=column, sticky=sticky)
            self.run_canvas.configure(**{axis + "scrollcommand": scroll.set})
        self.run_canvas.bind("<Button-1>", self.go_to_placement)

        ttk.Label(proof, text="Issues · double-click to locate").pack(anchor="w")
        issue_frame = ttk.Frame(proof)
        issue_frame.pack(fill="x", pady=(3, 0))
        self.issue_list = ttk.Treeview(issue_frame, columns=("glyph", "master", "issue"),
                                       show="headings", height=6, selectmode="browse")
        for key, title, width in (("glyph", "Glyph", 70), ("master", "Master", 72), ("issue", "Issue", 280)):
            self.issue_list.heading(key, text=title)
            self.issue_list.column(key, width=width, minwidth=54, stretch=key == "issue")
        issue_scroll = ttk.Scrollbar(issue_frame, command=self.issue_list.yview)
        self.issue_list.configure(yscrollcommand=issue_scroll.set)
        self.issue_list.pack(side="left", fill="x", expand=True)
        issue_scroll.pack(side="right", fill="y")
        self.issue_list.bind("<Double-1>", self.go_to_issue)
        self.issue_list.bind("<Return>", self.go_to_issue)
        ttk.Label(root, textvariable=self.status, padding=(14, 6)).pack(fill="x")

    @staticmethod
    def _selector(parent, title, variable, command):
        ttk.Label(parent, text=title).pack(side="left", padx=(0, 3))
        box = ttk.Combobox(parent, textvariable=variable, state="readonly", width=11)
        box.pack(side="left", padx=(0, 10))
        box.bind("<<ComboboxSelected>>", lambda event: command())
        return box

    @staticmethod
    def _field(parent, row, title, variable, select=None, editable=False):
        ttk.Label(parent, text=title).grid(row=row, column=0, sticky="w", padx=(0, 6), pady=2)
        if select is not None:
            widget = ttk.Combobox(parent, textvariable=variable, width=16,
                                  state="normal" if editable else "readonly")
            widget.bind("<<ComboboxSelected>>", lambda event: select())
        else:
            widget = ttk.Entry(parent, textvariable=variable, width=18)
        widget.grid(row=row, column=1, sticky="w", pady=2)
        return widget

    @property
    def draft(self):
        return self.project.glyphs[self.glyph_key.get()].masters[self.master_key.get()]

    def _install(self, project, path):
        self.project, self.path = project, path
        self.dirty = False
        keys = tuple(project.glyphs)
        for box in (self.glyph_box, self.left_box, self.right_box, self.child_box):
            box.configure(values=keys)
        self.master_box.configure(values=project.masters)
        self.glyph_key.set(keys[0])
        self.master_key.set(project.masters[0])
        pair = next(iter(project.kerning), (keys[0], keys[0]))
        self.left.set(pair[0])
        self.right.set(pair[1])
        self.specimen.delete("1.0", "end")
        self.specimen.insert("1.0", project.sample_text)
        self.specimen.edit_reset()
        self.specimen.edit_modified(False)
        self.run_canvas.xview_moveto(0)
        self.run_canvas.yview_moveto(0)
        self.select_glyph()
        self.refresh_all()
        self.status.set(f"Opened {project.name}")

    def select_glyph(self):
        self.point = self.drag = None
        self.selection.configure(text="Drag a node, a control handle, or an anchor")
        self.advance.set(f"{self.draft.advance:g}")
        self.read_pair()
        self.refresh_names()
        self.draw_outline()

    def refresh_names(self):
        self.anchor_box.configure(values=tuple(self.draft.anchors))
        self.component_box.configure(values=tuple(item.key for item in self.draft.components))
        if self.anchor.get() not in self.draft.anchors:
            self.anchor.set(next(iter(self.draft.anchors), ""))
        if self.component.get() not in self.component_box.cget("values"):
            self.component.set(self.draft.components[0].key if self.draft.components else "")
        self.read_anchor()
        self.read_component()

    def read_anchor(self):
        if self.anchor.get() in self.draft.anchors:
            x, y = self.draft.anchors[self.anchor.get()]
            self.anchor_x.set(f"{x:g}")
            self.anchor_y.set(f"{y:g}")
        else:
            self.anchor_x.set("")
            self.anchor_y.set("")

    def read_component(self):
        item = next((c for c in self.draft.components if c.key == self.component.get()), None)
        self.child.set(item.glyph if item else "")
        self.target.set(item.target if item else "")
        self.source.set(item.source if item else "")

    def read_pair(self):
        index = self.project.masters.index(self.master_key.get())
        values = self.project.kerning.get((self.left.get(), self.right.get()), (0, 0))
        self.kern.set(f"{values[index]:g}")

    def apply_advance(self):
        try:
            value = model.number(float(self.advance.get()))
            if value < 0:
                raise ValueError("Advance must be nonnegative.")
        except ValueError as error:
            self.status.set(str(error))
            return
        self.draft.advance = value
        self.changed("Updated advance")

    def apply_pair(self):
        pair = self.left.get(), self.right.get()
        if any(key not in self.project.glyphs for key in pair):
            self.status.set("Choose both glyphs for the pair.")
            return
        try:
            value = model.number(float(self.kern.get()))
        except ValueError as error:
            self.status.set(str(error))
            return
        values = list(self.project.kerning.get(pair, (0, 0)))
        values[self.project.masters.index(self.master_key.get())] = value
        self.project.kerning[pair] = tuple(values)
        self.changed(f"Updated pair {pair[0]} / {pair[1]}")

    def apply_anchor(self):
        try:
            key = model.name(self.anchor.get())
            point = model.point([float(self.anchor_x.get()), float(self.anchor_y.get())])
        except ValueError as error:
            self.status.set(str(error))
            return
        self.draft.anchors[key] = point
        self.refresh_names()
        self.changed(f"Updated anchor {key}")

    def delete_anchor(self):
        key = self.anchor.get()
        if key in self.draft.anchors:
            del self.draft.anchors[key]
            if self.point == ("anchor", key, ""):
                self.point = None
            self.refresh_names()
            self.changed(f"Deleted anchor {key}")

    def apply_component(self):
        try:
            item = model.Component(*(model.name(v.get()) for v in
                                     (self.component, self.child, self.target, self.source)))
        except ValueError as error:
            self.status.set(str(error))
            return
        items = self.draft.components
        for index, old in enumerate(items):
            if old.key == item.key:
                items[index] = item
                break
        else:
            items.append(item)
        self.refresh_names()
        self.changed(f"Updated component {item.key}")

    def delete_component(self):
        key = self.component.get()
        for index, item in enumerate(self.draft.components):
            if item.key == key:
                del self.draft.components[index]
                self.refresh_names()
                self.changed(f"Deleted component {key}")
                break

    def rotate_start(self):
        if self.point is None or self.point[0] == "anchor":
            self.status.set("Select a contour node first.")
            return
        _, i, j = self.point
        contour = self.draft.contours[i]
        if j:
            self.draft.contours[i] = Contour(contour.key, contour.nodes[j:] + contour.nodes[:j])
            self.point = ("node", i, 0)
            self.changed(f"Moved start of {contour.key}")

    def match_nodes(self):
        glyph = self.project.glyphs[self.glyph_key.get()]
        plans = find_plans(glyph, self.project.masters)
        if not plans:
            self.status.set("No correspondence fits this glyph; both masters were left unchanged.")
            return
        if plans[0].rotated_master is None:
            self.status.set(f"{glyph.key} already corresponds between the masters.")
            return
        chosen = plans[0]
        if len(plans) > 1:
            first_label, last_label = self.project.masters
            answer = messagebox.askyesnocancel(
                "Choose the endpoint to rotate",
                f"Two equivalent correspondences fit. Rotate the {first_label} master's ring "
                f"instead of the {last_label} master?\n\n"
                f"Yes = rotate {first_label} · No = rotate {last_label} · Cancel = keep both unchanged.")
            if answer is None:
                self.status.set("Correspondence found but not applied; glyph unchanged.")
                return
            chosen = next(plan for plan in plans
                          if plan.rotated_master == (first_label if answer else last_label))
        apply_plan(glyph, self.project.masters, chosen)
        self.master_key.set(chosen.rotated_master)
        self.point = None
        self.select_glyph()
        self.changed(f"Matched nodes of {glyph.key} via the {chosen.rotated_master} master")

    def changed(self, message):
        self.dirty = True
        self.refresh_all()
        self.status.set(message)

    def refresh_all(self):
        title = self.project.name + (" *" if self.dirty else "")
        self.root.title(f"{title} · GlyphSplice")
        self.title.configure(text=title)
        self.draw_outline()
        self.refresh_issues()
        self.refresh_proof()

    def refresh_issues(self):
        self.issues = audit.inspect(self.project)
        self.issue_list.delete(*self.issue_list.get_children())
        for index, issue in enumerate(self.issues):
            self.issue_list.insert("", "end", iid=str(index),
                                   values=(issue.glyph, issue.master or "Both", issue.code + " · " + issue.item))

    def go_to_issue(self, event=None):
        selected = self.issue_list.selection()
        if not selected:
            return
        issue = self.issues[int(selected[0])]
        self.glyph_key.set(issue.glyph)
        self.master_key.set(issue.master or self.project.masters[1])
        self.select_glyph()
        self.status.set(issue.detail)
        for i, contour in enumerate(self.draft.contours):
            if contour.key == issue.item:
                self.point = ("node", i, 0)
        if issue.item and any(c.key == issue.item for c in self.draft.components):
            self.component.set(issue.item)
            self.read_component()
            self.tabs.select(self.components_tab)
        self.draw_outline()

    def transform(self):
        size = self.project.units
        width, height = self.outline.winfo_width(), self.outline.winfo_height()
        scale = min(max(1, width - 38) / size, max(1, height - 24) / size)
        return 26, height * .84, scale

    def draw_outline(self):
        canvas = self.outline
        canvas.delete("all")
        self.handles.clear()
        ox, oy, scale = self.transform()

        def screen(point):
            return ox + point[0] * scale, oy - point[1] * scale

        right = canvas.winfo_width()
        for pos in (0, self.project.units * .7):
            y = screen((0, pos))[1]
            canvas.create_line(0, y, right, y, fill=GUIDE, dash=(3, 4))
        advance = screen((self.draft.advance, 0))[0]
        canvas.create_line(ox, 0, ox, canvas.winfo_height(), fill=GUIDE)
        canvas.create_line(advance, 0, advance, canvas.winfo_height(), fill=TEAL, dash=(3, 4))
        endpoint = self.project.masters.index(self.master_key.get())
        try:
            shape = Instance(self.project, endpoint).resolve(self.glyph_key.get())
            for contour in shape.contours[len(self.draft.contours):]:
                self._draw_ring(canvas, [screen(p) for p in contour.polyline()], "#94a7a0", dash=(4, 3))
        except ValueError:
            pass

        for i, contour in enumerate(self.draft.contours):
            self._draw_ring(canvas, [screen(p) for p in contour.polyline()], INK)
            for j, node in enumerate(contour.nodes):
                identity = ("node", i, j)
                x, y = screen(node.point)
                radius = 5 if j == 0 or self.point == identity else 3
                canvas.create_rectangle(x - radius, y - radius, x + radius, y + radius,
                                        fill=TEAL if j == 0 or self.point == identity else PAPER,
                                        outline=TEAL)
                self.handles[identity] = (x, y)
                if self.point is not None and self.point[1:] == (i, j):
                    for side in ("incoming", "outgoing"):
                        delta = getattr(node, side)
                        # Separate collapsed controls so either can be pulled off a straight node.
                        display = screen(add(node.point, delta))
                        if delta == (0, 0):
                            display = (x + (-12 if side == "incoming" else 12), y - 12)
                        hx, hy = display
                        canvas.create_line(x, y, hx, hy, fill="#748498")
                        canvas.create_oval(hx - 3, hy - 3, hx + 3, hy + 3, fill="#748498", outline="")
                        self.handles[(side, i, j)] = display
        for key, location in self.draft.anchors.items():
            x, y = screen(location)
            canvas.create_polygon(x, y-6, x+6, y, x, y+6, x-6, y,
                                  fill="#bd782f", outline=PAPER)
            canvas.create_text(x + 9, y - 8, anchor="w", text=key, fill=INK)
            self.handles[("anchor", key, "")] = (x, y)

    @staticmethod
    def _draw_ring(canvas, ring, color, **style):
        if ring:
            canvas.create_line(*(value for point in ring + ring[:1] for value in point),
                               fill=color, width=2, **style)

    def pick_point(self, event):
        if not self.handles:
            return
        identity, pixel = min(self.handles.items(),
                              key=lambda item: (event.x - item[1][0])**2 + (event.y - item[1][1])**2)
        if (event.x - pixel[0])**2 + (event.y - pixel[1])**2 > 11**2:
            self.point = None
            self.drag = None
            self.draw_outline()
            return
        self.point = identity
        if identity[0] == "anchor":
            self.anchor.set(identity[1])
            self.read_anchor()
            label = identity[1]
        else:
            contour = self.draft.contours[identity[1]]
            label = f"{contour.key} / {contour.nodes[identity[2]].key}"
        self.selection.configure(text=f"{identity[0].capitalize()} · {label}")
        self.drag = event.x, event.y
        self.draw_outline()

    def preview_drag(self, event):
        if self.drag is None:
            return
        self.outline.delete("drag")
        self.outline.create_oval(event.x - 5, event.y - 5, event.x + 5, event.y + 5,
                                 outline=TEAL, width=2, tags=("drag",))

    def finish_drag(self, event):
        if self.drag is None or self.point is None:
            return
        start, self.drag = self.drag, None
        self.outline.delete("drag")
        if start == (event.x, event.y):
            return
        ox, oy, scale = self.transform()
        to = (round((event.x - ox) / scale, 2), round((oy - event.y) / scale, 2))
        kind, i, j = self.point
        try:
            if kind == "anchor":
                self.draft.anchors[i] = model.point(list(to))
                self.read_anchor()
            else:
                contour = self.draft.contours[i]
                nodes = list(contour.nodes)
                field = "point" if kind == "node" else kind
                value = to if field == "point" else sub(to, nodes[j].point)
                nodes[j] = replace(nodes[j], **{field: model.point(list(value))})
                self.draft.contours[i] = Contour(contour.key, tuple(nodes))
        except ValueError as error:
            self.status.set(str(error))
            return
        self.changed(f"Moved {kind}")

    def set_weight(self, value):
        self.weight.set(value)
        self.refresh_proof()

    def specimen_changed(self, event=None):
        if not self.specimen.edit_modified():
            return
        self.specimen.edit_modified(False)
        text = self.specimen.get("1.0", "end-1c")
        if text != self.project.sample_text:
            self.project.sample_text = text
            self.dirty = True
            self.root.title(f"{self.project.name} * · GlyphSplice")
            self.title.configure(text=self.project.name + " *")
            self.refresh_proof()

    def refresh_proof(self):
        if not hasattr(self, "run_canvas"):
            return
        fraction = self.weight.get()
        self.weight_label.set(f"Weight {fraction:.0%}")
        self.proof = layout(Instance(self.project, fraction), self.specimen.get("1.0", "end-1c"))
        self.draw_proof()

    def draw_proof(self):
        proof = self.proof
        canvas = self.run_canvas
        canvas.delete("all")
        scale = 100 / proof.units
        left, baseline = 13, 103
        if proof.placements:
            left += max(0, -min(p.x for p in proof.placements)) * scale
        for line in range(proof.line_count):
            y = baseline + line * 130
            canvas.create_line(0, y, max(420, left + proof.width * scale + 22), y,
                               fill=GUIDE, tags=("baseline",))
        for p in proof.placements:
            x, y = left + p.x * scale, baseline - p.y * scale
            tag = f"placement:{p.index}"
            if p.problem:
                canvas.create_rectangle(x, y - 70, x + max(15, p.advance * scale), y,
                                        outline=ALERT, dash=(3, 3), tags=(tag,))
                canvas.create_text(x + 3, y - 66, anchor="nw", text=p.char, fill=ALERT, tags=(tag,))
            elif p.shape and p.shape.contours:
                rings = [[(x + a * scale, y - b * scale) for a, b in contour.polyline()]
                         for contour in p.shape.contours]
                top = int(min(v for ring in rings for _, v in ring))
                bottom = int(max(v for ring in rings for _, v in ring)) + 1
                step = max(1, ceil((bottom - top) / 700))
                for strip in filled_strips(rings, top, bottom, step):
                    canvas.create_rectangle(*strip, outline="", fill=INK, tags=(tag,))
            canvas.create_text(x + 2, y + 5, text=p.char if p.char != " " else "·",
                               anchor="nw", fill=TEAL, tags=(tag,))
        canvas.configure(scrollregion=canvas.bbox("all") or (0, 0, 420, 220))

    def go_to_placement(self, event):
        current = self.run_canvas.find_withtag("current")
        if not current:
            return
        tag = next((name for name in self.run_canvas.gettags(current[0])
                    if name.startswith("placement:")), None)
        if tag is None:
            return
        index = int(tag.partition(":")[2])
        placement = next(p for p in self.proof.placements if p.index == index)
        if placement.key is not None:
            self.glyph_key.set(placement.key)
            self.select_glyph()
        self.status.set(placement.problem or
                        f"{placement.key} at {placement.x:g} · advance {placement.advance:g} · pair {placement.kern:g}")

    def maybe_save(self):
        if not self.dirty:
            return True
        answer = messagebox.askyesnocancel("Unsaved project", "Save your edits before leaving this project?")
        return answer is not None and (not answer or self.save_project())

    def _open(self, path, as_sample=False):
        if not self.maybe_save():
            return
        try:
            project = model.load(path)
        except (ValueError, OSError) as error:
            messagebox.showerror("Open project", str(error))
            return
        room = getattr(self, "press_room", None)
        if room is not None and room.window.winfo_exists():
            room.close()
            if room.window.winfo_exists():
                return
        self._install(project, None if as_sample else path)

    def open_sample(self):
        self._open(model.SAMPLE, as_sample=True)

    def open_project(self):
        path = filedialog.askopenfilename(filetypes=[("GlyphSplice project", "*.json"), ("All files", "*")])
        if path:
            self._open(Path(path))

    def save_as(self):
        path = filedialog.asksaveasfilename(defaultextension=".json",
                                            filetypes=[("GlyphSplice project", "*.json")])
        return bool(path) and self._save(Path(path))

    def save_project(self):
        return self.save_as() if self.path is None else self._save(self.path)

    def _save(self, path):
        self.specimen_changed()
        try:
            model.save(self.project, path)
        except (ValueError, OSError) as error:
            messagebox.showerror("Save project", str(error))
            return False
        self.path, self.dirty = path, False
        self.refresh_all()
        self.status.set(f"Saved {path.name}")
        return True

    def export_svg(self):
        path = filedialog.asksaveasfilename(defaultextension=".svg", filetypes=[("SVG", "*.svg")])
        if path:
            self.refresh_proof()
            try:
                export.write(Path(path), self.proof)
            except (ValueError, OSError) as error:
                messagebox.showerror("Export SVG", str(error))
                return
            self.status.set(f"Exported {Path(path).name}")

    def close(self):
        if self.maybe_save():
            room = getattr(self, "press_room", None)
            if room is not None and room.window.winfo_exists():
                room.close()
                if room.window.winfo_exists():
                    return
            self.root.destroy()


def main():
    parser = argparse.ArgumentParser(description="Open the GlyphSplice desktop studio.")
    parser.add_argument("project", type=Path, nargs="?", help="Project to open. Defaults to Relay Sans.")
    args = parser.parse_args()
    try:
        project = model.load(args.project or model.SAMPLE)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    root = tk.Tk()
    Studio(root, project, args.project)
    root.mainloop()
