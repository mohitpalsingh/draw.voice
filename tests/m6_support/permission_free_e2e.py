"""Permission-free in-process end-to-end harness for draw.voice.

Runs the real desktop application in-process (`drawvoice.app.run_app`) with:
- Synthetic voice (`InjectedVoice`, no audio device / microphone).
- Model-free planner (`LocalPlanner.start` patched to no-op, worker Popen refused).
- Scripted in-process `AppKit` modal seam (NSSavePanel / NSOpenPanel / NSAlert /
  NSPasteboard) substituted only for the duration of each modal action so the
  real `file_action -> file_chosen -> persistence -> stage_host -> GL draw -> ack`
  and modal alert paths execute end to end.
- In-process owned front-buffer capture (`read_front_frame` via `glReadPixels`,
  no Screen Recording).
- Unprivileged OS window binding (`CGWindowListCopyWindowInfo`, ignoring the
  redacted window title).

Zero macOS TCC permissions (Accessibility, Screen Recording, Automation Mode,
Computer Use, Microphone) are required or requested.

Ordering rule (macOS Cocoa / CoreText safety):
- Never invoke `drawvoice.metrics._core_text`, `drawvoice.metrics._measure`,
  `build_geometry()`, or `save_board()` before `app.run_app()` creates the
  native Cocoa `NSWindow`. Initializing CoreText before AppKit constructs
  `NSWindow` corrupts UIFoundation font initialization (`SIGABRT` in
  `-[__NSFontTypefaceInfo fontInstanceForKey:renderingMode:]`).
- `run_permission_free_e2e()` checks for pre-warmed metric caches, then installs
  fail-closed wrappers around `_core_text` and `_measure` before constructing the
  driver or calling `run_app`. The wrappers are released only by the stock
  `Scene.__init__` hook after it verifies the already-created native NSWindow.
  Fixture materialization (`_ensure_fixtures()`) is separately deferred until
  Phase 0 after the first owned frame is live. A later edit that accidentally
  moves geometry construction before Window construction therefore raises a
  Python error instead of risking another native abort.
"""
from __future__ import annotations

import builtins
from collections import deque
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
from functools import wraps
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import types
from unittest.mock import patch
from xml.etree import ElementTree

from drawvoice import app, planner
from drawvoice.board import Board
from drawvoice.export import svg as export_svg_str
from drawvoice.persistence import load_board, save_board
from drawvoice.viewport import to_scene
try:
    from m6_support.native_smoke import InjectedVoice, click_control, read_front_frame
except ModuleNotFoundError:
    from tests.m6_support.native_smoke import InjectedVoice, click_control, read_front_frame

DEFAULT_SIZE = "1280x720"
STARTUP_TIMEOUT = 30.0
STEP_TIMEOUT = 15.0

NSModalResponseOK = 1
NSModalResponseCancel = 0
NSAlertFirstButtonReturn = 1000
NSAlertSecondButtonReturn = 1001
NSAlertThirdButtonReturn = 1002
NSPasteboardTypeString = "public.utf8-plain-text"
_APPKIT_MISSING = object()


class AppKitScriptError(RuntimeError):
    """Raised when the app's modal calls diverge from the scripted expectation."""


class _FakeURL:
    def __init__(self, path: Path | str):
        self._path = str(path)

    def path(self) -> str:
        return self._path


class ScriptedAppKit:
    """In-process AppKit modal stub scoped to one modal action at a time.

    Non-modal attributes (such as `NSWorkspace` and `NSApplication`) delegate
    directly to the real `AppKit` module so Cocoa frame/window observation keeps
    working undisturbed.
    """

    def __init__(self):
        self._panels: deque[dict] = deque()
        self._alerts: deque[dict] = deque()
        self.requests: list[dict] = []
        self.pasteboard_writes: list[dict] = []
        self.pasteboard_read_value: str | None = None
        self._active_session: dict | None = None
        self._real_appkit = None

    def queue_save(self, path: Path | str | None = None, *, ok: bool = True):
        self._panels.append({
            "expected_class": "NSSavePanel",
            "response": NSModalResponseOK if ok else NSModalResponseCancel,
            "path": str(path) if (ok and path is not None) else None,
        })

    def queue_open(self, path: Path | str | None = None, *, ok: bool = True):
        self._panels.append({
            "expected_class": "NSOpenPanel",
            "response": NSModalResponseOK if ok else NSModalResponseCancel,
            "path": str(path) if (ok and path is not None) else None,
        })

    def queue_alert(self, response: int):
        self._alerts.append({"response": int(response)})

    def _build_module(self, real_appkit):
        controller = self

        class _BasePanel:
            _cls_name = "NSPanel"

            def __init__(self):
                self._name_field = None
                self._allowed_types = None
                self._allows_multiple = None
                self._can_choose_dirs = None
                self._selected_path = None

            def setNameFieldStringValue_(self, value):
                self._name_field = str(value)

            def setAllowedFileTypes_(self, types_list):
                self._allowed_types = [str(x) for x in types_list]

            def setAllowsMultipleSelection_(self, flag):
                self._allows_multiple = bool(flag)

            def setCanChooseDirectories_(self, flag):
                self._can_choose_dirs = bool(flag)

            def runModal(self):
                if not controller._panels:
                    raise AppKitScriptError(f"Unexpected {self._cls_name}.runModal() with empty script queue")
                item = controller._panels.popleft()
                if item["expected_class"] != self._cls_name:
                    raise AppKitScriptError(
                        f"Expected {item['expected_class']}, app created {self._cls_name}"
                    )
                self._selected_path = item["path"]
                record = {
                    "class": self._cls_name,
                    "name_field": self._name_field,
                    "allowed_file_types": self._allowed_types,
                    "allows_multiple_selection": self._allows_multiple,
                    "can_choose_directories": self._can_choose_dirs,
                    "modal_response": item["response"],
                    "modal_ok": item["response"] == NSModalResponseOK,
                    "selected_path": self._selected_path,
                }
                controller.requests.append(record)
                return item["response"]

            def URL(self):
                if self._selected_path is None:
                    return None
                return _FakeURL(self._selected_path)

        class _FakeSavePanel(_BasePanel):
            _cls_name = "NSSavePanel"

            @classmethod
            def savePanel(cls):
                return cls()

        class _FakeOpenPanel(_BasePanel):
            _cls_name = "NSOpenPanel"

            @classmethod
            def openPanel(cls):
                return cls()

        class _FakeAlert:
            def __init__(self):
                self._message = None
                self._informative = None
                self._buttons: list[str] = []

            @classmethod
            def alloc(cls):
                return cls()

            def init(self):
                return self

            def setMessageText_(self, text):
                self._message = str(text)

            def setInformativeText_(self, text):
                self._informative = str(text)

            def addButtonWithTitle_(self, title):
                self._buttons.append(str(title))

            def runModal(self):
                if not controller._alerts:
                    raise AppKitScriptError(
                        f"Unexpected NSAlert.runModal() ({self._message!r}) with empty alert queue"
                    )
                item = controller._alerts.popleft()
                response = item["response"]
                idx = response - NSAlertFirstButtonReturn
                selected = self._buttons[idx] if 0 <= idx < len(self._buttons) else None
                controller.requests.append({
                    "class": "NSAlert",
                    "message_text": self._message,
                    "informative_text": self._informative,
                    "buttons": list(self._buttons),
                    "modal_response": response,
                    "selected_button": selected,
                })
                return response

        class _FakePasteboard:
            def clearContents(self):
                return 0

            def setString_forType_(self, value, pb_type):
                controller.pasteboard_writes.append({"type": str(pb_type), "value": str(value)})
                return True

            def stringForType_(self, pb_type):
                if str(pb_type) == NSPasteboardTypeString:
                    return controller.pasteboard_read_value
                return None

            @classmethod
            def generalPasteboard(cls):
                return cls()

        class _AppKitProxy(types.ModuleType):
            def __getattr__(self, name):
                return getattr(real_appkit, name)

        mod = _AppKitProxy("AppKit")
        mod.NSSavePanel = _FakeSavePanel
        mod.NSOpenPanel = _FakeOpenPanel
        mod.NSAlert = _FakeAlert
        mod.NSPasteboard = _FakePasteboard
        mod.NSModalResponseOK = NSModalResponseOK
        mod.NSModalResponseCancel = NSModalResponseCancel
        mod.NSAlertFirstButtonReturn = NSAlertFirstButtonReturn
        mod.NSAlertSecondButtonReturn = NSAlertSecondButtonReturn
        mod.NSAlertThirdButtonReturn = NSAlertThirdButtonReturn
        mod.NSPasteboardTypeString = NSPasteboardTypeString
        return mod

    @contextmanager
    def activate(self, *, diagnostic_fn=None, frame_sequence: int | None = None):
        """Scope one scripted action, allowing a later-tick modal request.

        A product keyboard callback can return before AppKit is requested. If its
        queue is still nonempty, keep only this action's proxy installed and let
        `settle()` finish it on a subsequent owned frame. Every exit restores the
        exact prior module, including failures; there is never more than one
        active session.
        """
        if self._active_session is not None:
            raise AppKitScriptError("Nested scripted AppKit actions are forbidden")
        import AppKit as real_appkit

        previous = sys.modules.get("AppKit", _APPKIT_MISSING)
        self._real_appkit = real_appkit
        session = {
            "previous": previous,
            "start": len(self.requests),
            "requests": [],
            "diagnostic_fn": diagnostic_fn,
            "start_frame": frame_sequence,
        }
        self._active_session = session
        sys.modules["AppKit"] = self._build_module(real_appkit)
        try:
            yield session["requests"]
        except BaseException:
            self.close()
            raise
        # Synchronous actions restore immediately. Otherwise the seam remains
        # active only until settle() observes consumption or the next frame.
        if not self._panels and not self._alerts:
            self.close()

    def settle(self, frame_sequence: int):
        """Finish a deferred action once consumed; fail closed on the next frame."""
        session = self._active_session
        if session is None:
            return
        if session["start_frame"] is None:
            session["start_frame"] = frame_sequence
        if not self._panels and not self._alerts:
            self.close()
            return
        if frame_sequence > session["start_frame"]:
            diag_fn = session["diagnostic_fn"]
            diag = f" state={diag_fn()}" if callable(diag_fn) else ""
            panels, alerts = len(self._panels), len(self._alerts)
            self.close()
            raise AppKitScriptError(
                f"Unconsumed scripted AppKit modal(s) after next owned frame: "
                f"panels={panels}, alerts={alerts}{diag}"
            )

    def close(self):
        """Restore AppKit and collect all requests made by the active action."""
        session = self._active_session
        if session is None:
            return
        self._active_session = None
        previous = session["previous"]
        if previous is _APPKIT_MISSING:
            sys.modules.pop("AppKit", None)
        else:
            sys.modules["AppKit"] = previous
        session["requests"].extend(self.requests[session["start"]:])
        self._real_appkit = None


def observe_os_window(canvas) -> dict | None:
    """Bind the app's owned NSWindow to unprivileged CGWindowListCopyWindowInfo.

    Never reads or relies on kCGWindowName (redacted without Screen Recording).
    """
    if sys.platform != "darwin":
        return None
    import Quartz

    ns = canvas.window._window._nswindow
    expected_num = int(ns.windowNumber())
    expected_pid = os.getpid()
    opts = Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
    entries = Quartz.CGWindowListCopyWindowInfo(opts, Quartz.kCGNullWindowID) or []
    for entry in entries:
        pid = int(entry.get("kCGWindowOwnerPID", -1))
        num = int(entry.get("kCGWindowNumber", -1))
        if pid == expected_pid and num == expected_num:
            b = dict(entry.get("kCGWindowBounds", {}))
            return {
                "window_number": num,
                "owner_pid": pid,
                "owner_name": str(entry.get("kCGWindowOwnerName", "")),
                "bounds": {
                    "x": float(b.get("X", 0.0)),
                    "y": float(b.get("Y", 0.0)),
                    "width": float(b.get("Width", 0.0)),
                    "height": float(b.get("Height", 0.0)),
                },
                "layer": int(entry.get("kCGWindowLayer", -1)),
                "on_screen": bool(entry.get("kCGWindowIsOnscreen", False)),
                "nswindow_key": bool(ns.isKeyWindow()),
                "nswindow_visible": bool(ns.isVisible()),
                "nswindow_miniaturized": bool(ns.isMiniaturized()),
                "nswindow_occlusion_state": int(ns.occlusionState()),
                "matches_process_pid": True,
                "matches_nswindow_number": True,
                "title_redacted_not_used": True,
            }
    return None


def build_fixture_a() -> Board:
    """Multi-shape architecture diagram fixture saved via real persistence."""
    board = Board()
    board.apply({
        "revision": 0,
        "ops": [
            {"op": "add", "id": "api", "kind": "box", "label": "API Gateway"},
            {"op": "add", "id": "workers", "kind": "box", "label": "Workers",
             "instances": 3, "anchor": "api", "direction": "right"},
            {"op": "add", "id": "cache", "kind": "circle", "label": "Redis Cache",
             "anchor": "workers", "direction": "down"},
            {"op": "connect", "id": "e1", "from": "api", "to": "workers", "label": "Queue"},
            {"op": "connect", "id": "e2", "from": "workers", "to": "cache", "label": "Read"},
        ],
    })
    return board


def build_fixture_b() -> Board:
    """Distinct second diagram fixture (ram + DB stack) to verify Open replacement."""
    board = Board()
    board.apply({
        "revision": 0,
        "ops": [
            {"op": "add", "id": "n1", "kind": "box", "label": "ram"},
            {"op": "add", "id": "n2", "kind": "box", "label": "DB",
             "instances": 3, "anchor": "n1", "direction": "right"},
            {"op": "connect", "id": "e1", "from": "n1", "to": "n2", "label": "Arrow"},
        ],
    })
    return board


def _node_drag_points(canvas, node_id: str, dx_design: float = 44.0, dy_design: float = 22.0):
    """Return real scene coordinates to drag `node_id` cleanly inside FRAME."""
    layout_node = canvas.layout.nodes[node_id]
    cx = (layout_node.outer.x0 + layout_node.outer.x1) / 2.0
    cy = (layout_node.outer.y0 + layout_node.outer.y1) / 2.0
    start_design = canvas.view.to_design(canvas.layout, (cx, cy))
    end_design = (start_design[0] + dx_design, start_design[1] + dy_design)
    if canvas.view.hit(canvas.layout, start_design) != node_id:
        raise RuntimeError(f"Expected viewport hit on {node_id!r}, got {canvas.view.hit(canvas.layout, start_design)!r}")
    start_scene = to_scene(start_design)
    end_scene = to_scene(end_design)
    delta_scene = (end_scene[0] - start_scene[0], end_scene[1] - start_scene[1], 0.0)
    return start_scene, end_scene, delta_scene


def _perform_real_drag(canvas, node_id: str, dx_design: float = 44.0, dy_design: float = 22.0):
    start_scene, end_scene, delta_scene = _node_drag_points(canvas, node_id, dx_design, dy_design)
    canvas.on_mouse_press(start_scene, 1, 0)
    canvas.on_mouse_drag(end_scene, delta_scene, 1, 0)
    canvas.on_mouse_release(end_scene, 1, 0)


def _same_graph(a: dict, b: dict) -> bool:
    """Compare published graph state independent of monotonic session revision."""
    return (a["last"], a["nodes"], a["edges"]) == (b["last"], b["nodes"], b["edges"])


def _active_toast_text(canvas) -> str | None:
    ui_state = getattr(canvas, "ui_state", None)
    if ui_state is None:
        return None
    toast = ui_state.active_toast(time.monotonic())
    return toast[0] if toast else None


class PermissionFreeE2EDriver:
    """Tick-driven state machine exercising real draw.voice end to end without TCC."""

    def __init__(self, voice: InjectedVoice, work_dir: Path, *, frames_dir: Path | None = None):
        self.voice = voice
        self.work_dir = Path(work_dir)
        self.frames_dir = Path(frames_dir) if frames_dir is not None else None
        if self.frames_dir is not None:
            self.frames_dir.mkdir(parents=True, exist_ok=True)
        self.appkit = ScriptedAppKit()
        self.started = time.monotonic()
        self.step_started = None
        self.owner_frame = None
        self.last_frame = None
        self.done = False
        self.failure: str | None = None
        self.steps: list[dict] = []
        self.frames: list[dict] = []
        self.os_window_startup: dict | None = None
        self.os_window_final: dict | None = None
        self.build_receipt: dict = {}
        self.build_id: str | None = None
        self.worker_spawn_attempts = 0
        self.requested_size: str | None = None
        self.window_backing_size: str | None = None

        self.fixture_a_path = self.work_dir / "fixture_a.drawvoice.json"
        self.fixture_b_path = self.work_dir / "fixture_b.drawvoice.json"
        self.corrupt_path = self.work_dir / "corrupt.drawvoice.json"
        self.saved_path = self.work_dir / "saved_diagram.drawvoice.json"
        self.export_path = self.work_dir / "exported_diagram.svg"
        self.close_saved_path = self.work_dir / "saved_on_close.drawvoice.json"
        self.cancelled_save_path = self.work_dir / "should_not_exist.drawvoice.json"
        self.cancelled_export_path = self.work_dir / "should_not_exist.svg"
        self._fixtures_ready = False

        self._phase = 0
        self._waiting_frame_after: int | None = None
        self._pending_step: dict | None = None
        self._ctx: dict = {}

    def _ensure_fixtures(self):
        """Materialize fixtures via real persistence AFTER Cocoa/Window init.

        Calling CoreText via `save_board -> build_geometry` before AppKit creates
        the native NSWindow corrupts UIFoundation font init on macOS.
        """
        if self._fixtures_ready:
            return
        save_board(self.fixture_a_path, build_fixture_a())
        save_board(self.fixture_b_path, build_fixture_b())
        self.corrupt_path.write_text('{"nodes":', encoding="utf-8")
        self._fixtures_ready = True

    def _capture_frame(self, canvas, frame, name: str) -> dict:
        from PIL import Image

        img = read_front_frame(canvas, frame)
        if tuple(img.size) != tuple(frame.drawable[-2:]):
            raise ValueError(f"Frame size mismatch: {img.size} != {frame.drawable[-2:]}")
        if not any(lo != hi for lo, hi in img.getextrema()):
            raise ValueError(f"Uniform framebuffer for {name}")
        if self.frames_dir is not None:
            path = self.frames_dir / f"{name}.png"
            img.save(path, format="PNG")
            with Image.open(path) as check:
                if check.format != "PNG" or check.size != img.size:
                    raise ValueError(f"Corrupt PNG saved for {name}")
                check.verify()
            digest = sha256(path.read_bytes()).hexdigest()
            file_ref = path.name
        else:
            from io import BytesIO
            buf = BytesIO()
            img.save(buf, format="PNG")
            digest = sha256(buf.getvalue()).hexdigest()
            file_ref = None
        rec = {
            "name": name,
            "file": file_ref,
            "sha256": digest,
            "size": list(img.size),
            "frame_sequence": frame.sequence,
        }
        self.frames.append(rec)
        return rec

    def _record_step(self, canvas, frame, name: str, *, appkit_requests=None, details=None, frame_rec=None):
        ctl = canvas.controller
        self.steps.append({
            "step": name,
            "status": "passed",
            "ctl_status": ctl.status,
            "toast": _active_toast_text(canvas),
            "board_revision": ctl.board.revision,
            "saved_revision": canvas.saved_revision,
            "node_count": len(ctl.board.nodes),
            "edge_count": len(ctl.board.edges),
            "frame_sequence": frame.sequence,
            "appkit_requests": list(appkit_requests or []),
            "frame": frame_rec["name"] if frame_rec else None,
            "frame_sha256": frame_rec["sha256"] if frame_rec else None,
            "details": details or {},
        })

    def _fail(self, canvas, reason: str):
        self.failure = reason
        self.done = True
        self.appkit.close()
        canvas.quit_interaction = True

    def _wait_next_frame(self, frame, next_phase: int, pending: dict | None = None):
        self._waiting_frame_after = frame.sequence
        self._pending_step = pending
        self._phase = next_phase
        self.step_started = time.monotonic()

    def _safe_diag(self, canvas) -> dict:
        ctl = canvas.controller
        return {
            "focused": bool(getattr(canvas, "focused", False)),
            "draft_present": bool(getattr(canvas, "draft", "")),
            "input_rejected": bool(getattr(canvas, "input_rejected", False)),
            "gesture": getattr(canvas, "gesture", None) is not None,
            "busy": bool(ctl.active or ctl.staged or ctl.pending or ctl.review),
            "ctl_status": getattr(ctl, "status", None),
        }

    def _activate_appkit(self, canvas):
        return self.appkit.activate(
            diagnostic_fn=lambda: self._safe_diag(canvas),
            frame_sequence=self.last_frame.sequence if self.last_frame is not None else None,
        )

    def tick(self, canvas):
        from pyglet.window import key
        from drawvoice.endpoint_canvas import observe_frame

        if self.done:
            return
        now = time.monotonic()
        frame = observe_frame(canvas)

        if self.step_started is None:
            if now - self.started > STARTUP_TIMEOUT:
                return self._fail(canvas, "startup-timeout-no-owned-frame")
            if frame is None:
                return
            self.owner_frame = frame
            self.last_frame = frame
            self.step_started = now
            self.build_id = canvas.build_identity.build_id
            self.build_receipt = canvas.build_identity.receipt()
            self.window_backing_size = f"{canvas.window.size[0]}x{canvas.window.size[1]}"
        else:
            if frame is None or not self.owner_frame.same_owned_focus(frame):
                return self._fail(canvas, "owned-focus-or-frame-lost")
            if now - self.step_started > STEP_TIMEOUT:
                return self._fail(canvas, f"step-timeout-phase-{self._phase}")
            if frame.sequence <= self.last_frame.sequence:
                return
            self.last_frame = frame

        if self._waiting_frame_after is not None and frame.sequence <= self._waiting_frame_after:
            return

        ctl = canvas.controller
        try:
            # original_tick() has just run with any deferred modal seam still
            # installed; finalize it before phase assertions read its requests.
            self.appkit.settle(frame.sequence)
            self._run_phase(canvas, ctl, frame, key)
        except Exception as exc:
            self._fail(canvas, f"phase-{self._phase}:{type(exc).__name__}:{exc}")

    def _run_phase(self, canvas, ctl, frame, key):
        p = self._phase

        # Phase 0: Verify OS window binding, stock controls, model-free startup, capture empty frame.
        if p == 0:
            self._ensure_fixtures()
            os_win = observe_os_window(canvas)
            if os_win is None or not os_win["on_screen"] or not os_win["matches_nswindow_number"]:
                raise AssertionError(f"Unprivileged OS window binding failed: {os_win!r}")
            self.os_window_startup = os_win
            expected_controls = {"mic", "undo", "stop", "fit", "present", "describe", "grid", "about"}
            missing = expected_controls - set(canvas.buttons)
            if missing:
                raise AssertionError(f"Missing expected painted controls: {sorted(missing)}")
            if self.worker_spawn_attempts != 0:
                raise AssertionError(f"Model-free invariant violated: {self.worker_spawn_attempts} worker spawns")
            if canvas.draft or canvas.gesture or ctl.staged:
                raise AssertionError(f"unexpected-external-input-at-startup: {self._safe_diag(canvas)}")
            frec = self._capture_frame(canvas, frame, "01-startup-empty")
            self._ctx["empty_sha"] = frec["sha256"]
            self._record_step(canvas, frame, "startup_window_bound", frame_rec=frec, details={
                "os_window": os_win,
                "controls": sorted(canvas.buttons),
            })
            # Trigger Phase 1 action: Open Fixture A via real Cmd+O
            self.appkit.queue_open(self.fixture_a_path, ok=True)
            with self._activate_appkit(canvas) as reqs:
                canvas.on_key_press(key.O, key.MOD_COMMAND)
            self._wait_next_frame(frame, 1, {"reqs": reqs})
            return

        # Phase 1: Verify Fixture A opened, rendered, saved_revision synced, pixels changed.
        if p == 1:
            if ctl.staged:
                return  # Wait for staged frame ack
            reqs = self._pending_step["reqs"]
            if len(reqs) != 1 or reqs[0]["class"] != "NSOpenPanel":
                raise AssertionError(f"Unexpected Open panel request: {reqs}")
            if (reqs[0]["allows_multiple_selection"] is not False
                    or reqs[0]["can_choose_directories"] is not False
                    or reqs[0]["allowed_file_types"] != ["json"]):
                raise AssertionError(f"NSOpenPanel options mismatch: {reqs[0]}")
            expected_snap = load_board(self.fixture_a_path).snapshot()
            if not _same_graph(ctl.board.snapshot(), expected_snap):
                raise AssertionError("Opened board graph does not match Fixture A")
            if ctl.board.revision != 1:
                raise AssertionError(f"Expected revision 1 after first open, got {ctl.board.revision}")
            if canvas.saved_revision != ctl.board.revision:
                raise AssertionError("saved_revision did not sync after Open")
            if ctl.status != "Opened the local diagram.":
                raise AssertionError(f"Unexpected Open status: {ctl.status!r}")
            frec = self._capture_frame(canvas, frame, "02-open-fixture-a")
            if frec["sha256"] == self._ctx["empty_sha"]:
                raise AssertionError("Rendered pixels did not change after opening Fixture A")
            self._ctx["fixture_a_sha"] = frec["sha256"]
            self._record_step(canvas, frame, "open_fixture_a", appkit_requests=reqs, frame_rec=frec, details={
                "snapshot_equal": True,
                "pixels_changed_from_empty": True,
            })

            # Trigger Phase 2: Save Cancel via Cmd+S
            self.appkit.queue_save(self.cancelled_save_path, ok=False)
            with self._activate_appkit(canvas) as cancel_reqs:
                canvas.on_key_press(key.S, key.MOD_COMMAND)
            self._wait_next_frame(frame, 2, {"reqs": cancel_reqs})
            return

        # Phase 2: Verify Save Cancel leaves board and filesystem untouched.
        if p == 2:
            reqs = self._pending_step["reqs"]
            if len(reqs) != 1 or reqs[0]["class"] != "NSSavePanel" or reqs[0]["name_field"] != "diagram.drawvoice.json":
                raise AssertionError(f"Unexpected Save cancel request: {reqs}")
            if ctl.status != "File selection cancelled; board unchanged.":
                raise AssertionError(f"Unexpected Save cancel status: {ctl.status!r}")
            if self.cancelled_save_path.exists():
                raise AssertionError("Cancelled save must not create a file")
            self._record_step(canvas, frame, "save_cancel", appkit_requests=reqs, details={
                "file_absent": True,
            })

            # Trigger Phase 3: Save OK via Cmd+S
            self.appkit.queue_save(self.saved_path, ok=True)
            with self._activate_appkit(canvas) as save_reqs:
                canvas.on_key_press(key.S, key.MOD_COMMAND)
            self._wait_next_frame(frame, 3, {"reqs": save_reqs})
            return

        # Phase 3: Verify Save OK wrote valid file, reload equals board, status + toast set.
        if p == 3:
            reqs = self._pending_step["reqs"]
            if len(reqs) != 1 or reqs[0]["class"] != "NSSavePanel" or reqs[0]["name_field"] != "diagram.drawvoice.json":
                raise AssertionError(f"Unexpected Save OK request: {reqs}")
            if not self.saved_path.is_file():
                raise AssertionError("Saved file was not written")
            reloaded = load_board(self.saved_path)
            if reloaded.snapshot() != ctl.board.snapshot():
                raise AssertionError("Reloaded saved board does not equal live board")
            if ctl.status != "Saved this diagram locally.":
                raise AssertionError(f"Unexpected Save status: {ctl.status!r}")
            if canvas.saved_revision != ctl.board.revision:
                raise AssertionError("saved_revision not updated after Save")
            frec = self._capture_frame(canvas, frame, "03-saved-local")
            self._record_step(canvas, frame, "save_ok", appkit_requests=reqs, frame_rec=frec, details={
                "saved_bytes": self.saved_path.stat().st_size,
                "saved_sha256": sha256(self.saved_path.read_bytes()).hexdigest(),
                "reload_equal": True,
            })

            # Trigger Phase 4: Export Cancel via Cmd+E
            self.appkit.queue_save(self.cancelled_export_path, ok=False)
            with self._activate_appkit(canvas) as exp_cancel_reqs:
                canvas.on_key_press(key.E, key.MOD_COMMAND)
            self._wait_next_frame(frame, 4, {"reqs": exp_cancel_reqs})
            return

        # Phase 4: Verify Export Cancel leaves filesystem untouched.
        if p == 4:
            reqs = self._pending_step["reqs"]
            if len(reqs) != 1 or reqs[0]["class"] != "NSSavePanel" or reqs[0]["name_field"] != "diagram.svg":
                raise AssertionError(f"Unexpected Export cancel request: {reqs}")
            if ctl.status != "File selection cancelled; board unchanged.":
                raise AssertionError(f"Unexpected Export cancel status: {ctl.status!r}")
            if self.cancelled_export_path.exists():
                raise AssertionError("Cancelled export must not create an SVG")
            self._record_step(canvas, frame, "export_cancel", appkit_requests=reqs, details={
                "file_absent": True,
            })

            # Trigger Phase 5: Export SVG OK via Cmd+E
            self.appkit.queue_save(self.export_path, ok=True)
            with self._activate_appkit(canvas) as exp_reqs:
                canvas.on_key_press(key.E, key.MOD_COMMAND)
            self._wait_next_frame(frame, 5, {"reqs": exp_reqs})
            return

        # Phase 5: Verify Export SVG wrote valid XML SVG matching canonical export.
        if p == 5:
            reqs = self._pending_step["reqs"]
            if len(reqs) != 1 or reqs[0]["class"] != "NSSavePanel" or reqs[0]["name_field"] != "diagram.svg":
                raise AssertionError(f"Unexpected Export OK request: {reqs}")
            if not self.export_path.is_file():
                raise AssertionError("Exported SVG file was not written")
            svg_text = self.export_path.read_text(encoding="utf-8")
            root = ElementTree.fromstring(svg_text)
            if not root.tag.endswith("svg"):
                raise AssertionError(f"Exported root tag is not svg: {root.tag!r}")
            data_nodes = [el.get("data-node") for el in root.iter() if el.get("data-node")]
            if data_nodes != list(ctl.board.nodes):
                raise AssertionError(f"SVG data-node mismatch: {data_nodes} != {list(ctl.board.nodes)}")
            if svg_text != export_svg_str(ctl.board):
                raise AssertionError("Exported SVG differs from canonical drawvoice.export.svg()")
            if ctl.status != "Exported the diagram as SVG.":
                raise AssertionError(f"Unexpected Export status: {ctl.status!r}")
            frec = self._capture_frame(canvas, frame, "04-exported-svg")
            self._record_step(canvas, frame, "export_svg_ok", appkit_requests=reqs, frame_rec=frec, details={
                "svg_bytes": len(svg_text.encode("utf-8")),
                "svg_sha256": sha256(svg_text.encode("utf-8")).hexdigest(),
                "svg_nodes": data_nodes,
                "canonical_exact": True,
            })

            # Trigger Phase 6: Click real painted controls (Grid off, Present on)
            if not click_control(canvas, "grid"):
                raise AssertionError("Failed to click painted 'grid' control")
            if canvas.grid.enabled:
                raise AssertionError("Grid did not toggle off on button click")
            if not click_control(canvas, "grid"):
                raise AssertionError("Failed to re-enable 'grid' control")
            if not canvas.grid.enabled:
                raise AssertionError("Grid did not toggle back on")
            if not click_control(canvas, "present"):
                raise AssertionError("Failed to click painted 'present' control")
            self._wait_next_frame(frame, 6)
            return

        # Phase 6: Capture Presentation mode, exit Present, test Describe, About, Shortcuts, Mic+InjectedVoice+Stop.
        if p == 6:
            if not canvas.presenting:
                raise AssertionError("Canvas did not enter Presentation mode")
            frec = self._capture_frame(canvas, frame, "05-presenting-mode")
            if frec["sha256"] == self._ctx["fixture_a_sha"]:
                raise AssertionError("Presentation mode did not change rendered frame")
            if not click_control(canvas, "present"):
                raise AssertionError("Failed to exit Presentation mode")
            if canvas.presenting:
                raise AssertionError("Canvas did not exit Presentation mode")
            self._record_step(canvas, frame, "painted_controls_grid_and_present", frame_rec=frec, details={
                "grid_toggled_roundtrip": True,
                "present_entered_and_exited": True,
            })

            # Wait one frame for edit chrome to repaint before clicking edit-only buttons.
            self._wait_next_frame(frame, 7)
            return

        # Phase 7: Painted Describe, About (Copy Build ID), Cmd+/ Shortcuts, Cmd+V pasteboard, Mic + InjectedVoice.
        if p == 7:
            if not click_control(canvas, "describe"):
                raise AssertionError("Failed to click 'describe' control")
            if not ctl.architecture:
                raise AssertionError("Describe mode did not enable")
            if not click_control(canvas, "describe"):
                raise AssertionError("Failed to toggle 'describe' back off")
            if ctl.architecture:
                raise AssertionError("Describe mode did not disable")

            # Click painted About button -> Copy Build ID
            self.appkit.queue_alert(NSAlertSecondButtonReturn)
            with self._activate_appkit(canvas) as about_reqs:
                if not click_control(canvas, "about"):
                    raise AssertionError("Failed to click 'about' control")
            if len(about_reqs) != 1 or about_reqs[0]["message_text"] != "About draw.voice":
                raise AssertionError(f"Unexpected About alert: {about_reqs}")
            if about_reqs[0]["buttons"] != ["Done", "Copy Build ID", "Copy Receipt"]:
                raise AssertionError(f"Unexpected About buttons: {about_reqs[0]['buttons']}")
            if not self.appkit.pasteboard_writes or self.appkit.pasteboard_writes[-1]["value"] != canvas.build_identity.build_id:
                raise AssertionError("About 'Copy Build ID' did not copy exact build_id")
            if ctl.status != "Copied build information.":
                raise AssertionError(f"Unexpected About copy status: {ctl.status!r}")

            # Cmd+/ Shortcuts sheet
            self.appkit.queue_alert(NSAlertFirstButtonReturn)
            with self._activate_appkit(canvas) as shortcuts_reqs:
                canvas.on_key_press(key.SLASH, key.MOD_COMMAND)
            if len(shortcuts_reqs) != 1 or shortcuts_reqs[0]["message_text"] != "Keyboard Shortcuts":
                raise AssertionError(f"Unexpected Shortcuts alert: {shortcuts_reqs}")

            # Cmd+V paste via fake NSPasteboard -> Escape clears draft
            self.appkit.pasteboard_read_value = "draw a box labelled ram"
            with self._activate_appkit(canvas):
                canvas.on_key_press(key.V, key.MOD_COMMAND)
            if canvas.draft != "draw a box labelled ram":
                raise AssertionError(f"Cmd+V paste failed: draft={canvas.draft!r}")
            canvas.on_key_press(key.ESCAPE, 0)
            if canvas.draft != "":
                raise AssertionError("Escape did not clear draft")

            # Click painted Mic button -> InjectedVoice starts without opening any audio device
            if not click_control(canvas, "mic"):
                raise AssertionError("Failed to click 'mic' control")
            self._wait_next_frame(frame, 8, {
                "reqs": about_reqs + shortcuts_reqs,
                "copied_build_id": self.appkit.pasteboard_writes[-1]["value"],
            })
            return

        # Phase 8: Verify Mic active via InjectedVoice, deliver synthetic final in model-free mode, Stop.
        if p == 8:
            if not (canvas.capture and canvas.capture_ready and canvas.mic_badge == "MIC ON"):
                raise AssertionError(
                    f"InjectedVoice mic ready failed: capture={canvas.capture} ready={canvas.capture_ready} badge={canvas.mic_badge!r}"
                )
            board_before_voice = ctl.board.snapshot()
            self.voice.final(1, "draw a box labelled ram")
            self._wait_next_frame(frame, 9, {
                **self._pending_step,
                "board_before_voice": board_before_voice,
            })
            return

        # Phase 9: Verify model-free synthetic voice final leaves board intact, click Stop.
        if p == 9:
            board_before_voice = self._pending_step["board_before_voice"]
            if ctl.board.snapshot() != board_before_voice:
                raise AssertionError("Model-free voice final mutated board")
            if not click_control(canvas, "stop"):
                raise AssertionError("Failed to click 'stop' control")
            if canvas.capture:
                raise AssertionError("Stop did not clear capture flag")
            self._wait_next_frame(frame, 10, self._pending_step)
            return

        # Phase 10: Verify repainted MIC OFF badge, then perform real pointer drag edit.
        if p == 10:
            if canvas.capture or canvas.mic_badge != "MIC OFF":
                raise AssertionError(f"Stop did not turn mic off: capture={canvas.capture} badge={canvas.mic_badge!r}")
            self._record_step(canvas, frame, "controls_modals_and_injected_voice",
                              appkit_requests=self._pending_step["reqs"],
                              details={
                                  "describe_roundtrip": True,
                                  "copied_build_id": self._pending_step["copied_build_id"],
                                  "cmd_v_paste_and_escape": True,
                                  "injected_voice_ready_and_stop": True,
                                  "model_free_voice_board_unchanged": True,
                              })

            # Perform real pointer drag on node 'cache' to create genuine unsaved edits.
            rev_before = ctl.board.revision
            pos_before = (ctl.board.nodes["cache"]["x"], ctl.board.nodes["cache"]["y"])
            _perform_real_drag(canvas, "cache", dx_design=44.0, dy_design=20.0)
            self._wait_next_frame(frame, 11, {
                "rev_before": rev_before,
                "pos_before": pos_before,
            })
            return

        # Phase 11: Verify real drag edit incremented revision -> board is now unsaved (saved_revision != revision).
        if p == 11:
            if ctl.staged:
                return
            rev_before = self._pending_step["rev_before"]
            pos_before = self._pending_step["pos_before"]
            pos_after = (ctl.board.nodes["cache"]["x"], ctl.board.nodes["cache"]["y"])
            if ctl.board.revision != rev_before + 1:
                raise AssertionError(f"Drag did not increment revision: {rev_before} -> {ctl.board.revision}")
            if pos_after == pos_before:
                raise AssertionError("Drag did not move target node coordinates")
            if canvas.saved_revision == ctl.board.revision:
                raise AssertionError("Board should be unsaved after drag")
            if ctl.status != "Moved. Connections retained.":
                raise AssertionError(f"Unexpected drag status: {ctl.status!r}")
            frec = self._capture_frame(canvas, frame, "06-after-drag-unsaved")
            self._ctx["dragged_a_snap"] = ctl.board.snapshot()
            self._ctx["dragged_a_sha"] = frec["sha256"]
            self._record_step(canvas, frame, "real_drag_edit_unsaved", frame_rec=frec, details={
                "node": "cache",
                "pos_before": list(pos_before),
                "pos_after": list(pos_after),
                "dirty": canvas.saved_revision != ctl.board.revision,
            })

            # Trigger Phase 12: Open Fixture B while unsaved -> NSAlert Cancel!
            self.appkit.queue_open(self.fixture_b_path, ok=True)
            self.appkit.queue_alert(NSAlertFirstButtonReturn)  # "Cancel"
            with self._activate_appkit(canvas) as reqs:
                canvas.on_key_press(key.O, key.MOD_COMMAND)
            self._wait_next_frame(frame, 12, {"reqs": reqs})
            return

        # Phase 12: Verify Open-unsaved alert Cancel preserved unsaved edits.
        if p == 12:
            reqs = self._pending_step["reqs"]
            if len(reqs) != 2 or reqs[0]["class"] != "NSOpenPanel" or reqs[1]["class"] != "NSAlert":
                raise AssertionError(f"Expected NSOpenPanel + NSAlert on unsaved open: {reqs}")
            alert = reqs[1]
            if alert["message_text"] != "Replace the current unsaved diagram?":
                raise AssertionError(f"Unexpected replace alert message: {alert['message_text']!r}")
            if alert["buttons"] != ["Cancel", "Replace"] or alert["selected_button"] != "Cancel":
                raise AssertionError(f"Unexpected replace alert buttons/selection: {alert}")
            if ctl.status != "Open cancelled; your edits are still here.":
                raise AssertionError(f"Unexpected open-alert-cancel status: {ctl.status!r}")
            if ctl.board.snapshot() != self._ctx["dragged_a_snap"]:
                raise AssertionError("Open alert Cancel mutated the unsaved board")
            if canvas.saved_revision == ctl.board.revision:
                raise AssertionError("Open alert Cancel unexpectedly cleared dirty state")
            self._record_step(canvas, frame, "open_unsaved_alert_cancel", appkit_requests=reqs, details={
                "unsaved_board_retained": True,
            })

            # Trigger Phase 13: Open panel Cancel (no alert should fire!)
            self.appkit.queue_open(self.fixture_b_path, ok=False)
            with self._activate_appkit(canvas) as open_cancel_reqs:
                canvas.on_key_press(key.O, key.MOD_COMMAND)
            self._wait_next_frame(frame, 13, {"reqs": open_cancel_reqs})
            return

        # Phase 13: Verify Open panel Cancel skips alert and preserves board.
        if p == 13:
            reqs = self._pending_step["reqs"]
            if len(reqs) != 1 or reqs[0]["class"] != "NSOpenPanel" or reqs[0]["modal_ok"] is not False:
                raise AssertionError(f"Unexpected open panel cancel requests: {reqs}")
            if ctl.status != "File selection cancelled; board unchanged.":
                raise AssertionError(f"Unexpected open cancel status: {ctl.status!r}")
            if ctl.board.snapshot() != self._ctx["dragged_a_snap"]:
                raise AssertionError("Open panel cancel mutated the board")
            self._record_step(canvas, frame, "open_panel_cancel", appkit_requests=reqs, details={
                "alert_not_shown": True,
                "board_unchanged": True,
            })

            # Trigger Phase 14: Open Fixture B while unsaved -> NSAlert Replace!
            rev_before_replace = ctl.board.revision
            self.appkit.queue_open(self.fixture_b_path, ok=True)
            self.appkit.queue_alert(NSAlertSecondButtonReturn)  # "Replace"
            with self._activate_appkit(canvas) as replace_reqs:
                canvas.on_key_press(key.O, key.MOD_COMMAND)
            self._wait_next_frame(frame, 14, {"reqs": replace_reqs, "rev_before": rev_before_replace})
            return

        # Phase 14: Verify Open-unsaved alert Replace loaded Fixture B cleanly.
        if p == 14:
            if ctl.staged:
                return
            reqs = self._pending_step["reqs"]
            if len(reqs) != 2 or reqs[0]["class"] != "NSOpenPanel" or reqs[1]["class"] != "NSAlert":
                raise AssertionError(f"Expected NSOpenPanel + NSAlert on unsaved replace: {reqs}")
            alert = reqs[1]
            if alert["message_text"] != "Replace the current unsaved diagram?" or alert["selected_button"] != "Replace":
                raise AssertionError(f"Unexpected replace alert: {alert}")
            expected_b = load_board(self.fixture_b_path).snapshot()
            if not _same_graph(ctl.board.snapshot(), expected_b):
                raise AssertionError("Board graph does not match Fixture B after Replace")
            if ctl.board.revision != self._pending_step["rev_before"] + 1:
                raise AssertionError(
                    f"Expected monotonic revision increment on Replace open: "
                    f"{self._pending_step['rev_before']} -> {ctl.board.revision}"
                )
            if canvas.saved_revision != ctl.board.revision:
                raise AssertionError("saved_revision did not sync after Replace open")
            if ctl.status != "Opened the local diagram.":
                raise AssertionError(f"Unexpected Replace open status: {ctl.status!r}")
            frec = self._capture_frame(canvas, frame, "07-opened-fixture-b")
            if frec["sha256"] in (self._ctx["fixture_a_sha"], self._ctx["dragged_a_sha"]):
                raise AssertionError("Rendered pixels did not update to Fixture B")
            self._ctx["fixture_b_snap"] = ctl.board.snapshot()
            self._record_step(canvas, frame, "open_unsaved_alert_replace", appkit_requests=reqs, frame_rec=frec, details={
                "replaced_with_fixture_b": True,
                "pixels_changed": True,
            })

            # Trigger Phase 15: Open corrupt JSON file -> error status, Fixture B retained!
            self.appkit.queue_open(self.corrupt_path, ok=True)
            with self._activate_appkit(canvas) as invalid_reqs:
                canvas.on_key_press(key.O, key.MOD_COMMAND)
            self._wait_next_frame(frame, 15, {"reqs": invalid_reqs})
            return

        # Phase 15: Verify invalid Open fails safely and preserves Fixture B.
        if p == 15:
            reqs = self._pending_step["reqs"]
            if len(reqs) != 1 or reqs[0]["class"] != "NSOpenPanel":
                raise AssertionError(f"Unexpected invalid open request: {reqs}")
            if not ctl.status.startswith("File operation failed; board unchanged."):
                raise AssertionError(f"Unexpected invalid open status: {ctl.status!r}")
            if ctl.board.snapshot() != self._ctx["fixture_b_snap"]:
                raise AssertionError("Invalid open mutated live board")
            self._record_step(canvas, frame, "open_invalid_file_rejected", appkit_requests=reqs, details={
                "board_unchanged": True,
            })

            # Trigger Phase 16: Drag n2 on Fixture B -> then test Undo button, Redo Cmd+Shift+Z, Fit button.
            rev_before = ctl.board.revision
            _perform_real_drag(canvas, "n2", dx_design=36.0, dy_design=-18.0)
            self._wait_next_frame(frame, 16, {"rev_before": rev_before})
            return

        # Phase 16: Verify drag applied, then click painted Undo button.
        if p == 16:
            if ctl.staged:
                return
            if ctl.board.revision != self._pending_step["rev_before"] + 1:
                raise AssertionError("Second drag did not increment revision")
            self._ctx["dragged_b_snap"] = ctl.board.snapshot()
            if not click_control(canvas, "undo"):
                raise AssertionError("Failed to click painted 'undo' control")
            self._wait_next_frame(frame, 17)
            return

        # Phase 17: Verify painted Undo restored Fixture B exactly, then trigger Cmd+Shift+Z Redo.
        if p == 17:
            if ctl.staged:
                return
            if ctl.board.snapshot()["nodes"] != self._ctx["fixture_b_snap"]["nodes"]:
                raise AssertionError("Painted Undo did not restore Fixture B nodes")
            canvas.on_key_press(key.Z, key.MOD_COMMAND | key.MOD_SHIFT)
            self._wait_next_frame(frame, 18)
            return

        # Phase 18: Verify Redo restored dragged Fixture B, click Fit, then test Cmd+Q close Cancel + Save.
        if p == 18:
            if ctl.staged:
                return
            if ctl.board.snapshot()["nodes"] != self._ctx["dragged_b_snap"]["nodes"]:
                raise AssertionError("Cmd+Shift+Z Redo did not restore dragged nodes")
            if not click_control(canvas, "fit"):
                raise AssertionError("Failed to click painted 'fit' control")
            self._record_step(canvas, frame, "drag_undo_redo_fit_roundtrip", details={
                "undo_restored_exact_nodes": True,
                "redo_restored_exact_nodes": True,
                "fit_clicked": True,
            })

            # Board is unsaved (dragged Fixture B). Test Cmd+Q -> Cancel first.
            self.appkit.queue_alert(NSAlertFirstButtonReturn)  # "Cancel"
            with self._activate_appkit(canvas) as close_cancel_reqs:
                canvas.on_key_press(key.Q, key.MOD_COMMAND)
            if canvas.quit_interaction:
                raise AssertionError("Close Cancel should not quit app")
            if len(close_cancel_reqs) != 1 or close_cancel_reqs[0]["message_text"] != "Save this diagram before closing?":
                raise AssertionError(f"Unexpected close alert: {close_cancel_reqs}")
            if ctl.status != "Close cancelled; diagram retained.":
                raise AssertionError(f"Unexpected close cancel status: {ctl.status!r}")
            self._record_step(canvas, frame, "close_unsaved_cancel", appkit_requests=close_cancel_reqs, details={
                "quit_interaction": canvas.quit_interaction,
            })

            # Capture final OS window evidence and final frame before close-and-save exit.
            self.os_window_final = observe_os_window(canvas)
            if self.os_window_final is None or not self.os_window_final["matches_nswindow_number"]:
                raise AssertionError(f"Final OS window check failed: {self.os_window_final!r}")
            frec = self._capture_frame(canvas, frame, "08-final-before-close-save")

            # Now Cmd+Q -> "Save…" -> NSSavePanel OK -> file saved -> app exits cleanly!
            self.appkit.queue_alert(NSAlertSecondButtonReturn)  # "Save…"
            self.appkit.queue_save(self.close_saved_path, ok=True)
            with self._activate_appkit(canvas) as close_save_reqs:
                canvas.on_key_press(key.Q, key.MOD_COMMAND)
            if not canvas.quit_interaction:
                raise AssertionError("Close with Save… did not set quit_interaction")
            if not self.close_saved_path.is_file():
                raise AssertionError("Close with Save… did not write file")
            if load_board(self.close_saved_path).snapshot() != ctl.board.snapshot():
                raise AssertionError("Close-saved board reload mismatch")
            self._record_step(canvas, frame, "close_unsaved_save_and_exit",
                              appkit_requests=close_save_reqs, frame_rec=frec,
                              details={
                                  "quit_interaction": True,
                                  "saved_bytes": self.close_saved_path.stat().st_size,
                                  "reload_equal": True,
                                  "os_window_final": self.os_window_final,
                              })
            self.done = True
            return


def _assert_coretext_uninitialized(stage: str):
    """Hard regression guard: CoreText must not run before Cocoa NSWindow init."""
    from drawvoice.metrics import _core_text, _measure

    ct = _core_text.cache_info().currsize
    ms = _measure.cache_info().currsize
    if ct or ms:
        raise RuntimeError(
            f"CoreText/metrics initialized before Cocoa NSWindow ({stage}: "
            f"_core_text={ct}, _measure={ms}). Run in a fresh Python process and "
            "never call build_geometry/save_board before app.run_app()."
        )


@contextmanager
def _guard_coretext_until_window():
    """Fail closed on every metrics entry point until native Window creation.

    The cache preflight catches an already-warmed process; these wrappers catch
    a new pre-window call even when both caches begin empty. `geometry.advance`
    and `export.ink_baseline` call the wrapped module-level `_measure`, so they
    are covered without patching product source.
    """
    from drawvoice import metrics

    original_core_text = metrics._core_text
    original_measure = metrics._measure
    state = {"ready": False, "release_count": 0}

    def require_window():
        if not state["ready"]:
            raise RuntimeError(
                "CoreText access blocked before native NSWindow creation. "
                "Keep build_geometry/save_board after Window and Canvas.Scene initialization."
            )

    @wraps(original_core_text)
    def guarded_core_text():
        require_window()
        return original_core_text()

    @wraps(original_measure)
    def guarded_measure(text, size):
        require_window()
        return original_measure(text, size)

    # Preserve the introspection used by the cache preflight.
    guarded_core_text.cache_info = original_core_text.cache_info
    guarded_measure.cache_info = original_measure.cache_info

    def release():
        if not state["ready"]:
            state["ready"] = True
            state["release_count"] += 1

    with patch.object(metrics, "_core_text", guarded_core_text), \
            patch.object(metrics, "_measure", guarded_measure):
        yield release, state


def run_permission_free_e2e(*, size: str = DEFAULT_SIZE, frames_dir: Path | None = None,
                            report_path: Path | None = None) -> dict:
    """Launch the real app in-process, drive the full permission-free E2E, and return the report."""
    _assert_coretext_uninitialized("entry")
    if "manimlib" in sys.modules:
        raise RuntimeError("Run permission-free E2E in a fresh Python process so draw.voice owns Manim config.")

    voice = InjectedVoice()
    original_import = builtins.__import__
    hooked = False
    original_run = None
    original_init = None
    manim_cache_verified = False

    with tempfile.TemporaryDirectory(prefix="dv-pfe2e-") as work_tmp:
        with ExitStack() as stack:
            release_coretext, coretext_guard_state = stack.enter_context(_guard_coretext_until_window())
            driver = PermissionFreeE2EDriver(voice, Path(work_tmp), frames_dir=frames_dir)
            driver.requested_size = size
            _assert_coretext_uninitialized("pre-run-app")

            def observed_init(scene, *args, **kwargs):
                if "window" in kwargs:
                    window = kwargs["window"]
                else:
                    window = None
                native_window = getattr(getattr(window, "_window", None), "_nswindow", None)
                if native_window is None:
                    raise RuntimeError(
                        "Refusing to initialize Canvas.Scene before the app-created native NSWindow is verifiable."
                    )
                # app.py constructs Window before Canvas; only now may the
                # Canvas constructor's initial build_geometry use CoreText.
                release_coretext()
                return original_init(scene, *args, **kwargs)

            def observed_run(canvas):
                if sys.platform == "darwin":
                    from AppKit import NSApplication
                    NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
                    canvas.window._window.activate()
                original_tick = canvas.tick

                def tick():
                    original_tick()
                    driver.tick(canvas)

                canvas.tick = tick
                return original_run(canvas)

            class _NoSpawnSubprocess:
                def __getattr__(self, name):
                    return getattr(subprocess, name)

                def Popen(self, *args, **kwargs):
                    driver.worker_spawn_attempts += 1
                    raise RuntimeError("Model-free E2E forbids spawning any planner worker subprocess.")

            def import_observer(name, globals=None, locals=None, fromlist=(), level=0):
                nonlocal hooked, original_run, original_init, manim_cache_verified
                module = original_import(name, globals, locals, fromlist, level)
                if name == "manimlib" and "Scene" in (fromlist or ()) and not hooked:
                    hooked = True
                    if len(sys.argv) != 3 or sys.argv[1] != "--config_file":
                        raise RuntimeError("Stock private Manim config not active.")
                    base = Path(sys.argv[2]).resolve().parent
                    config = sys.modules["manimlib.config"].manim_config
                    if Path(config.directories["cache"]).resolve() != base / "glyphs":
                        raise RuntimeError("Manim cache escaped app-owned temporary root.")
                    manim_cache_verified = True
                    original_run = module.Scene.run
                    original_init = module.Scene.__init__
                    stack.enter_context(patch.object(module.Scene, "run", observed_run))
                    stack.enter_context(patch.object(module.Scene, "__init__", observed_init))
                return module

            stack.enter_context(patch.object(builtins, "__import__", import_observer))
            stack.enter_context(patch.object(planner, "subprocess", _NoSpawnSubprocess()))
            stack.enter_context(patch.object(planner.LocalPlanner, "start", lambda self: None))
            stack.enter_context(patch.object(app, "Voice", return_value=voice))

            try:
                app.run_app(app.options(["--size", size]))
                if not driver.done:
                    driver.failure = driver.failure or "premature-window-close"
            except BaseException as exc:
                driver.failure = driver.failure or f"runner-exception:{type(exc).__name__}:{exc}"
                driver.appkit.close()
                raise

        report = {
            "schema": "drawvoice.permission-free-e2e/v1",
            "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "scope": (
                "Permission-free in-process E2E of real draw.voice (ManimGL + pyglet + Cocoa window); "
                "synthetic InjectedVoice (no mic), model-free (no Gemma worker), scripted in-process AppKit modal seam"
            ),
            "permissions_required": [],
            "model_free": True,
            "worker_spawn_attempts": driver.worker_spawn_attempts,
            "audio_device_opened": False,
            "hooked_stock_scene": hooked,
            "manim_private_cache_verified": manim_cache_verified,
            "coretext_order_guard": dict(coretext_guard_state),
            "build_id": driver.build_id,
            "source_sha256": driver.build_receipt.get("source_sha256"),
            "git_commit": driver.build_receipt.get("git_commit"),
            "source_dirty": driver.build_receipt.get("source_dirty"),
            "requested_size": driver.requested_size or size,
            "window_backing_size": driver.window_backing_size,
            "os_window_evidence": {
                "startup": driver.os_window_startup,
                "final": driver.os_window_final,
            },
            "steps_passed": sum(1 for s in driver.steps if s["status"] == "passed"),
            "steps_total": len(driver.steps),
            "steps": driver.steps,
            "appkit_requests_count": len(driver.appkit.requests),
            "appkit_requests": driver.appkit.requests,
            "frames": driver.frames,
            "failure": driver.failure,
            "passed": bool(driver.done and driver.failure is None and hooked and driver.worker_spawn_attempts == 0),
        }

        if report_path is not None:
            report_path = Path(report_path)
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

        return report
