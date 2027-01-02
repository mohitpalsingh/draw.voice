"""Canonical design tokens for draw.voice's earthy editorial chrome and canvas.

Pure Python data only — no Manim, pyglet, AppKit, or runtime side effects.
One scene unit equals 90 design pixels on the canonical 1280x720 coordinate frame.
"""
from __future__ import annotations

from dataclasses import dataclass

# ---------------------------------------------------------------------------
# Color palette: Warm Earthy Paper + Claude-inspired Editorial Ink & Accents
# ---------------------------------------------------------------------------

# Core diagram paper & semantic ink (preserved verbatim for diagram continuity)
PAPER = "#F8F6F0"
INK = "#20241F"
RUST = "#A13D2D"
SLATE = "#315C82"
FOREST = "#246047"

# Chrome surfaces (warm parchment -> vellum -> sand hierarchy)
CHROME_PAPER = "#F4F1E9"         # Frame / HUD strip backdrop
CHROME_INK = "#24212D"           # Deep espresso-charcoal primary UI ink
SECONDARY = "#666059"            # Warm stone secondary ink (>=5.5:1 on CHROME_PAPER)
MUTED = "#726B63"                # Quiet caption / empty-state ink (>=4.65:1 on CHROME_PAPER)
PERIOD = "#A13D2D"               # Warm terracotta wordmark period (5.78:1 on CHROME_PAPER)

CONTROL_FILL = "#FCFBF7"         # Warm vellum control surface (replaces harsh #FFFFFF)
CONTROL_HOVER = "#F2EDE2"        # Subtle warm hover wash
CONTROL_PRESSED = "#E7E0D2"      # Tactile pressed wash
CONTROL_DISABLED = "#EFECE4"     # Quiet disabled surface

SURFACE_SUBTLE = "#ECE7DC"       # Recessed toolbar island / tray fill
SURFACE_CARD = "#FAF8F3"         # Elevated sheet / review panel fill
SHADOW_TINT = "#DDD6C8"          # Warm paper drop-shadow offset

PRIMARY_FILL = "#24212D"         # Deep charcoal primary CTA (Present / Edit)
PRIMARY_HOVER = "#353142"
PRIMARY_PRESSED = "#18161E"

APPROVE_FILL = "#246047"         # Explicit Forest approval CTA
APPROVE_HOVER = "#1D4F3A"
APPROVE_PRESSED = "#163D2D"

MIC_WASH = "#E5EDE4"             # Active microphone sage wash
MIC_HOVER = "#D8E5D6"
MIC_PRESSED = "#CBDCC9"

DANGER_WASH = "#F7E7E2"          # Subtle terracotta hover/press wash for Stop
DANGER_HOVER = "#F2DBD4"

FIELD_FILL = "#FDFCF9"           # Command input surface (idle)
FIELD_WASH = "#F3EFE6"           # Command input surface (listening / voice review)
PROPOSAL_WASH = "#F2EFE6"        # Proposal review card surface

GRID_DOT = "#C9C4B8"             # Subtle warm canvas dot grid
RULE = "#D6D0C4"                 # Hairline structural divider
CONTROL_RULE = "#847E73"         # Default control border (>=3.5:1 on CHROME_PAPER)
CONTROL_RULE_HOVER = "#5B564E"   # Crisp hover border (>=6.4:1 on CHROME_PAPER)
FOCUS_RING = "#315C82"           # Accessible Slate focus ring (>=6.2:1 on CHROME_PAPER)
SELECTION_HOVER = "#5C7F9E"      # Soft Slate canvas hover halo
REVEAL_ACCENT = "#477B71"        # Post-ACK reveal corner tick

# Keep every explicitly requested diagram color distinct on the warm paper palette.
OUTLINES = {
    "white": INK,
    "blue": SLATE,
    "green": FOREST,
    "red": RUST,
    "gold": "#775719",
    "teal": "#2C6769",
    "gray": "#535B56",
}
FILLS = {
    "white": PAPER,
    "blue": "#E7EDF0",
    "green": "#E5EDE4",
    "red": "#F3E5DF",
    "gold": "#F1E9D2",
    "teal": "#DDECE9",
    "gray": "#E8E8E2",
}

# ---------------------------------------------------------------------------
# Typography: Claude-like Editorial Serif + Humanist Sans + Technical Mono
# Uses only verified system fonts installed in macOS Pango (no web/bundled fonts).
# ---------------------------------------------------------------------------

FAMILIES = {
    "headline": ("Charter", "Georgia", "Baskerville", "Palatino", "serif"),
    "body": ("Avenir Next", "Helvetica Neue", "Arial", "Liberation Sans", "sans-serif"),
    "meta": ("Menlo", "Monaco", "DejaVu Sans Mono", "monospace"),
}


@dataclass(frozen=True)
class TypeRole:
    family_role: str
    size: int
    weight: str = "normal"
    tracking_em: float = 0.0


TYPE_SCALE = {
    "display": TypeRole("headline", 34, "bold", -0.04),
    "heading": TypeRole("headline", 24, "bold", -0.02),
    "empty_title": TypeRole("headline", 26, "normal", -0.01),
    "input": TypeRole("body", 24, "normal", 0.0),
    "body": TypeRole("body", 21, "normal", 0.0),
    "control": TypeRole("body", 21, "semibold", 0.0),
    "status": TypeRole("body", 18, "normal", 0.0),
    "meta": TypeRole("meta", 19, "normal", 0.0),
    "caption": TypeRole("body", 17, "medium", 0.0),
    "tooltip": TypeRole("body", 16, "medium", 0.0),
}

# ---------------------------------------------------------------------------
# Spatial Rhythm, Radii, Strokes, Elevation, and Motion
# 1 scene unit = 90 design px (4px base grid = 4/90 scene units).
# ---------------------------------------------------------------------------

UNIT_PX = 90.0
SPACE_1 = 4.0 / UNIT_PX          # 4px  (0.0444)
SPACE_2 = 8.0 / UNIT_PX          # 8px  (0.0889)
SPACE_3 = 12.0 / UNIT_PX         # 12px (0.1333)
SPACE_4 = 16.0 / UNIT_PX         # 16px (0.1778)
SPACE_6 = 24.0 / UNIT_PX         # 24px (0.2667)

CHROME_TEXT_LEFT = -6.70
CONTROL_LABEL_PAD = 0.08         # per side; keeps approved label fit
FIELD_WIDTH = 8.58               # spans CHROME_TEXT_LEFT to 1.88 (clear of Fit at 2.23)
FIELD_TEXT_PAD = 0.14            # per side; editable command bar horizontal inset

RADIUS_SM = 0.08                 # 7.2px — status pill / badge
RADIUS_MD = 0.11                 # 9.9px — buttons / controls
RADIUS_LG = 0.14                 # 12.6px — input card / toolbar tray
RADIUS_XL = 0.16                 # 14.4px — review / reflow sheet
CONTROL_RADIUS = RADIUS_MD

# Manim stroke widths (not scene units or physical pixel promises)
DIVIDER_STROKE = 1.15
TRAY_STROKE = 1.00
CONTROL_STROKE = 1.35
FIELD_STROKE = 1.45
FOCUS_STROKE = 2.25
SHADOW_OFFSET_Y = -0.026         # ~2.3 design px warm tactile drop shadow
FOCUS_OUTSET = 0.045             # ~4 design px clear focus halo outside control

# Motion & ephemeral feedback timings (seconds; motion collapses to 0 under Reduce Motion)
MOTION_INSTANT = 0.0
MOTION_FAST = 0.10
MOTION_BASE = 0.16
MOTION_REVEAL = 0.14
TOOLTIP_DELAY = 0.35
TOAST_DURATION = 3.0

TOOLTIP_FILL = PRIMARY_FILL
TOOLTIP_INK = CONTROL_FILL


# ---------------------------------------------------------------------------
# Component Visual State Matrix: variant -> state -> (fill, ink, border)
# Every (ink, fill) pair meets WCAG 2.1 AA >= 4.5:1; borders >= 3.0:1.
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ControlStyle:
    fill: str
    ink: str
    border: str
    elevated: bool = True


BUTTON_VARIANTS = {
    "default": {
        "idle": ControlStyle(CONTROL_FILL, CHROME_INK, CONTROL_RULE, True),
        "hover": ControlStyle(CONTROL_HOVER, CHROME_INK, CONTROL_RULE_HOVER, True),
        "pressed": ControlStyle(CONTROL_PRESSED, CHROME_INK, CONTROL_RULE_HOVER, False),
        "disabled": ControlStyle(CONTROL_DISABLED, SECONDARY, RULE, False),
    },
    "toggle_on": {
        "idle": ControlStyle(CONTROL_FILL, CHROME_INK, CONTROL_RULE_HOVER, True),
        "hover": ControlStyle(CONTROL_HOVER, CHROME_INK, CHROME_INK, True),
        "pressed": ControlStyle(CONTROL_PRESSED, CHROME_INK, CHROME_INK, False),
        "disabled": ControlStyle(CONTROL_DISABLED, SECONDARY, RULE, False),
    },
    "primary": {
        "idle": ControlStyle(PRIMARY_FILL, CONTROL_FILL, PRIMARY_FILL, True),
        "hover": ControlStyle(PRIMARY_HOVER, CONTROL_FILL, PRIMARY_HOVER, True),
        "pressed": ControlStyle(PRIMARY_PRESSED, CONTROL_FILL, PRIMARY_PRESSED, False),
        "disabled": ControlStyle(SECONDARY, CONTROL_FILL, SECONDARY, False),
    },
    "approve": {
        "idle": ControlStyle(APPROVE_FILL, CONTROL_FILL, APPROVE_FILL, True),
        "hover": ControlStyle(APPROVE_HOVER, CONTROL_FILL, APPROVE_HOVER, True),
        "pressed": ControlStyle(APPROVE_PRESSED, CONTROL_FILL, APPROVE_PRESSED, False),
        "disabled": ControlStyle(CONTROL_DISABLED, SECONDARY, RULE, False),
    },
    "danger": {
        "idle": ControlStyle(CONTROL_FILL, RUST, CONTROL_RULE, True),
        "hover": ControlStyle(DANGER_WASH, RUST, RUST, True),
        "pressed": ControlStyle(DANGER_HOVER, RUST, RUST, False),
        "disabled": ControlStyle(CONTROL_DISABLED, SECONDARY, RULE, False),
    },
    "mic_idle": {
        "idle": ControlStyle(CONTROL_FILL, SECONDARY, CONTROL_RULE, True),
        "hover": ControlStyle(CONTROL_HOVER, CHROME_INK, CONTROL_RULE_HOVER, True),
        "pressed": ControlStyle(CONTROL_PRESSED, CHROME_INK, CONTROL_RULE_HOVER, False),
        "disabled": ControlStyle(CONTROL_DISABLED, SECONDARY, RULE, False),
    },
    "mic_active": {
        "idle": ControlStyle(MIC_WASH, FOREST, FOREST, True),
        "hover": ControlStyle(MIC_HOVER, FOREST, FOREST, True),
        "pressed": ControlStyle(MIC_PRESSED, FOREST, FOREST, False),
        "disabled": ControlStyle(CONTROL_DISABLED, SECONDARY, RULE, False),
    },
}

STATUS_TONES = {
    "idle": SECONDARY,
    "info": SECONDARY,
    "busy": SLATE,
    "success": FOREST,
    "error": RUST,
}


def relative_luminance(hex_color: str) -> float:
    """Compute WCAG 2.1 relative luminance for a #RRGGBB hex string."""
    values = [int(hex_color[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
    return sum(
        weight * (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)
        for v, weight in zip(values, (0.2126, 0.7152, 0.0722))
    )


def contrast_ratio(a: str, b: str) -> float:
    """Compute WCAG 2.1 contrast ratio between two #RRGGBB hex colors."""
    lo, hi = sorted((relative_luminance(a), relative_luminance(b)))
    return (hi + 0.05) / (lo + 0.05)
