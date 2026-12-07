"""Evaluate a press checklist against actual glyphs and specimens."""

from dataclasses import dataclass
from unicodedata import category

from glyphsplice.design.fields import option, real, structure, text
from glyphsplice.instances.renderer import Instance
from glyphsplice.instances.survey import read
from glyphsplice.proofing.placement import layout
from glyphsplice.proofing.specimens import tile_readings, typeset
from .audit import inspect


@dataclass(frozen=True)
class Policy:
    required: str
    minimum_points: float
    maximum_overhang: float
    selected: str


@dataclass(frozen=True)
class Finding:
    rule: str
    result: str
    label: str
    weight: float | None
    evidence: str
    glyph: str | None = None


def policy(raw):
    structure(raw, "required minimum_points maximum_overhang selected", "Press policy")
    chars = text(raw["required"], "Required characters", 260, multiline=True, optional=True)
    required = "".join(dict.fromkeys(c for c in chars if c not in "\t\r\n"))
    if any(category(c) in {"Cc", "Cs", "Cn"} for c in required):
        raise ValueError("Required characters must be printable Unicode scalars.")
    return Policy(required, real(raw["minimum_points"], "Minimum tile size", 5, 96),
                  real(raw["maximum_overhang"], "Permitted protrusion", 0, 10000),
                  option(raw["selected"], "Review scope", ("Specimen letters", "Mapped glyphs")))


def default_policy(project):
    required = "".join(dict.fromkeys(c for c in project.sample_text if c not in "\r\n\t"))[:260]
    return {"required": required, "minimum_points": 12, "maximum_overhang": project.units * .12,
            "selected": "Specimen letters"}


def placed_required(project, current, when):
    current_weight = current.proof.weight
    occurrences = {p.char for p in current.proof.placements}
    inspected = layout(Instance(project, current_weight), when.required)
    for expected in inspected.placements:
        label = f"{expected.char if expected.char != ' ' else 'Space'} · U+{ord(expected.char):04X}"
        if expected.problem:
            yield Finding("Required character", "Failed", label, current_weight, expected.problem, expected.key)
        elif expected.char not in occurrences:
            yield Finding("Required character", "Review", label, current_weight,
                          "This weight can render the glyph, but the text does not exercise it.", expected.key)


def edge_findings(project, tile, options):
    if options.selected == "Mapped glyphs":
        chosen = (key for key, glyph in project.glyphs.items() if glyph.char is not None)
    else:
        chosen = dict.fromkeys(p.key for p in tile.proof.placements if p.key is not None)
    instance = Instance(project, tile.proof.weight)
    for key in chosen:
        reading = read(instance, key)
        if reading.issue:
            yield Finding("Outline", "Failed", key, instance.weight, reading.issue, key)
            continue
        if reading.bounds is None:
            continue
        exceeded = []
        for name, boundary in (("left", reading.left), ("right", reading.right)):
            if boundary < -options.maximum_overhang:
                exceeded.append(f"{name} overhang {-boundary:.2f} units")
        if exceeded:
            yield Finding("Overhang", "Review", key, instance.weight,
                          " / ".join(exceeded) + f" (limit {options.maximum_overhang:g})", key)


def point_findings(sheet, options):
    for row in tile_readings(sheet):
        if row["actual_points"] + 1e-9 < options.minimum_points:
            yield Finding("Print size", "Failed", "Tile " + row["label"], row["weight"],
                          f"Prints at {row['actual_points']:.2f} pt against {options.minimum_points:g} pt.")


def review(project, proof, options):
    sheet = typeset(project, proof)
    sheet_rules = list(point_findings(sheet, options))
    for tile in sheet.tiles:
        sheet_rules.extend(placed_required(project, tile, options))
        sheet_rules.extend(edge_findings(project, tile, options))
    for issue in inspect(project):
        sheet_rules.append(Finding("Source master", "Review", issue.glyph, None,
                                    issue.code + " · " + issue.detail, issue.glyph))
    order = {"Failed": 0, "Review": 1}
    return tuple(sorted(sheet_rules, key=lambda row: (order[row.result], row.rule, row.label,
                                                     -1 if row.weight is None else row.weight)))


def filter_rows(findings, state, kind, search):
    term = search.strip().casefold()
    for finding in findings:
        if state != "Any result" and finding.result != state:
            continue
        if kind != "Any rule" and finding.rule != kind:
            continue
        parts = (finding.label.casefold(), finding.evidence.casefold())
        if not term or any(term in part for part in parts):
            yield finding
