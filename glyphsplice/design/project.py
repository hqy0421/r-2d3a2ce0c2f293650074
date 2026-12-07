"""Project schema and atomic JSON I/O."""

from dataclasses import asdict, dataclass
import json
from math import isfinite
from pathlib import Path
from tempfile import NamedTemporaryFile

from glyphsplice.outlines.curves import Contour, Node, Point

COORD_LIMIT = 1_000_000
SAMPLE = Path(__file__).resolve().parents[2] / "samples" / "relay-sans.json"


@dataclass(frozen=True)
class Component:
    key: str
    glyph: str
    target: str
    source: str


@dataclass
class Master:
    advance: float
    contours: list[Contour]
    anchors: dict[str, Point]
    components: list[Component]


@dataclass
class Glyph:
    key: str
    char: str | None
    masters: dict[str, Master]


@dataclass
class Project:
    name: str
    units: int
    masters: tuple[str, str]
    glyphs: dict[str, Glyph]
    kerning: dict[tuple[str, str], tuple[float, float]]
    sample_text: str

    def to_data(self) -> dict:
        return {
            "format": 1, "name": self.name, "units": self.units, "masters": self.masters,
            "glyphs": [asdict(glyph) for glyph in self.glyphs.values()],
            "kerning": [{"left": left, "right": right, "values": values}
                        for (left, right), values in self.kerning.items()],
            "sample_text": self.sample_text,
        }


def number(value) -> float:
    if type(value) not in (float, int) or not -COORD_LIMIT <= value <= COORD_LIMIT:
        raise ValueError("A coordinate or metric is outside the supported range.")
    if not isfinite(value):
        raise ValueError("Coordinates and metrics must be finite.")
    return float(value)


def point(value) -> Point:
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError("A point needs exactly two coordinates.")
    return number(value[0]), number(value[1])


def name(value) -> str:
    if not isinstance(value, str) or not value.strip() or value.strip() != value:
        raise ValueError("Names must be nonempty and have no surrounding spaces.")
    if any(ord(ch) < 32 or 0xD800 <= ord(ch) <= 0xDFFF or ord(ch) in (0xFFFE, 0xFFFF)
           for ch in value):
        raise ValueError("Names cannot contain control characters or invalid Unicode.")
    return value


def unique(items):
    keys = set()
    for item in items:
        if item.key in keys:
            raise ValueError(f"Duplicate object name: {item.key}")
        keys.add(item.key)
        yield item


def read_master(raw: dict) -> Master:
    advance = number(raw["advance"])
    if advance < 0:
        raise ValueError("Advance must be nonnegative.")
    contours = []
    for entry in raw["contours"]:
        nodes = tuple(unique(Node(name(n["key"]), point(n["point"]), point(n["incoming"]),
                                  point(n["outgoing"])) for n in entry["nodes"]))
        if len(nodes) < 3:
            raise ValueError("Closed contours need at least three nodes.")
        contours.append(Contour(name(entry["key"]), nodes))
    anchors = {name(k): point(v) for k, v in raw["anchors"].items()}
    components = list(unique(Component(*(name(c[k]) for k in ("key", "glyph", "target", "source")))
                             for c in raw["components"]))
    return Master(advance, list(unique(contours)), anchors, components)


def load(path: Path) -> Project:
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    try:
        raw = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=pairs)
        if type(raw["format"]) is not int or raw["format"] != 1:
            raise ValueError("Unsupported GlyphSplice project format.")
        units = raw["units"]
        if type(units) is not int or not 16 <= units <= 16384:
            raise ValueError("Design units per em must be an integer from 16 to 16384.")
        labels = raw["masters"]
        if not isinstance(labels, list) or len(labels) != 2:
            raise ValueError("The project needs two master names.")
        first, last = map(name, labels)
        if first == last:
            raise ValueError("Master names must differ.")
        master_names = first, last
        glyphs = {}
        chars = set()
        for entry in raw["glyphs"]:
            key = name(entry["key"])
            char = entry["char"]
            if char is not None:
                if (not isinstance(char, str) or len(char) != 1 or ord(char) < 32
                        or 0xD800 <= ord(char) <= 0xDFFF or char in chars):
                    raise ValueError(f"Invalid or duplicate character for {key}.")
                chars.add(char)
            if key in glyphs or set(entry["masters"]) != set(master_names):
                raise ValueError(f"Duplicate glyph or wrong master names for {key}.")
            glyphs[key] = Glyph(key, char, {label: read_master(entry["masters"][label])
                                           for label in master_names})
        if not glyphs:
            raise ValueError("The project needs at least one glyph.")
        kerning = {}
        for entry in raw["kerning"]:
            pair = name(entry["left"]), name(entry["right"])
            if pair in kerning or any(key not in glyphs for key in pair):
                raise ValueError(f"Unknown or duplicate kerning pair: {pair}")
            left, right = entry["values"]
            kerning[pair] = number(left), number(right)
        sample_text = raw["sample_text"]
        if not isinstance(sample_text, str) or any(0xD800 <= ord(ch) <= 0xDFFF for ch in sample_text):
            raise ValueError("Sample text must contain valid Unicode.")
        return Project(name(raw["name"]), units, master_names, glyphs, kerning, sample_text)
    except (KeyError, AttributeError, TypeError) as error:
        raise ValueError(f"Invalid project structure: {error}") from error


def save(project: Project, path: Path) -> None:
    data = json.dumps(project.to_data(), ensure_ascii=True, allow_nan=False, indent=2) + "\n"
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                dir=path.parent, delete=False) as file:
            temporary = Path(file.name)
            file.write(data)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
