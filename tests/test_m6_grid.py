"""View-only grid contracts: exercise the real projection and layer, never Gemma or the mic."""
import copy
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from drawvoice.board import Board
from drawvoice.export import svg
from drawvoice.geometry import FRAME, H, build_geometry
from drawvoice.grid import DotGrid, MAX_POINTS, project_grid
from drawvoice.persistence import load_board, save_board
from drawvoice.viewport import Viewport

SIZES = ((800, 450), (1280, 720))


def board_with_link():
    b = Board()
    b.apply({"revision": 0, "ops": [
        {"op": "add", "id": "cpu", "kind": "box", "label": "CPU"},
        {"op": "add", "id": "cache", "kind": "box", "label": "Cache", "instances": 3},
        {"op": "connect", "id": "bus", "from": "cpu", "to": "cache", "label": "Fetch"}
    ]})
    return b


class GridProjection(unittest.TestCase):
    def test_pitch_radius_clip_and_world_origin_at_both_sizes(self):
        for size in SIZES:
            scale = size[1] / H
            xs, ys, radius = project_grid((1., 640., 335.), size)
            self.assertEqual(((xs[1] - xs[0])*scale, (ys[1] - ys[0])*scale, radius*scale),
                             (20., 20., 1.))
            self.assertIn(640., xs)
            self.assertIn(335., ys)
            for lo, hi, axis in ((FRAME[0], FRAME[2], xs), (FRAME[1], FRAME[3], ys)):
                self.assertGreaterEqual(min(axis) - radius, lo)
                self.assertLessEqual(max(axis) + radius, hi)

    def test_zoom_pan_and_fit_share_the_graph_transform_on_blank_and_sparse_boards(self):
        for size in SIZES:
            for board in (Board(), board_with_link()):
                layout, view = build_geometry(board), Viewport()
                for v in (view.pan(layout, 9, -13, allow_empty=True),
                          view.zoom_at(layout, 1.5, (570, 310), allow_empty=True), view.fit()):
                    t = v.transform(layout)
                    xs, ys, r = project_grid(t, size)
                    self.assertIn(t[1], xs)
                    self.assertIn(t[2], ys)
                    local = v.to_world(layout, (xs[1], ys[1]))
                    self.assertAlmostEqual(local[0] / (20*r), round(local[0] / (20*r)))
                    self.assertAlmostEqual(local[1] / (20*r), round(local[1] / (20*r)))

    def test_extreme_zoom_and_large_window_bound_grid_buffer_and_preserve_phase(self):
        for w, h in (*SIZES, (5120, 2880)):
            for zoom in (.01, .4, 1., 4., 64.):
                xs, ys, r = project_grid((zoom, -34502.75, 7845.25), (w, h))
                self.assertLessEqual(len(xs)*len(ys), MAX_POINTS)
                step = xs[1] - xs[0]
                self.assertGreaterEqual(step/r, 12.)
                self.assertAlmostEqual((xs[0]+34502.75)/step, round((xs[0]+34502.75)/step))
                self.assertAlmostEqual((ys[0]-7845.25)/step, round((ys[0]-7845.25)/step))
        for size in ((0, 0), (1, 1)):
            xs, ys, _ = project_grid((1., 0., 0.), size)
            self.assertFalse(xs and ys)


class FakeScene:
    def __init__(self):
        self.display = []
    def add(self, item):
        assert item not in self.display
        self.display.append(item)
    def remove(self, item):
        self.display.remove(item)


class Cloud:
    def __init__(self, points, radius):
        self.radius, self.changes, self.count = radius, 0, len(points)
    def set_points(self, points):
        self.count = len(points)
        self.changes += 1
        return self
    def set_radius(self, value):
        self.radius = value
        return self


class GridLayerTest(unittest.TestCase):
    @patch('drawvoice.grid._points', new=lambda xs, ys: range(len(xs)*len(ys)))
    @patch('drawvoice.grid._cloud', side_effect=Cloud)
    def test_single_cached_batch_presentation_toggle_and_nonmutation(self, new_cloud):
        b, scene, layer, view = board_with_link(), FakeScene(), DotGrid(), Viewport()
        baseline, graphic = copy.deepcopy(b), svg(b)
        with tempfile.TemporaryDirectory() as temp:
            f = Path(temp) / "diagram.json"
            save_board(f, b)
            before = f.read_bytes()
            for size in SIZES:
                layout = build_geometry(b)
                hit_point = view.to_design(layout, layout.nodes["cpu"].center)
                for state in (True, False, True):
                    layer.enabled = state
                    for present in (False, True, False):
                        layer.sync(scene, view, layout, size, present)
                        self.assertEqual(len(scene.display), int(state and not present))
                        self.assertEqual(view.hit(layout, hit_point), "cpu")
                shape = scene.display[0]
                level = shape.changes
                for _ in range(60):
                    layer.sync(scene, view, layout, size, False)
                # Reopen the same graph, whose unchanged projected geometry also reuses the buffer.
                layer.sync(scene, view, build_geometry(load_board(f)), size, False)
                self.assertEqual(shape.changes, level)
                panned = view.pan(layout, 12, 18)
                layer.sync(scene, panned, layout, size, False)
                self.assertIs(scene.display[0], shape)
                self.assertEqual(shape.changes, level + 1)
                self.assertEqual(len(b.history), len(baseline.history))
            self.assertEqual(new_cloud.call_count, 1)
            layer.sync(scene, view, layout, (1, 1), False)
            self.assertFalse(scene.display)
            self.assertEqual(svg(b), graphic)
            self.assertEqual(b, baseline)
            save_board(f, b)
            self.assertEqual(f.read_bytes(), before)


@unittest.skipUnless(os.environ.get("DRAWVOICE_TEST_GRID_GL") == "1", "opt-in offscreen GL; no app or model")
class OffscreenGL(unittest.TestCase):
    def test_retina_and_standard_background_and_foreground(self):
        """Check the pinned renderer at 1x/2x without creating a desktop window."""
        import numpy as np
        # ManimGL parses argv at import; the unittest arguments are not app options.
        with patch.object(sys, 'argv', ['manimgl']):
            from manimlib import Camera, Rectangle
            from drawvoice.ui_theme import CHROME_PAPER
            from drawvoice.grid import _cloud, _points
        layout = build_geometry(Board())
        for w, h in SIZES:
            xs, ys, radius = project_grid(Viewport().transform(layout), (w, h))
            for dpi in (1, 2):
                px = w*dpi/1280
                cam = Camera(resolution=(w*dpi,h*dpi), background_color=CHROME_PAPER)
                cloud = _cloud(_points(xs, ys), radius / 90)
                self.assertEqual(len(cloud.get_family()), 1)
                def pixels(*objects):
                    cam.capture(*objects)
                    return np.asarray(cam.get_image())[:,:,:3]
                blank = pixels()
                dots = pixels(cloud)
                changed = np.any(dots != blank, axis=2)
                self.assertGreater(int(changed.sum()), len(xs)*len(ys))
                # Every changed pixel is inside a known grid dot, not just inside the canvas.
                expected = np.zeros_like(changed)
                for y in ys:
                    for x in xs:
                        expected[int((y-radius)*px):int((y+radius)*px)+1,
                                 int((x-radius)*px):int((x+radius)*px)+1] = True
                self.assertFalse(np.any(changed & ~expected))
                for y in ys[::5]:
                    for x in xs[::5]:
                        region = changed[int((y-radius)*px):int((y+radius)*px)+1,
                                         int((x-radius)*px):int((x+radius)*px)+1]
                        self.assertTrue(region.any(), (w, h, dpi, x, y))
                # Opaque foreground geometry occludes grid just as in the native scene.
                box = Rectangle(width=3, height=1, fill_color="#F8F6F0", fill_opacity=1)
                box_only, both = pixels(box), pixels(cloud, box)
                mid = (slice(int((360-30)*px),int((360+30)*px)),
                       slice(int((640-100)*px),int((640+100)*px)))
                self.assertTrue(np.array_equal(box_only[mid], both[mid]))
                self.assertTrue(np.any(box_only != both))

    def test_populated_offscreen_frames_and_grid_cost(self):
        """Scene-group rendering, not a full-app latency or acoustic benchmark."""
        import contextlib
        import time
        from statistics import median
        import numpy as np
        with patch.object(sys, 'argv', ['manimgl']):
            from manimlib import Camera
            from manimlib.config import manim_config
        from drawvoice.render import scene_group
        from drawvoice.ui_theme import CHROME_PAPER
        from drawvoice.grid import _cloud, _points
        b = Board()
        for row in range(3):
            for col in range(4):
                ident = f"n{1+row*4+col}"
                op = dict(op="add", id=ident, kind="box", label=f"Service {row*4+col+1}")
                group = [op]
                if row or col:
                    src = f"n{int(ident[1:])-(1 if col else 4)}"
                    op.update(anchor=src, direction="right" if col else "down")
                    group.append({"op":"connect", "id":"e"+ident[1:], "from":src, "to":ident})
                b.apply({"revision":b.revision, "ops":group})
        layout = build_geometry(b)
        self.assertEqual((len(layout.nodes),len(layout.edges)), (12,11))
        try:
            import psutil
            current_rss = psutil.Process().memory_info
        except ImportError:  # RSS is informational; no new runtime dependency.
            current_rss = None
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as patcher:
            patcher.enter_context(patch.object(tempfile, "tempdir", tmp))
            patcher.enter_context(patch.dict(manim_config.directories, {"cache": tmp, "temporary_storage":tmp}))
            for w, h in SIZES:
                cam = Camera(resolution=(w,h), background_color=CHROME_PAPER)
                group = scene_group(b)
                xs, ys, radius = project_grid(Viewport().transform(layout), (w,h))
                cloud = _cloud(_points(xs,ys),radius/90)
                def capture(enabled):
                    if enabled:
                        cam.capture(cloud, group)
                    else:
                        cam.capture(group)
                capture(False)
                off = np.asarray(cam.get_image())[:,:,:3]
                capture(True)
                on = np.asarray(cam.get_image())[:,:,:3]
                # All strong line/arrow/text pixels stay ink with the grid underneath.
                ink = off.max(axis=2) < 160
                self.assertGreater(ink.sum(), 100)
                self.assertFalse(np.any(on.max(axis=2)[ink] > off.max(axis=2)[ink]+2))
                self.assertGreater(np.any(on != off,axis=2).sum(), len(xs)*len(ys)//2)
                # GPU synchronization includes the draw itself; alternate warmed blocks
                # to avoid giving one mode all the cold frames. RSS includes shared buffers.
                timing = {False:[], True:[]}
                rss = {False:[], True:[]}
                for enabled in (False, True, True, False):
                    for n in range(22):
                        tic=time.perf_counter_ns()
                        capture(enabled)
                        cam.ctx.finish()
                        if n>=2:
                            timing[enabled].append((time.perf_counter_ns()-tic)/1e6)
                    if current_rss:
                        rss[enabled].append(current_rss().rss/1048576)
                for flag in (False,True):
                    lat=timing[flag]
                    print(f"grid {w}x{h} {'on' if flag else 'off'}: n={len(lat)}, "
                          f"median={median(lat):.3f} ms p95={np.percentile(lat,95):.3f} ms, "
                          f"RSS range MiB={[round(x,1) for x in rss[flag]]}; "
                          f"grid vertex bytes={cloud.data.nbytes if flag else 0}")
