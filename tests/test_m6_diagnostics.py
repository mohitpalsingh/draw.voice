"""Content-free receipts, launch isolation and artifact identity. No model/mic/window."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from drawvoice import build_info, planner
from drawvoice.controller import Controller, ModelDiagnostic
from drawvoice.diagnostic_receipt import diagnostic_receipt
from drawvoice.voice import VoiceEvent


class Diagnostics(TestCase):
    def setUp(self):
        self.c = Controller(clock=lambda: 0.)
        self.identity = build_info.BuildIdentity("test-build", json.dumps({
            "model_expected_sha256": "pinned", "git_commit": "test"}))

    def receipt(self, state="ready"):
        return diagnostic_receipt(self.identity, self.c.last_diagnostic,
                                  mode="describe" if self.c.architecture else "commands", model_state=state)

    def stage(self, text="Draw a box labelled RAM"):
        self.assertTrue(self.c.submit(text))
        request = self.c.route(self.c.advance(), worker_ready=True)
        self.assertTrue(self.c.model_result(request, json.dumps({"v":"plan","ops":["BOX RAM"]})))
        return self.c.staged[0]

    def test_dispatch_and_speech_failure_are_distinct_without_content(self):
        self.assertTrue(self.c.submit("private text"))
        self.assertIsNone(self.c.route(self.c.advance(), worker_ready=False))
        r = self.receipt("failed")
        self.assertEqual((r["build_id"], r["input_channel"], r["stage"], r["reason"], r["attempt"]),
                         ("test-build", "typed", "dispatch", "worker-not-ready", None))
        self.assertEqual(r["worker_verified_model_sha256"], "unknown")
        self.assertNotIn("private text", json.dumps(r))
        self.c.begin(7)
        self.c.receive(VoiceEvent(7, "error", text="private microphone error"))
        r = self.receipt("unavailable")
        self.assertEqual((r["input_channel"], r["stage"], r["reason"]), ("voice", "input", "voice-unavailable"))
        self.assertNotIn("private microphone error", json.dumps(r))

    def test_render_failure_and_acknowledged_frame_differ(self):
        token = self.stage()
        self.assertFalse(self.c.ack(token, error="private render details"))
        r = self.receipt()
        self.assertEqual((r["stage"], r["reason"], r["attempt"], r["input_channel"]),
                         ("presentation", "frame-failed", 1, "typed"))
        self.assertEqual(r["worker_verified_model_sha256"], "pinned")
        self.assertFalse(self.c.board.nodes)
        self.assertNotIn("private render details", json.dumps(r))
        token = self.stage()
        self.assertTrue(self.c.ack(token))
        self.assertEqual(self.receipt()["reason"], "frame-acknowledged")
        self.assertFalse(self.c.ack(token))  # stale ACK cannot overwrite the latest receipt
        self.assertEqual(self.receipt()["reason"], "frame-acknowledged")

    def test_startup_states_are_explicit_before_any_input(self):
        for state in ("cold", "starting", "ready", "busy", "failed", "unavailable"):
            r = self.receipt(state)
            self.assertEqual((r["stage"], r["reason"], r["input_channel"]),
                             ("startup", "worker-" + state, "unknown"))
            self.assertEqual(r["worker_verified_model_sha256"] == "pinned", state in ("ready", "busy"))

    def test_model_receipt_sanitizes_unexpected_fields(self):
        d = ModelDiagnostic("commands", 2, "raw text with secrets", "other", "other")
        r = diagnostic_receipt(self.identity, d, mode="other", model_state="other")
        self.assertEqual((r["reason"], r["stage"], r["input_channel"], r["mode"], r["model_state"]),
                         ("unknown",) * 5)
        self.assertEqual(r["attempt"], 2)

    def test_actual_speech_binary_and_plist_affect_identity(self):
        with TemporaryDirectory() as d:
            root = Path(d).resolve()
            helper = root / "Speech.app/Contents/MacOS/DrawVoiceSpeech"
            helper.parent.mkdir(parents=True)
            helper.write_bytes(b"helper one")
            helper.chmod(0o700)
            plist = helper.parents[1] / "Info.plist"
            plist.write_bytes(b"plist one")
            with patch.object(build_info, "HELPER", helper), patch.object(build_info, "_git", return_value=None):
                a = build_info.capture_build_identity()
                helper.write_bytes(b"helper two")
                b = build_info.capture_build_identity()
                plist.write_bytes(b"plist two")
                c = build_info.capture_build_identity()
            self.assertEqual(len({a.build_id, b.build_id, c.build_id}), 3)
            self.assertTrue(a.receipt()["native_speech_helper"]["executable"])
            self.assertNotEqual(a.receipt()["native_speech_helper"]["sha256"], b.receipt()["native_speech_helper"]["sha256"])
            self.assertNotEqual(b.receipt()["native_speech_plist"]["sha256"], c.receipt()["native_speech_plist"]["sha256"])

    def test_worker_ignores_inherited_python_and_loader_overrides(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            marker = root / "loaded"
            (root / "sitecustomize.py").write_text("from pathlib import Path\nPath(" + repr(str(marker)) + ").touch()\n")
            with patch.dict(os.environ, {"PYTHONPATH": d, "PYTHONHOME": d, "DYLD_LIBRARY_PATH": d,
                                         "HTTP_PROXY": "http://invalid.example"}):
                env = planner._worker_environment(42)
                self.assertFalse({"PYTHONPATH", "PYTHONHOME", "DYLD_LIBRARY_PATH", "HTTP_PROXY"} & env.keys())
                self.assertEqual(env["DRAWVOICE_WORKER_FD"], "42")
                # No pipe is provided, so the real worker must refuse before
                # any model access. -I also excludes a hostile sitecustomize.
                env.pop("DRAWVOICE_WORKER_FD")
                # Prove -I also ignores hostile values even if passed by a caller.
                env.update(PYTHONPATH=d, PYTHONHOME=d)
                proc = subprocess.run([sys.executable, "-I", "-B", str(planner._WORKER)], env=env,
                                      capture_output=True, timeout=10)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn(b"Start draw.voice through its desktop app", proc.stderr)
            self.assertFalse(marker.exists())


class AboutControl(TestCase):
    """Exercise the actual modal handler with an inert AppKit substitute."""
    def setUp(self):
        import ast
        import inspect
        import textwrap
        import types
        from drawvoice import app
        from types import SimpleNamespace
        tree = ast.parse(textwrap.dedent(inspect.getsource(app.run_app)))
        method = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "show_about")
        self.ctl = Controller(clock=lambda: 0.)
        self.identity = build_info.BuildIdentity("dv:example", json.dumps({
            "git_commit":"commit", "source_sha256":"digest", "model_expected_sha256":"pinned",
            "artifact_inventory_complete":False}))
        self.copied, self.alerts = [], []
        owner = self
        class Alert:
            choice = 1
            @classmethod
            def alloc(cls): return cls()
            def init(self): return self
            def setMessageText_(self, value): self.title = value
            def setInformativeText_(self, value): self.info = value
            def addButtonWithTitle_(self, title): pass
            def runModal(self):
                owner.alerts.append(self)
                return self.choice
        class Pasteboard:
            @classmethod
            def generalPasteboard(cls): return cls()
            def clearContents(self): pass
            def setString_forType_(self, value, kind):
                owner.copied.append(value)
                return True
        self.alert = Alert
        self.appkit = types.ModuleType("AppKit")
        self.appkit.NSAlert = Alert
        self.appkit.NSAlertSecondButtonReturn = 2
        self.appkit.NSAlertThirdButtonReturn = 3
        self.appkit.NSPasteboard = Pasteboard
        self.appkit.NSPasteboardTypeString = "string"
        self.canvas = SimpleNamespace(busy_for_host=lambda: False, gesture=None, draft="",
                                      input_rejected=False, endpoint_job=None, capture=False,
                                      owned_export_panel=False)
        def stop(reason):
            self.canvas.capture = False
            self.ctl.cancel(reason)
        self.canvas.stop = stop
        env = {"ctl": self.ctl, "identity": self.identity, "planner": SimpleNamespace(state="ready",pid=12),
               "diagnostic_receipt": diagnostic_receipt, "json": json}
        exec(compile(ast.Module(body=[method], type_ignores=[]), "<About handler>", "exec"), env)
        self.about = lambda: env["show_about"](self.canvas)

    def test_copy_is_explicit_and_includes_local_receipt(self):
        with patch.dict(sys.modules, {"AppKit": self.appkit}):
            self.about()
            self.assertFalse(self.copied)
            self.alert.choice = 2
            self.about()
            self.assertEqual(self.copied[-1], "dv:example")
            self.alert.choice = 3
            self.about()
        receipt = json.loads(self.copied[-1])
        self.assertEqual((receipt["build_id"], receipt["model_state"]), ("dv:example", "ready"))
        self.assertFalse(self.canvas.owned_export_panel)

    def test_pending_edit_blocks_modal_and_stopping_mic_preserves_mode(self):
        self.canvas.draft = "unfinished"
        with patch.dict(sys.modules, {"AppKit": self.appkit}):
            self.about()
            self.assertFalse(self.alerts)
            self.canvas.draft = ""
            self.canvas.capture = True
            self.ctl.architecture = True
            self.about()
        self.assertFalse(self.canvas.capture)
        self.assertTrue(self.ctl.architecture)
        self.assertIn("Mode: describe", self.alerts[-1].info)


class SingleLayout(TestCase):
    def test_renderer_uses_the_supplied_canonical_layout(self):
        from types import SimpleNamespace
        from drawvoice import render
        from drawvoice.board import Board
        group = object()
        module = SimpleNamespace(VGroup=lambda: group, VMobject=object, Text=object)
        layout = SimpleNamespace(nodes={}, edges={})
        with patch.dict(sys.modules, {"manimlib": module}), \
             patch.object(render, "build_geometry", side_effect=AssertionError("layout rebuilt")):
            self.assertIs(render.scene_group(Board(), layout=layout), group)
