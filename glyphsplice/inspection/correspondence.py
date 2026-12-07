"""Find usable node-order correspondences between the two masters of one glyph.

A re-traced bold master keeps the same pen shape but can start its closed
contours on a different node or walk them in a different order. Interpolation
needs contour and node identities to line up. Because a closed contour has no
intrinsic first node, a cyclic rotation of the node list repairs the ordering
without moving a single point or control handle: both endpoint shapes, outer
rings and counters stay exactly the same geometry.

For every misaligned contour there are two equivalent ways to establish the
same pairing — rotate the first master's ring or rotate the second's. Both are
returned so the proofreader can choose which endpoint file to touch. Walking a
ring backwards is never offered: it would flip the contour winding, which the
compatibility audit rejects, so a glyph that only matches backwards is left
untouched.
"""

from copy import deepcopy
from dataclasses import dataclass

from glyphsplice.design.project import Glyph, Master
from glyphsplice.inspection.audit import correspondence
from glyphsplice.outlines.curves import Contour


@dataclass(frozen=True)
class ContourMatch:
    """One contour's repair: rotate one master's ring by ``shift`` positions."""

    contour: str
    master: str
    shift: int
    node_pairs: tuple[tuple[str, str], ...]

    def describe(self) -> str:
        first, second = self.node_pairs[0]
        return (f"{self.contour}: rotate the {self.master} ring by {self.shift} "
                f"to start on “{second}”, pairing it with “{first}”.")


@dataclass(frozen=True)
class CorrespondencePlan:
    """A complete set of contour repairs that makes one glyph interpolate."""

    glyph: str
    rotated_master: str | None
    matches: tuple[ContourMatch, ...]

    def describe(self) -> str:
        if not self.matches:
            return f"{self.glyph} already corresponds; no change needed."
        return " ".join(match.describe() for match in self.matches)


def _rotate(nodes: tuple, shift: int) -> tuple:
    shift %= len(nodes)
    return nodes[shift:] + nodes[:shift]


def _same_ring_shape(before: Contour, after: Contour) -> bool:
    """A closed ring rotated to another start node traces the same ink.

    Path command order changes with the chosen start node, so the rendered
    polylines are compared as point sets rather than as path strings.
    """
    if len(before.nodes) != len(after.nodes):
        return False
    return frozenset(before.polyline()) == frozenset(after.polyline())


def _same_geometry(left: Glyph, right: Glyph, label: str) -> bool:
    rings_a = sorted(left.masters[label].contours, key=lambda c: c.key)
    rings_b = sorted(right.masters[label].contours, key=lambda c: c.key)
    return (len(rings_a) == len(rings_b)
            and all(a.key == b.key and _same_ring_shape(a, b)
                    for a, b in zip(rings_a, rings_b, strict=True)))


def _rotation_offset(first: Contour, last: Contour) -> int | None:
    """Same-direction shift of the last ring that lines its node keys up."""
    if len(first.nodes) != len(last.nodes):
        return None
    target = tuple(node.key for node in first.nodes)
    current = tuple(node.key for node in last.nodes)
    if set(target) != set(current):
        return None
    for shift in range(len(current)):
        if _rotate(current, shift) == target:
            return shift
    return None


def _candidate(glyph: Glyph, masters: tuple[str, str], rotate_label: str,
               offsets: dict[str, int]) -> CorrespondencePlan | None:
    matches = []
    for first, last in zip(glyph.masters[masters[0]].contours,
                           glyph.masters[masters[1]].contours, strict=True):
        offset = offsets[last.key]
        if offset == 0:
            continue
        if rotate_label == masters[1]:
            rotated = _rotate(last.nodes, offset)
            pairs = tuple((a.key, b.key) for a, b in zip(first.nodes, rotated, strict=True))
        else:
            rotated = _rotate(first.nodes, -offset)
            pairs = tuple((a.key, b.key) for a, b in zip(rotated, last.nodes, strict=True))
        matches.append(ContourMatch(last.key, rotate_label,
                                    offset if rotate_label == masters[1] else len(last.nodes) - offset,
                                    pairs))
    return CorrespondencePlan(glyph.key, rotate_label if matches else None, tuple(matches))


def _is_sound(original: Glyph, masters: tuple[str, str], plan: CorrespondencePlan) -> bool:
    """Apply the plan to a copy and require a clean audit with unchanged shapes."""
    trial = deepcopy(original)
    if plan.rotated_master is not None:
        draft = trial.masters[plan.rotated_master]
        by_key = {contour.key: contour for contour in draft.contours}
        for match in plan.matches:
            contour = by_key[match.contour]
            by_key[match.contour] = Contour(contour.key, _rotate(contour.nodes, match.shift))
        draft.contours = [by_key[contour.key] for contour in draft.contours]
    if not _same_geometry(original, trial, masters[0]):
        return False
    if not _same_geometry(original, trial, masters[1]):
        return False
    return correspondence(trial, masters) == []


def find_plans(glyph: Glyph, masters: tuple[str, str]) -> tuple[CorrespondencePlan, ...]:
    """Enumerate every sound correspondence that repairs the selected glyph.

    Returns an empty tuple when contour identity differs, a ring only matches
    backwards (a winding change), node sets differ, or another incompatibility
    blocks interpolation. A glyph without ordering issues yields one no-op
    plan. Otherwise the two equivalent endpoint rotations are returned.
    """
    first_label, last_label = masters
    first, last = (glyph.masters[label] for label in masters)
    if [c.key for c in first.contours] != [c.key for c in last.contours]:
        return ()
    if {issue.code for issue in correspondence(glyph, masters)} - {"NODE_ORDER"}:
        return ()

    offsets: dict[str, int] = {}
    misaligned = False
    for ring_a, ring_b in zip(first.contours, last.contours, strict=True):
        if [n.key for n in ring_a.nodes] == [n.key for n in ring_b.nodes]:
            offsets[ring_a.key] = 0
            continue
        misaligned = True
        offset = _rotation_offset(ring_a, ring_b)
        if offset is None:
            return ()
        offsets[ring_a.key] = offset

    if not misaligned:
        return (CorrespondencePlan(glyph.key, None, ()),)

    plans = []
    for label in masters:
        candidate = _candidate(glyph, masters, label, offsets)
        if candidate is not None and _is_sound(glyph, masters, candidate):
            plans.append(candidate)
    return tuple(plans)


def apply_plan(glyph: Glyph, masters: tuple[str, str], plan: CorrespondencePlan) -> None:
    """Rotate one master's contours in place without changing any geometry."""
    if plan.rotated_master is None:
        return
    draft: Master = glyph.masters[plan.rotated_master]
    by_key = {contour.key: contour for contour in draft.contours}
    for match in plan.matches:
        contour = by_key[match.contour]
        by_key[match.contour] = Contour(contour.key, _rotate(contour.nodes, match.shift))
    draft.contours = [by_key[contour.key] for contour in draft.contours]
