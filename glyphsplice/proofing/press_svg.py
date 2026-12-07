"""Printable artwork for the actual one-page specimen layout."""

from xml.etree import ElementTree as ET

from glyphsplice.outlines.curves import svg_number as n, svg_path

NS = "http://www.w3.org/2000/svg"
PALETTE = {"text": "#182d31", "green": "#486d66", "rule": "#a5b8ad", "proof": "#fdfcf5",
           "fault": "#9f4942", "page": "#fffdf7"}


def element(parent, kind, *, caption=None, **attrs):
    clean = {key.replace("_", "-"): n(value) if type(value) in (int, float) else value
             for key, value in attrs.items()}
    made = ET.SubElement(parent, kind, clean)
    if caption is not None:
        made.text = caption
    return made


def sheet_svg(sheet):
    root = ET.Element("svg", {"xmlns": NS, "width": f"{n(sheet.width)}mm", "height": f"{n(sheet.height)}mm",
                              "viewBox": f"0 0 {n(sheet.width)} {n(sheet.height)}"})
    element(root, "title", caption=sheet.title)
    element(root, "rect", x=0, y=0, width=sheet.width, height=sheet.height, fill=PALETTE["page"])
    headers = element(root, "g", font_family="sans-serif")
    element(headers, "text", x=sheet.margin, y=sheet.margin + 4, font_size=4.2,
            font_weight="bold", fill=PALETTE["text"], caption=sheet.title)
    element(headers, "text", x=sheet.margin, y=sheet.margin + 9, font_size=2.7,
            fill=PALETTE["green"], caption=sheet.project)
    x0, y0 = sheet.width - sheet.margin - 20, sheet.margin + 7
    element(headers, "line", x1=x0, x2=x0 + 20, y1=y0, y2=y0, stroke=PALETTE["text"], stroke_width=.24)
    for endpoint in (x0, x0 + 20):
        element(headers, "line", x1=endpoint, x2=endpoint, y1=y0 - 1, y2=y0 + 1,
                stroke=PALETTE["text"], stroke_width=.24)
    element(headers, "text", x=x0 + 10, y=y0 - 2.5, font_size=2.2, text_anchor="middle",
            fill=PALETTE["green"], caption="20 mm")
    for tile in sheet.tiles:
        draw_tile(root, tile, sheet.guides)
    return ET.tostring(root, encoding="unicode") + "\n"


def draw_tile(root, tile, guides):
    vector = element(root, "g", data_weight=tile.proof.weight, data_points=tile.printed_size)
    element(vector, "rect", x=tile.x, y=tile.y, width=tile.width, height=tile.height, rx=1,
            fill=PALETTE["proof"], stroke=PALETTE["rule"], stroke_width=.17)
    caption = f"{tile.proof.weight:.0%} • {tile.printed_size:.1f} pt"
    if tile.errors:
        caption += f" • {tile.errors} unresolved"
    element(vector, "text", x=tile.x + 4, y=tile.y + 5, fill=PALETTE["green"],
            font_family="sans-serif", font_size=2.8, caption=caption)
    if guides:
        for line in range(tile.proof.line_count):
            _, y = tile.position(0, -line * tile.proof.units * 1.3)
            element(vector, "line", x1=tile.x + 3, x2=tile.x + tile.width - 3, y1=y, y2=y,
                    stroke=PALETTE["rule"], stroke_width=.12, stroke_dasharray="1 1")
    for placement in tile.proof.placements:
        x, y = tile.position(placement.x, placement.y)
        if placement.problem:
            error = element(vector, "g", data_index=placement.index, data_char=f"{ord(placement.char):04X}")
            element(error, "title", caption=placement.problem)
            element(error, "rect", x=x, y=y - tile.proof.units * .7 * tile.scale,
                    width=max(placement.advance, tile.proof.units * .15) * tile.scale,
                    height=tile.proof.units * .7 * tile.scale, fill="none",
                    stroke=PALETTE["fault"], stroke_width=.25, stroke_dasharray="1 1")
        elif placement.shape and placement.shape.contours:
            element(vector, "path", d=svg_path(placement.shape.contours),
                    transform=f"translate({n(x)} {n(y)}) scale({n(tile.scale)})",
                    fill=PALETTE["text"], fill_rule="evenodd",
                    data_index=placement.index, data_glyph=placement.key)
