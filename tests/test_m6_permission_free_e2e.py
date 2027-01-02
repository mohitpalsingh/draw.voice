"""Opt-in permission-free in-process end-to-end test for draw.voice.

Run explicitly in a fresh Python process:
    cd draw.voice && DRAWVOICE_TEST_M6_PERMISSION_FREE_E2E=1 \\
      .venv/bin/python -B -m unittest tests.test_m6_permission_free_e2e -v

Optional outputs:
    DRAWVOICE_M6_PFE2E_REPORT=<path.json>
    DRAWVOICE_M6_PFE2E_FRAMES_DIR=<dir>
    DRAWVOICE_M6_SIZE=1280x720

Skipped unless DRAWVOICE_TEST_M6_PERMISSION_FREE_E2E=1 so the default software
suite remains fast, headless, and unchanged.
"""
from __future__ import annotations

import os
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, patch

try:
    from m6_support.permission_free_e2e import (
        DEFAULT_SIZE, AppKitScriptError, ScriptedAppKit,
        _assert_coretext_uninitialized, _guard_coretext_until_window,
        run_permission_free_e2e,
    )
except ModuleNotFoundError:
    from tests.m6_support.permission_free_e2e import (
        DEFAULT_SIZE, AppKitScriptError, ScriptedAppKit,
        _assert_coretext_uninitialized, _guard_coretext_until_window,
        run_permission_free_e2e,
    )

EXPECTED_STEPS = [
    "startup_window_bound",
    "open_fixture_a",
    "save_cancel",
    "save_ok",
    "export_cancel",
    "export_svg_ok",
    "painted_controls_grid_and_present",
    "controls_modals_and_injected_voice",
    "real_drag_edit_unsaved",
    "open_unsaved_alert_cancel",
    "open_panel_cancel",
    "open_unsaved_alert_replace",
    "open_invalid_file_rejected",
    "drag_undo_redo_fit_roundtrip",
    "close_unsaved_cancel",
    "close_unsaved_save_and_exit",
]


class PermissionFreeHarnessOfflineTest(unittest.TestCase):
    """Headless regression tests for harness seams; these never create a window."""

    def test_coretext_preflight_rejects_warmed_cache(self):
        from drawvoice import metrics

        warmed = Mock(cache_info=Mock(return_value=types.SimpleNamespace(currsize=1)))
        with patch.object(metrics, "_measure", warmed):
            with self.assertRaisesRegex(RuntimeError, "before Cocoa NSWindow"):
                _assert_coretext_uninitialized("offline-test")

    def test_coretext_wrappers_fail_closed_then_release_once(self):
        from drawvoice import metrics

        fake_core = Mock(return_value="synthetic")
        fake_measure = Mock(return_value=(12.5, 1.25))
        fake_core.cache_info = Mock(return_value=types.SimpleNamespace(currsize=0))
        fake_measure.cache_info = fake_core.cache_info
        with patch.object(metrics, "_core_text", fake_core), patch.object(metrics, "_measure", fake_measure):
            with _guard_coretext_until_window() as (release, state):
                for call in (lambda: metrics._core_text(), lambda: metrics.advance("ram", 18)):
                    with self.assertRaisesRegex(RuntimeError, "before native NSWindow"):
                        call()
                with self.assertRaisesRegex(RuntimeError, "before native NSWindow"):
                    metrics.ink_baseline("ram", 18)
                fake_measure.assert_not_called()
                release()
                release()
                self.assertEqual(metrics.advance("ram", 18), 12.5)
                self.assertEqual(metrics.ink_baseline("ram", 18), 1.25)
                self.assertEqual(state, {"ready": True, "release_count": 1})

    def test_deferred_appkit_action_survives_until_consumed(self):
        real = types.ModuleType("AppKit")
        appkit = ScriptedAppKit()
        appkit.queue_open("/tmp/diagram.json", ok=True)
        with patch.dict(sys.modules, {"AppKit": real}):
            with appkit.activate(frame_sequence=10) as requests:
                self.assertEqual(requests, [])
            proxy = sys.modules["AppKit"]
            self.assertIsNot(proxy, real)
            appkit.settle(10)  # Action's originating frame may finish without consuming.
            panel = proxy.NSOpenPanel.openPanel()
            panel.setAllowsMultipleSelection_(False)
            panel.setCanChooseDirectories_(False)
            panel.setAllowedFileTypes_(["json"])
            self.assertEqual(panel.runModal(), 1)
            self.assertEqual(panel.URL().path(), "/tmp/diagram.json")
            appkit.settle(11)
            self.assertIs(sys.modules["AppKit"], real)
            self.assertEqual(requests[0]["class"], "NSOpenPanel")
            self.assertEqual(requests[0]["allowed_file_types"], ["json"])

    def test_unconsumed_deferred_action_fails_closed_after_next_frame(self):
        real = types.ModuleType("AppKit")
        appkit = ScriptedAppKit()
        appkit.queue_open("/tmp/diagram.json", ok=True)
        with patch.dict(sys.modules, {"AppKit": real}):
            with appkit.activate(frame_sequence=20):
                pass
            with self.assertRaisesRegex(AppKitScriptError, "after next owned frame"):
                appkit.settle(21)
            self.assertIs(sys.modules["AppKit"], real)


@unittest.skipUnless(
    os.environ.get("DRAWVOICE_TEST_M6_PERMISSION_FREE_E2E") == "1",
    "opt-in permission-free in-process E2E; requires local display, zero TCC permissions",
)
class PermissionFreeE2ETest(unittest.TestCase):
    def test_in_process_app_file_flows_controls_and_os_window_binding(self):
        size = os.environ.get("DRAWVOICE_M6_SIZE", DEFAULT_SIZE)
        frames_env = os.environ.get("DRAWVOICE_M6_PFE2E_FRAMES_DIR")
        report_env = os.environ.get("DRAWVOICE_M6_PFE2E_REPORT")
        frames_dir = Path(frames_env) if frames_env else None
        report_path = Path(report_env) if report_env else None

        report = run_permission_free_e2e(
            size=size,
            frames_dir=frames_dir,
            report_path=report_path,
        )

        self.assertIsNone(report["failure"], report["failure"])
        self.assertTrue(report["passed"], report)
        self.assertTrue(report["hooked_stock_scene"])
        self.assertTrue(report["coretext_order_guard"]["ready"])
        self.assertEqual(report["coretext_order_guard"]["release_count"], 1)
        self.assertTrue(report["manim_private_cache_verified"])
        self.assertTrue(report["model_free"])
        self.assertEqual(report["worker_spawn_attempts"], 0)
        self.assertFalse(report["audio_device_opened"])
        self.assertEqual(report["permissions_required"], [])

        startup_win = report["os_window_evidence"]["startup"]
        final_win = report["os_window_evidence"]["final"]
        self.assertIsNotNone(startup_win)
        self.assertIsNotNone(final_win)
        self.assertTrue(startup_win["matches_process_pid"])
        self.assertTrue(startup_win["matches_nswindow_number"])
        self.assertTrue(startup_win["on_screen"])
        self.assertEqual(startup_win["window_number"], final_win["window_number"])

        actual_steps = [s["step"] for s in report["steps"]]
        self.assertEqual(actual_steps, EXPECTED_STEPS)
        self.assertEqual(report["steps_passed"], len(EXPECTED_STEPS))
        self.assertEqual(report["steps_total"], len(EXPECTED_STEPS))

        # Verify every captured front-buffer frame hash is well-formed and distinct states differ.
        self.assertEqual(len(report["frames"]), 8)
        by_name = {f["name"]: f for f in report["frames"]}
        for frame_rec in report["frames"]:
            self.assertEqual(len(frame_rec["sha256"]), 64)
            self.assertGreater(frame_rec["size"][0], 0)
            self.assertGreater(frame_rec["size"][1], 0)
        self.assertNotEqual(by_name["01-startup-empty"]["sha256"], by_name["02-open-fixture-a"]["sha256"])
        self.assertNotEqual(by_name["02-open-fixture-a"]["sha256"], by_name["05-presenting-mode"]["sha256"])
        self.assertNotEqual(by_name["02-open-fixture-a"]["sha256"], by_name["07-opened-fixture-b"]["sha256"])

        # Verify every scripted AppKit modal request was recorded.
        self.assertGreaterEqual(report["appkit_requests_count"], 14)
        classes = [r["class"] for r in report["appkit_requests"]]
        self.assertIn("NSSavePanel", classes)
        self.assertIn("NSOpenPanel", classes)
        self.assertIn("NSAlert", classes)


if __name__ == "__main__":
    unittest.main()
