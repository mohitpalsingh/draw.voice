"""Exercise the production chrome paint method without pretending to render pixels."""
import ast
import inspect
import textwrap
import unittest
from types import SimpleNamespace as NS

from drawvoice import app, ui_theme as ui
from drawvoice.controller import Controller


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


class Text(Shape):
    def __init__(self, text, **kw):
        super().__init__(text, **kw)
        self.text, self.width = text, len(text) * .12  # deterministic test glyph, not optical proof
    def get_width(self):
        return self.width
    def set_width(self, width):
        self.width = width
        return self


class Chrome(unittest.TestCase):
    def setUp(self):
        tree = ast.parse(inspect.getsource(app.run_app))
        method = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == 'refresh_strip')
        self.ctl = NS(**{k:v for k, v in vars(Controller()).items() if k in ('partial','last_transcript','phase','status')},
                      exact_label_prompt=None, choice_ids=(), awaiting_label=False,
                      architecture=False, reviewable_proposal=lambda: None)
        self.original = self.ctl.status
        self.ed = NS(ticket=None, text='', message=None, sync=lambda _: None)
        self.canvas = NS(label_editor=self.ed, presenting=False, draft='', input_rejected=False,
                         capture=False, capture_ready=False, ptt_finishing=False, ptt_held=False,
                         worker_notice=None, chrome=None, chrome_key=None, buttons={},
                         remove=lambda _: None, add=lambda _: None)
        self.planner = NS(state='ready')
        env = dict(ctl=self.ctl, planner=self.planner, fixture_png=None, np=NS(array=tuple),
                   VGroup=Shape, Text=Text, Rectangle=Shape, RoundedRectangle=RoundedRectangle,
                   Line=Shape, ui=ui, PAPER=ui.CHROME_PAPER, INK=ui.CHROME_INK, textwrap=textwrap,
                   _FOOTER_TARGETS=app._FOOTER_TARGETS, _FOOTER_Y=app._FOOTER_Y,
                   _BUTTON_HEIGHT=app._BUTTON_HEIGHT, _button_bounds=app._button_bounds)
        # Substitute only glyph creation and its font lookup, not application state or layout.
        env['ui'] = NS(**{k:getattr(ui,k) for k in vars(ui) if k.isupper()}, face=lambda role:ui.FAMILIES[role][0])
        exec(compile(ast.Module(body=[method],type_ignores=[]), '<production chrome>', 'exec'), env)
        self.refresh = lambda:env['refresh_strip'](self.canvas)

    def text(self):
        self.refresh()
        return {o.text:o for o in self.canvas.chrome.children if isinstance(o, Text)}

    def test_one_idle_instruction_without_rewriting_controller_or_input(self):
        prompt = 'Type a command, or turn on the mic'
        self.assertTrue({prompt, 'Ready.'} <= self.text().keys())
        self.assertNotIn(self.original, self.text())
        self.assertEqual(self.ctl.status, self.original)
        cached = self.canvas.chrome
        self.assertIn('Ready.', self.text())
        self.assertIs(self.canvas.chrome, cached)
        # Even a real utterance identical to the placeholder is not idle.
        for obj, key in ((self.canvas,'draft'), (self.ctl,'partial'), (self.ctl,'last_transcript')):
            with self.subTest(key=key):
                setattr(obj, key, prompt)
                self.assertTrue({prompt,self.original} <= self.text().keys())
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
        for capture,ready,finishing,badge,prompt in (
                (True,False,False,'MIC STARTING','Waiting for the local microphone…'),
                (True,True,False,'MIC ON','Listening for your next command…'),
                (True,True,True,'MIC CLOSING','Finishing the spoken command…')):
            with self.subTest(badge=badge):
                self.canvas.capture, self.canvas.capture_ready, self.canvas.ptt_finishing = capture,ready,finishing
                self.assertTrue({badge,prompt,self.original} <= self.text().keys())

    def test_rules_align_with_text_and_outer_action_borders(self):
        title = self.text()['draw.voice']
        rules = [r for r in self.canvas.chrome.children if r.kw.get('stroke_color') == ui.RULE]
        self.assertEqual(len(rules),2)
        for name,rule in zip(('mic','stop'),rules):
            self.assertAlmostEqual(rule.args[0][0], title.at[0] - title.width / 2)
            self.assertAlmostEqual(rule.args[1][0], self.canvas.buttons[name][1])
            self.assertEqual(rule.kw['stroke_width'], ui.DIVIDER_STROKE)
        self.assertEqual([r.args[0][1] for r in rules], [3.14,-2.70])

    def test_friday_wordmark_and_controls(self):
        texts = self.text()
        title = texts['draw.voice']
        self.assertEqual(title.kw['font'], 'Helvetica Neue')
        self.assertEqual(title.kw['weight'], 'ultrabold')
        self.assertLess(int(title.kw['global_config']['letter_spacing']), 0)
        self.assertEqual(title.kw['fill_color'], '#24212D')
        self.assertEqual(title.kw['t2c'], {'.': '#7051DB'})
        self.assertEqual(self.canvas.chrome.children[0].kw['fill_color'], '#F4F1E9')
        meta = next(t for t in texts.values() if t.at[1] == 3.57)
        self.assertEqual(meta.kw['font'], 'Menlo')

        def action(name):
            t = self.text()[name]
            box = next(o for o in self.canvas.chrome.children
                       if isinstance(o, RoundedRectangle) and o.at == t.at)
            self.assertAlmostEqual(box.kw['corner_radius'], .10)
            self.assertEqual(t.kw['weight'], 'semibold')
            return box.kw['fill_color'], t.kw['fill_color']

        self.assertEqual(action('Present'), ('#211E2B', '#FFFFFF'))
        self.assertEqual(action('Describe'), ('#FFFFFF', '#24212D'))
        self.assertEqual(action('Stop'), ('#FFFFFF', ui.RUST))
        self.canvas.capture = self.canvas.capture_ready = True
        self.assertEqual(action('MIC ON'), (ui.MIC_WASH, ui.FOREST))

    def test_all_painted_actions_coincide_with_original_targets(self):
        self.ctl.exact_label_prompt = object()
        self.text()
        defs = {'present':(3.66,3.61,1.50),'mic':(5.85,3.61,2.08),
                'describe':(1.63,3.61,1.86),
                'label_field':(1.03,-3.25,1.90), 'fit':(2.78,-3.25,1.10),
                'undo':(4.22,-3.25,1.32),'stop':(6.05,-3.25,1.44)}
        edges = [r for r in self.canvas.chrome.children if r.kw.get('stroke_width')==ui.CONTROL_STROKE]
        self.assertEqual(set(self.canvas.buttons), set(defs))
        self.assertEqual(len(edges), len(defs))
        for name,(cx,cy,w) in defs.items():
            want = (cx-w/2,cx+w/2,cy-.26,cy+.26)
            self.assertEqual(self.canvas.buttons[name], want)
            box = next(r for r in edges if r.at[:2]==(cx,cy))
            self.assertIsInstance(box, RoundedRectangle)
            self.assertEqual((box.kw['width'],box.kw['height']), (w,.52))
        self.assertLess(self.canvas.buttons['undo'][0]-self.canvas.buttons['fit'][1],
                        self.canvas.buttons['stop'][0]-self.canvas.buttons['undo'][1])

    def test_field_and_help_align_and_keep_safe_padding(self):
        self.ed.ticket = NS(question=NS(kind='box'))
        self.ed.text = 'x'*80
        texts = self.text()
        field = next(r for r in self.canvas.chrome.children if r.kw.get('stroke_width')==ui.FIELD_STROKE)
        self.assertIsInstance(field, RoundedRectangle)
        self.assertEqual(field.kw['fill_color'], ui.FIELD_WASH)
        field_left = field.at[0]-field.kw['width']/2
        field_right = field.at[0]+field.kw['width']/2
        for label in ('Label for new box','Return draws · Commands discards'):
            self.assertAlmostEqual(texts[label].at[0]-texts[label].width/2, field_left)
        t = texts[self.ed.text]
        self.assertAlmostEqual(t.at[0]-t.width/2-field_left, .14)
        self.assertAlmostEqual(field_right-t.at[0]-t.width/2, .14)
        self.assertLess(field_right, self.canvas.buttons['label_field'][0])
        self.assertIn('Commands', texts)
        self.ed.message = 'Label field closed. Return to commands.'
        self.assertIn(self.ed.message, self.text())
        self.assertNotIn(self.ed.text, self.text())
