"""SVG export from the actual positioned proof."""

from pathlib import Path
from xml.etree import ElementTree as ET

from glyphsplice.outlines.curves import svg_number as n, svg_path
from glyphsplice.proofing.placement import Proof


def svg(proof: Proof) -> str:
    em = proof.units
    min_x = min([0.0] + [p.x for p in proof.placements])
    max_x = max([proof.width, em / 2] + [
        p.x + (max(p.advance, em * .15) if p.problem else p.advance) for p in proof.placements
    ])
    top = -em
    bottom = ((proof.line_count - 1) * 1.3 + .35) * em
    for p in proof.placements:
        if p.shape is None:
            continue
        for contour in p.shape.contours:
            for segment in contour.segments():
                for x, y in segment:
                    min_x = min(min_x, p.x + x)
                    max_x = max(max_x, p.x + x)
                    top = min(top, -p.y - y)
                    bottom = max(bottom, -p.y - y)
    margin = em * .08
    box = min_x - margin, top - margin, max_x - min_x + 2 * margin, bottom - top + 2 * margin
    root = ET.Element("svg", {"xmlns": "http://www.w3.org/2000/svg",
                              "viewBox": " ".join(map(n, box)),
                              "data-weight": n(proof.weight),
                              "data-units": str(em)})
    ET.SubElement(root, "title").text = "GlyphSplice specimen"
    for p in proof.placements:
        group = ET.SubElement(root, "g", {"transform": f"translate({n(p.x)} {n(-p.y)})",
                                         "data-index": str(p.index), "data-codepoint": f"{ord(p.char):04X}",
                                         "data-glyph": p.key or "", "data-kern": n(p.kern),
                                         "data-advance": n(p.advance)})
        if p.problem:
            ET.SubElement(group, "title").text = p.problem
            ET.SubElement(group, "rect", {"x": "0", "y": n(-em * .7),
                                          "width": n(max(p.advance, em * .15)),
                                          "height": n(em * .7), "fill": "none",
                                          "stroke": "#aa4040", "stroke-width": n(em * .013)})
        elif p.shape and p.shape.contours:
            ET.SubElement(group, "path", {"d": svg_path(p.shape.contours), "fill": "#212b32",
                                          "fill-rule": "evenodd"})
    return ET.tostring(root, encoding="unicode")


def write(path: Path, proof: Proof) -> None:
    path.write_text(svg(proof) + "\n", encoding="utf-8")
