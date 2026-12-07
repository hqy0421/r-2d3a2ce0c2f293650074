"""Measurements for proof geometry in design units."""

from dataclasses import dataclass
from math import hypot, isclose, sqrt

from .curves import cubic


@dataclass(frozen=True)
class Bounds:
    left: float
    bottom: float
    right: float
    top: float

    @classmethod
    def enclosing(cls, points):
        points = tuple(points)
        if not points:
            return None
        x, y = zip(*points)
        return cls(min(x), min(y), max(x), max(y))

    @property
    def width(self):
        return self.right - self.left

    @property
    def height(self):
        return self.top - self.bottom

    def translated(self, x, y):
        return Bounds(self.left + x, self.bottom + y, self.right + x, self.top + y)

    def union(self, other):
        if other is None:
            return self
        return Bounds(min(self.left, other.left), min(self.bottom, other.bottom),
                      max(self.right, other.right), max(self.top, other.top))

    def padded(self, distance):
        return Bounds(self.left - distance, self.bottom - distance,
                      self.right + distance, self.top + distance)


def extrema(a, b, c, d):
    """Solve derivative roots for one axis, excluding the endpoints."""
    quadratic = -a + 3 * b - 3 * c + d
    linear = 2 * (a - 2 * b + c)
    constant = b - a
    if isclose(quadratic, 0, abs_tol=1e-10):
        roots = () if isclose(linear, 0, abs_tol=1e-10) else (-constant / linear,)
    else:
        discriminant = linear * linear - 4 * quadratic * constant
        if discriminant < 0:
            roots = ()
        else:
            radius = sqrt(discriminant)
            roots = ((-linear - radius) / (2 * quadratic), (-linear + radius) / (2 * quadratic))
    return tuple(t for t in roots if 0 < t < 1)


def segment_bounds(segment):
    marks = {0.0, 1.0}
    for axis in zip(*segment):
        marks.update(extrema(*axis))
    return Bounds.enclosing(cubic(*segment, t) for t in marks)


def ink_bounds(contours):
    result = None
    for contour in contours:
        for segment in contour.segments():
            bounds = segment_bounds(segment)
            result = bounds if result is None else result.union(bounds)
    return result


def length(contour, resolution):
    """Approximate travelled outline length for workshop diagnostics."""
    samples = contour.polyline(resolution)
    if not samples:
        return 0.0
    return sum(hypot(b[0] - a[0], b[1] - a[1])
               for a, b in zip(samples, samples[1:] + samples[:1]))


def fit_bounds(placements, em):
    combined = None
    for placement in placements:
        if placement.shape is None:
            width = max(placement.advance, em * .15)
            box = Bounds(placement.x, placement.y, placement.x + width, placement.y + em * .7)
        else:
            local = ink_bounds(placement.shape.contours)
            if local is None:
                continue
            box = local.translated(placement.x, placement.y)
        combined = box if combined is None else combined.union(box)
    return combined
