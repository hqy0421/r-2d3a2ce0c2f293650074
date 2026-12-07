import unittest
from copy import deepcopy
from dataclasses import replace

from glyphsplice import audit, model
from glyphsplice.instances.renderer import Instance, Unavailable
from glyphsplice.inspection.correspondence import apply_plan, find_plans
from glyphsplice.outlines.curves import Contour, Node


def ring(key, names, points):
    return Contour(key, tuple(Node(name, point) for name, point in zip(names, points)))


SQUARE = ((0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0))


def glyph_with(light_rings, heavy_rings):
    glyph = deepcopy(model.load(model.SAMPLE).glyphs["O"])
    glyph.key = "Fixture"
    glyph.char = None
    glyph.masters["Light"].contours = list(light_rings)
    glyph.masters["Heavy"].contours = list(heavy_rings)
    glyph.masters["Light"].anchors = {}
    glyph.masters["Heavy"].anchors = {}
    return glyph


def ring_points(glyph, label, index):
    return frozenset(glyph.masters[label].contours[index].polyline())


class CorrespondenceTests(unittest.TestCase):
    def setUp(self):
        self.project = model.load(model.SAMPLE)
        self.masters = self.project.masters

    def test_sample_q_offers_two_equivalent_endpoint_rotations(self):
        q = self.project.glyphs["Q"]
        plans = find_plans(q, self.masters)
        self.assertEqual(2, len(plans))
        self.assertEqual({"Light", "Heavy"}, {plan.rotated_master for plan in plans})
        # Both plans pair the same node identities, only the ring start differs.
        pairing = {frozenset(plan.matches[0].node_pairs) for plan in plans}
        self.assertEqual(1, len(pairing))
        self.assertEqual(frozenset((("north", "north"), ("east", "east"),
                                    ("south", "south"), ("west", "west"))),
                         next(iter(pairing)))

    def test_either_plan_keeps_both_endpoint_shapes_and_restores_interpolation(self):
        for chosen in ("Light", "Heavy"):
            project = model.load(model.SAMPLE)
            q = project.glyphs["Q"]
            before = {label: [ring_points(q, label, i) for i in range(3)]
                      for label in self.masters}
            with self.assertRaises(Unavailable):
                Instance(project, .4).resolve("Q")
            plan = next(plan for plan in find_plans(q, self.masters)
                        if plan.rotated_master == chosen)
            apply_plan(q, self.masters, plan)
            for label in self.masters:
                for i in range(3):
                    self.assertEqual(before[label][i], ring_points(q, label, i))
            self.assertFalse(any(issue.glyph == "Q" for issue in audit.inspect(project)))
            made = Instance(project, .4).resolve("Q")
            self.assertEqual(3, len(made.contours))
            expected_start = "east" if chosen == "Light" else "north"
            self.assertEqual(expected_start, made.contours[0].nodes[0].key)
            self.assertEqual({"north", "east", "south", "west"},
                             {node.key for node in made.contours[0].nodes})

    def test_the_two_plans_produce_identical_interpolated_outlines(self):
        resolved = []
        for chosen in ("Light", "Heavy"):
            project = model.load(model.SAMPLE)
            q = project.glyphs["Q"]
            plan = next(plan for plan in find_plans(q, self.masters)
                        if plan.rotated_master == chosen)
            apply_plan(q, self.masters, plan)
            resolved.append(Instance(project, .35).resolve("Q").contours)
        # Same pairing, different ring start: compare the rendered ink, not node order.
        for contour_a, contour_b in zip(resolved[0], resolved[1], strict=True):
            self.assertEqual(frozenset(contour_a.polyline()),
                             frozenset(contour_b.polyline()))

    def test_reversed_traversal_has_no_usable_plan_and_glyph_is_left_alone(self):
        # Heavy walks the same ink backwards: identical points, opposite winding.
        light = (ring("body", ("n", "e", "s", "w"), SQUARE),)
        reversed_points = (SQUARE[0], SQUARE[3], SQUARE[2], SQUARE[1])
        heavy = (ring("body", ("n", "w", "s", "e"), reversed_points),)
        glyph = glyph_with(light, heavy)
        self.assertLess(heavy[0].signed_area() * light[0].signed_area(), 0)
        snapshot = deepcopy(glyph)
        self.assertEqual((), find_plans(glyph, self.masters))
        self.assertEqual(snapshot, glyph)

    def test_differing_node_sets_cannot_be_matched(self):
        light = (ring("body", ("n", "e", "s", "w"), SQUARE),)
        heavy = (ring("body", ("a", "b", "c", "d"),
                      tuple(reversed(SQUARE))),)
        glyph = glyph_with(light, heavy)
        self.assertEqual((), find_plans(glyph, self.masters))

    def test_other_compatibility_issue_blocks_repair(self):
        q = deepcopy(self.project.glyphs["Q"])
        q.masters["Light"].anchors["top"] = (0.0, 0.0)
        self.assertTrue({issue.code for issue in audit.correspondence(q, self.masters)}
                        - {"NODE_ORDER"})
        self.assertEqual((), find_plans(q, self.masters))

    def test_contour_identity_mismatch_blocks_repair(self):
        q = deepcopy(self.project.glyphs["Q"])
        q.masters["Heavy"].contours[0] = replace(q.masters["Heavy"].contours[0], key="rim")
        self.assertEqual((), find_plans(q, self.masters))

    def test_aligned_glyph_returns_single_noop_plan(self):
        o = self.project.glyphs["O"]
        plans = find_plans(o, self.masters)
        self.assertEqual(1, len(plans))
        self.assertIsNone(plans[0].rotated_master)
        self.assertEqual((), plans[0].matches)
        before = deepcopy(o)
        apply_plan(o, self.masters, plans[0])
        self.assertEqual(before, o)

    def test_multiple_misaligned_rings_share_one_coherent_plan_per_master(self):
        names = ("n", "e", "s", "w")
        light = (ring("outside", names, SQUARE),
                 ring("counter", names, ((2.0, 2.0), (8.0, 2.0), (8.0, 8.0), (2.0, 8.0))))
        heavy_rings = [Contour(c.key, c.nodes[1:] + c.nodes[:1]) for c in light]
        glyph = glyph_with(light, tuple(heavy_rings))
        plans = find_plans(glyph, self.masters)
        self.assertEqual(2, len(plans))
        for plan in plans:
            self.assertEqual(2, len(plan.matches))
            snapshot = deepcopy(glyph)
            apply_plan(glyph, self.masters, plan)
            self.assertEqual([], audit.correspondence(glyph, self.masters))
            for label in self.masters:
                for i, contour in enumerate(snapshot.masters[label].contours):
                    self.assertEqual(frozenset(contour.polyline()),
                                     ring_points(glyph, label, i))
            glyph = snapshot


if __name__ == "__main__":
    unittest.main()
