"""Draw physical presses, outlines, and diagnostics with Tk."""

from math import ceil

from glyphsplice.outlines.curves import filled_strips
from glyphsplice.outlines.extents import Bounds, ink_bounds
from .controls import ACCENT, INK, MARK, MUTE, PAPER, RULE


def outline_rings(canvas, contours, point, color, *, outline=False, tags=()):
    rings = [[point(x, y) for x, y in contour.polyline()] for contour in contours]
    rings = [ring for ring in rings if ring]
    if not rings:
        return
    if outline:
        for ring in rings:
            segments = ring + ring[:1]
            canvas.create_line(*(v for p in segments for v in p), fill=color, width=2, tags=tags)
        return
    minimum = int(min(y for ring in rings for _, y in ring))
    maximum = ceil(max(y for ring in rings for _, y in ring))
    for strip in filled_strips(rings, minimum, maximum, max(1, ceil((maximum - minimum) / 350))):
        canvas.create_rectangle(*strip, fill=color, outline="", tags=tags)


def viewport(canvas, extent, margin=22):
    width = max(canvas.winfo_width() - 2 * margin, 1)
    height = max(canvas.winfo_height() - 2 * margin, 1)
    scale = min(width / max(1.0, extent.width), height / max(1.0, extent.height))
    x0 = (canvas.winfo_width() - extent.width * scale) / 2
    y0 = (canvas.winfo_height() - extent.height * scale) / 2

    def point(x, y):
        return x0 + (x - extent.left) * scale, y0 + (extent.top - y) * scale

    return point


def press_page(canvas, sheet, chosen=None):
    canvas.delete("all")
    point = viewport(canvas, Bounds(0, -sheet.height, sheet.width, 0), 12)
    canvas.create_rectangle(*point(0, 0), *point(sheet.width, -sheet.height),
                            fill=PAPER, outline=RULE, width=2)
    canvas.create_text(*point(sheet.margin, -sheet.margin), text=sheet.title,
                       anchor="nw", fill=INK, font=("TkDefaultFont", 12, "bold"))
    for tile in sheet.tiles:
        number = tile.ordinal
        tag = f"tile:{number}"
        x1, y1 = point(tile.x, -tile.y)
        x2, y2 = point(tile.x + tile.width, -tile.y - tile.height)
        canvas.create_rectangle(x1, y1, x2, y2, fill="#f4f3ea",
                                outline=ACCENT if number == chosen else RULE,
                                width=2 if number == chosen else 1, tags=(tag,))
        canvas.create_text(x1 + 5, y1 + 3, anchor="nw", fill=MUTE,
                           text=f"{tile.proof.weight:.0%}  •  {tile.printed_size:.1f} pt", tags=(tag,))

        def mapped(x, y):
            a, b = tile.position(x, y)
            return point(a, -b)

        if sheet.guides:
            for line in range(tile.proof.line_count):
                _, y = mapped(0, -line * tile.proof.units * 1.3)
                canvas.create_line(x1 + 2, y, x2 - 2, y, dash=(2, 3), fill=RULE, tags=(tag,))
        for placement in tile.proof.placements:
            x, y = placement.x, placement.y
            if placement.problem:
                unit = tile.proof.units
                canvas.create_rectangle(*mapped(x, y + unit * .7),
                                        *mapped(x + max(placement.advance, unit * .15), y),
                                        outline=MARK, dash=(2, 3), tags=(tag,))
            elif placement.shape and placement.shape.contours:
                def move(a, b):
                    return mapped(x + a, y + b)

                outline_rings(canvas, placement.shape.contours, move, INK, tags=(tag,))


def metric_shape(canvas, em, reading, shape, show_anchors=True):
    canvas.delete("all")
    context = Bounds(0, -em * .2, max(reading.advance, em * .33), em * .86)
    bounds = context.union(reading.bounds).padded(em * .07)
    point = viewport(canvas, bounds)
    width = canvas.winfo_width()
    _, baseline = point(0, 0)
    canvas.create_line(10, baseline, width - 10, baseline, dash=(3, 4), fill=RULE)
    origin, _ = point(0, 0)
    right, _ = point(reading.advance, 0)
    canvas.create_line(origin, 18, origin, canvas.winfo_height() - 15, fill=RULE)
    canvas.create_line(right, 18, right, canvas.winfo_height() - 15, fill=ACCENT, dash=(3, 3))
    if shape is None:
        canvas.create_text(16, 13, anchor="nw", fill=MARK, text=reading.issue, width=max(50, width - 40))
        return
    outline_rings(canvas, shape.contours, point, INK)
    if reading.bounds:
        b = reading.bounds
        canvas.create_rectangle(*point(b.left, b.top), *point(b.right, b.bottom), dash=(3, 3), outline=ACCENT)
    if show_anchors:
        for label, coordinate in reading.anchors.items():
            x, y = point(*coordinate)
            canvas.create_polygon(x - 4, y, x, y - 4, x + 4, y, x, y + 4,
                                  fill="#b77b3d", outline=PAPER)
            canvas.create_text(x + 6, y - 5, anchor="sw", text=label, fill=MUTE)


def metric_chart(canvas, traces, em):
    canvas.delete("all")
    if not traces:
        return
    values = [v for r in traces for v in (r.advance, r.left, r.right) if v is not None]
    low = min(0, min(values))
    high = max(em / 10, max(values))
    width = max(2, canvas.winfo_width() - 84)
    heights = max(2, canvas.winfo_height() - 58)

    def XY(weight, value):
        return (49 + weight * width, 18 + (high - value) * heights / (high - low))

    _, zero = XY(0, 0)
    canvas.create_line(48, zero, 50 + width, zero, fill=RULE)
    for weight in (0, .25, .5, .75, 1):
        x, y = XY(weight, low)
        canvas.create_line(x, 18, x, y, fill=RULE, dash=(2, 3))
        canvas.create_text(x, y + 12, text=f"{weight:.0%}", fill=MUTE)
    for label, color in (("advance", ACCENT), ("left", "#a46c46"), ("right", "#756e9d")):
        segments = []
        for row in sorted(traces, key=lambda r: r.weight):
            value = getattr(row, label)
            if value is None or row.issue:
                if len(segments) > 1:
                    canvas.create_line(*[n for p in segments for n in p], fill=color, width=2)
                segments.clear()
                continue
            xy = XY(row.weight, value)
            canvas.create_oval(xy[0]-3, xy[1]-3, xy[0]+3, xy[1]+3, fill=color, outline="")
            segments.append(xy)
        if len(segments) > 1:
            canvas.create_line(*[n for p in segments for n in p], fill=color, width=2)
    canvas.create_text(8, 11, text=f"{high:g}", anchor="nw", fill=MUTE)
    canvas.create_text(8, 18 + heights, text=f"{low:g}", anchor="nw", fill=MUTE)
