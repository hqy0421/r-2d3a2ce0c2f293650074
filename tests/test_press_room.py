from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as ET

from glyphsplice.design.project import SAMPLE, load
from glyphsplice.design import review_case
from glyphsplice.inspection import components, coverage, readiness
from glyphsplice.inspection.report import review_summary
from glyphsplice.instances.survey import survey
from glyphsplice.outlines.curves import Contour, Node
from glyphsplice.outlines.extents import segment_bounds
from glyphsplice.outlines.ink import compare_resolutions, occupancy
from glyphsplice.proofing.press_svg import sheet_svg
from glyphsplice.proofing.specimens import defaults, settings, typeset


class PressRoomTests(unittest.TestCase):
    def setUp(self):
        self.font = load(SAMPLE)

    def test_bounds_are_derivative_extrema_not_control_box(self):
        box = segment_bounds(((0, 0), (0, 100), (100, 100), (100, 0)))
        self.assertAlmostEqual(box.top, 75)
        self.assertEqual(box.width, 100)
        observed = survey(self.font, "A", (0, .5, 1))
        self.assertEqual(len(observed), 3)
        self.assertNotEqual(observed[0].advance, observed[2].advance)
        self.assertTrue(survey(self.font, "Q", (.5,))[0].issue)

    def test_even_odd_ink_leaves_a_counter(self):
        outer = Contour("outside", tuple(Node(str(i), p) for i, p in enumerate(((0,0),(10,0),(10,10),(0,10)))))
        hole = Contour("inside", tuple(Node(str(i), p) for i, p in enumerate(((2,2),(8,2),(8,8),(2,8)))))
        reading = occupancy((outer, hole), 10, 100)
        self.assertAlmostEqual(reading.area, 64)
        self.assertAlmostEqual(reading.density, .64)
        self.assertEqual(max(r.arcs for r in reading.bands), 2)
        self.assertEqual([r["requested"] for r in compare_resolutions((outer, hole), 10, [100, 20, 20])],
                         [20, 100])

    def test_list_reports_directed_pairs_missing_mapping_and_unresolved_identity(self):
        result = coverage.specimen(self.font, .5, "AV\nVQ?")
        self.assertEqual([(p.left,p.right) for p in result["pairs"]], [("A","V"),("V","Q")])
        self.assertEqual(result["pairs"][0].adjustment, -90)
        self.assertEqual([r.value for r in coverage.filters(result, "", "Missing")], ["?"])
        self.assertEqual([r.value for r in coverage.filters(result, "", "Unresolved")], ["Q"])
        self.assertEqual(coverage.issue_at(result, 3).key, "V")

    def test_attachments_trace_a_missing_source_and_navigate_owners(self):
        heavy = self.font.masters[-1]
        link = next(l for l in components.links(self.font, heavy, "Acircumflex") if l.component == "accent")
        self.assertEqual(link.issue, "Source anchor missing")
        self.assertIn("Acircumflex", {r["glyph"] for r in components.owners(self.font, heavy, "circumflex")})
        self.assertEqual(components.anchor_table(self.font, "A", .5)[0]["status"], "")

    def test_press_sheet_uses_actual_size_and_curves(self):
        config = replace(defaults(self.font), body="AVQ\nÂO", size=96)
        sheet = typeset(self.font, config)
        self.assertEqual((sheet.width, sheet.height), (297, 210))
        self.assertTrue(any(tile.printed_size < config.size for tile in sheet.tiles))
        self.assertTrue(all(tile.x + tile.width <= sheet.width - sheet.margin + 1e-7 for tile in sheet.tiles))
        svg = ET.fromstring(sheet_svg(sheet))
        self.assertEqual(svg.get("width"), "297mm")
        self.assertEqual(len(svg.findall(".//{*}g[@data-weight]")), len(config.weights))
        self.assertTrue(all(path.get("fill-rule") == "evenodd" for path in svg.findall(".//{*}path")))
        self.assertTrue(svg.findall(".//{*}g[@data-char='0051']"))

    def test_readiness_distinguishes_absent_exercise_and_missing_glyph(self):
        config = replace(defaults(self.font), weights=(0,), body="A", size=10)
        gate = readiness.policy({"required": "V?", "minimum_points": 12, "maximum_overhang": 0,
                                 "selected": "Specimen letters"})
        result = readiness.review(self.font, config, gate)
        self.assertTrue(any(r.rule == "Print size" and r.result == "Failed" for r in result))
        self.assertTrue(any(r.rule == "Required character" and r.glyph == "V" and r.result == "Review" for r in result))
        self.assertTrue(any(r.rule == "Required character" and r.glyph is None and r.result == "Failed" for r in result))

    def test_case_sidecar_round_trip_and_html_retains_real_findings(self):
        original = self.font.to_data()
        case = review_case.new(self.font, defaults(self.font))
        case = review_case.add(case, self.font, "Q", .5, "Shape", "Review Q <inside> ring")
        case = review_case.review(case, case.notes[0].id, "Revisit", "Casey")
        with TemporaryDirectory() as directory:
            path = Path(directory) / "review.json"
            review_case.save_case(path, case, self.font)
            self.assertEqual(review_case.load_case(path, self.font), case)
            with self.assertRaisesRegex(ValueError, "another font"):
                review_case.load_case(path, replace(self.font, units=2048))
        self.assertEqual(self.font.to_data(), original)
        self.assertEqual(len(review_case.find(case, "Revisit", "Casey")), 1)
        result = review_summary(self.font, case, typeset(self.font, case.proof))
        self.assertIn("NODE_ORDER", result)
        self.assertIn("&lt;inside&gt;", result)
