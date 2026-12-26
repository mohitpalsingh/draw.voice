"""One local window for drawing commands. The default needs no model or microphone."""
import argparse
import json
import os
from pathlib import Path
import queue
import sys
import tempfile
import threading
import time

from .baseline import propose as baseline
from .controller import Controller, MAX_CHARS
from .planner import LocalPlanner
from .voice import Voice


def options(argv=None):
    p = argparse.ArgumentParser(description="draw.voice")
    p.add_argument("--baseline", action="store_true", help="Use the deterministic rule interpreter.")
    p.add_argument("--model", default=os.environ.get("DRAWVOICE_MODEL"))
    p.add_argument("--npu-python", default=os.environ.get("DRAWVOICE_NPU_PYTHON"))
    p.add_argument("--cache", default=str(Path.home() / "Library/Caches/draw.voice"))
    p.add_argument("--review-voice", action="store_true", help="Edit each final transcript before applying.")
    p.add_argument("--fixture-png", type=Path, help="Synthetic hidden native check; no model or microphone.")
    p.add_argument("--reveal", action="store_true", help="Briefly highlight new nodes unless Reduce Motion is on.")
    p.add_argument("--size", choices=("1280x720", "800x450"), default="1280x720")
    a = p.parse_args(argv)
    if not (a.baseline or a.fixture_png) and bool(a.model) != bool(a.npu_python):
        p.error("Model mode requires both --model and --npu-python; use --baseline for rules.")
    return a


def run_app(a, *, voice=None, after_frame=None, hidden=False):
    """after_frame is an in-process test observer, never loaded from a user file."""
    planner = LocalPlanner(a.npu_python, a.model, a.cache) if (
        not a.baseline and not a.fixture_png and a.model and a.npu_python) else None
    ctl = Controller(review_voice=a.review_voice)
    voice = Voice() if voice is None else voice
    result = queue.SimpleQueue()
    width, height = map(int, a.size.split("x"))
    # Bound per-session work: one model thread at a time even across cancellations.
    model_slot = threading.BoundedSemaphore(1)
    temp = tempfile.TemporaryDirectory(prefix="drawvoice-")
    config = Path(temp.name) / "manim.yml"
    config.write_text("directories:\n  base: " + json.dumps(temp.name) +
                      "\n  cache: " + json.dumps(temp.name + "/glyphs") + "\n")
    original_argv, sys.argv = sys.argv, ["manimgl", "--config_file", str(config)]
    import moderngl_window.context.pyglet.window as backend
    original_wrapper = backend.PygletWrapper
    if a.fixture_png or hidden:
        class Hidden(original_wrapper):
            def __init__(self, *args, **kwargs):
                kwargs["visible"] = False
                super().__init__(*args, **kwargs)
                if self.visible:
                    raise RuntimeError("Test window is not hidden.")
        backend.PygletWrapper = Hidden
    import numpy as np
    from manimlib import Scene, VGroup, Text, Line, RoundedRectangle
    from manimlib.window import Window
    from pyglet.window import key, mouse
    from .render import scene_group

    # Shared with the native/SVG diagram; no OS fonts or settings changed.
    from .geometry import PAPER, INK
    from .reveal import Reveal

    class Canvas(Scene):
        default_camera_config = {"background_color": PAPER, "fps": 30}

        def __str__(self):
            return "draw.voice"

        def setup(self):
            self.controller = ctl
            self.drawn, self.chrome = VGroup(), VGroup()
            self.chrome_key, self.review_turn = None, None
            self.draft, self.focused, self.quit_interaction = "", True, False
            self.capture = self.input_rejected = False
            self.buttons = {}
            self.reveal = Reveal(enabled=a.reveal)
            self.reveal_group = VGroup()
            self.window._window.push_handlers(on_text=self.on_text, on_deactivate=self.on_deactivate,
                                              on_activate=self.on_activate, on_key_press=self.consume_key)
            self.add(self.drawn)

        def construct(self):
            if a.fixture_png:
                doc = {"revision": 0, "ops": [
                    {"op": "add", "id": "ram", "kind": "box", "label": "RAM"},
                    {"op": "add", "id": "cpu", "kind": "box", "label": "CPU", "anchor": "ram", "direction": "up"},
                    {"op": "connect", "id": "bus", "from": "ram", "to": "cpu", "heads": "both", "label": "Memory bus"}]}
                b = ctl.board.stage(doc)
                g = scene_group(b)
                self.remove(self.drawn)
                self.drawn = g
                self.add(g)
                self.refresh_strip()
                self.update_frame(0, force_draw=True)
                ctl.board.ack(b)
                self.get_image().save(a.fixture_png)
                self.quit_interaction = True

        def interact(self):
            while not self.quit_interaction and not self.window.is_closing:
                self.window._window.dispatch_events()
                if self.quit_interaction or self.window.is_closing:
                    break
                self.tick()
                if after_frame is not None:
                    after_frame(self)
                time.sleep(1/60)

        def toggle_mic(self):
            if self.capture:
                self.stop("Listening stopped.")
                return
            if not self.focused:
                return
            if ctl.active or ctl.pending:
                ctl.status = "Finish or cancel the current edit before enabling the mic."
                return
            try:
                ctl.begin(voice.start())
                self.capture = True
                self.draft = ""
            except (RuntimeError, OSError) as exc:
                self.stop(str(exc), error=True)

        def stop(self, reason="Cancelled; listening stopped.", *, error=False):
            voice.stop()
            ctl.cancel(reason, error=error)
            self.capture = self.input_rejected = False
            self.draft = ""

        def paste_text(self, value):
            stray = "\n" in value or "\r" in value
            if stray:
                self.draft = ""
                self.input_rejected = True
                ctl.status = "Multiline paste rejected. Press Return, then paste one command."
                return
            self.on_text(value)

        def on_deactivate(self):
            self.focused = False
            self.stop("Window inactive; listening stopped. Board retained.")

        def on_activate(self):
            self.focused = True

        def on_text(self, value):
            if self.focused and not self.input_rejected and isinstance(value, str) and value.isprintable():
                # Don't submit a silently truncated prefix of an oversized paste.
                if len(self.draft) + len(value) > MAX_CHARS:
                    self.draft = ""
                    self.input_rejected = True
                    ctl.status = "Input too long. Press Return and enter a shorter command."
                else:
                    self.draft += value

        def submit(self):
            if self.input_rejected:
                self.input_rejected = False
                ctl.status = "Rejected draft discarded. Enter one new command."
                return
            if not self.draft.strip():
                return
            value = self.draft
            if ctl.review:
                self.draft = ""
                self.dispatch(ctl.confirm_review(value))
            elif ctl.submit(value):
                self.draft = ""
                self.pump()

        def undo(self):
            if ctl.review:
                ctl.cancel("Transcript discarded; listening stopped.")
                voice.stop()
                self.capture = False
            self.draft = ""
            ctl.submit("undo")
            self.pump()

        def export(self):
            # Native app export goes only to a location explicitly selected by the
            # user. Never give the interpreter paths, AppKit, or filesystem access.
            try:
                from AppKit import NSSavePanel, NSModalResponseOK
                from .export import svg
                panel = NSSavePanel.savePanel()
                panel.setNameFieldStringValue_("diagram.svg")
                if panel.runModal() == NSModalResponseOK:
                    path = Path(str(panel.URL().path()))
                    path.write_text(svg(ctl.board), encoding="utf-8")
                    ctl.status = "Exported the current board."
            except Exception:
                ctl.status = "SVG export unavailable; the board is unchanged."

        def consume_key(self, symbol, modifiers):
            # Pyglet's default Escape closes a window even when MGL's exit_key is None.
            self.on_key_press(symbol, modifiers)
            return True

        def on_key_press(self, symbol, modifiers):
            if symbol == key.ESCAPE:
                self.stop()
                return
            if not self.focused:
                return
            if symbol == key.Q and modifiers & key.MOD_COMMAND:
                self.stop()
                self.quit_interaction = True
            elif symbol == key.V and modifiers & key.MOD_CTRL:
                self.toggle_mic()
            elif symbol in (key.ENTER, key.NUM_ENTER):
                self.submit()
            elif symbol == key.BACKSPACE:
                self.input_rejected = False
                self.draft = self.draft[:-1]
            elif symbol == key.Z and modifiers & key.MOD_COMMAND:
                self.undo()
            elif symbol == key.E and modifiers & key.MOD_COMMAND:
                self.export()
            elif symbol == key.V and modifiers & key.MOD_COMMAND:
                try:
                    from AppKit import NSPasteboard, NSPasteboardTypeString
                    value = NSPasteboard.generalPasteboard().stringForType_(NSPasteboardTypeString)
                    if value:
                        self.paste_text(str(value))
                except ImportError:
                    # pbpaste is a local, read-only macOS clipboard service. Only
                    # invoked on an explicit paste; no clipboard capture or logs.
                    import subprocess
                    try:
                        value = subprocess.check_output(["/usr/bin/pbpaste"], timeout=1, text=True)
                        self.paste_text(value)
                    except (OSError, ValueError, subprocess.SubprocessError):
                        ctl.status = "Clipboard unavailable."
                except Exception:
                    ctl.status = "Clipboard unavailable."

        def on_mouse_press(self, point, button, modifiers):
            if button != mouse.LEFT or not self.focused:
                return
            x, y, _ = point
            for name, (left, right, bottom, top) in self.buttons.items():
                if left <= x <= right and bottom <= y <= top:
                    {"mic": self.toggle_mic, "undo": self.undo, "stop": self.stop}[name]()
                    return

        def dispatch(self, job):
            if job is None:
                return
            token, command, context = job
            if planner is None:
                try:
                    ctl.resolved(token, baseline(command, context))
                except Exception as exc:
                    ctl.resolved(token, error=exc)
                return
            if not model_slot.acquire(blocking=False):
                ctl.resolved(token, error="Previous model request is finishing; repeat this command.")
                return

            def work():
                try:
                    result.put((token, planner.propose(command, context), None))
                except Exception as exc:
                    result.put((token, None, str(exc)[:200]))
                finally:
                    model_slot.release()
            threading.Thread(target=work, daemon=True).start()

        def pump(self):
            self.dispatch(ctl.advance())
            if ctl.review is not self.review_turn:
                self.review_turn = ctl.review
                if ctl.review:
                    self.draft = ctl.review.text

        def sync_mic(self):
            if self.capture and ctl.session is None:
                voice.stop()
                self.capture = False
                self.draft = ""

        def tick(self):
            for e in voice.poll():
                ctl.receive(e)
                self.pump()
                self.sync_mic()
            while True:
                try:
                    token, doc, error = result.get_nowait()
                except queue.Empty:
                    break
                ctl.resolved(token, doc, error)
            self.pump()
            self.sync_mic()
            if ctl.request_export:
                ctl.request_export = False
                self.export()
            self.refresh_strip()
            if not ctl.staged:
                self.refresh_reveal()
                self.update_frame(0, force_draw=True)
                return
            token, candidate, _ = ctl.staged
            previous, group = self.drawn, None
            old_ids = tuple(ctl.board.nodes)
            try:
                group = scene_group(candidate)
                self.remove(previous)
                self.add(group)
                self.update_frame(0, force_draw=True)  # real GL draw + swap
                committed = ctl.ack(token)
            except Exception as exc:
                ctl.ack(token, error=str(exc)[:210] or "Could not present this diagram.")
                committed = False
            if committed:
                self.drawn = group
                self.reveal.arm(old_ids, ctl.board)
            else:
                if group is not None:
                    self.remove(group)
                self.add(previous)
            self.refresh_reveal()
            self.refresh_strip()
            self.update_frame(0, force_draw=True)

        def refresh_reveal(self):
            overlay = self.reveal.group_if_changed(ctl.board)
            if overlay is not None:
                self.remove(self.reveal_group)
                self.reveal_group = overlay
                self.add(overlay)

        def refresh_strip(self):
            kind = "Local model" if planner else "Direct commands"
            badge = {"preparing": "Starting mic", "listening": "Listening", "applying": "Applying",
                     "review": "Review", "error": "Error", "ready": "Mic off"}[ctl.phase]
            transcript = self.draft or ctl.partial or ctl.last_transcript or "Type a command, or turn on the mic"
            sig = (transcript, ctl.status, ctl.phase, self.capture)
            if sig == self.chrome_key:
                return
            self.remove(self.chrome)

            def label(s, x, y, size, max_width, color=INK, align_left=False):
                t = Text(s, font="Arial", font_size=size, disable_ligatures=True).set_color(color)
                if t.get_width() > max_width:
                    t.set_width(max_width)
                t.move_to(np.array([x + (t.get_width() / 2 if align_left else 0), y, 0.]))
                return t

            g = VGroup(Line(np.array([-6.8,-2.70,0]), np.array([6.8,-2.70,0]),
                            stroke_color="#CDC8BE", stroke_width=1.5))
            g.add(label(f"draw.voice   /   {kind}", -6.70, 3.64, 19, 5., "#625E58", True))
            g.add(label(badge, 6.06, 3.64, 19, 2.0,
                        "#175949" if self.capture else "#625E58"))
            g.add(label(transcript, -6.70, -3.04, 26, 8.65, INK, True))
            # Keep material status readable instead of shrinking an error to dust.
            import textwrap
            lines = textwrap.wrap(ctl.status or "Ready.", width=78)
            for i, line in enumerate(lines[:3]):
                g.add(label(line, -6.70, -3.40-i*.22, 16, 8.75, "#4B4943", True))
            for name, x, title in (("mic", 2.98, "Mic on" if self.capture else "Mic off"),
                                   ("undo", 4.57, "Undo"), ("stop", 6.10, "Stop")):
                halfw, y = .68, -3.23
                g.add(RoundedRectangle(width=halfw*2, height=.57, corner_radius=.09, stroke_width=1.6,
                                       stroke_color="#827F78",
                                       fill_color="#CEF0DE" if name=="mic" and self.capture else "#FFFDF9",
                                       fill_opacity=1).move_to(np.array([x,y,0.])))
                g.add(label(title, x, y, 19, halfw*1.7))
                self.buttons[name] = (x-halfw, x+halfw, y-.29, y+.29)
            self.chrome, self.chrome_key = g, sig
            self.add(g)

    # ManimGL 1.7.2 renders Pango markup via <temp>/<content-hash>.svg, then
    # unlinks it. Two instances drawing "RAM" can race even with separate
    # manim cache dirs. Keep every process's glyph scratch private as well.
    w = None
    previous_tempdir = tempfile.tempdir
    tempfile.tempdir = temp.name
    try:
        w = Window(size=(width,height), position_string="OO", monitor_index=0)
        w.exit_key = None
        canvas = Canvas(window=w, skip_animations=False,
                        camera_config={"resolution": (width,height), "background_color": PAPER})
        canvas.run()
        return canvas
    finally:
        voice.stop()
        if planner:
            planner.close()
        if w:
            try:
                w.destroy()
            except Exception:
                pass
        sys.argv = original_argv
        backend.PygletWrapper = original_wrapper
        tempfile.tempdir = previous_tempdir
        temp.cleanup()


def main():
    run_app(options())


if __name__ == "__main__":
    main()
