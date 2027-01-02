"""Exercise the production chrome builder and Canvas.refresh_strip without pretending to render pixels."""
import ast
import inspect
import time
import unittest
from types import SimpleNamespace as NS

from drawvoice import app, ui_chrome, ui_theme as ui
from drawvoice.controller import Controller
from drawvoice.ui_state import UIState, zoom_percent


class Shape:
    def __init__(self, *args, **kw):
        self.args, self.kw, self.at, self.children = args, kw, (0, 0, 0), []

    def move_to(self, xyz):
        self.at = tuple(xyz)
        return self

    def add(self, *shapes):
        self.children.extend(shapes)
        return self

    def set_z_index(self, _):
        return self


class RoundedRectangle(Shape):
    pass


class DotShape(Shape):
    pass


class Text(Shape):
    def __init__(self, text, **kw):
        super().__init__(text, **kw)
        self.text, self.width = text, len(text) * 0.12  # deterministic test glyph, not optical proof

    def get_width(self):
        return self.width

    def set_width(self, width):
        self.width = width
        return self


def test_primitives():
    return ui_chrome.ChromePrimitives(
        group=Shape,
        text=Text,
        rect=Shape,
        rounded_rect=RoundedRectangle,
        line=Shape,
        dot=lambda r, color: DotShape(radius=r, fill_color=color),
        point=tuple,
        face=lambda role: ui.FAMILIES[role][0],
    )


class Chrome(unittest.TestCase):
    def setUp(self):
        tree = ast.parse(inspect.getsource(app.run_app))
        method = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == 'refresh_strip')
        self.ctl = NS(**{k: v for k, v in vars(Controller()).items() if k in ('partial', 'last_transcript', 'phase', 'status')},
                      architecture=False, review=None, reviewable_proposal=lambda: None)
        self.original = self.ctl.status
        self.canvas = NS(presenting=False, draft='', input_rejected=False, focused=True,
                         capture=False, capture_ready=False, ptt_finishing=False, ptt_held=False,
                         grid=NS(enabled=True), worker_notice=None, chrome=None, chrome_key=None, buttons={},
                         ui_state=UIState(), _chrome_primitives=test_primitives(),
                         remove=lambda _: None, add=lambda _: None)
        self.planner = NS(state='ready')
        env = dict(
            ctl=self.ctl, planner=self.planner, time=time,
            ChromeSnapshot=ui_chrome.ChromeSnapshot,
            build_chrome=ui_chrome.build_chrome,
            build_reflow_sheet=ui_chrome.build_reflow_sheet,
            chrome_signature=ui_chrome.chrome_signature,
            manim_primitives=test_primitives,
            mic_badge_text=ui_chrome.mic_badge_text,
            UIState=UIState,
            zoom_percent=zoom_percent,
            scene_group=lambda *a, **k: Shape(),
        )
        exec(compile(ast.Module(body=[method], type_ignores=[]), '<production chrome>', 'exec'), env)
        self.refresh = lambda: env['refresh_strip'](self.canvas)

    def text(self):
        self.refresh()
        return {o.text: o for o in self.canvas.chrome.children if isinstance(o, Text)}

    def test_one_idle_instruction_without_rewriting_controller_or_input(self):
        prompt = 'Type a command, or turn on the mic'
        self.assertTrue({prompt, 'Ready.'} <= self.text().keys())
        self.assertNotIn(self.original, self.text())
        self.assertEqual(self.ctl.status, self.original)
        cached = self.canvas.chrome
        self.assertIn('Ready.', self.text())
        self.assertIs(self.canvas.chrome, cached)
        # Even a real utterance identical to the placeholder is not idle.
        for obj, key in ((self.canvas, 'draft'), (self.ctl, 'partial'), (self.ctl, 'last_transcript')):
            with self.subTest(key=key):
                setattr(obj, key, prompt)
                self.assertTrue({prompt, self.original} <= self.text().keys())
                setattr(obj, key, '')
                self.assertIn('Ready.', self.text())

    def test_non_idle_status_and_recovery_stay_verbatim(self):
        for s in (app._REOPEN, 'Selected n1.', 'Saved this diagram locally.', 'Another readiness message.'):
            with self.subTest(s=s):
                self.ctl.status = s
                self.ctl.phase = 'error' if s == app._REOPEN else 'ready'
                self.assertIn(s, self.text())
        self.ctl.phase, self.ctl.status = 'error', self.original
        self.assertIn(self.original, self.text())
        self.ctl.phase = 'ready'
        self.canvas.presenting = True
        self.assertTrue({'Edit', 'Presenting', self.original} <= self.text().keys())
        self.assertNotIn('Undo', self.text())
        self.assertNotIn('Type a command, or turn on the mic', self.text())
        self.canvas.presenting = False
        for capture, ready, finishing, badge, prompt in (
                (True, False, False, 'MIC STARTING', 'Waiting for the local microphone…'),
                (True, True, False, 'MIC ON', 'Listening for your next command…'),
                (True, True, True, 'MIC CLOSING', 'Finishing the spoken command…')):
            with self.subTest(badge=badge):
                self.canvas.capture, self.canvas.capture_ready, self.canvas.ptt_finishing = capture, ready, finishing
                self.assertTrue({badge, prompt, self.original} <= self.text().keys())

    def test_rules_align_with_text_and_outer_action_borders(self):
        title = self.text()['draw.voice']
        rules = [r for r in self.canvas.chrome.children
                 if r.kw.get('stroke_color') == ui.RULE and r.kw.get('stroke_width') == ui.DIVIDER_STROKE]
        self.assertEqual(len(rules), 2)
        for name, rule in zip(('mic', 'stop'), rules):
            self.assertAlmostEqual(rule.args[0][0], title.at[0] - title.width / 2)
            self.assertAlmostEqual(rule.args[1][0], self.canvas.buttons[name][1])
            self.assertEqual(rule.kw['stroke_width'], ui.DIVIDER_STROKE)
        self.assertEqual([r.args[0][1] for r in rules], [3.14, -2.70])

    def test_editorial_wordmark_and_control_surfaces(self):
        texts = self.text()
        title = texts['draw.voice']
        self.assertEqual(title.kw['font'], 'Charter')
        self.assertEqual(title.kw['weight'], 'bold')
        self.assertLess(int(title.kw['global_config']['letter_spacing']), 0)
        self.assertEqual(title.kw['fill_color'], ui.CHROME_INK)
        self.assertEqual(title.kw['t2c'], {'.': ui.PERIOD})
        self.assertEqual(self.canvas.chrome.children[0].kw['fill_color'], ui.CHROME_PAPER)
        meta = next(t for t in texts.values() if t.at[1] == 3.57)
        self.assertEqual(meta.kw['font'], 'Menlo')

        def action(name, key):
            texts_now = self.text()
            t = texts_now[name]
            l, r, b, top = self.canvas.buttons[key]
            cx, cy = (l + r) / 2, (b + top) / 2
            box = next(o for o in self.canvas.chrome.children
                       if isinstance(o, RoundedRectangle)
                       and o.kw.get('stroke_width') == ui.CONTROL_STROKE
                       and abs(o.at[0] - cx) < 1e-6 and abs(o.at[1] - cy) < 1e-6)
            self.assertAlmostEqual(box.kw['corner_radius'], ui.CONTROL_RADIUS)
            self.assertEqual(t.kw['weight'], 'semibold')
            self.assertEqual(t.kw['font'], 'Avenir Next')
            return box.kw['fill_color'], t.kw['fill_color']

        self.assertEqual(action('Present', 'present'), (ui.PRIMARY_FILL, ui.CONTROL_FILL))
        self.assertEqual(action('Describe', 'describe'), (ui.CONTROL_FILL, ui.CHROME_INK))
        self.assertEqual(action('Stop', 'stop'), (ui.CONTROL_FILL, ui.RUST))
        self.canvas.capture = self.canvas.capture_ready = True
        self.assertEqual(action('MIC ON', 'mic'), (ui.MIC_WASH, ui.FOREST))

    def test_all_painted_actions_coincide_with_original_targets(self):
        self.text()
        defs = {'present': (3.66, 3.61, 1.50), 'mic': (5.85, 3.61, 2.08),
                'describe': (1.63, 3.61, 1.86), 'grid': (-0.13, 3.61, 1.18), 'about': (-1.50, 3.61, 1.04),
                'fit': (2.78, -3.25, 1.10),
                'undo': (4.22, -3.25, 1.32), 'stop': (6.05, -3.25, 1.44)}
        edges = [r for r in self.canvas.chrome.children
                 if isinstance(r, RoundedRectangle) and r.kw.get('stroke_width') == ui.CONTROL_STROKE
                 and r.kw.get('height') == ui_chrome.BUTTON_HEIGHT]
        self.assertEqual(set(self.canvas.buttons), set(defs))
        self.assertEqual(len(edges), len(defs))
        for name, (cx, cy, w) in defs.items():
            want = (cx - w / 2, cx + w / 2, cy - 0.26, cy + 0.26)
            self.assertEqual(self.canvas.buttons[name], want)
            box = next(r for r in edges if r.at[:2] == (cx, cy))
            self.assertIsInstance(box, RoundedRectangle)
            self.assertEqual((box.kw['width'], box.kw['height']), (w, 0.52))
        self.assertLess(self.canvas.buttons['undo'][0] - self.canvas.buttons['fit'][1],
                        self.canvas.buttons['stop'][0] - self.canvas.buttons['undo'][1])

    def test_no_retired_exact_label_field_or_alternate_runtime_controls(self):
        self.text()
        self.assertNotIn('label_field', self.canvas.buttons)
        self.assertNotIn('Type label', self.text())
