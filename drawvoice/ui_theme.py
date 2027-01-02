"""Native diagram and chrome paint tokens plus deterministic Pango font resolution.

All visual token values live in ``drawvoice.ui_tokens`` and are re-exported here
so existing callers keep a stable facade.
"""
from functools import lru_cache

from .ui_tokens import (
    APPROVE_FILL,
    APPROVE_HOVER,
    APPROVE_PRESSED,
    BUTTON_VARIANTS,
    CHROME_INK,
    CHROME_PAPER,
    CHROME_TEXT_LEFT,
    CONTROL_DISABLED,
    CONTROL_FILL,
    CONTROL_HOVER,
    CONTROL_LABEL_PAD,
    CONTROL_PRESSED,
    CONTROL_RADIUS,
    CONTROL_RULE,
    CONTROL_RULE_HOVER,
    CONTROL_STROKE,
    ControlStyle,
    DANGER_HOVER,
    DANGER_WASH,
    DIVIDER_STROKE,
    FAMILIES,
    FIELD_FILL,
    FIELD_STROKE,
    FIELD_TEXT_PAD,
    FIELD_WASH,
    FIELD_WIDTH,
    FILLS,
    FOCUS_OUTSET,
    FOCUS_RING,
    FOCUS_STROKE,
    FOREST,
    GRID_DOT,
    INK,
    MIC_HOVER,
    MIC_PRESSED,
    MIC_WASH,
    MOTION_BASE,
    MOTION_FAST,
    MOTION_INSTANT,
    MOTION_REVEAL,
    MUTED,
    OUTLINES,
    PAPER,
    PERIOD,
    PRIMARY_FILL,
    PRIMARY_HOVER,
    PRIMARY_PRESSED,
    PROPOSAL_WASH,
    RADIUS_LG,
    RADIUS_MD,
    RADIUS_SM,
    RADIUS_XL,
    REVEAL_ACCENT,
    RULE,
    RUST,
    SECONDARY,
    SELECTION_HOVER,
    SHADOW_OFFSET_Y,
    SHADOW_TINT,
    SLATE,
    SPACE_1,
    SPACE_2,
    SPACE_3,
    SPACE_4,
    SPACE_6,
    STATUS_TONES,
    SURFACE_CARD,
    SURFACE_SUBTLE,
    TOAST_DURATION,
    TOOLTIP_DELAY,
    TOOLTIP_FILL,
    TOOLTIP_INK,
    TRAY_STROKE,
    TYPE_SCALE,
    TypeRole,
    UNIT_PX,
    contrast_ratio,
    relative_luminance,
)


def choose_font(role, installed):
    choices = FAMILIES[role]
    return next((face for face in choices[:-1] if face in installed), choices[-1])


@lru_cache(maxsize=1)
def _installed():
    # ManimGL already shapes through Pango; inspect that engine, not OS font names.
    # Pango's generic aliases still work when the inventory is unavailable.
    try:
        from manimpango import list_fonts
        return frozenset(list_fonts())
    except (ImportError, OSError, RuntimeError):
        return frozenset()


def face(role):
    return choose_font(role, _installed())


__all__ = [
    "APPROVE_FILL", "APPROVE_HOVER", "APPROVE_PRESSED", "BUTTON_VARIANTS",
    "CHROME_INK", "CHROME_PAPER", "CHROME_TEXT_LEFT", "CONTROL_DISABLED",
    "CONTROL_FILL", "CONTROL_HOVER", "CONTROL_LABEL_PAD", "CONTROL_PRESSED",
    "CONTROL_RADIUS", "CONTROL_RULE", "CONTROL_RULE_HOVER", "CONTROL_STROKE",
    "ControlStyle", "DANGER_HOVER", "DANGER_WASH", "DIVIDER_STROKE", "FAMILIES",
    "FIELD_FILL", "FIELD_STROKE", "FIELD_TEXT_PAD", "FIELD_WASH", "FIELD_WIDTH",
    "FILLS", "FOCUS_OUTSET", "FOCUS_RING", "FOCUS_STROKE", "FOREST", "GRID_DOT",
    "INK", "MIC_HOVER", "MIC_PRESSED", "MIC_WASH", "MOTION_BASE", "MOTION_FAST",
    "MOTION_INSTANT", "MOTION_REVEAL", "MUTED", "OUTLINES", "PAPER", "PERIOD",
    "PRIMARY_FILL", "PRIMARY_HOVER", "PRIMARY_PRESSED", "PROPOSAL_WASH",
    "RADIUS_LG", "RADIUS_MD", "RADIUS_SM", "RADIUS_XL", "REVEAL_ACCENT", "RULE",
    "RUST", "SECONDARY", "SELECTION_HOVER", "SHADOW_OFFSET_Y", "SHADOW_TINT",
    "SLATE", "SPACE_1", "SPACE_2", "SPACE_3", "SPACE_4", "SPACE_6",
    "STATUS_TONES", "SURFACE_CARD", "SURFACE_SUBTLE", "TOAST_DURATION",
    "TOOLTIP_DELAY", "TOOLTIP_FILL", "TOOLTIP_INK", "TRAY_STROKE",
    "TYPE_SCALE", "TypeRole", "UNIT_PX", "choose_font", "contrast_ratio",
    "face", "relative_luminance",
]
