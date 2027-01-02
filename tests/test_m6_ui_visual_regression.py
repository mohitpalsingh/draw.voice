"""Opt-in offscreen GL visual regression harness for draw.voice chrome & canvas states.

Run explicitly:
    cd draw.voice && DRAWVOICE_TEST_UI_GL=1 .venv/bin/python -B -m unittest tests.test_m6_ui_visual_regression

Renders named UI states at both 800x450 and 1280x720 via ManimGL's offscreen
Camera (no desktop window, no Gemma worker, no microphone) to PNGs + a JSON
manifest under the gitignored ``draw.voice/.local/ui-visual-regression/``
directory so subsequent passes can diff golden frames deterministically.
"""
from __future__ import annotations

import contextlib
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from drawvoice import ui_chrome, ui_theme as ui
from drawvoice.board import Board
from drawvoice.geometry import FRAME, H, W, build_geometry
from drawvoice.grid import project_grid
from drawvoice.ui_state import UIState
from drawvoice.viewport import Viewport

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / ".local" / "ui-visual-regression"
SIZES = ((800, 450), (1280, 720))


def _sample_board() -> Board:
    b = Board()
    b.apply({
        "revision": 0,
        "ops": [
            {"op": "add", "id": "api", "kind": "box", "label": "API Gateway"},
            {"op": "add", "id": "workers", "kind": "box", "label": "Workers", "instances": 3,
             "anchor": "api", "direction": "right"},
            {"op": "add", "id": "cache", "kind": "circle", "label": "Redis Cache",
             "anchor": "workers", "direction": "down"},
            {"op": "connect", "id": "e1", "from": "api", "to": "workers", "label": "Queue"},
            {"op": "connect", "id": "e2", "from": "workers", "to": "cache", "label": "Read"},
        ],
    })
    return b


def _states(empty_board: Board, populated_board: Board):
    proposal = NS(
        rows=("Existing box: API Gateway", "Existing box: Workers", "Arrow 1: API Gateway → Redis Cache"),
        reflow=None,
    )
    pop_layout = build_geometry(populated_board)
    zoomed_view = Viewport().zoom_at(pop_layout, 1.25, (640.0, 335.0))
    return [
        (
            "empty_idle",
            empty_board,
            Viewport(),
            None,
            None,
            ui_chrome.ChromeSnapshot(
                architecture=False, presenting=False, grid_enabled=True, focused=True,
                capture=False, capture_ready=False, ptt_held=False, ptt_finishing=False,
                draft="", partial="", last_transcript="", input_rejected=False, in_review=False,
                status="Ready. Type a command or enable the microphone.", phase="ready",
                planner_state="ready", worker_notice=None, proposal=None, panel=None,
                board_empty=True, zoom_pct=100, ui_state=UIState(),
            ),
        ),
        (
            "populated_selected_hover",
            populated_board,
            Viewport(),
            "workers",
            "api",
            ui_chrome.ChromeSnapshot(
                architecture=False, presenting=False, grid_enabled=True, focused=True,
                capture=False, capture_ready=False, ptt_held=False, ptt_finishing=False,
                draft="", partial="", last_transcript="", input_rejected=False, in_review=False,
                status="Applied complete drawing command.", phase="ready",
                planner_state="ready", worker_notice=None, proposal=None, panel=None,
                board_empty=False, zoom_pct=100, ui_state=UIState(hovered_control="fit"),
                active_tooltip="fit",
            ),
        ),
        (
            "typing_draft_focus",
            populated_board,
            zoomed_view,
            None,
            None,
            ui_chrome.ChromeSnapshot(
                architecture=False, presenting=False, grid_enabled=True, focused=True,
                capture=False, capture_ready=False, ptt_held=False, ptt_finishing=False,
                draft="Add a Postgres box below API Gateway", partial="", last_transcript="",
                input_rejected=False, in_review=False,
                status="Ready.", phase="ready",
                planner_state="ready", worker_notice=None, proposal=None, panel=None,
                board_empty=False, zoom_pct=125, ui_state=UIState(focused_control="describe"),
                active_tooltip="describe",
            ),
        ),
        (
            "mic_listening",
            populated_board,
            Viewport(),
            None,
            None,
            ui_chrome.ChromeSnapshot(
                architecture=False, presenting=False, grid_enabled=True, focused=True,
                capture=True, capture_ready=True, ptt_held=False, ptt_finishing=False,
                draft="", partial="", last_transcript="", input_rejected=False, in_review=False,
                status="Listening locally. Speak one command.", phase="listening",
                planner_state="ready", worker_notice=None, proposal=None, panel=None,
                board_empty=False, zoom_pct=100, ui_state=UIState(),
            ),
        ),
        (
            "proposal_review",
            populated_board,
            Viewport(),
            None,
            None,
            ui_chrome.ChromeSnapshot(
                architecture=False, presenting=False, grid_enabled=True, focused=True,
                capture=False, capture_ready=False, ptt_held=False, ptt_finishing=False,
                draft="", partial="", last_transcript="", input_rejected=False, in_review=False,
                status="Review proposal and click Approve.", phase="ready",
                planner_state="ready", worker_notice=None, proposal=proposal, panel=None,
                board_empty=False, zoom_pct=100, ui_state=UIState(hovered_control="approve"),
            ),
        ),
        (
            "toast_confirmation",
            populated_board,
            Viewport(),
            None,
            None,
            ui_chrome.ChromeSnapshot(
                architecture=False, presenting=False, grid_enabled=True, focused=True,
                capture=False, capture_ready=False, ptt_held=False, ptt_finishing=False,
                draft="", partial="", last_transcript="", input_rejected=False, in_review=False,
                status="Exported the diagram as SVG.", phase="ready",
                planner_state="ready", worker_notice=None, proposal=None, panel=None,
                board_empty=False, zoom_pct=100, ui_state=UIState(),
                active_toast=("Exported the diagram as SVG.", "success"),
            ),
        ),
        (
            "presenting_mode",
            populated_board,
            Viewport(),
            None,
            None,
            ui_chrome.ChromeSnapshot(
                architecture=False, presenting=True, grid_enabled=True, focused=True,
                capture=False, capture_ready=False, ptt_held=False, ptt_finishing=False,
                draft="", partial="", last_transcript="", input_rejected=False, in_review=False,
                status="Presentation view.", phase="ready",
                planner_state="ready", worker_notice=None, proposal=None, panel=None,
                board_empty=False, zoom_pct=100, ui_state=UIState(),
            ),
        ),
    ]


@unittest.skipUnless(
    os.environ.get("DRAWVOICE_TEST_UI_GL") == "1",
    "opt-in offscreen GL UI visual regression; no window or model",
)
class OffscreenUIVisualRegression(unittest.TestCase):
    def test_render_named_ui_states_and_write_manifest(self):
        import numpy as np

        with patch.object(sys, "argv", ["manimgl"]):
            from manimlib import Camera
            from manimlib.config import manim_config

        from drawvoice.grid import _cloud, _points
        from drawvoice.render import apply_view, scene_group, selection_group

        OUT_DIR.mkdir(parents=True, exist_ok=True)
        empty_board, populated_board = Board(), _sample_board()
        prim = ui_chrome.manim_primitives()
        manifest = {
            "schema": "drawvoice.ui-visual-regression/v1",
            "sizes": [f"{w}x{h}" for w, h in SIZES],
            "frames": [],
        }

        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(tempfile, "tempdir", tmp))
            stack.enter_context(patch.dict(manim_config.directories, {"cache": tmp, "temporary_storage": tmp}))

            for w, h in SIZES:
                cam = Camera(resolution=(w, h), background_color=ui.CHROME_PAPER)
                for name, board, view, selected, hovered, snap in _states(empty_board, populated_board):
                    layout = build_geometry(board)
                    t0 = time.perf_counter_ns()
                    chrome_group, buttons, _ = ui_chrome.build_chrome(snap, prim)
                    build_ms = (time.perf_counter_ns() - t0) / 1e6

                    layers = []
                    if snap.grid_enabled and not snap.presenting:
                        xs, ys, radius = project_grid(view.transform(layout), (w, h))
                        if xs and ys:
                            layers.append(_cloud(_points(xs, ys), radius / 90.0))
                    if board.nodes:
                        layers.append(apply_view(scene_group(board, layout=layout), layout, view))
                    if selected or hovered:
                        layers.append(selection_group(layout, view, selected=selected, hovered=hovered))
                    layers.append(chrome_group)

                    t1 = time.perf_counter_ns()
                    cam.capture(*layers)
                    cam.ctx.finish()
                    paint_ms = (time.perf_counter_ns() - t1) / 1e6

                    img = cam.get_image().convert("RGB")
                    arr = np.asarray(img)
                    self.assertEqual(img.size, (w, h))

                    # Verify non-empty ink in top bar, footer bar, and canvas where expected.
                    top_band = arr[: int(80 * h / H), :, :]
                    bot_band = arr[int(590 * h / H):, :, :]
                    self.assertGreater(int((top_band.max(axis=2) < 160).sum()), 200, (name, w, h))
                    self.assertGreater(int((bot_band.max(axis=2) < 160).sum()), 120, (name, w, h))
                    if board.nodes or name == "empty_idle":
                        canvas_band = arr[
                            int(FRAME[1] * h / H): int(FRAME[3] * h / H),
                            int(FRAME[0] * w / W): int(FRAME[2] * w / W),
                            :,
                        ]
                        self.assertGreater(int((canvas_band.max(axis=2) < 180).sum()), 80, (name, w, h))

                    filename = f"{name}-{w}x{h}.png"
                    out_path = OUT_DIR / filename
                    img.save(out_path)
                    digest = sha256(out_path.read_bytes()).hexdigest()
                    manifest["frames"].append({
                        "state": name,
                        "size": f"{w}x{h}",
                        "file": filename,
                        "sha256": digest,
                        "buttons": sorted(buttons.keys()),
                        "build_ms": round(build_ms, 2),
                        "paint_ms": round(paint_ms, 2),
                    })

        manifest_path = OUT_DIR / "manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
        self.assertEqual(len(manifest["frames"]), len(SIZES) * 7)
        self.assertTrue(manifest_path.exists())


if __name__ == "__main__":
    unittest.main()
