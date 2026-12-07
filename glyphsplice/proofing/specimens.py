"""Arrange existing proofs on sheets suitable for the type workshop."""

from dataclasses import dataclass
from math import ceil

from glyphsplice.design.fields import integer, option, real, structure, text
from glyphsplice.instances.renderer import Instance
from glyphsplice.instances.survey import levels
from glyphsplice.outlines.extents import Bounds, fit_bounds
from .placement import Proof, layout

FORMATS = {"A4": (210, 297), "Letter": (215.9, 279.4), "A3": (297, 420)}
POINT_TO_MM = 25.4 / 72


@dataclass(frozen=True)
class SpecimenSettings:
    title: str
    body: str
    weights: tuple[float, ...]
    size: float
    paper: str
    orientation: str
    columns: int
    margin: float
    guides: bool

    def paper_size(self):
        width, height = FORMATS[self.paper]
        return (width, height) if self.orientation == "Portrait" else (height, width)

    def record(self):
        return {"title": self.title, "body": self.body, "weights": list(self.weights),
                "size": self.size, "paper": self.paper, "orientation": self.orientation,
                "columns": self.columns, "margin": self.margin, "guides": self.guides}


def defaults(project, weight=0.5):
    chosen = tuple(dict.fromkeys((0.0, weight, 1.0)))
    return SpecimenSettings("Press comparison", project.sample_text[:300] or "A",
                            chosen, 34.0, "A4", "Landscape", 2, 12.0, True)


def settings(raw):
    structure(raw, "title body weights size paper orientation columns margin guides", "Specimen settings")
    guides = raw["guides"]
    if type(guides) is not bool:
        raise ValueError("Baseline guides have an on or off setting.")
    title = text(raw["title"], "Heading", 75)
    body = text(raw["body"], "Specimen", 300, multiline=True).replace("\r\n", "\n").replace("\r", "\n")
    if body.count("\n") > 12:
        raise ValueError("A specimen may contain at most thirteen lines.")
    return SpecimenSettings(title.strip(), body, levels(raw["weights"]),
                            real(raw["size"], "Requested point size", 6, 96),
                            option(raw["paper"], "Paper", tuple(FORMATS)),
                            option(raw["orientation"], "Orientation", ("Portrait", "Landscape")),
                            integer(raw["columns"], "Columns", 1, 4),
                            real(raw["margin"], "Margin", 6, 27), guides)


@dataclass(frozen=True)
class Tile:
    ordinal: int
    proof: Proof
    bounds: Bounds
    x: float
    y: float
    width: float
    height: float
    scale: float
    requested_scale: float

    @property
    def errors(self):
        return sum(p.problem is not None for p in self.proof.placements)

    @property
    def printed_size(self):
        return self.scale * self.proof.units / POINT_TO_MM

    def position(self, x, y):
        return (self.x + 4 + (x - self.bounds.left) * self.scale,
                self.y + 9 + (self.bounds.top - y) * self.scale)


@dataclass(frozen=True)
class Sheet:
    title: str
    project: str
    width: float
    height: float
    margin: float
    guides: bool
    tiles: tuple[Tile, ...]


def typeset(project, picked):
    width, height = picked.paper_size()
    gap = 5
    margin = picked.margin
    count = len(picked.weights)
    columns = min(picked.columns, count)
    rows = ceil(count / columns)
    tile_width = (width - 2 * margin - gap * (columns - 1)) / columns
    tile_height = (height - 2 * margin - 15 - gap * (rows - 1)) / rows
    if tile_height <= 14 or tile_width <= 12:
        raise ValueError("The selected paper and margins leave no space for a specimen.")
    tiles = []
    for ordinal, weight in enumerate(picked.weights):
        row, column = divmod(ordinal, columns)
        proof = layout(Instance(project, weight), picked.body)
        baseline_top = project.units * .8
        baseline_bottom = -project.units * (1.3 * (proof.line_count - 1) + .27)
        range_box = Bounds(0.0, baseline_bottom, max(project.units / 3, proof.width), baseline_top)
        bounds = range_box.union(fit_bounds(proof.placements, project.units))
        wanted = picked.size * POINT_TO_MM / project.units
        actual = min(wanted, (tile_width - 8) / bounds.width, (tile_height - 13) / bounds.height)
        tiles.append(Tile(ordinal, proof, bounds, margin + column * (tile_width + gap),
                          margin + 15 + row * (tile_height + gap), tile_width, tile_height, actual, wanted))
    return Sheet(picked.title, project.name, width, height, margin, picked.guides, tuple(tiles))


def tile_readings(sheet):
    for tile in sheet.tiles:
        yield {"label": f"{tile.ordinal + 1:02d}", "weight": tile.proof.weight, "lines": tile.proof.line_count,
               "placements": len(tile.proof.placements), "unavailable": tile.errors,
               "actual_points": tile.printed_size, "scaled_to_fit": tile.scale < tile.requested_scale}
