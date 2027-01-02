"""Headless UI interaction & presentation state machine for draw.voice.

Tracks pointer hover (with tooltip dwell), tactile press, keyboard focus
traversal, cursor hints, auto-dismissing confirmation toasts, status tone
classification, and viewport zoom formatting without any ManimGL, pyglet,
or AppKit imports. Never mutates the board or widens edit authority.
"""
from __future__ import annotations

from dataclasses import dataclass

from .ui_tokens import TOAST_DURATION, TOOLTIP_DELAY

# Deterministic Tab traversal order across visible stock controls.
# "approve" is intentionally excluded from keyboard activation because proposal
# approval strictly requires a verified foreground human pointer press+release.
TAB_ORDER = ("about", "grid", "describe", "present", "mic", "fit", "undo", "stop")

CONTROL_TOOLTIPS = {
    "about": "About draw.voice",
    "grid": "Toggle dot grid  ·  ⌘G",
    "describe": "Switch Commands / Describe",
    "present": "Presentation view  ·  ⌘⇧P",
    "mic": "Toggle microphone  ·  ⌃V",
    "fit": "Fit diagram  ·  ⌘0",
    "undo": "Undo last edit  ·  ⌘Z",
    "stop": "Stop / cancel  ·  Esc",
    "approve": "Click to apply proposal",
}

SHORTCUTS_TEXT = (
    "Navigation & View\n"
    "  ⌘0        Fit diagram to canvas\n"
    "  ⌘1        Reset zoom to 100%\n"
    "  ⌘= / ⌘−   Zoom in / out\n"
    "  Alt+Drag  Pan canvas (or right-drag)\n"
    "  ⌘G        Toggle dot grid\n"
    "  ⌘⇧P       Toggle Present / Edit view\n\n"
    "Voice, Commands & History\n"
    "  ⌃V        Toggle microphone\n"
    "  F8        Hold for push-to-talk (--ptt)\n"
    "  Return    Submit typed command\n"
    "  Esc       Stop listening or cancel\n"
    "  Tab       Cycle toolbar keyboard focus\n"
    "  ⌘Z / ⇧⌘Z  Undo / Redo\n\n"
    "Files & App\n"
    "  ⌘S / ⌘O   Save / Open local diagram\n"
    "  ⌘E        Export SVG\n"
    "  ⌘/        Show keyboard shortcuts\n"
    "  ⌘Q        Quit draw.voice"
)

_SUCCESS_PREFIXES = (
    "Saved",
    "Exported",
    "Opened",
    "Copied",
    "Applied",
    "Moved.",
    "Undid",
    "Redid",
)
_BUSY_PREFIXES = (
    "Listening",
    "Waiting for",
    "Released.",
    "Working",
    "Interpreting",
    "Thinking",
    "Finishing",
    "Microphone off. Finishing",
)


def classify_status(status: str | None, phase: str | None = None) -> str:
    """Map controller status + phase to a semantic UI tone key."""
    if phase == "error":
        return "error"
    text = (status or "").strip()
    if not text or text == "Ready.":
        return "idle"
    if any(text.startswith(prefix) for prefix in _SUCCESS_PREFIXES):
        return "success"
    if any(text.startswith(prefix) for prefix in _BUSY_PREFIXES):
        return "busy"
    return "info"


def zoom_percent(view, layout) -> int:
    """Return rounded view zoom percentage relative to the canonical scale."""
    if view is None or layout is None:
        return 100
    scale = view.transform(layout)[0]
    base = layout.scale or 1.0
    if scale <= 0 or base <= 0:
        return 100
    return max(10, min(999, int(round((scale / base) * 100))))


def hit_control(buttons: dict[str, tuple[float, float, float, float]], x: float, y: float) -> str | None:
    """Return the uniquely hit control name at scene coordinates (x, y)."""
    hits = [
        name for name, (left, right, bottom, top) in buttons.items()
        if left <= x <= right and bottom <= y <= top
    ]
    return hits[0] if len(hits) == 1 else None


@dataclass
class UIState:
    """Ephemeral chrome & canvas pointer/focus/tooltip/toast state for one window."""

    hovered_control: str | None = None
    hover_since: float = 0.0
    pressed_control: str | None = None
    focused_control: str | None = None
    hovered_entity: str | None = None
    hovered_field: bool = False
    cursor_kind: str = "default"
    toast_message: str | None = None
    toast_tone: str = "info"
    toast_until: float = 0.0

    def control_state(self, name: str) -> str:
        """Return the visual interaction state for a named control."""
        if self.pressed_control == name:
            return "pressed"
        if self.hovered_control == name:
            return "hover"
        return "idle"

    def is_focused(self, name: str) -> bool:
        return self.focused_control == name

    def pointer_move(
        self,
        x: float,
        y: float,
        *,
        buttons: dict[str, tuple[float, float, float, float]],
        field_bounds: tuple[float, float, float, float] | None = None,
        entity: str | None = None,
        in_drawing: bool = False,
        gesture_kind: str | None = None,
        now: float = 0.0,
    ) -> str:
        """Update hover, tooltip dwell start, and cursor state from scene coords."""
        control = hit_control(buttons, x, y)
        if control != self.hovered_control:
            self.hovered_control = control
            self.hover_since = now if control is not None else 0.0
        if field_bounds is not None and control is None:
            fl, fr, fb, ft = field_bounds
            self.hovered_field = fl <= x <= fr and fb <= y <= ft
        else:
            self.hovered_field = False
        self.hovered_entity = entity if (control is None and in_drawing and gesture_kind is None) else None
        self.cursor_kind = self._resolve_cursor(gesture_kind)
        return self.cursor_kind

    def pointer_press(self, control: str | None, *, gesture_kind: str | None = None) -> None:
        self.pressed_control = control
        if control is not None:
            self.focused_control = None
        self.dismiss_toast()
        self.cursor_kind = self._resolve_cursor(gesture_kind)

    def pointer_release(self, *, gesture_kind: str | None = None) -> None:
        self.pressed_control = None
        self.cursor_kind = self._resolve_cursor(gesture_kind)

    def tooltip_control(self, now: float) -> str | None:
        """Return control name whose tooltip should be shown at timestamp ``now``."""
        if self.focused_control in CONTROL_TOOLTIPS and self.focused_control != "approve":
            return self.focused_control
        if (
            self.hovered_control in CONTROL_TOOLTIPS
            and self.pressed_control is None
            and (now - self.hover_since) >= TOOLTIP_DELAY
        ):
            return self.hovered_control
        return None

    def show_toast(
        self,
        message: str,
        tone: str = "info",
        *,
        now: float,
        duration: float = TOAST_DURATION,
    ) -> None:
        """Arm a non-blocking, auto-dismissing confirmation toast."""
        cleaned = (message or "").strip()
        if not cleaned or duration <= 0:
            self.dismiss_toast()
            return
        self.toast_message = cleaned
        self.toast_tone = tone if tone in ("idle", "info", "busy", "success", "error") else "info"
        self.toast_until = now + duration

    def dismiss_toast(self) -> None:
        self.toast_message = None
        self.toast_tone = "info"
        self.toast_until = 0.0

    def active_toast(self, now: float) -> tuple[str, str] | None:
        """Return ``(message, tone)`` while unexpired; expire cleanly past deadline."""
        if self.toast_message is None:
            return None
        if now >= self.toast_until:
            self.dismiss_toast()
            return None
        return (self.toast_message, self.toast_tone)

    def focus_cycle(
        self,
        buttons: dict[str, tuple[float, float, float, float]],
        *,
        reverse: bool = False,
    ) -> str | None:
        """Move keyboard focus along the visible non-approve controls."""
        visible = [name for name in TAB_ORDER if name in buttons]
        if not visible:
            self.focused_control = None
            return None
        if self.focused_control not in visible:
            self.focused_control = visible[-1] if reverse else visible[0]
            return self.focused_control
        idx = visible.index(self.focused_control)
        step = -1 if reverse else 1
        next_idx = idx + step
        if next_idx < 0 or next_idx >= len(visible):
            # Return focus cleanly to the command field (None) at either end of the cycle.
            self.focused_control = None
        else:
            self.focused_control = visible[next_idx]
        return self.focused_control

    def clear_focus(self) -> None:
        self.focused_control = None

    def clear_pointer(self) -> None:
        self.hovered_control = None
        self.hover_since = 0.0
        self.pressed_control = None
        self.hovered_entity = None
        self.hovered_field = False
        self.cursor_kind = "default"

    def sync_visible_buttons(self, buttons: dict[str, tuple[float, float, float, float]]) -> None:
        """Drop stale hover/press/focus references if a control disappeared."""
        if self.hovered_control not in buttons:
            self.hovered_control = None
            self.hover_since = 0.0
        if self.pressed_control not in buttons:
            self.pressed_control = None
        if self.focused_control not in buttons:
            self.focused_control = None

    def chrome_signature(self) -> tuple:
        """Hashable slice of interaction state affecting chrome paint."""
        return (self.hovered_control, self.pressed_control, self.focused_control, self.hovered_field)

    def _resolve_cursor(self, gesture_kind: str | None) -> str:
        if gesture_kind in ("pan", "drag"):
            return "grabbing"
        if self.hovered_control is not None:
            return "pointer"
        if self.hovered_field:
            return "text"
        if self.hovered_entity is not None:
            return "grab"
        return "default"
