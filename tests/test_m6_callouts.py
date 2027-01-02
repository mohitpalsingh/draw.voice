"""Pure callout paint/identity contracts. No native window, microphone or model."""
import sys
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
from xml.etree import ElementTree

from drawvoice import geometry as g, metrics, render
from drawvoice.board import Board
from drawvoice.export import svg
from drawvoice.viewport import Viewport, to_scene


def callout_drawing():
    letter = g.Lettering("data: request", 0., -120., 22., 112.,
                         leader=((0., 0.), (0., -120. + 22.*1.17/2)))
    edge = g.Edge(((-100., 0.), (100., 0.)), letter, "end", "white")
    return g.Drawing({}, {"e1": edge}, 1., 640., 335.)


class InertGroup:
    def __init__(self):
        self.children = []

    def add(self, *objects):
        self.children.extend(objects)


class InertPath:
    def set_points_as_corners(self, points):
        self.points = tuple(tuple(map(float, point)) for point in points)
        return self

    def set_stroke(self, color, width, opacity):
        self.stroke = color, width, opacity
        return self

    def set_fill(self, color, opacity):
        self.fill = color, opacity
        return self


class InertText:
    def __init__(self, text, **kwargs):
        self.text = text

    def set_color(self, color):
        return self

    def get_width(self):
        return 1.

    def set_width(self, width):
        return self

    def get_height(self):
        return 0.

    def move_to(self, point):
        return self


class CalloutPaintAndHitTests(TestCase):
    def test_svg_and_native_adapters_share_annotation_geometry_not_graph_identity(self):
        # Load NumPy before patching sys.modules: patch.dict restores the whole
        # module map, and removing a newly imported C extension prevents reload.
        import numpy
        drawing = callout_drawing()
        label = drawing.edges["e1"].label
        fake_manim = SimpleNamespace(VGroup=InertGroup, VMobject=InertPath, Text=InertText)
        with patch.dict(sys.modules, {"manimlib": fake_manim}), \
             patch("drawvoice.render.ui.face", return_value="Arial"):
            group = render.scene_group(Board(), layout=drawing)
        paths = [obj for obj in group.children if isinstance(obj, InertPath)]
        leaders = [obj for obj in paths if obj.stroke[0] == g.CALLOUT_INK]
        self.assertGreater(len(leaders), 1)
        self.assertEqual(len(leaders), len(g.leader_segments(label.leader)))
        for native, segment in zip(leaders, g.leader_segments(label.leader)):
            self.assertEqual(native.points, tuple(to_scene(drawing.pt(p)) for p in segment))
            self.assertEqual(native.stroke, (g.CALLOUT_INK, 1.25, 1))
            self.assertEqual(native.fill[1], 0)
        self.assertEqual(sum(path.fill[1] == 1 for path in paths), 1)  # one actual arrow tip
        self.assertEqual([obj.text for obj in group.children if isinstance(obj, InertText)],
                         [label.value])

        with patch("drawvoice.export.build_geometry", return_value=drawing), \
             patch("drawvoice.export.ink_baseline", return_value=0.):
            for size in ((800, 450), (1280, 720)):
                with self.subTest(size=size):
                    root = ElementTree.fromstring(svg(Board(), *size))
                    callout, = root.findall('.//{*}polyline[@data-callout="e1"]')
                    self.assertEqual(callout.get("points"), " ".join(
                        f"{x:.2f},{y:.2f}" for x, y in label.leader))
                    self.assertEqual(callout.get("stroke-dasharray"), "4 4")
                    self.assertEqual(callout.get("stroke"), g.CALLOUT_INK)
                    self.assertEqual(callout.get("stroke-width"), "1.25")
                    for attr in ("marker-start", "marker-end", "data-edge", "data-tip", "data-node"):
                        self.assertIsNone(callout.get(attr))
                    self.assertEqual(len(root.findall('.//{*}polyline[@data-edge="e1"]')), 1)
                    self.assertEqual(len(root.findall('.//{*}polygon[@data-tip="e1"]')), 1)
                    self.assertEqual([t.text for t in root.findall(".//{*}text")], [label.value])

    def test_callout_text_and_leader_select_host_edge_but_blank_union_does_not(self):
        drawing = callout_drawing()
        label = drawing.edges["e1"].label
        self.assertTrue(label.box.contains((50., -50.)))  # reserved, deliberately empty area
        self.assertFalse(label.text_box.contains((50., -50.)))
        for view in (Viewport(), Viewport(manual=(1.4, 640., 360.))):
            with self.subTest(view=view):
                for point in ((label.x, label.y), (0., -50.), (-70., 0.)):
                    self.assertEqual(view.hit(drawing, view.to_design(drawing, point)), "e1")
                self.assertIsNone(view.hit(drawing, view.to_design(drawing, (50., -50.))))

    def test_dash_spacing_has_no_out_of_range_or_zero_length_segments(self):
        self.assertEqual(g.leader_segments(()), ())
        self.assertEqual(g.leader_segments(((0., 0.), (0., 0.))), ())
        for end in ((0., 8.), (0., 8.01), (0., 33.), (0., -33.), (33., 0.)):
            segments = g.leader_segments(((0., 0.), end))
            distance = lambda p: (p[0]**2 + p[1]**2)**.5
            for index, (start, stop) in enumerate(segments):
                self.assertAlmostEqual(distance(start), 8*index)
                self.assertGreater(distance(stop), distance(start))
                self.assertLessEqual(distance(stop), distance(end)+1e-8)
                self.assertLessEqual(distance(stop)-distance(start), 4.+1e-8)


class CoreTextOwnershipTests(TestCase):
    def test_dictionary_retain_callbacks_and_reverse_create_release_order(self):
        dictionary_calls, released = [], []
        strings = iter((10, 40))

        def dictionary(_, keys, values, count, key_callbacks, value_callbacks):
            dictionary_calls.append((keys[0], values[0], count, key_callbacks, value_callbacks))
            return 30

        api = (lambda *args: next(strings), released.append, lambda *args: 20,
               dictionary, lambda *args: 50, lambda *args: 60, lambda *args: 42.,
               lambda *args: SimpleNamespace(y=-2., h=10.), 100, 200, 300)
        with patch("drawvoice.metrics._core_text", return_value=api):
            measured = metrics._measure.__wrapped__("synthetic CF fixture", 22)
        self.assertEqual(measured, (42., 3.))
        self.assertEqual(dictionary_calls, [(100, 20, 1, 200, 300)])
        self.assertEqual(released, [60, 50, 40, 30, 20, 10])
