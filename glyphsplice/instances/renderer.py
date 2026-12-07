"""Instance geometry, recursive components and per-pair metrics."""

from dataclasses import dataclass
from math import isfinite

from glyphsplice.inspection import audit
from glyphsplice.outlines.curves import Contour, Point, blend, mix, sub
from glyphsplice.design.project import Project


@dataclass(frozen=True)
class InstanceGlyph:
    key: str
    advance: float
    contours: tuple[Contour, ...]
    anchors: dict[str, Point]


class Unavailable(ValueError):
    pass


class Instance:
    def __init__(self, project: Project, weight: float):
        if not isfinite(weight) or not 0 <= weight <= 1:
            raise ValueError("Instance weight must be between 0 and 1.")
        self.project = project
        self.weight = weight
        self._made: dict[str, InstanceGlyph] = {}
        self._failed: dict[str, str] = {}

    def advance(self, key: str) -> float:
        glyph = self.project.glyphs[key]
        light, bold = self.project.masters
        return blend(glyph.masters[light].advance, glyph.masters[bold].advance, self.weight)

    def kern(self, left: str, right: str) -> float:
        a, b = self.project.kerning.get((left, right), (0, 0))
        return blend(a, b, self.weight)

    def _shape(self, key: str):
        glyph = self.project.glyphs[key]
        light, bold = self.project.masters
        if self.weight in (0, 1):
            label = light if self.weight == 0 else bold
            draft = glyph.masters[label]
            issues = audit.local_issues(self.project, glyph, label)
            if issues:
                raise Unavailable(issues[0].detail)
            return tuple(draft.contours), dict(draft.anchors), draft.components

        issues = audit.correspondence(glyph, self.project.masters)
        for label in (light, bold):
            issues.extend(audit.local_issues(self.project, glyph, label))
        if issues:
            raise Unavailable(issues[0].detail)
        a, b = glyph.masters[light], glyph.masters[bold]
        contours = tuple(x.interpolate(y, self.weight) for x, y in zip(a.contours, b.contours))
        anchors = {name: mix(point, b.anchors[name], self.weight) for name, point in a.anchors.items()}
        return contours, anchors, a.components

    def resolve(self, key: str) -> InstanceGlyph:
        if key not in self.project.glyphs:
            raise Unavailable(f"No glyph named {key}.")
        if key in self._failed:
            raise Unavailable(self._failed[key])
        if key in self._made:
            return self._made[key]

        active = set()
        stack = []

        def push(name):
            contours, anchors, components = self._shape(name)
            active.add(name)
            stack.append((name, list(contours), anchors, iter(components), None))

        try:
            push(key)
            while stack:
                name, outlines, anchors, edges, waiting = stack[-1]
                edge = waiting if waiting is not None else next(edges, None)
                if edge is None:
                    self._made[name] = InstanceGlyph(name, self.advance(name), tuple(outlines), anchors)
                    stack.pop()
                    active.remove(name)
                elif edge.glyph in active:
                    chain = " → ".join([item[0] for item in stack] + [edge.glyph])
                    raise Unavailable(f"Component cycle: {chain}")
                elif edge.glyph not in self._made:
                    stack[-1] = (name, outlines, anchors, edges, edge)
                    push(edge.glyph)
                else:
                    child = self._made[edge.glyph]
                    offset = sub(anchors[edge.target], child.anchors[edge.source])
                    for contour in child.contours:
                        moved = contour.translate(offset)
                        # Length prefixes preserve contour identity even when keys include separators.
                        outlines.append(Contour(f"{len(edge.key)}:{edge.key}/{moved.key}", moved.nodes))
                    stack[-1] = (name, outlines, anchors, edges, None)
        except Unavailable as error:
            self._failed[key] = str(error)
            raise
        return self._made[key]
