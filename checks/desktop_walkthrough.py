"""Run the original editor and real press-room widgets using synthetic files."""

from pathlib import Path
import tempfile
import tkinter as tk
from unittest.mock import patch
from xml.etree import ElementTree as ET

from glyphsplice.design.project import SAMPLE, load
from glyphsplice.desktop.studio import Studio
from glyphsplice.desktop.workroom import open_room


def main():
    root = tk.Tk()
    root.report_callback_exception = lambda _, exception, __: (_ for _ in ()).throw(exception)
    try:
        studio = Studio(root, load(SAMPLE), None)
        root.update()
        studio.glyph_key.set("A")
        studio.select_glyph()
        studio.specimen.delete("1.0", "end")
        studio.specimen.insert("1.0", "AVQ\nÂO")
        studio.specimen_changed()
        studio.set_weight(.5)
        assert studio.proof.placements[1].x == 550
        open_room(studio)
        room = studio.press_room
        root.update()
        assert len(room.press.sheet.tiles) == 3
        assert room.press.canvas.find_all()
        room.tabs.select(room.metrics)
        root.update()
        assert len(room.metrics.readings) == 5
        assert room.metrics.graph.find_all()
        room.tabs.select(room.coverage)
        root.update()
        assert any(row.problem for row in room.coverage.usage["characters"])
        room.tabs.select(room.links)
        room.links.key.set("Acircumflex")
        room.links.master_pick.set("Heavy")
        root.update()
        assert any(row.issue for row in room.links.outbound)
        room.tabs.select(room.ink)
        root.update()
        assert room.ink.reading.area > 0
        assert room.ink.canvas.find_all()
        room.tabs.select(room.preflight)
        room.preflight.requires.delete("1.0", "end")
        room.preflight.requires.insert("1.0", "A?")
        room.preflight.refresh()
        root.update()
        assert any(row.rule == "Required character" and row.result == "Failed" for row in room.preflight.findings)
        room.press.stage()
        room.cases.inherit()
        room.cases.new_note.insert("1.0", "Recheck the live AV proof.")
        room.cases.add()
        root.update()
        assert room.case.notes[0].glyph == "A"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "specimen.svg"
            with patch("tkinter.filedialog.asksaveasfilename", return_value=str(path)):
                room.press.export()
            svg = ET.parse(path).getroot()
            assert svg.get("width") == "297mm" and svg.findall(".//{*}path")
            path = Path(directory) / "press.json"
            with patch("tkinter.filedialog.asksaveasfilename", return_value=str(path)):
                room.cases.save()
            assert path.stat().st_size > 0
            with patch("tkinter.filedialog.askopenfilename", return_value=str(path)):
                room.cases.open()
            assert room.case.notes[0].remark == "Recheck the live AV proof."
        print("Tk verified: original kerning, specimen composition, metrics, coverage, attachment paths, "
              "ink bands, readiness, case reload and actual SVG export.")
    finally:
        root.destroy()


if __name__ == "__main__":
    main()
