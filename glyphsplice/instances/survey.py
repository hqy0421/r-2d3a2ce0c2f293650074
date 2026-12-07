"""Inspect the same outline instances used in the desktop proof."""

from dataclasses import dataclass

from glyphsplice.design.fields import array, real
from glyphsplice.outlines.extents import Bounds, ink_bounds, length
from .renderer import Instance, Unavailable


@dataclass(frozen=True)
class Reading:
    weight: float
    advance: float
    bounds: Bounds | None
    contours: int
    perimeter: float
    anchors: dict
    issue: str = ""

    @property
    def left(self):
        return self.bounds.left if self.bounds else None

    @property
    def right(self):
        return self.advance - self.bounds.right if self.bounds else None


def levels(raw):
    weights = tuple(real(value, "Weight", 0, 1) for value in array(raw, "Weights", 12))
    if not weights or len(set(weights)) != len(weights):
        raise ValueError("Enter at least one weight and avoid duplicates.")
    return weights


def read(instance, key):
    advance = instance.advance(key)
    try:
        outline = instance.resolve(key)
    except Unavailable as error:
        return Reading(instance.weight, advance, None, 0, 0.0, {}, str(error))
    boundary = ink_bounds(outline.contours)
    distance = sum(length(contour, instance.project.units / 75) for contour in outline.contours)
    return Reading(instance.weight, advance, boundary, len(outline.contours), distance, outline.anchors)


def survey(project, key, weights):
    if key not in project.glyphs:
        raise ValueError(f"No glyph named {key}.")
    return tuple(read(Instance(project, t), key) for t in levels(weights))


def appearance(project, weights, keys=None):
    weights = levels(weights)
    selected = tuple(project.glyphs) if keys is None else tuple(keys)
    if any(key not in project.glyphs for key in selected):
        raise ValueError("Unknown glyph in the coverage selection.")
    result = []
    for weight in weights:
        instance = Instance(project, weight)
        available = unavailable = empty = 0
        notes = []
        for key in selected:
            try:
                value = instance.resolve(key)
            except Unavailable as error:
                unavailable += 1
                notes.append((key, str(error)))
            else:
                available += 1
                if not value.contours:
                    empty += 1
        result.append({"weight": weight, "available": available, "unavailable": unavailable,
                       "empty": empty, "issues": notes})
    return result
