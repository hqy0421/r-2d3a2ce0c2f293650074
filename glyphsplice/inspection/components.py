"""Find owners and attachment paths in one source master."""

from collections import deque
from dataclasses import dataclass

from glyphsplice.instances.renderer import Instance, Unavailable


@dataclass(frozen=True)
class Link:
    owner: str
    component: str
    source: str
    owner_anchor: str
    source_anchor: str
    position: tuple | None
    offset: tuple | None
    issue: str


def links(project, label, key):
    if label not in project.masters or key not in project.glyphs:
        raise ValueError("Select a glyph and one of the project's masters.")
    glyph = project.glyphs[key].masters[label]
    result = []
    for edge in glyph.components:
        source = project.glyphs.get(edge.glyph)
        target = glyph.anchors.get(edge.target)
        start = None if source is None else source.masters[label].anchors.get(edge.source)
        if source is None:
            why = "Source glyph missing"
        elif target is None:
            why = "Owner anchor missing"
        elif start is None:
            why = "Source anchor missing"
        else:
            why = ""
        offset = None if why else (target[0] - start[0], target[1] - start[1])
        result.append(Link(key, edge.key, edge.glyph, edge.target, edge.source, target, offset, why))
    return tuple(result)


def owners(project, label, source):
    if label not in project.masters or source not in project.glyphs:
        raise ValueError("Select an available source glyph and master.")
    parents = {}
    for key, glyph in project.glyphs.items():
        for edge in glyph.masters[label].components:
            parents.setdefault(edge.glyph, []).append((key, edge.key))
    queue = deque([(source, ())])
    discovered = {source}
    found = []
    while queue:
        child, trail = queue.popleft()
        for owner, component in parents.get(child, ()):
            chain = ((owner, component, child),) + trail
            if owner != source:
                found.append({"glyph": owner, "component": component, "distance": len(chain), "trail": chain})
            if owner not in discovered:
                discovered.add(owner)
                queue.append((owner, chain))
    return sorted(found, key=lambda row: (row["distance"], row["glyph"], row["component"]))


def anchor_table(project, key, weight):
    glyph = project.glyphs[key]
    first, last = project.masters
    a, b = glyph.masters[first].anchors, glyph.masters[last].anchors
    reason = ""
    try:
        resolved = Instance(project, weight).resolve(key).anchors
    except Unavailable as error:
        resolved = {}
        reason = str(error)
    entries = []
    for point in dict.fromkeys([*a, *b]):
        entries.append({"anchor": point, "a": a.get(point), "b": b.get(point),
                        "actual": resolved.get(point), "status": reason if point not in resolved else ""})
    return entries
