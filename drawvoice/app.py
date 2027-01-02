"""One local window for Gemma-first drawing commands. Starts muted."""
import argparse
import json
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
from .ui_chrome import BUTTON_HEIGHT as _BUTTON_HEIGHT
from .ui_chrome import FOOTER_TARGETS as _FOOTER_TARGETS
from .ui_chrome import FOOTER_Y as _FOOTER_Y
from .ui_chrome import button_bounds as _button_bounds
from .voice import Voice

_REOPEN = "Gemma unavailable. Board retained. Reopen to retry."


def options(argv=None):
    p = argparse.ArgumentParser(
        description="draw.voice. Local Gemma interprets spoken and typed drawing commands. Starts muted.",
        allow_abbrev=False)
    p.add_argument("--review-voice", action="store_true", help="Edit each final transcript before applying.")
    p.add_argument("--ptt", action="store_true", help="Enable hold-F8 push-to-talk. Starts muted; release to finish.")
    p.add_argument("--reveal", action="store_true", help="Briefly highlight new nodes unless Reduce Motion is on.")
    p.add_argument("--size", choices=("1280x720", "800x450"), default="1280x720")
    return p.parse_args(argv)


def _runtime_controller(a):
    return Controller(review_voice=a.review_voice)


def run_app(a):
    """Launch the single local Gemma desktop application."""
    from .endpoint_canvas import observe_frame, panel_for, FrontendChoices
    from .build_info import capture_build_identity
    from .diagnostic_receipt import diagnostic_receipt
    from endpoint_dispatch import EndpointDispatch, Dispatch
    identity = capture_build_identity()
    ctl = _runtime_controller(a)
    ctl.reserve_repair_window = True
    startup_notice = None
    planner = None
    try:
        planner = LocalPlanner()
    except (OSError, ValueError) as exc:
        problem = str(exc) if isinstance(exc, ValueError) else "Local Gemma files could not be read."
        startup_notice = f"{problem} Check the installation, then reopen draw.voice."
        ctl.status = startup_notice
    voice = Voice()
    endpoint = EndpointDispatch(ctl, planner)
    endpoint_result = queue.SimpleQueue()
    result = queue.SimpleQueue()
    width, height = map(int, a.size.split("x"))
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
    from .ui_chrome import (ChromeSnapshot, FIELD_BOUNDS, build_chrome, build_reflow_sheet,
                            chrome_signature, manim_primitives, mic_badge_text)
    from .ui_state import SHORTCUTS_TEXT, UIState, zoom_percent
    from .ui_theme import CHROME_PAPER as PAPER, CHROME_INK as INK
    from .viewport import Viewport, from_scene
    from .render import apply_view, selection_group
    from .reveal import Reveal
    from .grid import DotGrid

    class Canvas(Scene):
        default_camera_config = {"background_color": PAPER, "fps": 30}

        def __str__(self):
            return "draw.voice"

        def setup(self):
            # Scene.add indexes each descendant by Python id. A lookup table must not
            # own discarded geometry; visible groups and pending frames own live objects.
            self.id_to_mobject_map = WeakValueDictionary(self.id_to_mobject_map)
            self.controller = ctl
            self.build_identity = identity
            self.drawn, self.chrome = VGroup(), VGroup()
            self._start_render_resource_reclamation()
            self.ui_state = UIState()
            self._cursor_applied = None
            self._chrome_primitives = manim_primitives()
            self.chrome_key, self.review_turn = None, None
            self.owned_export_panel = False
            self.worker_notice = startup_notice
            self.draft, self.focused, self.quit_interaction = "", True, False
            self.shown_proposal = None
            self.shown_endpoint_panel = None
            self._clear_approval()
            self.endpoint_dispatch = endpoint
            self.endpoint_front = FrontendChoices(endpoint)
            self.endpoint_job = None
            self.focus_generation = 0
            self.capture = self.capture_ready = self.input_rejected = False
            self.buttons = {}
            self.view = Viewport()
            self.grid = DotGrid()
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


        def update_frame(self, *args, grid_view=None, **kwargs):
            # A staged frame can use a new fit before the controller ACKs it.
            # On rejection, the next frame uses the still-current view/layout.
            if hasattr(self, "grid"):
                view, layout = grid_view or (self.view, self.layout)
                self.grid.sync(self, view, layout, tuple(self.window.size), self.presenting)
            return super().update_frame(*args, **kwargs)

        def toggle_grid(self):
            if self.focused and not self.presenting:
                self.grid.enabled = not self.grid.enabled
                ui_state = getattr(self, "ui_state", None)
                if ui_state is not None:
                    ui_state.show_toast("Grid on." if self.grid.enabled else "Grid off.", "info", now=time.monotonic())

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
            if ctl.active or ctl.pending or ctl.staged or ctl.review or self.draft:
                ctl.status = "Finish or cancel the current edit before enabling the mic."
                return
            try:
                ctl.begin(voice.start_ptt() if ptt else voice.start(), ptt=ptt)
                self.capture = True
                self.capture_ready = False
                self.draft = ""
            except (RuntimeError, OSError) as exc:
                self.stop(str(exc), error=True)

        def stop(self, reason="Cancelled; listening stopped.", *, error=False):
            self._clear_approval()
            voice.stop()
            ctl.cancel(reason, error=error)
            front=getattr(self,"endpoint_front",None)
            if front is not None:
                front.paint = None
            self.capture = self.capture_ready = self.input_rejected = False
            self.ptt_held = self.ptt_finishing = False
            self.ptt_deadline = self.drag_candidate = None
            self.gesture = self.open_pending = self.drag_point = None
            self.selection_key = None
            self.draft = ""
            ui_state = getattr(self, "ui_state", None)
            if ui_state is not None:
                ui_state.clear_pointer()
                ui_state.clear_focus()
                ui_state.dismiss_toast()

        def paste_text(self, value):
            if value:
                ctl.description_draft_started()
            stray = "\n" in value or "\r" in value
            if stray:
                self.draft = ""
                self.input_rejected = True
                ctl.status = "Multiline paste rejected. Press Return, then paste one command."
                return
            self.on_text(value)

        def on_deactivate(self):
            self._clear_approval()
            self.focused = False
            self.focus_generation += 1
            ui_state = getattr(self, "ui_state", None)
            if ui_state is not None:
                ui_state.clear_pointer()
                ui_state.clear_focus()
                ui_state.dismiss_toast()
            if not getattr(self, "owned_export_panel", False):
                self.stop("Window inactive; listening stopped. Board retained.")

        def on_activate(self):
            self._clear_approval()
            self.focused = True
            self.focus_generation += 1

        def on_text(self, value):
            if self.focused and not self.input_rejected and isinstance(value, str) and value.isprintable():
                if value:
                    ctl.description_draft_started()
                if self.presenting:
                    ctl.status = "Switch to Edit to type. Voice and Stop are still available."
                    return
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
            ui_state = getattr(self, "ui_state", None)
            try:
                if action == "save":
                    save_board(path, ctl.board)
                    self.saved_revision = ctl.board.revision
                    ctl.status = "Saved this diagram locally."
                    if ui_state is not None:
                        ui_state.show_toast(ctl.status, "success", now=time.monotonic())
                elif action == "export":
                    export_svg(path, ctl.board)
                    ctl.status = "Exported the diagram as SVG."
                    if ui_state is not None:
                        ui_state.show_toast(ctl.status, "success", now=time.monotonic())
                elif action == "open":
                    candidate = ctl.board.stage_open(load_board(path))
                    if ctl.stage_host(candidate, "Opened the local diagram.", replacing=True):
                        self.open_pending = candidate
                        if ui_state is not None:
                            ui_state.show_toast("Opened the local diagram.", "success", now=time.monotonic())
                else:
                    raise ValueError("Unknown file action.")
            except (ValueError, OSError) as exc:
                ctl.status = f"File operation failed; board unchanged. {exc}"[:180]
                if ui_state is not None:
                    ui_state.show_toast("File operation failed; board unchanged.", "error", now=time.monotonic())

        def show_about(self):
            # A modal must never dismiss or approve a pending drawing. Capture
            # the last diagnostic before stopping an active microphone.
            if (self.busy_for_host() or self.gesture or self.draft or self.input_rejected
                    or ctl.proposal or self.endpoint_job):
                ctl.status = "Finish or cancel the active edit before opening About."
                return
            mode = "describe" if ctl.architecture else "commands"
            state = planner.state if planner is not None else "unavailable"
            if state in {"ready", "busy"} and planner.pid is None:
                state = "failed"
            receipt = diagnostic_receipt(identity, ctl.last_diagnostic,
                                         mode=mode, model_state=state)
            if self.capture:
                self.stop("Microphone off. About is open.")
                ctl.architecture = mode == "describe"
            self.owned_export_panel = True
            try:
                from AppKit import (NSAlert, NSAlertSecondButtonReturn, NSAlertThirdButtonReturn,
                                    NSPasteboard, NSPasteboardTypeString)
                alert = NSAlert.alloc().init()
                alert.setMessageText_("About draw.voice")
                alert.setInformativeText_(
                    f"Build\n"
                    f"  Build ID: {identity.build_id}\n"
                    f"  Commit: {receipt['git_commit']}\n"
                    f"  Source SHA-256: {receipt['source_sha256']}\n"
                    f"  Artifact inventory: {'complete' if receipt['artifact_inventory_complete'] else 'incomplete'}\n\n"
                    f"Runtime\n"
                    f"  Gemma: {state}\n"
                    f"  Mode: {mode}\n\n"
                    "Copy Receipt includes local build and diagnostic metadata, not commands or diagrams.")
                for title in ("Done", "Copy Build ID", "Copy Receipt"):
                    alert.addButtonWithTitle_(title)
                choice = alert.runModal()
                value = (identity.build_id if choice == NSAlertSecondButtonReturn else
                         json.dumps(receipt, indent=2, sort_keys=True) if choice == NSAlertThirdButtonReturn
                         else None)
                if value is not None:
                    pasteboard = NSPasteboard.generalPasteboard()
                    pasteboard.clearContents()
                    if not pasteboard.setString_forType_(value, NSPasteboardTypeString):
                        ctl.status = "Could not copy build information."
                    else:
                        ctl.status = "Copied build information."
                        ui_state = getattr(self, "ui_state", None)
                        if ui_state is not None:
                            ui_state.show_toast("Copied build information.", "success", now=time.monotonic())
            except Exception:
                ctl.status = "About was unavailable. The board is unchanged."
            finally:
                self.owned_export_panel = False

        def show_shortcuts(self):
            """Read-only native keyboard shortcuts sheet (same safety guard as About)."""
            if (self.busy_for_host() or self.gesture or self.draft or self.input_rejected
                    or ctl.proposal or self.endpoint_job):
                ctl.status = "Finish or cancel the active edit before opening Shortcuts."
                return
            mode = ctl.architecture
            if self.capture:
                self.stop("Microphone off. Shortcuts sheet is open.")
                ctl.architecture = mode
            self.owned_export_panel = True
            try:
                from AppKit import NSAlert
                alert = NSAlert.alloc().init()
                alert.setMessageText_("Keyboard Shortcuts")
                alert.setInformativeText_(SHORTCUTS_TEXT)
                alert.addButtonWithTitle_("Done")
                alert.runModal()
            except Exception:
                ctl.status = "Shortcuts sheet was unavailable. The board is unchanged."
            finally:
                self.owned_export_panel = False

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

        def _sync_cursor(self):
            ui_state = getattr(self, "ui_state", None)
            wnd = getattr(self, "window", None)
            native = getattr(wnd, "_window", None)
            if ui_state is None or native is None:
                return
            kind = ui_state.cursor_kind
            if kind == getattr(self, "_cursor_applied", None):
                return
            try:
                cursor_map = {
                    "default": native.CURSOR_DEFAULT,
                    "pointer": native.CURSOR_HAND,
                    "text": native.CURSOR_TEXT,
                    "grab": native.CURSOR_HAND,
                    "grabbing": native.CURSOR_SIZE,
                }
                native.set_mouse_cursor(native.get_system_mouse_cursor(cursor_map.get(kind, native.CURSOR_DEFAULT)))
                self._cursor_applied = kind
            except Exception:
                pass

        def _invoke_control(self, name):
            action = {
                "mic": self.toggle_mic,
                "undo": self.undo,
                "stop": self.stop,
                "fit": lambda: self.change_view(self.view.fit()),
                "present": self.toggle_present,
                "describe": self.toggle_describe,
                "grid": self.toggle_grid,
                "about": self.show_about,
            }.get(name)
            if action is not None:
                action()

        def on_key_press(self, symbol, modifiers):
            if symbol == key.ESCAPE:
                self.stop()
                return
            if not self.focused:
                return
            cmd = bool(modifiers & key.MOD_COMMAND)
            ui_state = getattr(self, "ui_state", None)
            if symbol == key.TAB and not cmd and not self.draft:
                if ui_state is not None:
                    ui_state.focus_cycle(self.buttons, reverse=bool(modifiers & key.MOD_SHIFT))
                return
            if symbol == key.Q and cmd:
                self.request_close()
            elif symbol == key.F8 and a.ptt:
                if not self.ptt_held and not self.capture and not self.ptt_finishing and self.focused:
                    self.toggle_mic(ptt=True)
                    self.ptt_held = self.capture
            elif symbol == key.V and modifiers & key.MOD_CTRL:
                self.toggle_mic()
            elif symbol in (key.ENTER, key.NUM_ENTER):
                if ui_state is not None and ui_state.focused_control and not self.draft and not self.input_rejected:
                    target = ui_state.focused_control
                    if target != "approve":
                        self._invoke_control(target)
                        return
                self.submit()
            elif symbol == key.SPACE and not cmd and ui_state is not None and ui_state.focused_control and not self.draft:
                target = ui_state.focused_control
                if target != "approve":
                    self._invoke_control(target)
                    return
            elif symbol == key.BACKSPACE:
                if ui_state is not None:
                    ui_state.clear_focus()
                self.input_rejected = False
                self.draft = self.draft[:-1]
            elif symbol == key.Z and cmd:
                if modifiers & key.MOD_SHIFT:
                    if ctl.redo_from_ui():
                        self.pump()
                else:
                    self.undo()
            elif cmd and symbol in (key.S, key.O, key.E):
                self.file_action({key.S: "save", key.O: "open", key.E: "export"}[symbol])
            elif cmd and symbol == key._0:
                self.change_view(self.view.fit())
            elif cmd and symbol == key._1:
                self.change_view(Viewport())
            elif cmd and symbol == key.G:
                self.toggle_grid()
            elif cmd and symbol == key.SLASH:
                self.show_shortcuts()
            elif cmd and symbol in (key.EQUAL, key.MINUS):
                self.change_view(self.view.zoom_at(self.layout, 1.25 if symbol == key.EQUAL else .8, (640,335),
                                                   allow_empty=self.grid.enabled and not self.presenting))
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
            # Track hover + native cursor only; never disturb an in-flight approval gesture.
            ui_state = getattr(self, "ui_state", None)
            if ui_state is None or not self.focused:
                return
            if getattr(self, "approval_press", None) is not None or getattr(self, "approval_swap", None) is not None:
                return
            x, y = float(point[0]), float(point[1])
            p = from_scene(point)
            in_draw = self.in_drawing(p)
            entity = self.view.hit(self.layout, p) if (in_draw and not self.gesture and not self.presenting) else None
            show_field = not (self.presenting or self.shown_proposal is not None or self.shown_endpoint_panel is not None)
            ui_state.pointer_move(
                x,
                y,
                buttons=self.buttons,
                field_bounds=FIELD_BOUNDS if show_field else None,
                entity=entity,
                in_drawing=in_draw,
                gesture_kind=self.gesture[0] if self.gesture else None,
                now=time.monotonic(),
            )
            self._sync_cursor()

        def on_mouse_press(self, point, button, modifiers):
            # A new press never carries authority from an earlier gesture.
            self.approval_press = self.approval_deferred_press = self.approval_deferred_release = None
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
                        if name == "approve":
                            # Do not stage on mouse-down. Bind this human
                            # gesture to the exact already-painted proposal.
                            if getattr(self,"approval_swap",None) is not None:
                                event=self._approval_at(point,swapping=True)
                                if event is not None:
                                    self.approval_deferred_press=(event,tuple(point[:2]))
                            else:
                                self.approval_press=self._approval_at(point)
                            return
                        ui_state = getattr(self, "ui_state", None)
                        if ui_state is not None:
                            ui_state.pointer_press(name)
                        self._invoke_control(name)
                        if hasattr(self, "_sync_cursor"):
                            self._sync_cursor()
                        return
            p = from_scene(point)
            if not self.in_drawing(p):
                return
            ui_state = getattr(self, "ui_state", None)
            if button in (mouse.RIGHT, mouse.MIDDLE) or (button == mouse.LEFT and modifiers & key.MOD_ALT):
                self.gesture = ("pan", p, self.view)
                if ui_state is not None:
                    ui_state.pointer_press(None, gesture_kind="pan")
                if hasattr(self, "_sync_cursor"):
                    self._sync_cursor()
                return
            if button != mouse.LEFT or self.busy_for_host():
                return
            target = self.view.hit(self.layout,p)
            ctl.select(target)
            if target in ctl.board.nodes:
                n = ctl.board.nodes[target]
                self.gesture = ("drag", p, target, ctl.board.revision, n["x"], n["y"])
                if ui_state is not None:
                    ui_state.pointer_press(None, gesture_kind="drag")
                if hasattr(self, "_sync_cursor"):
                    self._sync_cursor()

        def toggle_describe(self):
            if not self.focused or self.presenting or self.draft or self.gesture:
                return
            enabled = not ctl.architecture
            self.stop("Switching input mode; any earlier turn discarded.")
            ctl.set_architecture(enabled)

        def _clear_approval(self):
            self.approval_press = self.approval_paint = self.approval_swap = self.approval_swap_prior = None
            self.approval_deferred_press = self.approval_deferred_release = None

        @staticmethod
        def _same_approval(a,b):
            return (a is not None and b is not None and a[0] is b[0]
                    and a[1]==b[1] and a[2]==b[2] and a[3] is b[3])

        def _approval_at(self, point, *, swapping=False):
            """Unique hit on an owned frame; in-swap events are receipts only."""
            paint=getattr(self,"approval_swap" if swapping else "approval_paint",None)
            if (paint is None or not self.focused or self.presenting or self.draft
                    or self.input_rejected or self.gesture is not None):
                return None
            proposal, frame, bounds, owner=paint
            if (proposal is not self.shown_proposal or proposal is not ctl.reviewable_proposal()
                    or proposal is not ctl._presented_proposal
                    or frame.focus_epoch!=self.focus_generation or self.buttons.get("approve")!=bounds):
                return None
            x,y=point[:2]
            if [name for name,(l,r,b,t) in self.buttons.items() if l<=x<=r and b<=y<=t]!=["approve"]:
                return None
            dispatch=getattr(self,"endpoint_dispatch",None)
            entry=dispatch.entry if dispatch is not None and proposal is dispatch.entry.arrow else None
            observed=observe_frame(self)
            if entry is not owner:
                return None
            if swapping:
                # Native events are queued before flip and drained after it.
                # Accept only a repaint of the exact previously confirmed
                # proposal/owner/bounds and pre-swap drawable/frame. A click
                # queued over an old proposal is not authority for a newly
                # presented replacement. Never first-paint approve in swap.
                if (not self._same_approval(getattr(self,"approval_swap_prior",None),paint)
                        or observed is None or not frame.same_owned_focus(observed)
                        or observed.sequence<=frame.sequence):
                    return None
            elif observed!=frame:
                return None
            return (proposal,observed,bounds,owner)

        def approve_description(self, point):
            """Consume one mouse-down only on a matching, focused mouse-up."""
            pressed,self.approval_press=getattr(self,"approval_press",None),None
            if pressed is None:
                return False
            current=self._approval_at(point)
            if (current is None or current[0] is not pressed[0] or current[2]!=pressed[2]
                    or current[3] is not pressed[3] or not pressed[1].same_owned_focus(current[1])):
                return False
            proposal,frame,_,owner=current
            # Never downgrade a dedicated endpoint gesture to stock approval.
            # Both routes still run their original controller/owner vetoes.
            return owner.approve_arrow(proposal,frame) if owner is not None else ctl.approve_proposal(proposal)

        def toggle_present(self):
            self._clear_approval()
            front=getattr(self,"endpoint_front",None)
            if front is not None:
                front.invalidate_owned()
            self.presenting = not self.presenting
            ui_state = getattr(self, "ui_state", None)
            if ui_state is not None:
                ui_state.show_toast("Presentation view." if self.presenting else "Editing view.", "info", now=time.monotonic())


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
                self.change_view(self.gesture[2].pan(self.layout,p[0]-origin[0],p[1]-origin[1],
                                                     allow_empty=self.grid.enabled and not self.presenting))
                return
            if ctl.board.revision != self.gesture[3] or ctl.active:
                self.gesture = None
                self.selection_key = None
                return
            # Move the highlight only. No intermediate board revisions or undo entries.
            self.drag_point = p
            self.refresh_selection()

        def on_mouse_release(self, point, button, modifiers):
            ui_state = getattr(self, "ui_state", None)
            if (getattr(self,"approval_press",None) is not None
                    or getattr(self,"approval_deferred_press",None) is not None):
                if button!=mouse.LEFT:
                    self.approval_press=self.approval_deferred_press=self.approval_deferred_release=None
                elif getattr(self,"approval_swap",None) is not None:
                    event=self._approval_at(point,swapping=True)
                    if event is None:
                        self.approval_press=self.approval_deferred_press=self.approval_deferred_release=None
                    else:
                        self.approval_deferred_release=(event,tuple(point[:2]))
                else:
                    self.approve_description(point)
                if ui_state is not None:
                    ui_state.pointer_release()
                if hasattr(self, "_sync_cursor"):
                    self._sync_cursor()
                return
            if not self.gesture:
                if ui_state is not None:
                    ui_state.pointer_release()
                if hasattr(self, "_sync_cursor"):
                    self._sync_cursor()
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
                if ui_state is not None:
                    ui_state.pointer_release()
                if hasattr(self, "_sync_cursor"):
                    self._sync_cursor()

        def on_mouse_scroll(self, point, offset, x_offset, y_offset):
            p = from_scene(point)
            if self.focused and not self.gesture and self.in_drawing(p) and y_offset:
                factor = 1.08 ** max(-5, min(5, y_offset))
                self.change_view(self.view.zoom_at(self.layout,factor,p,
                                                   allow_empty=self.grid.enabled and not self.presenting))

        def refresh_selection(self):
            ui_state = getattr(self, "ui_state", None)
            hovered = ui_state.hovered_entity if (ui_state is not None and not self.presenting) else None
            dragging = bool(self.drag_point and self.gesture and self.gesture[0] == "drag")
            sig = (ctl.board.revision, self.view, ctl.selected, hovered, self.drag_point, dragging)
            if self.selection_key != sig:
                self.remove(self.selection)
                self.selection = selection_group(self.layout, self.view, ctl.selected,
                                                 hovered=hovered, dragging=dragging)
                if dragging:
                    p, origin = self.drag_point, self.gesture[1]
                    self.selection.shift(np.array([(p[0]-origin[0])/90, -(p[1]-origin[1])/90, 0.]))
                self.selection_key = sig
                self.selection.set_z_index(5)
                self.add(self.selection)
                self.bring_to_front(self.chrome)

        def enqueue_endpoint(self, job):
            """Only an already handed-off dispatch job enters the shared planner."""
            if not isinstance(job, Dispatch):
                return
            if self.endpoint_job is not None or ctl.model_request is not job.request:
                if ctl.model_request is job.request:
                    ctl.cancel("Endpoint dispatch was not owned; board retained.")
                return
            self.endpoint_job=job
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
            while True:
                try:
                    job,receipt,fault=endpoint_result.get_nowait()
                except queue.Empty:
                    return
                if self.endpoint_job is not job:
                    continue
                self.endpoint_job=None
                if fault and ctl.model_request is job.request:
                    ctl.cancel("Local endpoint dispatch failed; board retained.")
                elif receipt is not None:
                    endpoint.deliver(receipt,observe_frame(self))
                    self.fence_unseen_draft()
                # Pump after popping every owned completion, including None.
                self.pump()

                # An admitted request in the normal path may finish its bounded
                # call. Drain its result before advancing the latest queued turn.

        def dispatch(self,job):
            self.enqueue_endpoint(endpoint.accepted(job,native_busy=self.endpoint_job is not None))
            if ctl.status.startswith("Gemma is not ready") and (self.worker_notice or planner is None
                                                                 or planner.state in {"cold","failed"}):
                ctl.status=self.worker_notice or _REOPEN


        def pump(self):
            if self.endpoint_job is None:
                self.enqueue_endpoint(endpoint.pump())
                if ctl.status.startswith("Gemma is not ready") and (self.worker_notice or planner is None
                                                                     or planner.state in {"cold","failed"}):
                    ctl.status=self.worker_notice or _REOPEN
            if ctl.review is not self.review_turn:
                self.review_turn=ctl.review
                if ctl.review:
                    self.draft=ctl.review.text

        def sync_mic(self):
            if (self.capture or self.ptt_finishing) and ctl.session is None:
                voice.stop()
                self.capture = self.capture_ready = self.ptt_held = self.ptt_finishing = False
                self.ptt_deadline = None
                self.draft = ""

        def draw_idle_frame(self):
            # A background repaint may update the view without the user
            # seeing it. Match the shown ticket and this focused interval.
            shown_proposal = self.shown_proposal if ctl.proposal else None
            focus_generation, focused = self.focus_generation, self.focused
            front=getattr(self,"endpoint_front",None)
            dispatch=getattr(self,"endpoint_dispatch",None)
            before=observe_frame(self)
            bounds=self.buttons.get("approve")
            owner=dispatch.entry if dispatch is not None and shown_proposal is dispatch.entry.arrow else None
            swap=((shown_proposal,before,bounds,owner) if
                  shown_proposal is not None and before is not None and bounds is not None and focused else None)
            prior=getattr(self,"approval_paint",None)
            self.approval_swap=swap
            self.approval_swap_prior=prior if self._same_approval(prior,swap) else None
            self.approval_paint=self.approval_deferred_press=self.approval_deferred_release=None
            try:
                self.update_frame(0, force_draw=True)
            except BaseException:
                self._clear_approval()
                raise
            after=observe_frame(self)
            # An event that stops, changes focus or presents another mode
            # cleared this exact swap context. Never resurrect its receipts.
            owned_swap=swap is not None and self.approval_swap is swap
            deferred_press=self.approval_deferred_press if owned_swap else None
            deferred_release=self.approval_deferred_release if owned_swap else None
            self.approval_swap=self.approval_swap_prior=self.approval_deferred_press=self.approval_deferred_release=None
            if front is not None:
                front.paint_after_swap(before,after,self.shown_endpoint_panel,shown_proposal)
            current_owner=dispatch.entry if dispatch is not None and shown_proposal is dispatch.entry.arrow else None
            confirmed_swap=(owned_swap and shown_proposal is not None
                            and self.shown_proposal is shown_proposal and focused and self.focused
                            and self.focus_generation==focus_generation and after is not None
                            and before.same_owned_focus(after) and after.sequence>before.sequence
                            and self.buttons.get("approve")==bounds and owner is current_owner
                            and not (self.presenting or self.draft or self.input_rejected or self.gesture is not None))
            if dispatch is None or shown_proposal is None or shown_proposal is not dispatch.entry.arrow:
                # Bind controller presentation (including a strict first-paint
                # deadline) to this actual owned native foreground swap.
                ctl.proposal_presented(shown_proposal if confirmed_swap else None)
            if confirmed_swap and ctl._presented_proposal is shown_proposal:
                self.approval_paint=(shown_proposal,after,bounds,owner)
            pressed=getattr(self,"approval_press",None)
            paint=self.approval_paint
            if pressed is not None and (paint is None or paint[0] is not pressed[0] or paint[2]!=pressed[2]
                    or paint[3] is not pressed[3] or not pressed[1].same_owned_focus(paint[1])):
                self.approval_press=None
            # Complete a native click that arrived during swap only against
            # the identical just-verified paint (or reject it). Re-observe
            # the owned drawable and unique hit; the controller/endpoint
            # still authorizes only the consumed, exact proposal ticket.
            if deferred_press is not None:
                expected,point=deferred_press
                current=self._approval_at(point)
                self.approval_press=current if self._same_approval(expected,current) else None
            if deferred_release is not None:
                expected,point=deferred_release
                if self._same_approval(expected,self._approval_at(point)):
                    self.approve_description(point)
                else:
                    self.approval_press=None


        def fence_unseen_draft(self):
            if ctl.proposal and (self.draft or self.input_rejected):
                # This new draft began before the model offered a review.
                # Clearing the draft later cannot resurrect the old offer.
                ctl.description_draft_started()
                ctl.status = "Older proposal discarded. Finish your new request."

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
                elif (self.endpoint_job is None and e.kind=="final"
                      and self.capture and not (self.presenting or self.draft or self.input_rejected
                                                or self.ptt_held or self.ptt_finishing)):
                    self.enqueue_endpoint(endpoint.voice(e,observe_frame(self)))
                elif e.kind=="final":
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
                    raise RuntimeError("Unexpected worker result outside the dispatcher.")
            self.take_endpoint_results()
            ctl.expire_model()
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
                reviewed=getattr(candidate,"_reviewed_reflow_geometry",None)
                layout = reviewed.drawing() if reviewed is not None else build_geometry(candidate)
                base = scene_group(candidate, layout=layout)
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
                    self.update_frame(0, force_draw=True, grid_view=(view, layout))  # real GL draw + swap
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
            proposal = ctl.reviewable_proposal() if not (self.presenting or self.draft or self.input_rejected) else None
            if getattr(self, "approval_press", None) is not None and self.approval_press[0] is not proposal:
                self._clear_approval()
            dispatch = getattr(self, "endpoint_dispatch", None)
            panel = (
                panel_for(dispatch.entry, observe_frame(self))
                if dispatch is not None
                and proposal is None
                and self.capture
                and not (self.presenting or self.draft or self.input_rejected or self.ptt_held or self.ptt_finishing)
                else None
            )
            ui_state = getattr(self, "ui_state", None)
            if ui_state is None:
                ui_state = UIState()
                self.ui_state = ui_state
            board = getattr(ctl, "board", None)
            board_empty = (not board.nodes) if board is not None else None
            now = time.monotonic()
            in_approval = (
                getattr(self, "approval_press", None) is not None
                or getattr(self, "approval_swap", None) is not None
            )
            active_tooltip = None if in_approval else ui_state.tooltip_control(now)
            active_toast = None if (proposal is not None or panel is not None) else ui_state.active_toast(now)
            snap = ChromeSnapshot(
                architecture=ctl.architecture,
                presenting=self.presenting,
                grid_enabled=self.grid.enabled,
                focused=getattr(self, "focused", True),
                capture=self.capture,
                capture_ready=self.capture_ready,
                ptt_held=self.ptt_held,
                ptt_finishing=self.ptt_finishing,
                draft=self.draft,
                partial=ctl.partial,
                last_transcript=ctl.last_transcript,
                input_rejected=self.input_rejected,
                in_review=bool(getattr(ctl, "review", None)),
                status=ctl.status,
                phase=ctl.phase,
                planner_state=planner.state if planner is not None else "",
                worker_notice=self.worker_notice,
                proposal=proposal,
                panel=panel,
                board_empty=board_empty,
                zoom_pct=zoom_percent(getattr(self, "view", None), getattr(self, "layout", None)),
                ui_state=ui_state,
                active_tooltip=active_tooltip,
                active_toast=active_toast,
            )
            self.mic_badge = mic_badge_text(snap)
            sig = chrome_signature(snap)
            if sig == self.chrome_key:
                return
            # New chrome has not yet swapped into the front buffer.
            self.approval_paint = self.approval_swap = self.approval_swap_prior = None
            self.approval_deferred_press = self.approval_deferred_release = None
            self.remove(self.chrome)
            self.shown_proposal = proposal
            self.shown_endpoint_panel = None
            prim = getattr(self, "_chrome_primitives", None) or manim_primitives()
            try:
                g, buttons, shown_panel = build_chrome(
                    snap,
                    prim,
                    render_reflow=lambda prop: build_reflow_sheet(
                        prop, board=ctl.board, ctl=ctl, prim=prim, scene_group_fn=scene_group
                    ),
                )
            except Exception:
                # No incomplete, clipped, expired, or unrenderable move list may
                # earn the existing click authority.
                ctl.description_draft_started()
                ctl.status = "Complete re-layout preview unavailable. Board retained."
                self.shown_proposal = self.shown_endpoint_panel = None
                self.chrome_key = None
                self.refresh_strip()
                return
            self.buttons.clear()
            self.buttons.update(buttons)
            ui_state.sync_visible_buttons(self.buttons)
            if panel is not None and shown_panel is None:
                self.endpoint_front.invalidate_owned()
            self.shown_endpoint_panel = shown_panel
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
        tempfile.tempdir = previous_tempdir
        temp.cleanup()


def main():
    run_app(options())


if __name__ == "__main__":
    main()
