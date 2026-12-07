"""Approximate visual ink occupancy with the same even–odd fill as proofs."""

from dataclasses import dataclass
from math import ceil

from glyphsplice.outlines.extents import ink_bounds


@dataclass(frozen=True)
class Band:
    bottom: float
    top: float
    covered: float
    open: float
    arcs: int


@dataclass(frozen=True)
class InkReading:
    area: float
    density: float
    height_step: float
    bands: tuple[Band, ...]


def crossings(paths, y):
    """Cross a horizontal probe without double-counting shared endpoints."""
    cut = []
    for path in paths:
        for a, b in zip(path, path[1:] + path[:1]):
            if (a[1] <= y < b[1]) or (b[1] <= y < a[1]):
                fraction = (y - a[1]) / (b[1] - a[1])
                cut.append(a[0] + fraction * (b[0] - a[0]))
    return sorted(cut)


def ranges(paths, y):
    endpoints = crossings(paths, y)
    return tuple((a, b) for a, b in zip(endpoints[::2], endpoints[1::2]) if a < b)


def occupancy(contours, em, target=64):
    """Return a banded midpoint integral and its resolution in source units."""
    box = ink_bounds(contours)
    if box is None or box.width <= 0 or box.height <= 0:
        return InkReading(0.0, 0.0, 0.0, ())
    if type(target) is not int or not 4 <= target <= 160:
        raise ValueError("Choose a sampling resolution of four through 160 rows.")
    count = min(target, max(4, ceil(box.height * target / em)))
    step = box.height / count
    curves = [ring.polyline(em / 85) for ring in contours]
    paths = [r for r in curves if len(r) > 2]
    readings = []
    for index in range(count):
        bottom = box.bottom + index * step
        top = bottom + step
        active = ranges(paths, (top + bottom) / 2)
        total = sum(end - start for start, end in active)
        readings.append(Band(bottom, top, total, max(0.0, box.width - total), len(active)))
    area = sum(r.covered for r in readings) * step
    return InkReading(area, min(1.0, area / (box.width * box.height)), step, tuple(readings))


def band_table(reading, entries):
    if type(entries) is not int or not 1 <= entries <= 24:
        raise ValueError("Choose one through 24 displayed rows.")
    if not reading.bands:
        return ()
    stride = ceil(len(reading.bands) / entries)
    result = []
    for index in range(0, len(reading.bands), stride):
        interval = reading.bands[index:index + stride]
        result.append({"from": interval[0].bottom, "to": interval[-1].top,
                       "average_ink": sum(r.covered for r in interval) / len(interval),
                       "average_open": sum(r.open for r in interval) / len(interval),
                       "max_runs": max(r.arcs for r in interval)})
    return tuple(result)


def compare_resolutions(contours, em, counts):
    """Describe how the estimate responds to sampling density."""
    records = []
    previous = None
    for count in dict.fromkeys(sorted(counts)):
        current = occupancy(contours, em, count)
        difference = None if previous is None else current.area - previous.area
        percent = None if previous is None or previous.area == 0 else 100 * difference / previous.area
        records.append({"requested": count, "actual": len(current.bands), "step": current.height_step,
                        "area": current.area, "density": current.density, "delta": difference, "delta_percent": percent})
        previous = current
    return tuple(records)
