"""Native diagram and chrome paint tokens."""
from functools import lru_cache

PAPER = "#F8F6F0"
INK = "#20241F"
RUST = "#A13D2D"
SLATE = "#315C82"
FOREST = "#246047"
CHROME_PAPER = "#F4F1E9"
CHROME_INK = "#24212D"
SECONDARY = "#69645E"
PERIOD = "#7051DB"
CONTROL_FILL = "#FFFFFF"
PRIMARY_FILL = "#211E2B"
MIC_WASH = "#E5EDE4"
FIELD_WASH = "#F2EDF9"
RULE = "#D4D0C5"
CONTROL_RULE = "#84877B"

# Only native chrome paint uses these scene units. Do not reuse them to infer
# graph bounds, pointer targets or saved positions. One unit = 90 design px.
CHROME_TEXT_LEFT = -6.70
CONTROL_LABEL_PAD = .08     # per side; keeps the approved label fit
FIELD_WIDTH = 6.68
FIELD_TEXT_PAD = .14        # per side; the editable field has its own inset
CONTROL_RADIUS = .10        # 9 design px

# Manim stroke widths, not scene units or physical pixel promises. Boundaries
# distinguish incidental separation, clickable actions and an active field.
DIVIDER_STROKE = 1.15
CONTROL_STROKE = 1.35
FIELD_STROKE = 1.50

# Keep every explicitly requested diagram color distinct, even with this quieter palette.
OUTLINES = {"white": INK, "blue": SLATE, "green": FOREST, "red": RUST,
            "gold": "#775719", "teal": "#2C6769", "gray": "#535B56"}
FILLS = {"white": PAPER, "blue": "#E7EDF0", "green": "#E5EDE4", "red": "#F3E5DF",
         "gold": "#F1E9D2", "teal": "#DDECE9", "gray": "#E8E8E2"}

FAMILIES = {"headline": ("Helvetica Neue", "Arial", "Liberation Sans", "sans-serif"),
            "body": ("Arial", "Helvetica Neue", "Liberation Sans", "sans-serif"),
            "meta": ("Menlo", "Monaco", "DejaVu Sans Mono", "monospace")}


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
