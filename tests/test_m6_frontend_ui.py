"""Headless frontend unit tests: tokens, UIState machine, chrome layout at 800x450 & 1280x720, selection."""
import unittest
from types import SimpleNamespace as NS

from drawvoice import ui_chrome, ui_theme as ui
from drawvoice.board import Board
from drawvoice.geometry import FRAME, H, W, build_geometry
from drawvoice.ui_state import (
    CONTROL_TOOLTIPS, SHORTCUTS_TEXT, TAB_ORDER, UIState, classify_status, hit_control, zoom_percent
)
from drawvoice.viewport import Viewport, from_scene


class Shape:
    def __init__(self, *args, **kw):
        self.args, self.kw, self.at, self.children = args, kw, (0.0, 0.0, 0.0), []

    def move_to(self, xyz):
        self.at = tuple(xyz)
        return self

    def add(self, *shapes):
        self.children.extend(shapes)
        return self

    def set_z_index(self, z):
        self.z = z
        return self


class RoundedRectangle(Shape):
    pass


class DotShape(Shape):
    pass


class Text(Shape):
    def __init__(self, text, **kw):
        super().__init__(text, **kw)
        self.text = text
        self.width = len(text) * 0.095
        self.height = kw.get("font_size", 21) / 90.0

    def get_width(self):
        return self.width

    def get_height(self):
        return self.height

    def set_width(self, width):
        self.width = width
        return self


def fake_primitives():
    return ui_chrome.ChromePrimitives(
        group=Shape,
        text=Text,
        rect=Shape,
        rounded_rect=RoundedRectangle,
        line=Shape,
        dot=lambda r, color: DotShape(radius=r, fill_color=color),
        point=tuple,
        face=lambda role: ui.FAMILIES[role][0],
    )


def make_snapshot(**overrides):
    base = dict(
        architecture=False,
        presenting=False,
        grid_enabled=True,
        focused=True,
        capture=False,
        capture_ready=False,
        ptt_held=False,
        ptt_finishing=False,
        draft="",
        partial="",
        last_transcript="",
        input_rejected=False,
        in_review=False,
        status="Ready. Type a command or enable the microphone.",
        phase="ready",
        planner_state="ready",
        worker_notice=None,
        proposal=None,
        panel=None,
        board_empty=True,
        zoom_pct=100,
        ui_state=UIState(),
    )
    base.update(overrides)
    return ui_chrome.ChromeSnapshot(**base)


class TokenScaleTests(unittest.TestCase):
    def test_spacing_and_radii_are_strictly_monotonic(self):
        spacing = (ui.SPACE_1, ui.SPACE_2, ui.SPACE_3, ui.SPACE_4, ui.SPACE_6)
        self.assertEqual(spacing, tuple(sorted(spacing)))
        self.assertEqual(len(set(spacing)), len(spacing))
        radii = (ui.RADIUS_SM, ui.RADIUS_MD, ui.RADIUS_LG, ui.RADIUS_XL)
        self.assertEqual(radii, tuple(sorted(radii)))
        self.assertEqual(len(set(radii)), len(radii))

    def test_type_scale_roles_resolve_to_valid_font_families(self):
        for role_name, spec in ui.TYPE_SCALE.items():
            self.assertIn(spec.family_role, ui.FAMILIES, role_name)
            self.assertGreaterEqual(spec.size, 15, role_name)
            self.assertLessEqual(spec.size, 36, role_name)

    def test_every_status_tone_meets_contrast_on_chrome_paper(self):
        for tone, color in ui.STATUS_TONES.items():
            self.assertGreaterEqual(ui.contrast_ratio(color, ui.CHROME_PAPER), 4.5, (tone, color))


class UIStateMachineTests(unittest.TestCase):
    def test_hover_press_focus_and_cursor_transitions(self):
        state = UIState()
        buttons = {
            "about": ui_chrome.button_bounds(*ui_chrome.TOP_TARGETS["about"][:1], ui_chrome.TOP_Y, ui_chrome.TOP_TARGETS["about"][1]),
            "fit": ui_chrome.button_bounds(ui_chrome.FOOTER_TARGETS["fit"][0], ui_chrome.FOOTER_Y, ui_chrome.FOOTER_TARGETS["fit"][1]),
            "approve": ui_chrome.button_bounds(*ui_chrome.APPROVE_TARGET),
        }
        # Hovering a button sets pointer cursor and hover state.
        ax = ui_chrome.TOP_TARGETS["about"][0]
        self.assertEqual(state.pointer_move(ax, ui_chrome.TOP_Y, buttons=buttons), "pointer")
        self.assertEqual(state.control_state("about"), "hover")
        # Pressing sets pressed state and clears keyboard focus.
        state.focused_control = "fit"
        state.pointer_press("about")
        self.assertEqual(state.control_state("about"), "pressed")
        self.assertIsNone(state.focused_control)
        state.pointer_release()
        self.assertEqual(state.control_state("about"), "hover")
        # Hovering the command field shows text cursor.
        fl, fr, fb, ft = ui_chrome.FIELD_BOUNDS
        self.assertEqual(
            state.pointer_move((fl + fr) / 2, (fb + ft) / 2, buttons=buttons, field_bounds=ui_chrome.FIELD_BOUNDS),
            "text",
        )
        self.assertTrue(state.hovered_field)
        # Hovering a canvas entity shows grab cursor; dragging shows grabbing.
        self.assertEqual(
            state.pointer_move(0.0, 0.0, buttons=buttons, entity="n1", in_drawing=True),
            "grab",
        )
        state.pointer_press(None, gesture_kind="drag")
        self.assertEqual(state.cursor_kind, "grabbing")

    def test_tab_cycle_never_focuses_approve_button(self):
        self.assertNotIn("approve", TAB_ORDER)
        state = UIState()
        buttons = {
            "about": ui_chrome.button_bounds(-1.50, 3.61, 1.04),
            "approve": ui_chrome.button_bounds(*ui_chrome.APPROVE_TARGET),
            "fit": ui_chrome.button_bounds(2.78, -3.25, 1.10),
            "stop": ui_chrome.button_bounds(6.05, -3.25, 1.44),
        }
        visited = []
        for _ in range(5):
            visited.append(state.focus_cycle(buttons))
        self.assertEqual(visited, ["about", "fit", "stop", None, "about"])
        self.assertNotIn("approve", visited)
        # Reverse cycle traverses backward and returns to None cleanly.
        state.clear_focus()
        self.assertEqual(state.focus_cycle(buttons, reverse=True), "stop")
        self.assertEqual(state.focus_cycle(buttons, reverse=True), "fit")

    def test_status_classification_and_zoom_percent(self):
        self.assertEqual(classify_status("Ready.", "ready"), "idle")
        self.assertEqual(classify_status("Saved this diagram locally.", "ready"), "success")
        self.assertEqual(classify_status("Listening for your next command…", "listening"), "busy")
        self.assertEqual(classify_status("File operation failed.", "error"), "error")
        self.assertEqual(classify_status("Selected n1.", "ready"), "info")

        b = Board()
        b.apply({"revision": 0, "ops": [{"op": "add", "id": "n1", "kind": "box", "label": "API"}]})
        d = build_geometry(b)
        v = Viewport()
        self.assertEqual(zoom_percent(v, d), 100)
        zoomed = v.zoom_at(d, 1.25, (640.0, 335.0))
        self.assertEqual(zoom_percent(zoomed, d), 125)
        self.assertEqual(hit_control({"a": (0, 1, 0, 1)}, 0.5, 0.5), "a")
        self.assertIsNone(hit_control({"a": (0, 1, 0, 1), "b": (0, 1, 0, 1)}, 0.5, 0.5))


class ChromeLayoutAndStatesTests(unittest.TestCase):
    def _assert_buttons_clean(self, buttons):
        items = list(buttons.items())
        for i, (name_a, a) in enumerate(items):
            # Inside canonical 1280x720 scene bounds (-7.11..7.11, -4.0..4.0)
            self.assertLess(a[0], a[1], name_a)
            self.assertLess(a[2], a[3], name_a)
            self.assertGreaterEqual(a[0], -7.11, name_a)
            self.assertLessEqual(a[1], 7.11, name_a)
            self.assertGreaterEqual(a[2], -4.0, name_a)
            self.assertLessEqual(a[3], 4.0, name_a)
            # Never overlap FRAME canvas region (26..1254, 80..590) in design pixels
            l_px, t_px = from_scene((a[0], a[3]))
            r_px, b_px = from_scene((a[1], a[2]))
            in_frame = (l_px < FRAME[2] and r_px > FRAME[0] and t_px < FRAME[3] and b_px > FRAME[1])
            self.assertFalse(in_frame, f"{name_a} intrudes into drawing FRAME")
            # Pairwise disjoint
            for name_b, b in items[i + 1:]:
                overlap = (a[0] < b[1] and b[0] < a[1] and a[2] < b[3] and b[2] < a[3])
                self.assertFalse(overlap, f"{name_a} overlaps {name_b}")
            # Minimum tap target size at both 800x450 and 1280x720
            for width, height in ((800, 450), (1280, 720)):
                px_w = (r_px - l_px) * (width / W)
                px_h = (b_px - t_px) * (height / H)
                self.assertGreaterEqual(px_w, 55.0, (name_a, width, height))
                self.assertGreaterEqual(px_h, 28.0, (name_a, width, height))

    def test_all_ui_states_are_disjoint_and_show_expected_affordances(self):
        prim = fake_primitives()
        proposal = NS(rows=("Existing box: API", "Arrow 1: API → DB"), reflow=None)
        scenarios = [
            ("empty_idle", make_snapshot(board_empty=True)),
            ("populated_idle", make_snapshot(board_empty=False, zoom_pct=125)),
            ("typing_draft", make_snapshot(board_empty=False, draft="Add a cache box", focused=True)),
            ("mic_listening", make_snapshot(board_empty=False, capture=True, capture_ready=True)),
            ("proposal_review", make_snapshot(board_empty=False, proposal=proposal)),
            ("presenting", make_snapshot(board_empty=False, presenting=True)),
            ("error_state", make_snapshot(board_empty=False, phase="error", status="Could not parse request.")),
        ]
        for label_name, snap in scenarios:
            with self.subTest(scenario=label_name):
                g, buttons, panel = ui_chrome.build_chrome(snap, prim)
                self.assertIsNone(panel)
                self._assert_buttons_clean(buttons)
                texts = [o.text for o in g.children if isinstance(o, Text)]
                if label_name == "empty_idle":
                    self.assertIn("Speak or type to draw", texts)
                else:
                    self.assertNotIn("Speak or type to draw", texts)
                if label_name == "populated_idle":
                    self.assertTrue(any(t.startswith("125%") for t in texts))
                if label_name == "proposal_review":
                    self.assertIn("approve", buttons)
                    self.assertIn("Proposed only", texts)
                    self.assertIn("Approve", texts)
                if label_name == "presenting":
                    self.assertNotIn("undo", buttons)
                    self.assertNotIn("grid", buttons)
                    self.assertFalse(any("⌘0 Fit" in t for t in texts))

    def test_hover_press_and_focus_ring_paint_distinct_visual_primitives(self):
        prim = fake_primitives()
        idle_snap = make_snapshot(board_empty=False)
        g_idle, _, _ = ui_chrome.build_chrome(idle_snap, prim)

        hover_state = UIState(hovered_control="fit")
        g_hover, _, _ = ui_chrome.build_chrome(make_snapshot(board_empty=False, ui_state=hover_state), prim)
        self.assertNotEqual(ui_chrome.chrome_signature(idle_snap),
                            ui_chrome.chrome_signature(make_snapshot(board_empty=False, ui_state=hover_state)))

        pressed_state = UIState(pressed_control="fit")
        g_pressed, _, _ = ui_chrome.build_chrome(make_snapshot(board_empty=False, ui_state=pressed_state), prim)
        # Pressed flattens drop-shadow (one fewer SHADOW_TINT RoundedRectangle than idle).
        shadows_idle = [o for o in g_idle.children if o.kw.get("fill_color") == ui.SHADOW_TINT]
        shadows_pressed = [o for o in g_pressed.children if o.kw.get("fill_color") == ui.SHADOW_TINT]
        self.assertEqual(len(shadows_pressed), len(shadows_idle) - 1)

        focused_state = UIState(focused_control="fit")
        g_focused, _, _ = ui_chrome.build_chrome(make_snapshot(board_empty=False, ui_state=focused_state), prim)
        focus_rings = [o for o in g_focused.children if o.kw.get("stroke_color") == ui.FOCUS_RING and o.kw.get("stroke_width") == ui.FOCUS_STROKE]
        self.assertEqual(len(focus_rings), 1)
        # Hovering fit changes its fill color to CONTROL_HOVER.
        fit_cx = ui_chrome.FOOTER_TARGETS["fit"][0]
        fit_box = next(
            o for o in g_hover.children
            if isinstance(o, RoundedRectangle)
            and o.kw.get("stroke_width") == ui.CONTROL_STROKE
            and abs(o.at[0] - fit_cx) < 1e-6 and abs(o.at[1] - ui_chrome.FOOTER_Y) < 1e-6
        )
        self.assertEqual(fit_box.kw["fill_color"], ui.CONTROL_HOVER)

    def test_masks_overlap_at_corners_without_intruding_into_frame(self):
        prim = fake_primitives()
        g, _, _ = ui_chrome.build_chrome(make_snapshot(board_empty=False), prim)
        masks = g.children[:4]
        self.assertEqual(len(masks), 4)
        for m in masks:
            self.assertEqual(m.kw["fill_color"], ui.CHROME_PAPER)
            self.assertEqual(m.kw["stroke_width"], 0)
        # Top mask bottom edge aligns with FRAME[1] = 80 design px (scene y = 3.1111).
        top_mask = masks[0]
        top_bottom = top_mask.at[1] - top_mask.kw["height"] / 2
        self.assertAlmostEqual(top_bottom, 4.0 - 80.0 / 90.0, places=6)
        # Bottom mask top edge aligns with FRAME[3] = 590 design px (scene y = -2.5556).
        bot_mask = masks[1]
        bot_top = bot_mask.at[1] + bot_mask.kw["height"] / 2
        self.assertAlmostEqual(bot_top, -4.0 + 130.0 / 90.0, places=6)

    def test_tooltip_dwell_focus_and_non_overlap(self):
        state = UIState()
        buttons = {"fit": ui_chrome.button_bounds(2.78, -3.25, 1.10),
                   "mic": ui_chrome.button_bounds(5.85, 3.61, 2.08)}
        state.pointer_move(2.78, -3.25, buttons=buttons, now=10.0)
        self.assertIsNone(state.tooltip_control(10.10))
        self.assertEqual(state.tooltip_control(10.40), "fit")
        # Pressing suppresses tooltip immediately.
        state.pointer_press("fit")
        self.assertIsNone(state.tooltip_control(10.50))
        state.pointer_release()
        # Keyboard focus shows tooltip immediately without waiting for dwell.
        state.clear_pointer()
        state.focused_control = "mic"
        self.assertEqual(state.tooltip_control(10.0), "mic")

        # Tooltip pill renders dark charcoal surface clamped cleanly inside window bounds.
        prim = fake_primitives()
        g, painted_buttons, _ = ui_chrome.build_chrome(
            make_snapshot(board_empty=False, active_tooltip="mic"),
            prim,
        )
        texts = {o.text: o for o in g.children if isinstance(o, Text)}
        self.assertIn(CONTROL_TOOLTIPS["mic"], texts)
        tip_bg = next(o for o in g.children if o.kw.get("fill_color") == ui.TOOLTIP_FILL and o.kw.get("height") == 0.32)
        self.assertLessEqual(tip_bg.at[0] + tip_bg.kw["width"] / 2, 6.83)
        self.assertGreaterEqual(tip_bg.at[0] - tip_bg.kw["width"] / 2, -6.83)
        self.assertEqual(set(painted_buttons), {"about", "grid", "describe", "present", "mic", "fit", "undo", "stop"})

    def test_floating_toast_auto_expiry_and_proposal_suppression(self):
        state = UIState()
        state.show_toast("Exported the diagram as SVG.", "success", now=5.0, duration=3.0)
        self.assertEqual(state.active_toast(6.0), ("Exported the diagram as SVG.", "success"))
        self.assertIsNone(state.active_toast(8.5))
        self.assertIsNone(state.toast_message)

        prim = fake_primitives()
        g_toast, _, _ = ui_chrome.build_chrome(
            make_snapshot(board_empty=False, active_toast=("Exported the diagram as SVG.", "success")),
            prim,
        )
        self.assertIn("Exported the diagram as SVG.", [o.text for o in g_toast.children if isinstance(o, Text)])
        # Never show toast during proposal review (never competes with Approve).
        proposal = NS(rows=("Existing box: API",), reflow=None)
        g_prop, _, _ = ui_chrome.build_chrome(
            make_snapshot(board_empty=False, proposal=proposal, active_toast=("Exported the diagram as SVG.", "success")),
            prim,
        )
        self.assertNotIn("Exported the diagram as SVG.", [o.text for o in g_prop.children if isinstance(o, Text)])

    def test_shortcuts_sheet_covers_core_keybindings_and_blocks_during_pending_edit(self):
        import ast
        import inspect
        import sys
        import types
        from unittest.mock import patch
        from drawvoice import app

        for token in ("⌘0", "⌘1", "⌘G", "⌘⇧P", "⌃V", "⌘Z", "⌘S", "⌘E", "⌘/"):
            self.assertIn(token, SHORTCUTS_TEXT)
        self.assertGreaterEqual(ui.contrast_ratio(ui.TOOLTIP_INK, ui.TOOLTIP_FILL), 4.5)

        tree = ast.parse(inspect.getsource(app.run_app))
        method = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "show_shortcuts")
        opened = []

        class Alert:
            @classmethod
            def alloc(cls): return cls()
            def init(self): return self
            def setMessageText_(self, v): self.title = v
            def setInformativeText_(self, v): self.info = v
            def addButtonWithTitle_(self, t): self.btn = t
            def runModal(self): opened.append(self); return 1

        appkit = types.ModuleType("AppKit")
        appkit.NSAlert = Alert
        ctl = NS(architecture=True, proposal=None, status="Ready.")
        canvas = NS(busy_for_host=lambda: False, gesture=None, draft="mid-edit",
                    input_rejected=False, endpoint_job=None, capture=False,
                    owned_export_panel=False, stop=lambda _: None)
        env = {"ctl": ctl, "SHORTCUTS_TEXT": SHORTCUTS_TEXT}
        exec(compile(ast.Module(body=[method], type_ignores=[]), "<Shortcuts>", "exec"), env)
        with patch.dict(sys.modules, {"AppKit": appkit}):
            env["show_shortcuts"](canvas)
            self.assertEqual(len(opened), 0)
            canvas.draft = ""
            env["show_shortcuts"](canvas)
            self.assertEqual(len(opened), 1)
            self.assertEqual(opened[0].title, "Keyboard Shortcuts")
            self.assertEqual(opened[0].info, SHORTCUTS_TEXT)
            self.assertFalse(canvas.owned_export_panel)


if __name__ == "__main__":
    unittest.main()
