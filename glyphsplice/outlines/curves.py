"""Closed cubic outlines in design units, with y pointing up."""

from dataclasses import dataclass
from math import ceil, hypot

Point = tuple[float, float]
ZERO = (0.0, 0.0)


def add(a: Point, b: Point) -> Point:
    return a[0] + b[0], a[1] + b[1]


def sub(a: Point, b: Point) -> Point:
    return a[0] - b[0], a[1] - b[1]


def blend(a: float, b: float, weight: float) -> float:
    return (1 - weight) * a + weight * b


def mix(a: Point, b: Point, weight: float) -> Point:
    return blend(a[0], b[0], weight), blend(a[1], b[1], weight)


@dataclass(frozen=True)
class Node:
    key: str
    point: Point
    incoming: Point = ZERO
    outgoing: Point = ZERO

    def interpolate(self, other: "Node", weight: float) -> "Node":
        return Node(self.key, mix(self.point, other.point, weight),
                    mix(self.incoming, other.incoming, weight),
                    mix(self.outgoing, other.outgoing, weight))


@dataclass(frozen=True)
class Contour:
    key: str
    nodes: tuple[Node, ...]

    def segments(self):
        for i, start in enumerate(self.nodes):
            end = self.nodes[(i + 1) % len(self.nodes)]
            yield start.point, add(start.point, start.outgoing), add(end.point, end.incoming), end.point

    def translate(self, offset: Point) -> "Contour":
        return Contour(self.key, tuple(Node(n.key, add(n.point, offset), n.incoming, n.outgoing)
                                       for n in self.nodes))

    def interpolate(self, other: "Contour", weight: float) -> "Contour":
        return Contour(self.key, tuple(a.interpolate(b, weight)
                                       for a, b in zip(self.nodes, other.nodes, strict=True)))

    def polyline(self, step: float = 24) -> list[Point]:
        points = []
        for a, b, c, d in self.segments():
            if a == b and c == d:
                points.append(a)
                continue
            length = sum(hypot(*sub(end, start)) for start, end in ((a, b), (b, c), (c, d)))
            count = max(4, min(96, ceil(length / step)))
            points.extend(cubic(a, b, c, d, i / count) for i in range(count))
        return points

    def signed_area(self) -> float:
        points = self.polyline()
        return sum(a[0] * b[1] - b[0] * a[1]
                   for a, b in zip(points, points[1:] + points[:1])) / 2


def cubic(a: Point, b: Point, c: Point, d: Point, t: float) -> Point:
    ab, bc, cd = mix(a, b, t), mix(b, c, t), mix(c, d, t)
    return mix(mix(ab, bc, t), mix(bc, cd, t), t)


def svg_number(value: float) -> str:
    return f"{value:.6f}".rstrip("0").rstrip(".") if abs(value) >= 0.0000005 else "0"


def svg_path(contours: tuple[Contour, ...]) -> str:
    def xy(p):
        return f"{svg_number(p[0])} {svg_number(-p[1])}"

    commands = []
    for contour in contours:
        commands.append(f"M {xy(contour.nodes[0].point)}")
        for a, b, c, d in contour.segments():
            commands.append(f"L {xy(d)}" if a == b and c == d else f"C {xy(b)} {xy(c)} {xy(d)}")
        commands.append("Z")
    return " ".join(commands)


def filled_strips(rings: list[list[Point]], top: int, bottom: int, step: int = 1):
    """Even-odd fill at pixel centres without depending on native polygon winding."""
    edges = [(a, b) for ring in rings for a, b in zip(ring, ring[1:] + ring[:1]) if a[1] != b[1]]
    if not edges:
        return
    first = max(top, ceil(min(min(a[1], b[1]) for a, b in edges) - .5))
    last = min(bottom, ceil(max(max(a[1], b[1]) for a, b in edges) - .5))
    active = []
    pending = iter(sorted(edges, key=lambda e: min(e[0][1], e[1][1])))
    edge = next(pending, None)
    for row in range(first, last, step):
        end = min(last, row + step)
        y = (row + end) / 2
        while edge is not None and min(edge[0][1], edge[1][1]) <= y:
            active.append(edge)
            edge = next(pending, None)
        active = [(a, b) for a, b in active if y < max(a[1], b[1])]
        xs = sorted(a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]) for a, b in active)
        for left, right in zip(xs[::2], xs[1::2]):
            if right > left:
                yield left, row, right, end
