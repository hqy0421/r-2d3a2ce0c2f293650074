"""A local press review accompanies the live font without changing its masters."""

from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
import json
from pathlib import Path

from glyphsplice.proofing.exports import replace_text
from glyphsplice.proofing.specimens import SpecimenSettings, settings
from .fields import array, identifier, integer, option, real, structure, text

STATES = ("Open", "Checked", "Revisit")
KINDS = ("Shape", "Spacing", "Attachment", "Coverage", "Paper")


@dataclass(frozen=True)
class Note:
    id: str
    glyph: str
    weight: float
    kind: str
    state: str
    remark: str
    reviewer: str
    created: str
    checked: str


@dataclass(frozen=True)
class PressCase:
    caption: str
    project: str
    units: int
    masters: tuple[str, str]
    proof: SpecimenSettings
    notes: tuple[Note, ...]

    def matches(self, project):
        return (self.project, self.units, self.masters) == (project.name, project.units, project.masters)

    def record(self):
        return {"format": 1, "caption": self.caption, "project": self.project, "units": self.units,
                "masters": list(self.masters), "proof": self.proof.record(), "notes": [asdict(row) for row in self.notes]}


def new(project, proof, caption=None):
    return PressCase(caption or project.name + " press review", project.name, project.units, project.masters, proof, ())


def stamp(raw, title):
    val = text(raw, title, 45, optional=True)
    if val:
        try:
            value = datetime.fromisoformat(val)
        except ValueError as error:
            raise ValueError(f"{title} is not a calendar time.") from error
        if value.utcoffset() is None:
            raise ValueError(f"{title} must include a time zone.")
    return val


def parse_note(raw):
    structure(raw, "id glyph weight kind state remark reviewer created checked", "Press observation")
    return Note(identifier(raw["id"], "Observation ID"), text(raw["glyph"], "Glyph", 75, optional=True),
                real(raw["weight"], "Weight", 0, 1), option(raw["kind"], "Category", KINDS),
                option(raw["state"], "Status", STATES), text(raw["remark"], "Observation", 320),
                text(raw["reviewer"], "Reviewer", 70, optional=True), stamp(raw["created"], "Observed at"),
                stamp(raw["checked"], "Checked at"))


def read_case(raw, project):
    structure(raw, "format caption project units masters proof notes", "Press case")
    if type(raw["format"]) is not int or raw["format"] != 1:
        raise ValueError("Unsupported press case format.")
    masters = tuple(text(v, "Master", 100) for v in array(raw["masters"], "Master names", 2))
    if len(masters) != 2 or masters[0] == masters[1]:
        raise ValueError("The press case needs two different master names.")
    notes = tuple(parse_note(item) for item in array(raw["notes"], "Observations", 300))
    if len({n.id for n in notes}) != len(notes):
        raise ValueError("Observation names must be unique.")
    value = PressCase(text(raw["caption"], "Case heading", 85), text(raw["project"], "Font name", 120),
                      integer(raw["units"], "Units", 16, 16384), masters, settings(raw["proof"]), notes)
    if not value.matches(project):
        raise ValueError("This press case uses another font name, units or master pair.")
    return value


def load_case(path, project):
    raw = Path(path).read_bytes()
    if len(raw) > 700_000:
        raise ValueError("The press case is larger than 700 kB.")
    return read_case(json.loads(raw.decode("utf-8-sig")), project)


def save_case(path, case, project):
    valid = read_case(case.record(), project)
    replace_text(path, json.dumps(valid.record(), ensure_ascii=False, allow_nan=False, indent=2) + "\n")


def add(case, project, glyph, weight, kind, note):
    if not case.matches(project):
        raise ValueError("Open a press case for the current font before recording an observation.")
    if glyph and glyph not in project.glyphs:
        raise ValueError(f"The font has no glyph named {glyph}.")
    if len(case.notes) >= 300:
        raise ValueError("This press case already holds 300 observations.")
    highest = max((int(n.id[5:]) for n in case.notes
                   if n.id.startswith("note-") and n.id[5:].isdigit()), default=0)
    record = parse_note({"id": f"note-{highest+1:03d}", "glyph": glyph, "weight": weight, "kind": kind,
                         "state": "Open", "remark": note, "reviewer": "",
                         "created": datetime.now(timezone.utc).isoformat(timespec="seconds"), "checked": ""})
    return replace(case, notes=(*case.notes, record))


def review(case, item, state, reviewer):
    option(state, "Status", STATES)
    reviewer = text(reviewer, "Reviewer", 70)
    updated = datetime.now(timezone.utc).isoformat(timespec="seconds")
    notes = []
    matched = False
    for note in case.notes:
        if note.id == item:
            notes.append(replace(note, state=state, reviewer=reviewer, checked=updated))
            matched = True
        else:
            notes.append(note)
    if not matched:
        raise ValueError("That observation is no longer available.")
    return replace(case, notes=tuple(notes))


def find(case, status, query):
    option(status, "Status filter", ("All", *STATES))
    query = query.strip().casefold()
    return tuple(note for note in case.notes if (status == "All" or note.state == status) and
                 (not query or any(query in value.casefold()
                                   for value in (note.glyph, note.kind, note.remark, note.reviewer))))
