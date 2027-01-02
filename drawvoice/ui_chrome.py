"""Component and layout engine for draw.voice's native chrome HUD.

Separated from ``app.py`` so every toolbar tray, tactile button, status pill,
command bar, proposal review card, reflow sheet, and empty canvas state can be
rendered against ManimGL or exercised headlessly in unit tests without AST
extraction. Preserves all M6 hit-target and native evidence coordinates.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import textwrap
import time
from typing import Any, Callable

from . import ui_theme as ui
from .ui_state import CONTROL_TOOLTIPS, UIState, classify_status

BUTTON_HEIGHT = 0.52
FOOTER_Y = -3.25
TOP_Y = 3.61
FOOTER_TARGETS = {
    "fit": (2.78, 1.10),
    "undo": (4.22, 1.32),
    "stop": (6.05, 1.44),
}
TOP_TARGETS = {
    "about": (-1.50, 1.04),
    "grid": (-0.13, 1.18),
    "describe": (1.63, 1.86),
    "present": (3.66, 1.50),
    "mic": (5.85, 2.08),
}
APPROVE_TARGET = (1.03, FOOTER_Y, 1.90)
FIELD_BOUNDS = (ui.CHROME_TEXT_LEFT - 0.12, 1.94, -3.25, -2.81)


def button_bounds(x: float, y: float, w: float) -> tuple[float, float, float, float]:
    return (x - w / 2, x + w / 2, y - BUTTON_HEIGHT / 2, y + BUTTON_HEIGHT / 2)


@dataclass(frozen=True)
class ChromePrimitives:
    """Thin paint-backend adapter (ManimGL in runtime, lightweight doubles in tests)."""

    group: Callable[[], Any]
    text: Callable[..., Any]
    rect: Callable[..., Any]
    rounded_rect: Callable[..., Any]
    line: Callable[..., Any]
    dot: Callable[..., Any]
    point: Callable[[tuple[float, float, float]], Any]
    face: Callable[[str], str] = ui.face


def manim_primitives() -> ChromePrimitives:
    """Construct the live ManimGL primitive adapter."""
    import numpy as np
    from manimlib import Dot, Line, Rectangle, RoundedRectangle, Text, VGroup

    def make_dot(radius: float, fill_color: str):
        return Dot(radius=radius, fill_color=fill_color, fill_opacity=1)

    return ChromePrimitives(
        group=VGroup,
        text=Text,
        rect=Rectangle,
        rounded_rect=RoundedRectangle,
        line=Line,
        dot=make_dot,
        point=lambda xyz: np.array(xyz),
        face=ui.face,
    )


@dataclass(frozen=True)
class ChromeSnapshot:
    """Pure input snapshot describing one chrome frame."""

    architecture: bool
    presenting: bool
    grid_enabled: bool
    focused: bool
    capture: bool
    capture_ready: bool
    ptt_held: bool
    ptt_finishing: bool
    draft: str
    partial: str
    last_transcript: str
    input_rejected: bool
    in_review: bool
    status: str
    phase: str
    planner_state: str
    worker_notice: str | None
    proposal: Any
    panel: Any
    board_empty: bool | None
    zoom_pct: int
    ui_state: UIState
    active_tooltip: str | None = None
    active_toast: tuple[str, str] | None = None


def mic_badge_text(snap: ChromeSnapshot) -> str:
    if snap.ptt_finishing and not snap.capture:
        return "MIC OFF"
    if snap.ptt_finishing:
        return "MIC CLOSING"
    if snap.capture and not snap.capture_ready:
        return "MIC STARTING"
    if snap.ptt_held:
        return "MIC ON · HELD"
    if snap.capture:
        return "MIC ON"
    return "MIC OFF"


def planner_status_text(snap: ChromeSnapshot) -> tuple[str, str]:
    state = "unavailable" if snap.worker_notice or not snap.planner_state else snap.planner_state
    if state in {"cold", "failed"}:
        state = "reopen to retry"
    return state, f"Gemma · {state}"


def display_copy(snap: ChromeSnapshot) -> tuple[str, str, bool]:
    """Return (transcript_text, status_text, is_placeholder)."""
    prompt = (
        "Finishing the spoken command…" if snap.ptt_finishing
        else "Listening for your next command…" if snap.capture and snap.capture_ready
        else "Waiting for the local microphone…" if snap.capture
        else "Type a command, or turn on the mic"
    )
    content = snap.draft or snap.partial or snap.last_transcript
    transcript = content or prompt
    status = snap.status
    # Keep the entry instruction once, above its readiness confirmation.
    # Display copy only; never shorten a transcript, error, listening cue,
    # label question, or presenting-mode message.
    if (
        not (content or snap.presenting or snap.capture or snap.ptt_finishing or snap.input_rejected)
        and snap.phase == "ready"
        and status == "Ready. Type a command or enable the microphone."
    ):
        status = "Ready."
    return transcript, status, not bool(content)


def chrome_signature(snap: ChromeSnapshot) -> tuple:
    """Cache key determining when chrome must be rebuilt."""
    _, kind = planner_status_text(snap)
    badge = mic_badge_text(snap)
    transcript, status, is_placeholder = display_copy(snap)
    return (
        snap.architecture,
        id(snap.proposal),
        transcript if not snap.presenting else None,
        is_placeholder if not snap.presenting else None,
        bool(snap.draft) if not snap.presenting else False,
        snap.focused,
        snap.input_rejected,
        snap.in_review,
        status,
        snap.phase,
        badge,
        snap.presenting,
        kind,
        snap.panel,
        snap.grid_enabled,
        snap.board_empty,
        snap.zoom_pct if not snap.presenting else None,
        snap.ui_state.chrome_signature(),
        snap.active_tooltip,
        snap.active_toast,
    )


def build_chrome(
    snap: ChromeSnapshot,
    prim: ChromePrimitives,
    *,
    render_reflow: Callable[[Any], Any] | None = None,
) -> tuple[Any, dict[str, tuple[float, float, float, float]], Any]:
    """Build the full native chrome VGroup and hit-target map.

    Returns ``(chrome_group, buttons, shown_endpoint_panel)``.
    """
    g = prim.group()
    buttons: dict[str, tuple[float, float, float, float]] = {}
    left = ui.CHROME_TEXT_LEFT
    pt = prim.point

    def label(
        text: str,
        x: float,
        y: float,
        size: int,
        max_width: float,
        color: str = ui.CHROME_INK,
        align_left: bool = False,
        align_right: bool = False,
        role: str = "body",
        **style,
    ):
        obj = prim.text(
            text,
            font=prim.face(role),
            font_size=size,
            disable_ligatures=True,
            fill_color=color,
            **style,
        )
        if obj.get_width() > max_width:
            obj.set_width(max_width)
        offset = obj.get_width() / 2 if align_left else (-obj.get_width() / 2 if align_right else 0.0)
        obj.move_to(pt((x + offset, y, 0.0)))
        return obj

    def mask(w: float, h: float, x: float, y: float, fill: str = ui.CHROME_PAPER):
        return prim.rect(
            width=w, height=h, fill_color=fill, fill_opacity=1, stroke_width=0, stroke_opacity=0
        ).move_to(pt((x, y, 0.0)))

    def tray(x0: float, x1: float, y: float, h: float = 0.64, layer=None):
        target = g if layer is None else layer
        target.add(
            prim.rounded_rect(
                width=x1 - x0,
                height=h,
                corner_radius=ui.RADIUS_LG,
                stroke_width=ui.TRAY_STROKE,
                stroke_color=ui.RULE,
                fill_color=ui.SURFACE_SUBTLE,
                fill_opacity=1,
            ).move_to(pt(((x0 + x1) / 2, y, 0.0)))
        )

    def button(
        name: str,
        x: float,
        y: float,
        title: str,
        w: float,
        *,
        variant: str = "default",
        indicator_color: str | None = None,
        layer=None,
    ):
        target = g if layer is None else layer
        state = snap.ui_state.control_state(name)
        style = ui.BUTTON_VARIANTS[variant][state]
        if style.elevated:
            target.add(
                prim.rounded_rect(
                    width=w,
                    height=BUTTON_HEIGHT,
                    corner_radius=ui.CONTROL_RADIUS,
                    stroke_width=0,
                    stroke_opacity=0,
                    fill_color=ui.SHADOW_TINT,
                    fill_opacity=1,
                ).move_to(pt((x, y + ui.SHADOW_OFFSET_Y, 0.0)))
            )
        if snap.ui_state.is_focused(name):
            target.add(
                prim.rounded_rect(
                    width=w + 2 * ui.FOCUS_OUTSET,
                    height=BUTTON_HEIGHT + 2 * ui.FOCUS_OUTSET,
                    corner_radius=ui.CONTROL_RADIUS + ui.FOCUS_OUTSET * 0.6,
                    stroke_width=ui.FOCUS_STROKE,
                    stroke_color=ui.FOCUS_RING,
                    fill_opacity=0,
                ).move_to(pt((x, y, 0.0)))
            )
        target.add(
            prim.rounded_rect(
                width=w,
                height=BUTTON_HEIGHT,
                corner_radius=ui.CONTROL_RADIUS,
                stroke_width=ui.CONTROL_STROKE,
                stroke_color=style.border,
                fill_color=style.fill,
                fill_opacity=1,
            ).move_to(pt((x, y, 0.0)))
        )
        text_x = x
        text_max_w = w - 2 * ui.CONTROL_LABEL_PAD
        if indicator_color is not None and w >= 1.15:
            dot_x = x - w / 2 + 0.16
            target.add(prim.dot(0.048, indicator_color).move_to(pt((dot_x, y, 0.0))))
            text_x = x + 0.06
            text_max_w = max(0.4, w - 2 * ui.CONTROL_LABEL_PAD - 0.16)
        target.add(
            label(
                title,
                text_x,
                y,
                ui.TYPE_SCALE["control"].size,
                text_max_w,
                style.ink,
                role="body",
                weight=ui.TYPE_SCALE["control"].weight,
            )
        )
        bounds = button_bounds(x, y, w)
        buttons[name] = bounds
        return bounds

    # 1. Opaque margins around FRAME (non-overlapping to avoid VGroup winding cancellation).
    g.add(
        mask(14.30, 80 / 90, 0.0, 4.0 - 40 / 90),
        mask(14.30, 130 / 90, 0.0, -4.0 + 65 / 90),
        mask(26 / 90, 510 / 90, -(640 - 13) / 90, 25 / 90),
        mask(26 / 90, 510 / 90, (640 - 13) / 90, 25 / 90),
    )

    # 2. Structural top & bottom hairline rules aligned with text rail & outer controls.
    mic_x, mic_w = TOP_TARGETS["mic"]
    stop_x, stop_w = FOOTER_TARGETS["stop"]
    for y_rule, right_edge in ((3.14, mic_x + mic_w / 2), (-2.70, stop_x + stop_w / 2)):
        g.add(
            prim.line(
                pt((left, y_rule, 0.0)),
                pt((right_edge, y_rule, 0.0)),
                stroke_color=ui.RULE,
                stroke_width=ui.DIVIDER_STROKE,
            )
        )

    # 3. Top bar: Editorial Charter wordmark + semantic status pill.
    display = ui.TYPE_SCALE["display"]
    g.add(
        label(
            "draw.voice",
            left,
            3.58,
            display.size,
            2.02,
            ui.CHROME_INK,
            align_left=True,
            role=display.family_role,
            weight=display.weight,
            t2c={".": ui.PERIOD},
            global_config={"letter_spacing": str(round(display.tracking_em * display.size * 1024))},
        )
    )
    planner_state, kind = planner_status_text(snap)
    meta_text = "Presenting" if snap.presenting else kind
    is_warn = not snap.presenting and planner_state in {"unavailable", "reopen to retry"}
    meta_ink = ui.RUST if is_warn else ui.SECONDARY
    meta_dot = (
        ui.SLATE if snap.presenting
        else ui.RUST if is_warn
        else ui.FOREST if planner_state == "ready"
        else ui.SLATE
    )
    # Recessed status pill enclosing the Gemma / Presenting indicator.
    g.add(
        prim.rounded_rect(
            width=2.04,
            height=0.38,
            corner_radius=ui.RADIUS_SM,
            stroke_width=ui.TRAY_STROKE,
            stroke_color=ui.RULE,
            fill_color=ui.SURFACE_SUBTLE,
            fill_opacity=1,
        ).move_to(pt((-3.52, 3.57, 0.0)))
    )
    g.add(prim.dot(0.044, meta_dot).move_to(pt((-4.38, 3.57, 0.0))))
    g.add(
        label(
            meta_text,
            -4.26,
            3.57,
            ui.TYPE_SCALE["meta"].size,
            1.68,
            meta_ink,
            align_left=True,
            role="meta",
        )
    )

    # 4. Top toolbar islands and controls (preserving exact hit coordinates).
    if not snap.presenting:
        # Group workspace controls [About | Grid | Describe] inside one recessed tray.
        about_l = TOP_TARGETS["about"][0] - TOP_TARGETS["about"][1] / 2
        desc_r = TOP_TARGETS["describe"][0] + TOP_TARGETS["describe"][1] / 2
        tray(about_l - 0.08, desc_r + 0.08, TOP_Y)

    badge = mic_badge_text(snap)
    mic_dot = (
        ui.FOREST if (snap.capture and snap.capture_ready)
        else ui.SLATE if (snap.capture or snap.ptt_finishing)
        else ui.MUTED
    )
    button(
        "mic",
        mic_x,
        TOP_Y,
        badge,
        mic_w,
        variant="mic_active" if snap.capture else "mic_idle",
        indicator_color=mic_dot,
    )
    pres_x, pres_w = TOP_TARGETS["present"]
    button(
        "present",
        pres_x,
        TOP_Y,
        "Edit" if snap.presenting else "Present",
        pres_w,
        variant="primary",
    )
    about_x, about_w = TOP_TARGETS["about"]
    button("about", about_x, TOP_Y, "About", about_w, variant="default")
    if not snap.presenting:
        grid_x, grid_w = TOP_TARGETS["grid"]
        button(
            "grid",
            grid_x,
            TOP_Y,
            "Grid on" if snap.grid_enabled else "Grid off",
            grid_w,
            variant="toggle_on" if snap.grid_enabled else "default",
            indicator_color=ui.FOREST if snap.grid_enabled else ui.MUTED,
        )
        desc_x, desc_w = TOP_TARGETS["describe"]
        button(
            "describe",
            desc_x,
            TOP_Y,
            "Commands" if snap.architecture else "Describe",
            desc_w,
            variant="toggle_on" if snap.architecture else "default",
        )

    # 5. Quiet centered editorial empty-canvas state (strictly deterministic on empty board).
    if (
        snap.board_empty is True
        and not snap.presenting
        and snap.proposal is None
        and snap.panel is None
    ):
        g.add(
            label(
                "Speak or type to draw",
                0.0,
                0.56,
                ui.TYPE_SCALE["empty_title"].size,
                6.4,
                ui.SECONDARY,
                role="headline",
            )
        )
        g.add(
            label(
                'Try "Add a box called API" or switch to Describe',
                0.0,
                0.16,
                ui.TYPE_SCALE["status"].size,
                7.6,
                ui.MUTED,
                role="body",
            )
        )
        g.add(
            label(
                "Ctrl+V Mic  ·  ⌘G Grid  ·  ⌘⇧P Present  ·  Alt+Drag Pan",
                0.0,
                -0.22,
                ui.TYPE_SCALE["caption"].size,
                7.6,
                ui.MUTED,
                role="meta",
            )
        )

    # 6. Footer left region: Proposal card, Endpoint choice panel, or Command bar + Status.
    shown_panel = None
    choice_layer = None
    if snap.proposal is not None:
        ax, ay, aw = APPROVE_TARGET
        button("approve", ax, ay, "Approve", aw, variant="approve")
        rows = ("Proposed only",) + tuple(snap.proposal.rows)
        card_top = -2.74
        card_bottom = max(-3.96, -2.89 - (len(rows) - 1) * 0.29 - 0.18)
        card_x0 = left - 0.16
        card_x1 = -0.06
        card_h = max(0.54, card_top - card_bottom)
        card_cy = (card_top + card_bottom) / 2
        g.add(
            prim.rounded_rect(
                width=card_x1 - card_x0,
                height=card_h,
                corner_radius=ui.RADIUS_MD,
                stroke_width=ui.TRAY_STROKE,
                stroke_color=ui.RULE,
                fill_color=ui.PROPOSAL_WASH,
                fill_opacity=1,
            ).move_to(pt(((card_x0 + card_x1) / 2, card_cy, 0.0)))
        )
        # Forest left accent stripe marking an unapplied proposal.
        g.add(
            prim.rect(
                width=0.045,
                height=max(0.24, card_h - 0.14),
                fill_color=ui.FOREST,
                fill_opacity=1,
                stroke_width=0,
                stroke_opacity=0,
            ).move_to(pt((card_x0 + 0.04, card_cy, 0.0)))
        )
        for i, row in enumerate(rows):
            is_header = i == 0
            g.add(
                label(
                    row,
                    left,
                    -2.89 - i * 0.29,
                    22,
                    6.55,
                    ui.FOREST if is_header else ui.CHROME_INK,
                    align_left=True,
                    role="body",
                    weight="semibold" if is_header else "normal",
                )
            )
        if getattr(snap.proposal, "reflow", None) is not None and render_reflow is not None:
            sheet = render_reflow(snap.proposal)
            g.add(sheet)
    elif snap.panel is not None:
        choice_layer = prim.group()
        # Subtle warm backing card for endpoint disambiguation.
        choice_layer.add(
            prim.rounded_rect(
                width=2.14 - (left - 0.12),
                height=0.92,
                corner_radius=ui.RADIUS_MD,
                stroke_width=ui.TRAY_STROKE,
                stroke_color=ui.RULE,
                fill_color=ui.SURFACE_SUBTLE,
                fill_opacity=1,
            ).move_to(pt(((left - 0.12 + 2.14) / 2, -3.18, 0.0)))
        )
        snap.panel.render(
            lambda name, x, y, title, w: button(name, x, y, title, w, variant="default", layer=choice_layer),
            lambda title: choice_layer.add(
                label(title, left, -2.87, 22, 9.5, ui.CHROME_INK, align_left=True, role="body", weight="semibold")
            ),
        )
    else:
        transcript, status, is_placeholder = display_copy(snap)
        if not snap.presenting:
            fl, fr, fb, ft = FIELD_BOUNDS
            fw, fh = fr - fl, ft - fb
            fcx, fcy = (fl + fr) / 2, (fb + ft) / 2
            active_field = bool(snap.draft) or snap.in_review or snap.capture or snap.ptt_finishing
            field_fill = ui.FIELD_WASH if (snap.capture or snap.ptt_finishing or snap.in_review) else ui.FIELD_FILL
            field_border = (
                ui.RUST if snap.input_rejected
                else ui.FOREST if snap.capture
                else ui.FOCUS_RING if (snap.focused and (bool(snap.draft) or snap.ui_state.hovered_field))
                else ui.CONTROL_RULE
            )
            field_stroke = ui.FIELD_STROKE if (active_field or snap.input_rejected or snap.ui_state.hovered_field) else ui.CONTROL_STROKE
            # Subtle warm elevation beneath the command input bar.
            g.add(
                prim.rounded_rect(
                    width=fw,
                    height=fh,
                    corner_radius=ui.RADIUS_LG,
                    stroke_width=0,
                    stroke_opacity=0,
                    fill_color=ui.SHADOW_TINT,
                    fill_opacity=1,
                ).move_to(pt((fcx, fcy + ui.SHADOW_OFFSET_Y, 0.0)))
            )
            g.add(
                prim.rounded_rect(
                    width=fw,
                    height=fh,
                    corner_radius=ui.RADIUS_LG,
                    stroke_width=field_stroke,
                    stroke_color=field_border,
                    fill_color=field_fill,
                    fill_opacity=1,
                ).move_to(pt((fcx, fcy, 0.0)))
            )
            text_obj = label(
                transcript,
                left,
                -3.03,
                ui.TYPE_SCALE["input"].size,
                8.30,
                ui.SECONDARY if is_placeholder else ui.CHROME_INK,
                align_left=True,
                role="body",
            )
            g.add(text_obj)
            # Subtle editing caret when actively composing a typed draft.
            if snap.draft and snap.focused and not snap.input_rejected:
                caret_x = min(fr - 0.14, left + text_obj.get_width() + 0.04)
                g.add(
                    prim.line(
                        pt((caret_x, -3.14, 0.0)),
                        pt((caret_x, -2.92, 0.0)),
                        stroke_color=ui.FOCUS_RING,
                        stroke_width=1.8,
                    )
                )
        tone = classify_status(status, snap.phase)
        status_color = ui.STATUS_TONES[tone]
        lines = textwrap.wrap(status or "Ready.", width=74)
        for i, line_text in enumerate(lines[:3]):
            y_pos = (-3.40 if not snap.presenting else -3.05) - i * 0.22
            g.add(
                label(
                    line_text,
                    left,
                    y_pos,
                    ui.TYPE_SCALE["status"].size,
                    8.75,
                    status_color,
                    align_left=True,
                    role="body",
                )
            )

    # 7. Footer right actions: recessed tray around [Fit | Undo], separated [Stop].
    if not snap.presenting:
        fit_l = FOOTER_TARGETS["fit"][0] - FOOTER_TARGETS["fit"][1] / 2
        undo_r = FOOTER_TARGETS["undo"][0] + FOOTER_TARGETS["undo"][1] / 2
        tray(fit_l - 0.08, undo_r + 0.08, FOOTER_Y)

    def footer(name: str, title: str, variant: str = "default"):
        fx, fw = FOOTER_TARGETS[name]
        button(name, fx, FOOTER_Y, title, fw, variant=variant)

    footer("fit", "Fit", "default")
    if not snap.presenting:
        footer("undo", "Undo", "default")
    footer("stop", "Stop", "danger")

    # 8. Compact zoom & shortcut telemetry strip (Avenir Next medium, legible at 800x450).
    if not snap.presenting:
        telemetry = f"{snap.zoom_pct}%  ·  ⌘0 Fit  ·  ⌘± Zoom  ·  ⌘S Save  ·  ⌘/ Keys"
        cap = ui.TYPE_SCALE["caption"]
        g.add(
            label(
                telemetry,
                stop_x + stop_w / 2,
                -3.75,
                cap.size,
                5.40,
                ui.SECONDARY,
                align_right=True,
                role=cap.family_role,
                weight=cap.weight,
            )
        )

    # 9. Validate endpoint choice panel bounds against all painted buttons.
    if snap.panel is not None:
        if snap.panel.check_controls(buttons):
            shown_panel = snap.panel
            g.add(choice_layer)
        else:
            for j in range(len(snap.panel.hits)):
                buttons.pop(f"endpoint_{j}", None)

    # 10. Non-blocking floating confirmation toast (never shown during proposal/panel review).
    if snap.active_toast is not None and snap.proposal is None and snap.panel is None:
        toast_text, toast_tone = snap.active_toast
        toast_accent = ui.STATUS_TONES.get(toast_tone, ui.SECONDARY)
        toast_border = toast_accent if toast_tone in ("success", "error", "busy") else ui.CONTROL_RULE
        t_obj = prim.text(
            toast_text,
            font=prim.face("body"),
            font_size=18,
            disable_ligatures=True,
            fill_color=ui.CHROME_INK,
            weight="medium",
        )
        max_toast_text = 7.4
        if t_obj.get_width() > max_toast_text:
            t_obj.set_width(max_toast_text)
        pill_w = min(8.2, max(2.2, t_obj.get_width() + 0.56))
        pill_h = 0.42
        toast_y = 2.54
        g.add(
            prim.rounded_rect(
                width=pill_w,
                height=pill_h,
                corner_radius=ui.RADIUS_LG,
                stroke_width=0,
                stroke_opacity=0,
                fill_color=ui.SHADOW_TINT,
                fill_opacity=1,
            ).move_to(pt((0.0, toast_y + ui.SHADOW_OFFSET_Y, 0.0)))
        )
        g.add(
            prim.rounded_rect(
                width=pill_w,
                height=pill_h,
                corner_radius=ui.RADIUS_LG,
                stroke_width=ui.CONTROL_STROKE,
                stroke_color=toast_border,
                fill_color=ui.SURFACE_CARD,
                fill_opacity=1,
            ).move_to(pt((0.0, toast_y, 0.0)))
        )
        dot_x = -pill_w / 2 + 0.19
        g.add(prim.dot(0.048, toast_accent).move_to(pt((dot_x, toast_y, 0.0))))
        t_obj.move_to(pt((0.08, toast_y, 0.0)))
        g.add(t_obj)

    # 11. Hover / focus tooltip pill with shortcut chip (never overlaps hit boxes or reflow sheet).
    tip_name = snap.active_tooltip
    has_reflow = snap.proposal is not None and getattr(snap.proposal, "reflow", None) is not None
    if tip_name and not has_reflow and tip_name in buttons and tip_name in CONTROL_TOOLTIPS:
        bl, br, bb, bt = buttons[tip_name]
        bx, by = (bl + br) / 2, (bb + bt) / 2
        tip_spec = ui.TYPE_SCALE["tooltip"]
        tip_text = CONTROL_TOOLTIPS[tip_name]
        tip_obj = prim.text(
            tip_text,
            font=prim.face(tip_spec.family_role),
            font_size=tip_spec.size,
            disable_ligatures=True,
            fill_color=ui.TOOLTIP_INK,
            weight=tip_spec.weight,
        )
        if tip_obj.get_width() > 3.6:
            tip_obj.set_width(3.6)
        tip_w = max(1.30, tip_obj.get_width() + 0.28)
        tip_h = 0.32
        tip_y = 2.96 if by > 0 else -2.62
        tip_x = max(-6.82 + tip_w / 2, min(6.82 - tip_w / 2, bx))
        g.add(
            prim.rounded_rect(
                width=tip_w,
                height=tip_h,
                corner_radius=ui.RADIUS_SM,
                stroke_width=0,
                stroke_opacity=0,
                fill_color=ui.SHADOW_TINT,
                fill_opacity=1,
            ).move_to(pt((tip_x, tip_y + ui.SHADOW_OFFSET_Y, 0.0)))
        )
        g.add(
            prim.rounded_rect(
                width=tip_w,
                height=tip_h,
                corner_radius=ui.RADIUS_SM,
                stroke_width=0,
                stroke_opacity=0,
                fill_color=ui.TOOLTIP_FILL,
                fill_opacity=1,
            ).move_to(pt((tip_x, tip_y, 0.0)))
        )
        tip_obj.move_to(pt((tip_x, tip_y, 0.0)))
        g.add(tip_obj)

    g.set_z_index(20)
    return g, buttons, shown_panel


def build_reflow_sheet(
    proposal,
    *,
    board,
    ctl,
    prim: ChromePrimitives,
    scene_group_fn: Callable[..., Any],
):
    """Build the styled re-layout preview sheet while keeping exact M6 invariants.

    Preserves the strict ``native_matrix.py`` contract:
    - Exact direct Text objects: title, col header, thumb header, move rows, footer
      at their exact canonical (x, y) rails.
    - Exactly two non-text direct children: ``mask`` (covering -6.83..6.83, -2.55..3.11)
      and ``graphic`` (the proposed diagram thumbnail inside (.35..6.65, -1.85..2.05)).
    - Zero width-clamping on coordinate rows; any unlegible move invalidates the offer.
    """
    from .reflow import MAX_MOVES, stage_reflow

    first = ctl._presented_proposal is not proposal
    until = proposal.present_by if first else proposal.expires
    deadline = time.monotonic() + max(0.0, until - ctl.clock())
    candidate = stage_reflow(
        board,
        json.loads(proposal.document),
        proposal.reflow,
        deadline=deadline,
        validate_geometry=False,
    )
    layout = proposal.reflow.geometry.drawing()
    rows = proposal.reflow.rows
    if not 0 < len(rows) <= MAX_MOVES:
        raise ValueError("Re-layout preview exceeds the review sheet.")

    pt = prim.point
    sheet = prim.group()

    # Single elevated warm parchment card primitive matching exact (-6.83, 6.83, -2.55, 3.11) bounds.
    sheet.add(
        prim.rounded_rect(
            width=13.66,
            height=5.66,
            corner_radius=ui.RADIUS_XL,
            stroke_width=ui.FIELD_STROKE,
            stroke_color=ui.CONTROL_RULE,
            fill_color=ui.SURFACE_CARD,
            fill_opacity=1,
        ).move_to(pt((0.0, 0.28, 0.0)))
    )

    def sheet_label(text: str, x: float, y: float, size: int, max_width: float, color: str, role: str, weight: str = "normal"):
        obj = prim.text(
            text,
            font=prim.face(role),
            font_size=size,
            disable_ligatures=True,
            fill_color=color,
            weight=weight,
        )
        if obj.get_width() > max_width:
            obj.set_width(max_width)
        obj.move_to(pt((x + obj.get_width() / 2, y, 0.0)))
        return obj

    sheet.add(
        sheet_label(
            "PREVIEW ONLY · NO CLEAR ROUTE FOUND IN THE AVAILABLE BUDGET",
            -6.55,
            2.76,
            24,
            12.95,
            ui.RUST,
            "headline",
            weight="bold",
        )
    )
    sheet.add(
        sheet_label(
            "Assigned label · old (x,y) → new (x,y)",
            -6.55,
            2.34,
            21,
            6.5,
            ui.CHROME_INK,
            "body",
            weight="semibold",
        )
    )
    sheet.add(
        sheet_label(
            "Proposed diagram",
            -6.55 + 7.1,
            2.34,
            21,
            6.1,
            ui.CHROME_INK,
            "body",
            weight="semibold",
        )
    )
    for index, row in enumerate(rows):
        # Do not use width-clamping for this authority text. Every coordinate digit
        # must remain legible; a line that cannot fit invalidates the offer.
        t = prim.text(row, font=prim.face("body"), font_size=20, disable_ligatures=True, fill_color=ui.CHROME_INK)
        if t.get_width() > 6.65 or t.get_height() > 0.31:
            raise ValueError("A complete re-layout move cannot fit visibly.")
        t.move_to(pt((-6.55 + t.get_width() / 2, 1.96 - index * 0.34, 0.0)))
        sheet.add(t)

    graphic = scene_group_fn(candidate, layout=layout)
    if graphic.get_width() > 6.3:
        graphic.set_width(6.3)
    if graphic.get_height() > 3.9:
        graphic.set_height(3.9)
    graphic.move_to(pt((3.5, 0.10, 0.0)))
    sheet.add(graphic)
    sheet.add(
        sheet_label(
            "Board retained until you release Approve.",
            -6.55,
            -2.30,
            18,
            12.9,
            ui.RUST,
            "body",
            weight="semibold",
        )
    )
    if time.monotonic() >= deadline or ctl.reviewable_proposal() is not proposal:
        raise ValueError("Re-layout preview expired.")
    return sheet
