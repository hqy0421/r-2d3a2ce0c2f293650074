from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as ET

from glyphsplice import audit, export, model
from glyphsplice.geometry import Contour, filled_strips, svg_path
from glyphsplice.instance import Instance, Unavailable
from glyphsplice.proof import layout

SVG = {"s": "http://www.w3.org/2000/svg"}


class WorkbenchTests(unittest.TestCase):
    def setUp(self):
        self.project = model.load(model.SAMPLE)

    def test_pair_metrics_use_actual_interpolated_advance_and_reset_after_break(self):
        proof = layout(Instance(self.project, .5), "AV\nV?A")
        self.assertEqual([0, 550, 0, 640.5, 1140.5], [p.x for p in proof.placements])
        self.assertEqual([0, -90, 0, 0, 0], [p.kern for p in proof.placements])
        self.assertEqual([0, 1, 3, 4, 5], [p.index for p in proof.placements])
        self.assertEqual(-1300, proof.placements[2].y)
        self.assertEqual("No glyph at U+003F.", proof.placements[3].problem)
        self.assertEqual(1780.5, proof.width)

    def test_component_translates_by_current_anchor_difference(self):
        instance = Instance(self.project, .5)
        contours = instance.resolve("Aacute").contours
        self.assertEqual(3, len(contours))
        self.assertEqual((322, 783), contours[-1].nodes[0].point)
        self.project.glyphs["Aacute"].masters["Light"].anchors["top"] = (329, 766)
        after = Instance(self.project, .5).resolve("Aacute")
        self.assertEqual((332, 793), after.contours[-1].nodes[0].point)
        self.assertEqual(contours[0], after.contours[0])

    def test_topology_issue_and_independent_endpoint(self):
        q = self.project.glyphs["Q"]
        issues = audit.inspect(self.project)
        self.assertTrue(any((i.glyph, i.code, i.item) == ("Q", "NODE_ORDER", "outside") for i in issues))
        self.assertEqual(3, len(Instance(self.project, 1).resolve("Q").contours))
        with self.assertRaisesRegex(Unavailable, "start point"):
            Instance(self.project, .4).resolve("Q")
        original = q.masters["Heavy"].contours[0]
        q.masters["Heavy"].contours[0] = Contour(original.key, original.nodes[-1:] + original.nodes[:-1])
        self.assertEqual("north", Instance(self.project, .4).resolve("Q").contours[0].nodes[0].key)
        self.assertFalse(any(i.glyph == "Q" for i in audit.inspect(self.project)))

    def test_missing_anchor_is_located_and_later_can_be_restored(self):
        issues = audit.inspect(self.project)
        self.assertTrue(any((i.glyph, i.master, i.code, i.item) ==
                            ("Acircumflex", "Heavy", "SOURCE_ANCHOR", "accent") for i in issues))
        self.assertIsNotNone(layout(Instance(self.project, 1), "Â").placements[0].problem)
        self.assertIsNone(layout(Instance(self.project, 0), "Â").placements[0].problem)
        self.project.glyphs["circumflex"].masters["Heavy"].anchors["origin"] = (0, 0)
        self.assertIsNone(layout(Instance(self.project, .8), "Â").placements[0].problem)

    def test_component_cycle_reports_path_without_affecting_unrelated_glyph(self):
        for label in self.project.masters:
            self.project.glyphs["A"].masters[label].components.append(
                model.Component("return", "Aacute", "base", "base"))
        self.assertTrue(any(issue.code == "COMPONENT_CYCLE" for issue in audit.inspect(self.project)))
        proof = layout(Instance(self.project, .5), "ÁV")
        self.assertIn("cycle", proof.placements[0].problem)
        self.assertIsNotNone(proof.placements[1].shape)

    def test_round_trip_preserves_project_and_rejects_duplicate_document_keys(self):
        with TemporaryDirectory() as path:
            file = Path(path) / "edit.json"
            self.project.sample_text = "AVA\nÂ"
            model.save(self.project, file)
            self.assertEqual(self.project, model.load(file))
            raw = json.loads(file.read_text(encoding="utf-8"))
            raw["glyphs"].append(raw["glyphs"][0])
            file.write_text(json.dumps(raw), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate character"):
                model.load(file)
            file.write_text('{"format":1,"format":1}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
                model.load(file)

    def test_svg_preserves_positions_paths_counters_and_unavailable_slots(self):
        proof = layout(Instance(self.project, .5), "AVO?")
        svg = ET.fromstring(export.svg(proof))
        groups = svg.findall("s:g", SVG)
        self.assertEqual("translate(550 0)", groups[1].get("transform"))
        self.assertEqual("2", groups[2].get("data-index"))
        path = groups[2].find("s:path", SVG)
        self.assertEqual("evenodd", path.get("fill-rule"))
        self.assertIn(" C ", path.get("d"))
        self.assertEqual(2, path.get("d").count("Z"))
        self.assertIsNotNone(groups[3].find("s:rect", SVG))

    def test_screen_fill_leaves_even_odd_hole(self):
        outer = [(0, 0), (10, 0), (10, 10), (0, 10)]
        hole = [(2, 2), (8, 2), (8, 8), (2, 8)]
        spans = list(filled_strips([outer, hole], 3, 4))
        self.assertEqual([(0, 3, 2, 4), (8, 3, 10, 4)], spans)

    def test_node_handles_interpolate_as_vectors(self):
        a = self.project.glyphs["O"].masters["Light"].contours[0]
        b = self.project.glyphs["O"].masters["Heavy"].contours[0]
        node = Instance(self.project, .5).resolve("O").contours[0].nodes[0]
        self.assertEqual((a.nodes[0].outgoing[0] + b.nodes[0].outgoing[0]) / 2, node.outgoing[0])
        changed = replace(a.nodes[0], outgoing=(0, 0))
        self.assertNotEqual(svg_path((a,)), svg_path((Contour(a.key, (changed,) + a.nodes[1:]),)))
