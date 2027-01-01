"""Synthetic exact-label recovery and footer layout. No native view, model or mic."""
import ast
from dataclasses import replace
import inspect
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from drawvoice.app import ExactLabelEditor, _FOOTER_TARGETS, _FOOTER_Y, _button_bounds, run_app
from drawvoice.board import Board
from drawvoice.controller import Controller, CONFIRM_SECONDS, MAX_CHARS
from drawvoice.geometry import FRAME, W, H
from drawvoice.viewport import WORLD, from_scene
from drawvoice.voice import VoiceEvent


class _SimulatedCommands(unittest.TestCase):
    def setUp(self):
        self.now=0
        self.c=Controller(clock=lambda:self.now, whole_turn=False)
        self.requests=[]

    def route(self):
        r=self.c.route(self.c.advance(),worker_ready=True)
        if r is not None:
            self.requests.append(r)
        return r

    def final(self,text,seq):
        self.c.receive(VoiceEvent(73,"final",seq,text))
        return self.route()

    def typed(self,text):
        self.c.submit(text)
        return self.route()

    def answer(self,req,text):
        self.assertIsNotNone(req)
        return self.c.model_result(req,json.dumps({"command":text}))


class ExactLabelFieldTests(_SimulatedCommands):
    def field(self,*,stack=False,voice_turn=None):
        text="Draw a stack" if stack else "Draw a box"
        request=self.typed(text) if voice_turn is None else self.final(text,voice_turn)
        self.assertFalse(self.answer(request,"NONE"))
        self.assertTrue(self.c.awaiting_label)
        self.assertIsNone(self.c.staged)
        shown_prompt=self.c.exact_label_prompt
        self.assertIsNotNone(shown_prompt)
        self.assertIsNone(self.c.open_exact_label_field(replace(shown_prompt)))
        field=self.c.open_exact_label_field(shown_prompt)
        self.assertIsNotNone(field)
        self.assertFalse(hasattr(field,"text"))
        return field

    def test_exact_multiword_field_only_stages_then_one_frame_and_undo(self):
        field=self.field(stack=True)
        with patch("drawvoice.planner_contract.make_gemma_request",side_effect=AssertionError),patch(
                "drawvoice.experiment_d.compile_reply",side_effect=AssertionError):
            self.assertTrue(self.c.submit_exact_label(field,"Look before leap"))
        self.assertFalse(self.c.awaiting_label)
        self.assertFalse(self.c.submit_exact_label(field,"Another"))
        self.assertEqual(len(self.requests),1)
        self.assertEqual(self.c.board.history,[])
        self.assertFalse(self.c.board.nodes)
        token=self.c.staged[0]
        self.assertTrue(self.c.preflight_frame(token))
        self.assertTrue(self.c.ack(token))
        self.assertFalse(self.c.ack(token))
        self.assertEqual((len(self.c.board.history), self.c.board.nodes["n1"]["label"],
                          self.c.board.nodes["n1"]["instances"]), (1,"Look before leap",3))
        self.assertIsNone(self.typed("undo"))
        self.assertTrue(self.c.ack(self.c.staged[0]))
        self.assertFalse(self.c.board.nodes)

    def test_command_like_text_is_data_but_does_not_run_the_command(self):
        self.assertTrue(self.answer(self.typed("Draw a box named API"),"BOX API"))
        self.assertTrue(self.c.ack(self.c.staged[0]))
        field=self.field()
        self.assertTrue(self.c.submit_exact_label(field,"Delete API"))
        self.assertTrue(self.c.ack(self.c.staged[0]))
        self.assertEqual([n["label"] for n in self.c.board.nodes.values()],["API","Delete API"])
        self.assertEqual(len(self.requests), 2)

    def test_invalid_literal_consumes_only_that_field(self):
        for bad in ("", " leading", "line\nbreak", 'a "quote"', "x"*81):
            with self.subTest(bad=bad):
                field=self.field()
                self.assertFalse(self.c.submit_exact_label(field,bad))
                self.assertFalse(self.c.submit_exact_label(field,"CPU"))
                self.assertFalse(self.c.awaiting_label)
                self.assertEqual(self.c.board.history,[])

    def test_new_drawing_and_speech_keep_model_first(self):
        self.c.begin(73)
        field=self.field(voice_turn=1)
        req=self.final('Label it "Look before leap"',2)
        self.assertEqual(json.loads(req.wire)["transcript"],'Label it "Look before leap"')
        self.assertFalse(self.c.submit_exact_label(field,"waiting"))
        self.assertEqual(req.missing_label_kind,"box")
        self.assertTrue(self.answer(req,"BOX Look before leap"))
        self.assertTrue(self.c.ack(self.c.staged[0]))
        self.assertEqual((self.c.session,self.c.phase,self.c.speech_paused),(73,"listening",False))

    def test_old_field_cannot_consume_new_question(self):
        first=self.field()
        self.typed("Clear the board")
        next=self.field(stack=True)
        self.assertFalse(self.c.submit_exact_label(first,"First"))
        self.assertTrue(self.c.submit_exact_label(next,"Second"))
        self.assertTrue(self.c.ack(self.c.staged[0]))
        self.assertEqual(self.c.board.nodes["n1"]["label"],"Second")

    def test_stop_esc_undo_open_doc_revision_session_and_expiry(self):
        for cancel in ("stop","esc","undo","clear","open","revision","session","expiry","dropped"):
            with self.subTest(cancel=cancel):
                self.setUp()
                self.c.begin(73)
                field=self.field(voice_turn=1)
                if cancel in ("stop","undo","clear"):
                    self.typed(cancel)
                elif cancel=="esc":
                    self.c.cancel()
                elif cancel=="open":
                    open_stage=self.c.board.stage_open(Board())
                    self.assertTrue(self.c.stage_host(open_stage,replacing=True))
                elif cancel=="revision":
                    self.c.board.apply({"revision":0,"ops":[{"op":"add","id":"n1","kind":"box","label":"API"}]})
                elif cancel=="session":
                    self.c.end_capture(73)
                elif cancel=="dropped":
                    self.c.receive(VoiceEvent(73,"turn_dropped",2))
                else:
                    self.now=CONFIRM_SECONDS
                snap=self.c.board.snapshot()
                self.assertFalse(self.c.submit_exact_label(field,"Late Name"))
                self.assertEqual(self.c.board.snapshot(),snap)

    def test_fresh_before_frame_and_reject_on_expiry_error_or_supersession(self):
        for case in ("time", "end_capture", "frame_error", "apply", "new", "stop"):
            with self.subTest(case=case):
                self.setUp()
                self.c.begin(73)
                field=self.field()  # typed origin under open voice capture
                self.assertTrue(self.c.submit_exact_label(field,"Full Name"))
                token=self.c.staged[0]
                self.assertTrue(self.c.preflight_frame(token))
                if case=="time":
                    self.now=CONFIRM_SECONDS
                elif case=="end_capture":
                    self.c.end_capture(73)
                elif case in ("apply","stop"):
                    self.typed(case)
                elif case=="new":
                    r=self.typed("Draw a box called New")
                    self.assertIsNotNone(r)
                self.assertFalse(self.c.ack(token,error="render failure" if case=="frame_error" else None))
                self.assertEqual(self.c.board.history,[])
                self.assertFalse(self.c.board.nodes)

    def test_no_field_from_absent_compound_conflicting_or_read_requests(self):
        for phrase in ("What boxes are on my diagram?", "Show me the existing box",
                       "Draw a box and connect X to Y", "Draw two boxes", "Draw a circle",
                       "Don't draw a box", "Connect Client to Missing"):
            with self.subTest(phrase=phrase):
                r=self.typed(phrase)
                self.assertFalse(self.answer(r,"BOX Relay"))
                self.assertIsNone(self.c.open_exact_label_field(self.c.exact_label_prompt))
                self.assertFalse(self.c.submit_exact_label(None,"No action"))
                self.assertEqual(self.c.board.history,[])


class ExactLabelEditorTests(_SimulatedCommands):
    def question(self):
        req = self.typed("Draw a stack")
        self.assertFalse(self.answer(req, "STACK fabricated"))
        return self.c.exact_label_prompt

    def test_editor_blank_and_deliberate_submission(self):
        editor = ExactLabelEditor()
        self.assertFalse(editor.open(self.c, None))
        prompt = self.question()
        self.assertIsNone(editor.ticket)  # no focus taken by opening the question
        self.assertTrue(editor.open(self.c, prompt))
        self.assertEqual(editor.text, "")
        editor.type_text(self.c, "Look before leap.")
        editor.backspace(self.c)
        editor.type_text(self.c, "\r")  # macOS emits an on_text before the Return key event
        self.assertFalse(self.c.board.nodes)
        self.assertTrue(editor.submit(self.c))
        self.assertIsNone(editor.ticket)
        self.assertEqual(editor.text, "")
        self.assertTrue(self.c.ack(self.c.staged[0]))
        self.assertEqual(self.c.board.nodes["n1"]["label"], "Look before leap")

    def test_expiry_and_new_command_keep_late_input_in_the_closed_field(self):
        for case in ("expiry", "new command", "stop/blur", "cancel button"):
            with self.subTest(case=case):
                self.setUp()
                editor = ExactLabelEditor()
                self.assertTrue(editor.open(self.c, self.question()))
                editor.type_text(self.c, "delete")
                if case == "new command":
                    request = self.typed("Draw a box labeled CPU")
                    self.assertEqual(request.transcript, "Draw a box labeled CPU")
                elif case == "expiry":
                    self.now += CONFIRM_SECONDS
                    self.c.expire_model()
                elif case == "cancel button":
                    editor.cancel(self.c)
                    self.assertIsNone(self.c.exact_label_prompt)
                else:
                    self.c.cancel()
                editor.type_text(self.c, " the board")
                self.assertEqual(editor.text, "")
                self.assertFalse(editor.submit(self.c))
                self.assertIsNone(editor.ticket)
                self.assertFalse(self.c.board.nodes)
                if case == "new command":
                    # The new command still reaches the worker and isn't
                    # cancelled by closing the stale field.
                    self.assertTrue(self.answer(request, "BOX CPU"))
                    self.assertTrue(self.c.ack(self.c.staged[0]))

    def test_invalid_paste_discards_entire_label_and_cannot_prefix_submit(self):
        for value in ("\nclear", "X"*81):
            with self.subTest(value=value):
                self.setUp()
                editor = ExactLabelEditor()
                self.assertTrue(editor.open(self.c, self.question()))
                editor.type_text(self.c, "Relay")
                editor.paste(self.c, value)
                self.assertFalse(self.c.awaiting_label)
                self.assertEqual(editor.text, "")
                editor.type_text(self.c, "Replace")
                self.assertFalse(editor.submit(self.c))
                self.assertFalse(self.c.board.nodes)

    def test_click_from_old_render_cannot_open_new_questions_field(self):
        editor = ExactLabelEditor()
        first = self.question()
        self.typed("undo")
        new = self.question()
        self.assertIsNot(first, new)
        self.assertFalse(editor.open(self.c, first))
        self.assertTrue(editor.open(self.c, new))
        self.assertEqual(editor.text, "")

    def test_blur_and_background_paint_cannot_send_late_keys_to_command_editor(self):
        # Run the actual input callbacks with inert collaborators. Importing
        # or executing Canvas.run would require native window/audio services.
        app = ast.parse(inspect.getsource(run_app)).body[0]
        canvas = next(method for method in app.body if isinstance(method, ast.ClassDef)
                      and method.name == "Canvas")
        names = {"stop", "on_deactivate", "on_activate", "on_text", "paste_text",
                 "submit", "on_key_press", "draw_idle_frame"}
        callbacks = ast.ClassDef(name="HeadlessCanvas", bases=[], keywords=[], decorator_list=[],
                                 type_params=[], body=[m for m in canvas.body
                                                       if getattr(m, "name", None) in names])
        tree = ast.fix_missing_locations(ast.Module(body=[callbacks], type_ignores=[]))
        fake_mic = SimpleNamespace(stop=lambda: None)
        env = {"ctl":self.c, "voice":fake_mic, "MAX_CHARS":MAX_CHARS,
               "key":SimpleNamespace(ESCAPE=1)}
        exec(compile(tree, "<Canvas input callbacks>", "exec"), env)
        c = env["HeadlessCanvas"]()
        c.focused, c.presenting, c.input_rejected = True, False, False
        c.focus_generation = 0
        c.draft = ""
        c.label_editor = ExactLabelEditor()
        c.pump, c.retire_stale_request = self.route, lambda: None
        c.update_frame = lambda *args, **kwargs: None
        self.assertTrue(c.label_editor.open(self.c, self.question()))
        c.on_text("Old label")
        c.on_deactivate()
        c.shown_closed_label_ticket = c.label_editor.ticket  # as set by refresh_strip
        c.draw_idle_frame()  # a background paint cannot acknowledge the notice
        self.assertTrue(c.label_editor.awaiting_blur_paint)
        c.on_activate()
        c.on_text("Draw a box named Ghost")
        c.submit()  # a queued Return from the previous still-visible field
        c.paste_text("Draw a box named Ghost")
        c.submit()
        self.assertEqual(c.draft, "")
        self.assertEqual(c.label_editor.text, "")
        self.assertIsNotNone(c.label_editor.ticket)
        self.assertEqual(len(self.requests), 1)  # only the original missing-label turn
        self.assertIsNone(self.c.model_request)
        self.assertIsNone(self.c.staged)
        self.assertEqual(self.c.board.history,[])

        c.shown_closed_label_ticket = None
        c.draw_idle_frame()  # a focused frame without this notice isn't enough
        self.assertTrue(c.label_editor.awaiting_blur_paint)
        c.shown_closed_label_ticket = c.label_editor.ticket
        c.draw_idle_frame()  # a focused frame presenting the same closed notice
        self.assertFalse(c.label_editor.awaiting_blur_paint)
        c.on_activate()  # another activation must rearm the visible-notice fence
        self.assertTrue(c.label_editor.awaiting_blur_paint)
        c.draw_idle_frame()
        c.submit()  # deliberate return to commands, not a label or model submission
        self.assertIsNone(c.label_editor.ticket)
        c.on_text("Draw a box named Real")
        c.submit()
        self.assertEqual(self.requests[-1].transcript, "Draw a box named Real")
        self.assertTrue(self.answer(self.requests[-1], "BOX Real"))
        self.assertTrue(self.c.ack(self.c.staged[0]))
        self.assertEqual([node["label"] for node in self.c.board.nodes.values()], ["Real"])

        self.assertTrue(c.label_editor.open(self.c, self.question()))
        c.on_deactivate()
        c.on_activate()
        c.on_key_press(1, 0)  # physical Escape is still a deliberate Stop
        self.assertIsNone(c.label_editor.ticket)
        self.assertIsNone(self.c.exact_label_prompt)


class ExactLabelFooterTests(unittest.TestCase):
    def test_label_hit_target_does_not_cover_canvas_prompt_or_other_controls(self):
        x,w = _FOOTER_TARGETS["label_field"]
        l,r,b,t = _button_bounds(x,_FOOTER_Y,w)
        self.assertGreater(from_scene((l,t))[1], FRAME[3])
        self.assertGreater(l, 0)  # left text edge -6.70 plus its max width 6.70
        self.assertGreater(from_scene((r,b))[1], FRAME[3])
        self.assertLess(from_scene((r,b))[1], H)
        for name,(x,w) in _FOOTER_TARGETS.items():
            if name != "label_field":
                self.assertLess(r,_button_bounds(x,_FOOTER_Y,w)[0])
        for width,height in ((800,450),(1280,720)):
            self.assertGreaterEqual((r-l)*WORLD*width/W,100)
            self.assertGreaterEqual((t-b)*WORLD*height/H,29)


if __name__ == "__main__": unittest.main()
