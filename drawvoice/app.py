"""One local window for Gemma-first drawing commands. Starts muted."""
import argparse
import json
import os
from pathlib import Path
import queue
import sys
import tempfile
import threading
import textwrap
import time
from weakref import WeakValueDictionary

from .controller import Controller, MAX_CHARS
from .planner import LocalPlanner
from .voice import Voice

_MODEL_NAME = "gemma-4-E2B-it_coreai_4k_32k.litertlm"
_REOPEN = "Gemma unavailable. Board retained. Reopen to retry."
_BUTTON_HEIGHT = .52
_FOOTER_Y = -3.25
_FOOTER_TARGETS = {"label_field": (1.03, 1.90), "fit": (2.78, 1.10),
                   "undo": (4.22, 1.32), "stop": (6.05, 1.44)}


def _button_bounds(x, y, w):
    return x-w/2, x+w/2, y-_BUTTON_HEIGHT/2, y+_BUTTON_HEIGHT/2


class ExactLabelEditor:
    """An explicit literal field, separate from the normal command draft."""
    def __init__(self):
        self.clear()

    def clear(self):
        self.ticket = None
        self.text = ""
        self.message = None
        self.awaiting_blur_paint = False

    def open(self, controller, shown_prompt):
        if self.ticket is None:
            self.ticket = controller.open_exact_label_field(shown_prompt)
        return self.ticket is not None

    def sync(self, controller):
        if self.ticket and not controller.exact_label_field_live(self.ticket):
            # Keep routing keys to this field until a deliberate Return or
            # Commands click. A stale name must never leak into command input.
            self.text = ""
            if self.message is None:
                self.message = "Label field closed. Return to commands."

    def type_text(self, controller, value):
        # Cocoa emits on_text("\r") before the actual Return key event.
        if isinstance(value, str) and value.isprintable():
            self.paste(controller, value)

    def paste(self, controller, value):
        self.sync(controller)
        if self.ticket and self.message is None and isinstance(value, str):
            if not value.isprintable() or len(self.text) + len(value) > 80:
                controller.cancel_exact_label_field(self.ticket)
                self.text = ""
                self.message = "Use one line of up to 80 characters. Return to commands."
            else:
                self.text += value

    def backspace(self, controller):
        self.sync(controller)
        self.text = self.text[:-1]

    def preserve_on_blur(self, controller):
        # The previous frame may still show the editable field on refocus.
        # Hold even Return until the closed-field notice has been presented.
        self.sync(controller)
        self.awaiting_blur_paint = self.ticket is not None

    def await_focused_notice(self):
        if self.ticket is not None and self.message:
            self.awaiting_blur_paint = True

    def notice_presented(self, *, focused, shown_ticket):
        if focused and self.message and self.ticket is shown_ticket:
            self.awaiting_blur_paint = False

    def cancel(self, controller):
        controller.cancel_exact_label_field(self.ticket)
        self.clear()

    def submit(self, controller):
        self.sync(controller)
        if self.ticket is None:
            return False
        if self.message:
            if not self.awaiting_blur_paint:
                self.cancel(controller)
            return False
        ticket, value = self.ticket, self.text
        self.clear()
        return controller.submit_exact_label(ticket, value)


def model_paths(a):
    """Resolve existing local files only. The worker still verifies the model checksum."""
    home = Path.home()
    app_cache = home / "Library/Caches/draw.voice"
    installs = ((app_cache, "npu-venv"), (home / ".cache/ai-pr-review", "litert-venv"))
    def candidate(path):
        try:
            return Path(path).expanduser() if path else None
        except RuntimeError:
            raise ValueError("Configured local path cannot be resolved.") from None

    python, model = candidate(a.npu_python), candidate(a.model)
    # A supplied path is authoritative, even when wrong; never silently use other weights.
    if python is not None and not _usable_worker(python):
        raise ValueError("Configured Gemma runtime is missing or not executable.")
    if model is not None and not model.is_file():
        raise ValueError("Configured Gemma model is missing.")
    if python is None or model is None:
        for base, env_dir in installs:
            py = python or base / env_dir / "bin/python"
            weights = model or base / "models" / _MODEL_NAME
            if _usable_worker(py) and weights.is_file():
                python, model = py, weights
                break
    if python is None or model is None:
        raise ValueError("Local Gemma setup was not found.")
    repo_cache = Path(__file__).resolve().parents[1] / ".local/npu-cache"
    cache = candidate(a.cache) or (repo_cache if repo_cache.is_dir() else app_cache)
    return python, model, cache


def _usable_worker(p):
    return p.is_file() and os.access(p, os.X_OK)


def options(argv=None):
    p = argparse.ArgumentParser(
        description="draw.voice. Local Gemma interprets spoken and typed drawing commands. Starts muted.",
        allow_abbrev=False)
    p.add_argument("--model", default=os.environ.get("DRAWVOICE_MODEL"))
    p.add_argument("--npu-python", default=os.environ.get("DRAWVOICE_NPU_PYTHON"))
    p.add_argument("--cache")
    p.add_argument("--review-voice", action="store_true", help="Edit each final transcript before applying.")
    p.add_argument("--ptt", action="store_true", help="Enable hold-F8 push-to-talk. Starts muted; release to finish.")
    p.add_argument("--reveal", action="store_true", help="Briefly highlight new nodes unless Reduce Motion is on.")
    p.add_argument("--size", choices=("1280x720", "800x450"), default="1280x720")
    return p.parse_args(argv)


class _AttemptAdmission:
    """Single-use handoff: a revoked queued request must not enter inference."""

    def __init__(self):
        self.lock = threading.Lock()
        self.revoked = self.claimed = False

    def revoke(self):
        with self.lock:
            self.revoked = True

    def admit(self, still_current):
        with self.lock:
            if self.revoked or self.claimed or not still_current():
                return False
            self.claimed = True
            return True


def _runtime_controller(a):
    # Normal launch owns the whole-turn Gemma transaction contract. The
    # historical compact seam is not a desktop fallback.
    return Controller(review_voice=a.review_voice, whole_turn=True)


def run_app(a, *, voice=None, planner=None, after_frame=None, hidden=False, fixture_png=None,
            endpoint_profile=None):
    """One Gemma dispatcher in ordinary use; explicit public profiles stay isolated."""
    from .controller import GEMMA_TIMEOUT_SECONDS
    from .endpoint_canvas import require_public_profile, observe_frame, panel_for, FrontendChoices, SYMBOLIC_PROFILE, SYMBOLIC_CONFIRMED_V2_PROFILE, AUTHORED_SYMBOLIC_PROFILE, EXACT_EXISTING_PROFILE
    from endpoint_dispatch import EndpointDispatch, Dispatch
    if endpoint_profile is not None:
        require_public_profile(endpoint_profile,voice=voice,observer=after_frame,hidden=hidden,fixture=fixture_png)
    if fixture_png is not None and (planner is not None or after_frame is not None):
        raise ValueError("A static fixture cannot run a planner or interactive observer.")
    ctl = _runtime_controller(a)
    ctl.reserve_repair_window = True
    startup_notice = None
    if fixture_png is None and planner is None:
        try:
            args = model_paths(a)
        except (OSError, ValueError) as exc:
            # Only our own sanitized ValueError messages may appear in chrome.
            problem = str(exc) if isinstance(exc, ValueError) else "Local Gemma files could not be read."
            startup_notice = f"{problem} Check the installation, then reopen draw.voice."
            ctl.status = startup_notice
        else:
            planner = LocalPlanner(*args)
    voice = Voice() if voice is None else voice
    if endpoint_profile is not None and planner is None:
        raise ValueError("Endpoint proof requires the existing E2B planner.")
    # Default desktop uses the approved one-plan lanes with the very same
    # existing LocalPlanner. Observer/profile admission is test-only, not
    # authority to interpret, select, paint, approve or publish an edit.
    endpoint = EndpointDispatch(ctl,planner,
        symbolic_voice=endpoint_profile in (None,SYMBOLIC_PROFILE,SYMBOLIC_CONFIRMED_V2_PROFILE,AUTHORED_SYMBOLIC_PROFILE,EXACT_EXISTING_PROFILE),
        confirmed_edge=endpoint_profile==SYMBOLIC_CONFIRMED_V2_PROFILE,
        single_authored=endpoint_profile in (None,AUTHORED_SYMBOLIC_PROFILE,EXACT_EXISTING_PROFILE),
        exact_existing=endpoint_profile in (None,EXACT_EXISTING_PROFILE)) if planner is not None else None
    endpoint_result = queue.SimpleQueue() if endpoint is not None else None
    result = queue.SimpleQueue()
    width, height = map(int, a.size.split("x"))
    # Bound per-session work: one model thread at a time even across cancellations.
    model_slot = threading.BoundedSemaphore(1)
    def prewarm():
        try:
            planner.start()
        except Exception:
            # Never echo a worker diagnostic or transcript into the meeting UI.
            # Host commands do not depend on prewarming or worker success.
            result.put((None, None, _REOPEN))
    temp = tempfile.TemporaryDirectory(prefix="drawvoice-")
    config = Path(temp.name) / "manim.yml"
    config.write_text("directories:\n  base: " + json.dumps(temp.name) +
                      "\n  cache: " + json.dumps(temp.name + "/glyphs") + "\n")
    original_argv, sys.argv = sys.argv, ["manimgl", "--config_file", str(config)]
    import moderngl_window.context.pyglet.window as backend
    original_wrapper = backend.PygletWrapper
    if fixture_png is not None or hidden:
        class Hidden(original_wrapper):
            def __init__(self, *args, **kwargs):
                kwargs["visible"] = False
                super().__init__(*args, **kwargs)
                if self.visible:
                    raise RuntimeError("Test window is not hidden.")
        backend.PygletWrapper = Hidden
    import numpy as np
    from manimlib import Scene, VGroup, Text, Line, Rectangle, RoundedRectangle
    from manimlib.window import Window
    from moderngl import InvalidObject
    from pyglet import gl
    from pyglet.window import key, mouse
    from .render import scene_group

    # A native skin only: canonical diagram geometry, exports and fitted bounds stay unchanged.
    from .geometry import build_geometry, FRAME
    from . import ui_theme as ui
    from .ui_theme import CHROME_PAPER as PAPER, CHROME_INK as INK
    from .viewport import Viewport, from_scene
    from .render import apply_view, selection_group
    from .reveal import Reveal

    class Canvas(Scene):
        default_camera_config = {"background_color": PAPER, "fps": 30}

        def __str__(self):
            return "draw.voice"

        def setup(self):
            # Scene.add indexes each descendant by Python id. A lookup table must not
            # own discarded geometry; visible groups and pending frames own live objects.
            self.id_to_mobject_map = WeakValueDictionary(self.id_to_mobject_map)
            self.controller = ctl
            self.drawn, self.chrome = VGroup(), VGroup()
            self._start_render_resource_reclamation()
            self.chrome_key, self.review_turn = None, None
            self.owned_export_panel = False
            self.worker_notice, self.inflight = startup_notice, None
            self.inflight_admission = None
            self.draft, self.focused, self.quit_interaction = "", True, False
            self.label_editor = ExactLabelEditor()
            self.shown_label_prompt = None
            self.shown_closed_label_ticket = None
            self.shown_proposal = None
            self.shown_endpoint_panel = None
            self.endpoint_dispatch = endpoint
            self.endpoint_front = FrontendChoices(endpoint) if endpoint is not None else None
            self.endpoint_job = None
            self.focus_generation = 0
            self.capture = self.capture_ready = self.input_rejected = False
            self.buttons = {}
            self.view = Viewport()
            self.layout = build_geometry(ctl.board)
            self.base_group = VGroup()  # immutable automatic-view drawing for inexpensive camera transforms
            self.selection, self.selection_key = VGroup(), None
            self.gesture = self.open_pending = self.drag_point = None
            self.drag_candidate = None
            self.saved_revision = ctl.board.revision
            self.presenting = self.ptt_held = self.ptt_finishing = False
            self.mic_badge = "MIC OFF"
            self.ptt_deadline = None
            self.reveal = Reveal(enabled=a.reveal)
            self.reveal_group = VGroup()
            self.window._window.push_handlers(on_text=self.on_text, on_deactivate=self.on_deactivate,
                                              on_activate=self.on_activate, on_key_press=self.consume_key,
                                              on_key_release=self.consume_release, on_close=self.request_close)
            self.add(self.drawn)
            if planner is not None:
                threading.Thread(target=prewarm, daemon=True).start()

        def construct(self):
            if fixture_png is not None:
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
                self.get_image().save(fixture_png)
                self.quit_interaction = True

        def _same_current_drawable(self, native_wnd, native_ctx):
            # Pyglet's current_context is bookkeeping, not Cocoa's current context.
            if sys.platform != "darwin" or gl.current_context is not native_ctx:
                return False
            from ctypes import c_void_p
            from pyglet.libs.darwin import cocoapy

            def ptr(obj):
                value = getattr(obj, "ptr", obj)
                return value.value if isinstance(value, c_void_p) else value

            cocoa_ctx = native_ctx._nscontext
            current = cocoapy.send_message("NSOpenGLContext", "currentContext", restype=c_void_p)
            if not ptr(cocoa_ctx) or ptr(cocoa_ctx) != ptr(current):
                return False
            view = cocoa_ctx.view()
            window = native_wnd._nswindow
            return (bool(ptr(view)) and bool(ptr(window)) and
                    ptr(view) == ptr(native_wnd._nsview) == ptr(window.contentView()) and
                    ptr(view.window()) == ptr(window))

        def _start_render_resource_reclamation(self):
            # Enable deferred finalization only on the app-owned display context.
            self._render_gc_binding = None
            wnd, ctx = self.window, self.camera.ctx
            if (threading.current_thread() is threading.main_thread() and wnd is not None
                    and not wnd.is_closing and wnd.ctx is ctx):
                native_wnd = wnd._window
                native_ctx = native_wnd.context
                if (native_ctx is not None and native_ctx.canvas is not None
                        and self._same_current_drawable(native_wnd, native_ctx)):
                    self._render_gc_binding = (wnd, ctx, native_wnd, native_ctx)
                    ctx.gc_mode = "context_gc"

        def _reclaim_render_resources(self, limit=256):
            binding = self._render_gc_binding
            if binding is None or threading.current_thread() is not threading.main_thread():
                return
            wnd, ctx, native_wnd, native_ctx = binding
            # Empty queues skip native context queries entirely.
            if ctx.gc_mode != "context_gc" or not ctx.objects:
                return
            if (self.window is not wnd or self.camera.ctx is not ctx or wnd.ctx is not ctx
                    or wnd.is_closing or wnd._window is not native_wnd
                    or native_wnd.context is not native_ctx or native_ctx.canvas is None
                    or not self._same_current_drawable(native_wnd, native_ctx)):
                return
            # ModernGL 5.13 may enqueue InvalidObject after explicit release.
            # Its all-at-once ctx.gc() tries to release that sentinel too.
            pending = ctx.objects
            count = len(pending)
            for _ in range(count if limit is None else min(count, limit)):
                item = pending.popleft()
                if type(item) is not InvalidObject:
                    item.release()

        def interact(self):
            try:
                while not self.quit_interaction and not self.window.is_closing:
                    self.window._window.dispatch_events()
                    if self.quit_interaction or self.window.is_closing:
                        break
                    self.tick()
                    # Draw, swap, ACK and any rollback have finished.
                    self._reclaim_render_resources()
                    if after_frame is not None:
                        after_frame(self)
                    time.sleep(1/60)
            finally:
                # Drain only queued dead resources while still attached.
                self._reclaim_render_resources(limit=None)

        def toggle_mic(self, *, ptt=False):
            if self.ptt_finishing:
                self.stop("Push-to-talk cancelled.")
                return
            if self.capture:
                self.stop("Listening stopped.")
                return
            if not self.focused:
                return
            continuing = bool(ptt and ctl.can_continue_choice)
            if ctl.active or ctl.pending or ctl.staged or ctl.review or (ctl.choice_ids and not continuing) or self.draft:
                ctl.status = "Finish or cancel the current edit before enabling the mic."
                return
            try:
                ctl.begin(voice.start_ptt() if ptt else voice.start(), continue_choice=continuing, ptt=ptt)
                self.capture = True
                self.capture_ready = False
                self.draft = ""
            except (RuntimeError, OSError) as exc:
                self.stop(str(exc), error=True)

        def stop(self, reason="Cancelled; listening stopped.", *, error=False, preserve_field=False):
            voice.stop()
            ctl.cancel(reason, error=error)
            front=getattr(self,"endpoint_front",None)
            if front is not None:
                front.paint = None
            self.retire_stale_request()
            self.capture = self.capture_ready = self.input_rejected = False
            self.ptt_held = self.ptt_finishing = False
            self.ptt_deadline = self.drag_candidate = None
            self.gesture = self.open_pending = self.drag_point = None
            self.selection_key = None
            self.draft = ""
            if preserve_field:
                self.label_editor.preserve_on_blur(ctl)
            else:
                self.label_editor.clear()

        def paste_text(self, value):
            if self.label_editor.ticket is not None:
                if self.focused:
                    self.label_editor.paste(ctl, value)
                return
            if value:
                ctl.description_draft_started()
            stray = "\n" in value or "\r" in value
            if stray:
                self.draft = ""
                self.input_rejected = True
                ctl.dismiss_label_question()
                ctl.status = "Multiline paste rejected. Press Return, then paste one command."
                return
            self.on_text(value)

        def on_deactivate(self):
            self.focused = False
            self.focus_generation += 1
            if not getattr(self, "owned_export_panel", False):
                self.stop("Window inactive; listening stopped. Board retained.", preserve_field=True)

        def on_activate(self):
            self.focused = True
            self.focus_generation += 1
            self.label_editor.await_focused_notice()

        def on_text(self, value):
            if self.label_editor.ticket is not None:
                if self.focused:
                    self.label_editor.type_text(ctl, value)
                return
            if self.focused and not self.input_rejected and isinstance(value, str) and value.isprintable():
                if value:
                    ctl.description_draft_started()
                if (not ctl.whole_turn and not self.draft and 0 < len(ctl.choice_ids) < 10
                        and len(value)==1 and value in "123456789"):
                    ctl.choose(int(value))
                    return
                if self.presenting:
                    ctl.status = "Switch to Edit to type. Voice and Stop are still available."
                    return
                # Don't submit a silently truncated prefix of an oversized paste.
                if len(self.draft) + len(value) > MAX_CHARS:
                    self.draft = ""
                    self.input_rejected = True
                    ctl.dismiss_label_question()
                    ctl.status = "Input too long. Press Return and enter a shorter command."
                else:
                    self.draft += value

        def submit(self):
            if self.label_editor.ticket is not None:
                self.label_editor.submit(ctl)
                return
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
            self.label_editor.cancel(ctl)
            if ctl.review:
                self.stop("Transcript discarded; listening stopped.")
            self.draft = ""
            ctl.undo_from_ui()
            self.pump()

        def busy_for_host(self):
            if ctl.active or ctl.staged or ctl.pending or ctl.review:
                ctl.status = "Finish or cancel the active command first."
                return True
            return False

        def file_action(self, action, *, approval=None):
            """Never send filenames to a planner; selection/cancel is exclusively native."""
            if (approval is not None and (action != "export" or not ctl.export_still_current(approval))):
                ctl.status = "Export approval expired or changed. No file was written."
                return
            if self.busy_for_host() or self.gesture or self.draft:
                ctl.status = "Finish or cancel the active edit before choosing a file."
                return
            held = ctl.detach_export_review(approval)
            board, revision = ctl.board, ctl.board.revision
            self.stop("Microphone off. Choose a local file.")
            generation = ctl._generation
            self.owned_export_panel = approval is not None
            try:
                from AppKit import NSSavePanel, NSOpenPanel, NSModalResponseOK, NSAlert, NSAlertSecondButtonReturn
                panel = NSOpenPanel.openPanel() if action == "open" else NSSavePanel.savePanel()
                if action == "open":
                    panel.setAllowsMultipleSelection_(False)
                    panel.setCanChooseDirectories_(False)
                    panel.setAllowedFileTypes_(["json"])
                else:
                    panel.setNameFieldStringValue_("diagram.svg" if action == "export" else "diagram.drawvoice.json")
                if panel.runModal() != NSModalResponseOK:
                    ctl.status = "File selection cancelled; board unchanged."
                    return
                path = Path(str(panel.URL().path()))
                if action == "open" and self.saved_revision != ctl.board.revision:
                    alert = NSAlert.alloc().init()
                    alert.setMessageText_("Replace the current unsaved diagram?")
                    alert.setInformativeText_("Opening a diagram replaces this board and its undo history. Cancel to save it first.")
                    alert.addButtonWithTitle_("Cancel")
                    alert.addButtonWithTitle_("Replace")
                    if alert.runModal() != NSAlertSecondButtonReturn:
                        ctl.status = "Open cancelled; your edits are still here."
                        return
                if approval is not None and (generation != ctl._generation or board is not ctl.board
                                             or revision != ctl.board.revision):
                    ctl.status = "The diagram changed; no file was written."
                    return
                self.file_chosen(action, path)
            except Exception:
                ctl.status = "The local file dialog was unavailable. Board unchanged."
            finally:
                self.owned_export_panel = False
                ctl.restore_export_review(held, generation, board, revision)

        def file_chosen(self, action, path):
            from .persistence import save_board, load_board, export_svg
            try:
                if action == "save":
                    save_board(path, ctl.board)
                    self.saved_revision = ctl.board.revision
                    ctl.status = "Saved this diagram locally."
                elif action == "export":
                    export_svg(path, ctl.board)
                    ctl.status = "Exported the diagram as SVG."
                elif action == "open":
                    candidate = ctl.board.stage_open(load_board(path))
                    if ctl.stage_host(candidate, "Opened the local diagram.", replacing=True):
                        self.open_pending = candidate
                else:
                    raise ValueError("Unknown file action.")
            except (ValueError, OSError) as exc:
                ctl.status = f"File operation failed; board unchanged. {exc}"[:180]

        def request_close(self):
            # Never let the native window close handler discard an edited board
            # on an ambiguous dialog response or a failed/cancelled save.
            if self.quit_interaction:
                return True
            if self.busy_for_host() or self.gesture or self.draft:
                ctl.status = "Finish or cancel the active edit before closing."
                return True
            self.stop("Microphone off.")
            if self.saved_revision != ctl.board.revision:
                try:
                    from AppKit import NSAlert, NSAlertSecondButtonReturn, NSAlertThirdButtonReturn
                    alert = NSAlert.alloc().init()
                    alert.setMessageText_("Save this diagram before closing?")
                    alert.setInformativeText_("This window has unsaved edits.")
                    for title in ("Cancel","Save…","Discard"):
                        alert.addButtonWithTitle_(title)
                    choice = alert.runModal()
                    if choice == NSAlertSecondButtonReturn:
                        self.file_action("save")
                        if self.saved_revision != ctl.board.revision:
                            return True
                    elif choice != NSAlertThirdButtonReturn:
                        ctl.status = "Close cancelled; diagram retained."
                        return True
                except Exception:
                    ctl.status = "Could not confirm close. Save the diagram with ⌘S."
                    return True
            self.quit_interaction = True
            return True

        def export(self):
            self.file_action("export")

        def consume_release(self, symbol, modifiers):
            if symbol == key.F8 and a.ptt:
                if self.ptt_held:
                    self.ptt_held = False
                    if self.capture:
                        self.ptt_finishing = True
                        self.ptt_deadline = time.monotonic() + 5
                        voice.release_ptt(ctl.session)
                        if not ctl.showing_repeat_notice:
                            ctl.status = "Released. Finishing local recognition."
                return True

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
            cmd = bool(modifiers & key.MOD_COMMAND)
            if symbol == key.Q and cmd:
                self.request_close()
            elif symbol == key.F8 and a.ptt:
                if not self.ptt_held and not self.capture and not self.ptt_finishing and self.focused:
                    self.toggle_mic(ptt=True)
                    self.ptt_held = self.capture
            elif symbol == key.V and modifiers & key.MOD_CTRL:
                self.toggle_mic()
            elif symbol in (key.ENTER, key.NUM_ENTER):
                self.submit()
            elif symbol == key.BACKSPACE:
                if self.label_editor.ticket is not None:
                    self.label_editor.backspace(ctl)
                else:
                    self.input_rejected = False
                    self.draft = self.draft[:-1]
            elif symbol == key.Z and cmd:
                if modifiers & key.MOD_SHIFT:
                    self.label_editor.cancel(ctl)
                    if ctl.redo_from_ui():
                        self.pump()
                else:
                    self.undo()
            elif cmd and symbol in (key.S, key.O, key.E):
                self.file_action({key.S: "save", key.O: "open", key.E: "export"}[symbol])
            elif cmd and symbol == key._0:
                self.change_view(self.view.fit())
            elif cmd and symbol in (key.EQUAL, key.MINUS):
                self.change_view(self.view.zoom_at(self.layout, 1.25 if symbol == key.EQUAL else .8, (640,335)))
            elif cmd and symbol == key.P and modifiers & key.MOD_SHIFT:
                self.toggle_present()
                ctl.status = "Presentation view." if self.presenting else "Editing view."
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

        @staticmethod
        def in_drawing(p):
            return FRAME[0] <= p[0] <= FRAME[2] and FRAME[1] <= p[1] <= FRAME[3]

        def change_view(self, view):
            if self.gesture and self.gesture[0] == "drag":
                self.gesture = self.drag_point = None
                self.selection_key = None
            if view == self.view:
                return
            group = apply_view(self.base_group.copy(), self.layout, view)
            self.remove(self.drawn,self.reveal_group)
            self.reveal.shown = ()
            self.drawn, self.view = group, view
            self.add(self.drawn)
            self.selection_key = None
            self.refresh_selection()
            self.bring_to_front(self.chrome)

        def on_mouse_motion(self, point, d_point):
            # Do not let the engine's own camera shortcuts move fixed hit targets.
            pass

        def on_mouse_press(self, point, button, modifiers):
            if not self.focused:
                return
            x, y = point[:2]
            if button == mouse.LEFT:
                front=getattr(self,"endpoint_front",None)
                if (front is not None and self.shown_endpoint_panel is not None
                        and not modifiers & key.MOD_ALT):
                    if self.shown_endpoint_panel.check_controls(self.buttons):
                        consumed,job=front.choice_click(self.shown_endpoint_panel,observe_frame(self),
                                                        (float(x),float(y)))
                        if consumed:
                            self.enqueue_endpoint(job)
                            return
                    else:
                        front.invalidate_owned()
                        self.shown_endpoint_panel=None
                for name, (left, right, bottom, top) in self.buttons.items():
                    if not name.startswith("endpoint_") and left <= x <= right and bottom <= y <= top:
                        {"mic": self.toggle_mic, "undo": self.undo, "stop": self.stop,
                         "fit": lambda: self.change_view(self.view.fit()),
                         "present": self.toggle_present, "describe": self.toggle_describe,
                         "approve": self.approve_description,
                         "label_field": self.toggle_exact_label_field}[name]()
                        return
            p = from_scene(point)
            if not self.in_drawing(p):
                return
            if button in (mouse.RIGHT, mouse.MIDDLE) or (button == mouse.LEFT and modifiers & key.MOD_ALT):
                self.gesture = ("pan", p, self.view)
                return
            if button != mouse.LEFT or self.busy_for_host():
                return
            self.label_editor.cancel(ctl)
            target = self.view.hit(self.layout,p,ctl.choice_ids)
            choosing = bool(ctl.choice_ids)
            ctl.select(target)
            if not choosing and target in ctl.board.nodes:
                n = ctl.board.nodes[target]
                self.gesture = ("drag", p, target, ctl.board.revision, n["x"], n["y"])

        def toggle_describe(self):
            if not self.focused or self.presenting or self.draft or self.gesture:
                return
            enabled = not ctl.architecture
            self.stop("Switching input mode; any earlier turn discarded.")
            ctl.set_architecture(enabled)

        def approve_description(self):
            if self.focused and not (self.presenting or self.draft or self.input_rejected):
                p=self.shown_proposal
                dispatch=getattr(self,"endpoint_dispatch",None)
                if dispatch is not None and p is not None and p is dispatch.entry.arrow:
                    dispatch.entry.approve_arrow(p,observe_frame(self))
                else:
                    ctl.approve_proposal(p)

        def toggle_present(self):
            self.label_editor.cancel(ctl)
            front=getattr(self,"endpoint_front",None)
            if front is not None:
                front.invalidate_owned()
            self.presenting = not self.presenting

        def toggle_exact_label_field(self):
            if self.label_editor.ticket is not None:
                self.label_editor.cancel(ctl)
                return
            if self.focused and not (self.presenting or self.draft or self.input_rejected):
                self.label_editor.open(ctl, self.shown_label_prompt)

        def moved_target(self,p):
            _, origin, target, rev, x, y = self.gesture
            ox, oy = self.view.to_logical(self.layout,origin)
            ex, ey = self.view.to_logical(self.layout,p)
            return target, x + ex - ox, y + ey - oy

        def on_mouse_drag(self, point, d_point, buttons, modifiers):
            if not self.focused or not self.gesture:
                return
            p = from_scene(point)
            kind, origin = self.gesture[:2]
            if kind == "pan":
                self.change_view(self.gesture[2].pan(self.layout,p[0]-origin[0],p[1]-origin[1]))
                return
            if ctl.board.revision != self.gesture[3] or ctl.active:
                self.gesture = None
                self.selection_key = None
                return
            # Move the highlight only. No intermediate board revisions or undo entries.
            self.drag_point = p
            self.refresh_selection()

        def on_mouse_release(self, point, button, modifiers):
            if not self.gesture:
                return
            try:
                p = from_scene(point)
                kind, origin = self.gesture[:2]
                if kind != "drag" or button != mouse.LEFT:
                    return
                if not self.in_drawing(p) or not self.focused or ctl.board.revision != self.gesture[3]:
                    ctl.status = "Move cancelled; board unchanged."
                    return
                if max(abs(p[i]-origin[i]) for i in (0,1)) < 4:
                    return
                target, x, y = self.moved_target(p)
                candidate = ctl.board.stage_drag(target,x,y)
                if candidate is not None:
                    if ctl.stage_host(candidate, "Moved. Connections retained."):
                        self.drag_candidate = candidate
            except ValueError as exc:
                ctl.status = f"Move not applied. {exc}"
            finally:
                self.gesture = self.drag_point = None
                self.selection_key = None

        def on_mouse_scroll(self, point, offset, x_offset, y_offset):
            p = from_scene(point)
            if self.focused and not self.gesture and self.in_drawing(p) and y_offset:
                factor = 1.12 ** max(-5, min(5, y_offset))
                self.change_view(self.view.zoom_at(self.layout,factor,p))

        def refresh_selection(self):
            sig = (ctl.board.revision, self.view, ctl.selected, tuple(ctl.choice_ids), self.drag_point)
            if self.selection_key != sig:
                self.remove(self.selection)
                self.selection = selection_group(self.layout,self.view,ctl.selected,ctl.choice_ids)
                if self.drag_point and self.gesture and self.gesture[0] == "drag":
                    p, origin = self.drag_point, self.gesture[1]
                    self.selection.shift(np.array([(p[0]-origin[0])/90, -(p[1]-origin[1])/90, 0.]))
                self.selection_key = sig
                self.selection.set_z_index(5)
                self.add(self.selection)
                self.bring_to_front(self.chrome)

        def enqueue_endpoint(self, job):
            """Only an already handed-off dispatch job enters the shared planner."""
            if endpoint is None or not isinstance(job, Dispatch):
                return
            if self.endpoint_job is not None or ctl.model_request is not job.request:
                if ctl.model_request is job.request:
                    ctl.cancel("Endpoint dispatch was not owned; board retained.")
                return
            self.endpoint_job,self.inflight=job,job.request
            def work():
                try:
                    receipt=endpoint.execute(job)
                    completed=(job,receipt,False)
                except Exception:
                    completed=(job,None,True)
                # Post even an obsolete completion. Main tick always pumps again.
                endpoint_result.put(completed)
            try:
                threading.Thread(target=work,daemon=True).start()
            except RuntimeError:
                endpoint_result.put((job,None,True))

        def take_endpoint_results(self):
            if endpoint is None:
                return
            while True:
                try:
                    job,receipt,fault=endpoint_result.get_nowait()
                except queue.Empty:
                    return
                if self.endpoint_job is not job:
                    continue
                self.endpoint_job=self.inflight=None
                if fault and ctl.model_request is job.request:
                    ctl.cancel("Local endpoint dispatch failed; board retained.")
                elif receipt is not None:
                    endpoint.deliver(receipt,observe_frame(self))
                    self.fence_unseen_draft()
                # Pump after popping every owned completion, including None.
                self.pump()

        def retire_stale_request(self):
            if getattr(self,"endpoint_dispatch",None) is not None:
                return  # the common dispatcher owns all requests in this profile
            # Controller invalidation is authoritative even if cancellation races
            # an already computed reply. Never auto-restart or reissue that turn.
            if self.inflight is not None and ctl.model_request is not self.inflight:
                self.inflight_admission.revoke()
                if not ctl.whole_turn:
                    self.inflight = self.inflight_admission = None
                    planner.cancel()
                # An admitted request in the normal path may finish its bounded
                # call. Drain its result before advancing the latest queued turn.

        def dispatch(self, job):
            dispatch=getattr(self,"endpoint_dispatch",None)
            if dispatch is not None:
                # Return from transcript review supplies an already accepted
                # active turn, not another queued or raw input.
                self.enqueue_endpoint(dispatch.accepted(job,native_busy=self.endpoint_job is not None))
                if ctl.status.startswith("Gemma is not ready"):
                    if self.worker_notice or planner.state in {"cold", "failed"}:
                        ctl.status = self.worker_notice or _REOPEN
                return
            self.retire_stale_request()
            if job is None:
                return
            # Routing passes the original drawing instruction. The model never
            # runs on the UI thread.
            req = ctl.route(job, worker_ready=bool(planner and planner.ready))
            if req is None:
                if ctl.status.startswith("Gemma is not ready"):
                    if self.worker_notice or planner and planner.state in {"cold", "failed"}:
                        ctl.status = self.worker_notice or _REOPEN
                return
            self.dispatch_request(req)

        def dispatch_request(self, req):
            if getattr(self,"endpoint_dispatch",None) is not None:
                raise ValueError("Legacy worker admission cannot enter the endpoint profile.")
            self.retire_stale_request()
            deadline = ctl.model_deadline(req)
            if deadline is None:
                return
            if planner is None or not model_slot.acquire(blocking=False):
                ctl.model_result(req, None, "Local worker is busy. No change made.")
                return

            self.inflight = req
            admission = self.inflight_admission = _AttemptAdmission()
            def work():
                try:
                    if not admission.admit(lambda: ctl.model_request is req and ctl.clock() < deadline):
                        raise TimeoutError("The drawing attempt was revoked before dispatch.")
                    remaining = min(GEMMA_TIMEOUT_SECONDS, deadline - ctl.clock())
                    if remaining <= 0:
                        raise TimeoutError("The drawing attempt expired before dispatch.")
                    output = (req, planner.infer(req, timeout=remaining), None)
                except Exception:
                    output = (req, None, "Local worker failed or timed out.")
                finally:
                    model_slot.release()
                # The UI may schedule the next attempt immediately after
                # receipt; release the single worker slot before queuing it.
                result.put(output)
            threading.Thread(target=work, daemon=True).start()

        def pump(self):
            self.retire_stale_request()
            dispatch=getattr(self,"endpoint_dispatch",None)
            if dispatch is not None:
                if self.endpoint_job is None:
                    self.enqueue_endpoint(dispatch.pump())
                    if ctl.status.startswith("Gemma is not ready"):
                        if self.worker_notice or planner.state in {"cold", "failed"}:
                            ctl.status = self.worker_notice or _REOPEN
            elif not (ctl.whole_turn and self.inflight is not None):
                self.dispatch(ctl.advance())
            if ctl.review is not self.review_turn:
                self.review_turn = ctl.review
                if ctl.review:
                    self.draft = ctl.review.text

        def sync_mic(self):
            if (self.capture or self.ptt_finishing) and ctl.session is None:
                voice.stop()
                self.capture = self.capture_ready = self.ptt_held = self.ptt_finishing = False
                self.ptt_deadline = None
                self.draft = ""

        def draw_idle_frame(self):
            # A background repaint may update the view without the user
            # seeing it. Match the shown ticket and this focused interval.
            shown_ticket = self.shown_closed_label_ticket
            shown_proposal = self.shown_proposal if ctl.proposal else None
            focus_generation, focused = self.focus_generation, self.focused
            front=getattr(self,"endpoint_front",None)
            dispatch=getattr(self,"endpoint_dispatch",None)
            before=observe_frame(self) if front is not None else None
            self.update_frame(0, force_draw=True)
            if front is not None:
                after=observe_frame(self)
                front.paint_after_swap(before,after,self.shown_endpoint_panel,shown_proposal)
            if dispatch is None or shown_proposal is None or shown_proposal is not dispatch.entry.arrow:
                ctl.proposal_presented(shown_proposal if focused and self.focused
                                       and self.focus_generation == focus_generation else None)
            self.label_editor.notice_presented(
                focused=focused and self.focused and self.focus_generation == focus_generation,
                shown_ticket=shown_ticket,
            )

        def handle_model_result(self, req, raw, error):
            if self.inflight is req:
                self.inflight = self.inflight_admission = None
            ctl.model_result(req, raw, error)
            retry = ctl.take_model_retry()
            if retry is not None:
                self.dispatch_request(retry)

        def fence_unseen_draft(self):
            if ctl.proposal and (self.draft or self.input_rejected):
                # This new draft began before the model offered a review.
                # Clearing the draft later cannot resurrect the old offer.
                ctl.description_draft_started()
                ctl.status = "Older proposal discarded. Finish your new request."
            if ctl.awaiting_label and (self.draft or self.input_rejected):
                # Editing started before this question was shown. Its answer
                # must not inherit authority from an unseen question.
                ctl.dismiss_label_question()
                ctl.status = "Finish the new drawing request and include its label."

        def tick(self):
            # Service an already-clicked export before promoting held speech or
            # consuming any more audio; the modal then explicitly stops the mic.
            run_export, export_approval = ctl.take_export_request()
            if run_export:
                self.file_action("export", approval=export_approval)
            for e in voice.poll():
                if e.kind == "ready" and self.capture and e.session == ctl.session:
                    self.capture_ready = True
                if e.kind == "capture_stopped" and self.ptt_finishing and e.session == ctl.session:
                    self.capture = self.capture_ready = False
                    if not ctl.showing_repeat_notice:
                        ctl.status = "Microphone off. Finishing local recognition."
                elif e.kind == "ptt_done" and self.ptt_finishing and e.session == ctl.session:
                    ctl.end_capture(e.session)
                    self.capture = self.capture_ready = self.ptt_finishing = False
                    self.ptt_deadline = None
                elif (endpoint is not None and self.endpoint_job is None and e.kind=="final"
                      and self.capture and not (self.presenting or self.draft or self.input_rejected
                                                or self.ptt_held or self.ptt_finishing)):
                    self.enqueue_endpoint(endpoint.voice(e,observe_frame(self)))
                elif endpoint is not None and e.kind=="final":
                    # If dedicated ingress is unavailable (including native
                    # ownership outliving the worker lock), refuse known
                    # ambiguous finals instead of draining them as stock.
                    endpoint.receive_while_busy(e)
                else:
                    ctl.receive(e)
                self.pump()
                self.sync_mic()
            if self.ptt_deadline is not None and time.monotonic() > self.ptt_deadline:
                self.stop("Release timed out. Microphone stopped; check the board and retry.", error=True)
            while True:
                try:
                    req, raw, error = result.get_nowait()
                except queue.Empty:
                    break
                if req is None:
                    self.worker_notice = error
                    ctl.status = error
                else:
                    self.handle_model_result(req, raw, error)
                    self.fence_unseen_draft()
            self.take_endpoint_results()
            ctl.expire_model()
            self.retire_stale_request()
            if (planner and planner.state in {"cold", "failed"}
                    and ctl.status.startswith(("Gemma translation", "Gemma timed out"))):
                ctl.status = _REOPEN
            self.pump()
            self.sync_mic()
            self.refresh_strip()
            if not ctl.staged:
                self.refresh_selection()
                self.refresh_reveal()
                self.draw_idle_frame()
                return
            token, candidate, _ = ctl.staged
            previous, group = self.drawn, None
            old_ids = tuple(ctl.board.nodes)
            committed = entered_frame = False
            try:
                base = scene_group(candidate)
                layout = build_geometry(candidate)
                view = Viewport() if self.open_pending is candidate else self.view
                if self.drag_candidate is candidate:
                    view = Viewport(manual=self.view.transform(self.layout))
                group = apply_view(base.copy(),layout,view)
                # Constructing or laying out the scene can outlive a label
                # question. The candidate cannot enter the native display then.
                if ctl.preflight_frame(token):
                    entered_frame = True
                    self.remove(previous, self.selection, self.reveal_group)
                    self.add(group)
                    self.bring_to_front(self.chrome)
                    self.update_frame(0, force_draw=True)  # real GL draw + swap
                    committed = ctl.ack(token)
            except Exception as exc:
                ctl.ack(token, error=str(exc)[:210] or "Could not present this diagram.")
                committed = False
            if committed:
                self.drawn, self.base_group = group, base
                self.view, self.layout = view, layout
                if self.open_pending is candidate:
                    self.saved_revision = ctl.board.revision
                self.reveal.arm(old_ids, ctl.board)
            elif entered_frame:
                if group is not None:
                    self.remove(group)
                self.add(previous)
                self.bring_to_front(self.chrome)
            self.drag_candidate = self.open_pending = self.gesture = self.drag_point = self.selection_key = None
            self.refresh_selection()
            self.refresh_reveal()
            self.refresh_strip()
            self.draw_idle_frame()

        def refresh_reveal(self):
            overlay = self.reveal.group_if_changed(ctl.board)
            if overlay is not None:
                self.remove(self.reveal_group)
                self.reveal_group = apply_view(overlay,self.layout,self.view).set_z_index(4)
                self.add(self.reveal_group)
                self.bring_to_front(self.chrome)

        def refresh_strip(self):
            self.label_editor.sync(ctl)
            editor = self.label_editor
            prompt_token = (ctl.exact_label_prompt if not (self.presenting or self.draft
                                                           or self.input_rejected or editor.ticket) else None)
            state = "unavailable" if self.worker_notice or planner is None else planner.state
            if state in {"cold", "failed"}:
                state = "reopen to retry"
            kind = f"Gemma · {state}" if fixture_png is None else "Static render check"
            # Microphone state is independent of the editing/clarification status.
            badge = ("MIC OFF" if self.ptt_finishing and not self.capture else "MIC CLOSING" if self.ptt_finishing else "MIC STARTING" if self.capture and not self.capture_ready
                     else "MIC ON · HELD" if self.ptt_held else "MIC ON" if self.capture else "MIC OFF")
            self.mic_badge = badge
            # A dropped/no-speech turn leaves no text. Do not ask a speaker to
            # enable a microphone that is already on or still being authorized.
            prompt = ("Finishing the spoken command…" if self.ptt_finishing else
                      "Listening for your next command…" if self.capture and self.capture_ready else
                      "Waiting for the local microphone…" if self.capture else
                      "Type a command, or turn on the mic")
            content = self.draft or ctl.partial or ctl.last_transcript
            transcript = content or prompt
            proposal = ctl.reviewable_proposal() if not (self.presenting or self.draft or self.input_rejected) else None
            dispatch=getattr(self,"endpoint_dispatch",None)
            panel=(panel_for(dispatch.entry,observe_frame(self)) if dispatch is not None and
                   proposal is None and self.capture and not (self.presenting or self.draft or
                   self.input_rejected or self.ptt_held or self.ptt_finishing or editor.ticket)
                   else None)
            status = ctl.status
            # Keep the entry instruction once, above its readiness confirmation.
            # This is display copy only. Never shorten a transcript, error,
            # listening cue, label question, or presenting-mode message.
            if (not (content or self.presenting or self.capture or self.ptt_finishing
                     or self.input_rejected or prompt_token or editor.ticket
                     or ctl.choice_ids or ctl.awaiting_label)
                    and ctl.phase == "ready" and status == "Ready. Type a command or enable the microphone."):
                status = "Ready."
            sig = (ctl.architecture, id(proposal), transcript if not self.presenting else None,
                   status, ctl.phase, badge, self.presenting,
                   kind, tuple(ctl.choice_ids), prompt_token, editor.ticket, editor.text, editor.message, panel)
            if sig == self.chrome_key:
                return
            self.remove(self.chrome)

            def label(s, x, y, size, max_width, color=INK, align_left=False, role="body", **style):
                t = Text(s, font=ui.face(role), font_size=size, disable_ligatures=True,
                         fill_color=color, **style)
                if t.get_width() > max_width:
                    t.set_width(max_width)
                t.move_to(np.array([x + (t.get_width() / 2 if align_left else 0), y, 0.]))
                return t

            # Opaque margins keep text and actions readable when a manual pan crosses chrome.
            g = VGroup()
            def mask(w,h,x,y):
                return Rectangle(width=w,height=h,fill_color=PAPER,fill_opacity=1,
                                 stroke_width=0).move_to(np.array([x,y,0.]))
            g.add(mask(14.25, 80/90, 0, 4-40/90), mask(14.25,130/90,0,-4+65/90),
                  mask(26/90,5.69,-(640-13)/90,.28), mask(26/90,5.69,(640-13)/90,.28))
            left = ui.CHROME_TEXT_LEFT
            mic_x, mic_w = 5.85, 2.08
            stop_x, stop_w = _FOOTER_TARGETS["stop"]
            # Both strips start on the text rail and end flush with the actual
            # outer control on their row. Do not reposition actionable controls.
            for y, right in ((3.14, mic_x+mic_w/2), (-2.70, stop_x+stop_w/2)):
                g.add(Line(np.array([left,y,0]),np.array([right,y,0]),
                           stroke_color=ui.RULE,stroke_width=ui.DIVIDER_STROKE))
            title_size = 34
            g.add(label("draw.voice",left,3.58,title_size,2.02,INK,True,"headline",
                        weight="ultrabold", t2c={".": ui.PERIOD},
                        global_config={"letter_spacing": str(round(-.07 * title_size * 1024))}))
            meta = "Presenting" if self.presenting else kind
            meta_ink = ui.RUST if not self.presenting and state in {"unavailable","reopen to retry"} and fixture_png is None else ui.SECONDARY
            g.add(label(meta,-4.43,3.57,21,5.10,meta_ink,True,"meta"))
            self.buttons.clear()
            def button(name,x,y,title,w,fill=ui.CONTROL_FILL,ink=INK,edge=ui.CONTROL_RULE,layer=None):
                group=g if layer is None else layer
                group.add(RoundedRectangle(width=w,height=_BUTTON_HEIGHT,corner_radius=ui.CONTROL_RADIUS,
                                       stroke_width=ui.CONTROL_STROKE,stroke_color=edge,
                                       fill_color=fill,fill_opacity=1).move_to(np.array([x,y,0.])))
                group.add(label(title,x,y,21,w-2*ui.CONTROL_LABEL_PAD,ink,weight="semibold"))
                self.buttons[name] = _button_bounds(x,y,w)
                return self.buttons[name]
            def footer(name,title):
                x,w = _FOOTER_TARGETS[name]
                button(name,x,_FOOTER_Y,title,w,ink=ui.RUST if name=="stop" else INK)
            active = self.capture
            button("mic",mic_x,3.61,badge,mic_w,ui.MIC_WASH if active else ui.CONTROL_FILL,
                   ui.FOREST if active else ui.SECONDARY,ui.FOREST if active else ui.CONTROL_RULE)
            button("present",3.66,3.61,"Edit" if self.presenting else "Present",1.50,
                   ui.PRIMARY_FILL,ui.CONTROL_FILL,ui.PRIMARY_FILL)
            if not self.presenting and fixture_png is None:
                button("describe",1.63,3.61,"Commands" if ctl.architecture else "Describe",1.86)
            self.shown_proposal = proposal
            self.shown_endpoint_panel = None
            choice_layer = None
            self.shown_label_prompt = prompt_token
            self.shown_closed_label_ticket = editor.ticket if editor.message else None
            if proposal is not None:
                button("approve",1.03,_FOOTER_Y,"Approve",1.90,ui.FOREST,ui.CONTROL_FILL,ui.FOREST)
                for i,line in enumerate(("Proposed only",) + proposal.rows):
                    g.add(label(line,left,-2.89-i*.29,22,6.55,INK,True))
            elif panel is not None:
                choice_layer=VGroup()
                panel.render(lambda name,x,y,title,w: button(name,x,y,title,w,layer=choice_layer),
                             lambda title: choice_layer.add(label(title,left,-2.87,22,9.5,INK,True)))
            elif editor.ticket is not None:
                footer("label_field","Commands")
                if editor.message:
                    for i,line in enumerate(textwrap.wrap(editor.message,width=44)[:3]):
                        g.add(label(line,left,-2.93-i*.30,24,6.70,INK,True))
                else:
                    target = "three-box stack" if editor.ticket.question.kind == "stack" else "box"
                    g.add(label(f"Label for new {target}",left,-2.93,21,6.70,INK,True))
                    g.add(RoundedRectangle(width=ui.FIELD_WIDTH,height=.48,corner_radius=ui.CONTROL_RADIUS,
                                           stroke_width=ui.FIELD_STROKE,stroke_color=ui.SLATE,
                                           fill_color=ui.FIELD_WASH,fill_opacity=1)
                          .move_to(np.array([left+ui.FIELD_WIDTH/2,-3.30,0.])))
                    # The placeholder is visible only; it is never a draft or a label.
                    g.add(label(editor.text or "Type the exact label",left+ui.FIELD_TEXT_PAD,-3.30,23,
                                ui.FIELD_WIDTH-2*ui.FIELD_TEXT_PAD,
                                INK if editor.text else ui.SECONDARY,True))
                    g.add(label("Return draws · Commands discards",left,-3.71,17,6.70,ui.SECONDARY,True))
            elif prompt_token is not None:
                footer("label_field","Type label")
                for i,line in enumerate(textwrap.wrap(ctl.status,width=44)[:3]):
                    g.add(label(line,left,-2.93-i*.30,24,6.70,INK,True))
            elif (ctl.choice_ids or ctl.awaiting_label) and not self.draft:
                # The question is the primary action, not fine-print status
                # beneath a duplicate transcript. Preserve tap targets at 800px.
                for i,line in enumerate(textwrap.wrap(ctl.status,width=53)[:4]):
                    g.add(label(line,left,-2.93-i*.30,24,8.62,INK,True))
            else:
                if not self.presenting:
                    g.add(label(transcript,left,-3.04,26,8.3,INK,True))
                lines = textwrap.wrap(status or "Ready.",width=74)
                for i,line in enumerate(lines[:3]):
                    y = (-3.40 if not self.presenting else -3.05)-i*.22
                    g.add(label(line,left,y,18,8.75,ui.RUST if ctl.phase=="error" else ui.SECONDARY,True))
            footer("fit","Fit")
            if not self.presenting:
                footer("undo","Undo")
            footer("stop","Stop")
            if panel is not None:
                if panel.check_controls(self.buttons):
                    self.shown_endpoint_panel=panel
                    g.add(choice_layer)
                else:
                    for j in range(len(panel.hits)):
                        self.buttons.pop(f"endpoint_{j}",None)
                    self.endpoint_front.invalidate_owned()

            # A separate render batch is essential: ManimGL otherwise paints all
            # VGroup fills together, then diagram strokes over the toolbar mask.
            g.set_z_index(20)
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
