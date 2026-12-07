"""Lay out actual outline instances at design-unit origins."""

from dataclasses import dataclass

from glyphsplice.instances.renderer import Instance, InstanceGlyph, Unavailable


@dataclass(frozen=True)
class Placement:
    char: str
    index: int
    key: str | None
    x: float
    y: float
    advance: float
    kern: float
    shape: InstanceGlyph | None
    problem: str | None


@dataclass(frozen=True)
class Proof:
    text: str
    weight: float
    units: int
    width: float
    line_count: int
    placements: tuple[Placement, ...]


def layout(instance: Instance, text: str) -> Proof:
    project = instance.project
    lookup = {glyph.char: key for key, glyph in project.glyphs.items() if glyph.char is not None}
    placements = []
    width = x = 0.0
    line = 0
    previous = None

    for index, char in enumerate(text):
        if char == "\n":
            width = max(width, x)
            line += 1
            x = 0.0
            previous = None
            continue
        key = lookup.get(char)
        shape = problem = None
        kern = 0.0
        if key is None:
            advance = project.units / 2
            problem = f"No glyph at U+{ord(char):04X}."
        else:
            advance = instance.advance(key)
            if previous is not None:
                kern = instance.kern(previous, key)
            try:
                shape = instance.resolve(key)
            except Unavailable as error:
                problem = str(error)
        x += kern
        placements.append(Placement(char, index, key, x, -line * project.units * 1.3,
                                    advance, kern, shape, problem))
        x += advance
        previous = key

    return Proof(text, instance.weight, project.units, max(width, x), line + 1, tuple(placements))
