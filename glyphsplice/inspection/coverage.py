"""Specimen coverage follows character occurrences and directed kerning pairs."""

from collections import Counter
from dataclasses import dataclass
import unicodedata

from glyphsplice.design.fields import text
from glyphsplice.instances.renderer import Instance
from glyphsplice.proofing.placement import layout


@dataclass(frozen=True)
class Character:
    value: str
    codepoint: str
    label: str
    occur: tuple[int, ...]
    glyph: str | None
    missing_outline: int
    problem: str


@dataclass(frozen=True)
class Pair:
    left: str
    right: str
    count: int
    adjustment: float
    defined: bool
    positions: tuple[int, ...]


def describe_character(value):
    if value == " ":
        return "Space"
    return unicodedata.name(value, "Unnamed character").title()


def specimen(project, weight, body):
    text(body, "Proof text", 2048, optional=True, multiline=True)
    instance = Instance(project, weight)
    proof = layout(instance, body)
    grouped = {}
    pairs = {}
    breaks = body.count("\n")
    previous = None
    for p in proof.placements:
        grouped.setdefault(p.char, []).append(p)
        if previous is not None and previous.y == p.y and previous.key and p.key:
            pairs.setdefault((previous.key, p.key), []).append(p)
        previous = p
    characters = []
    for value, entries in grouped.items():
        first = entries[0]
        failures = [p.problem for p in entries if p.problem]
        characters.append(Character(value, f"U+{ord(value):04X}", describe_character(value),
                                    tuple(p.index for p in entries), first.key, len(failures),
                                    failures[0] if failures else ""))
    observed = []
    for key, placements in pairs.items():
        observed.append(Pair(*key, len(placements), instance.kern(*key), key in project.kerning,
                             tuple(p.index for p in placements)))
    unexercised = [(left, right, instance.kern(left, right))
                   for left, right in project.kerning if (left, right) not in pairs]
    counts = Counter(p.key for p in proof.placements if p.key is not None)
    return {"proof": proof, "characters": characters, "pairs": observed, "breaks": breaks,
            "unexercised": unexercised, "glyphs_used": len(counts), "slots": len(proof.placements)}


def filters(result, query, state):
    query = query.casefold().strip()
    rows = []
    for row in result["characters"]:
        if state == "Missing" and row.glyph is not None:
            continue
        if state == "Unresolved" and (row.glyph is None or not row.missing_outline):
            continue
        parts = (row.value, row.codepoint, row.label, row.glyph or "", row.problem)
        if not query or any(query in part.casefold() for part in parts):
            rows.append(row)
    return rows


def issue_at(result, index):
    found = next((p for p in result["proof"].placements if p.index == index), None)
    if found is None:
        raise ValueError("The chosen character does not have a placed glyph.")
    return found
