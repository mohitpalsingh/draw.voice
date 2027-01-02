# draw.voice Frontend Phase 1 & 1b Evidence — 2 January 2027

**Decision Status:** **Option A ACCEPTED** (ManimGL + pyglet + AppKit, 0 new wheels) · Architecture spec: [frontend-rearchitecture-2027-01-02.md](frontend-rearchitecture-2027-01-02.md) · Machine-readable summary: [frontend-phase1-2027-01-02.json](frontend-phase1-2027-01-02.json)

## 1. Summary of Changes (Phase 1 + Phase 1b)

Zero new dependencies added (`requirements-renderer-macos-arm64.lock` and `requirements-worker-macos-arm64.lock` untouched). Board authority (`board.py`, `controller.py`, `geometry.py`, `orthogonal_routes.py`, `reflow.py`) and all 22 M6-pinned test/harness files untouched.

| File | Kind | Purpose |
| --- | --- | --- |
| `drawvoice/ui_tokens.py` | New | Immutable design-token layer: earthy parchment/vellum palette, Claude-editorial typography scale (`Charter` / `Avenir Next` / `Menlo`), 4px spacing scale, radii, elevation shadow, motion/tooltip/toast timings (`TOOLTIP_DELAY=0.35s`, `TOAST_DURATION=3.0s`), `TOOLTIP_FILL`/`TOOLTIP_INK`, WCAG contrast helper, `BUTTON_VARIANTS` state matrix, `STATUS_TONES`. |
| `drawvoice/ui_theme.py` | Refactored | Backward-compatible facade re-exporting all tokens from `ui_tokens.py` + deterministic Pango font resolution (`choose_font`, `face`). |
| `drawvoice/ui_state.py` | New | Pure headless UI state machine: pointer hover + `0.35s` tooltip dwell, tactile press, `Tab`/`Shift+Tab` focus traversal (`approve` excluded), cursor resolution (`default`/`pointer`/`text`/`grab`/`grabbing`), auto-dismissing floating confirmation toast (`3.0s`), `CONTROL_TOOLTIPS`, `SHORTCUTS_TEXT`, status tone classification, live `zoom_percent()`. |
| `drawvoice/ui_chrome.py` | New | Backend-agnostic HUD component & layout engine (`ChromePrimitives`): flush non-overlapping masks (`stroke_opacity=0`), recessed toolbar island trays, elevated shadow-flattening buttons with status dots & Slate WCAG focus rings, Charter wordmark + terracotta period, `Gemma · ready` status pill, tactile command bar with caret, Forest-striped proposal card, elevated reflow review sheet (exact 2-primitive `native_matrix` contract preserved), dark charcoal hover/focus tooltip pill with shortcut chip, non-blocking floating confirmation toast, crisp `Avenir Next` medium zoom/shortcut telemetry (`100% · ⌘0 Fit · ⌘± Zoom · ⌘S Save · ⌘/ Keys`), and deterministic empty canvas state. |
| `drawvoice/render.py` | Updated | Upgraded `selection_group(..., hovered=None, dragging=False)`: soft Slate hover halo on unselected nodes/edges; Excalidraw bounding frame + 4 warm-vellum corner handles on selected nodes; Forest drag accent; endpoint dots on selected edges. |
| `drawvoice/app.py` | Updated | Delegated `Canvas.refresh_strip()` to `ui_chrome.build_chrome()`; wired `on_mouse_motion` hover/dwell + pyglet `NSCursor` (fenced during `approval_press`/`approval_swap`), keyboard `Tab` focus + `Space`/`Enter` non-approve activation, `⌘G` Grid toggle, `⌘1` 100% zoom reset, `⌘/` read-only Keyboard Shortcuts sheet (`show_shortcuts()`), 1.08× scroll zoom, non-blocking confirmation toasts on Save/Export/Open/Copy/Grid/Present, and structured About modal copy. |
| `tests/test_m5_editorial_theme.py` | Evolved | Deliberately updated font fallback expectations (`Charter` / `Avenir Next` / `Menlo`); expanded WCAG ≥4.5:1 text & ≥3.0:1 boundary assertions across all 7 button variants × 4 states and all chrome surfaces while keeping core diagram palette exact. |
| `tests/test_m5_chrome_spacing.py` | Evolved | Exercises `ui_chrome` + `Canvas.refresh_strip` delegation; verifies Charter bold wordmark + terracotta period, warm vellum controls, exact hit targets, rail alignment, and zero retired controls. |
| `tests/test_m6_frontend_ui.py` | New | 13 headless tests covering token monotonicity, `UIState` hover/press/focus/cursor transitions, `approve` keyboard refusal, tooltip dwell/focus/clamping, floating toast auto-expiry & proposal suppression, `show_shortcuts()` modal guard & coverage, layout non-overlap & minimum tap-target sizes at 800×450 & 1280×720 across 7 states, and mask corner geometry. |
| `tests/test_m6_ui_visual_regression.py` | New | Opt-in offscreen GL visual regression harness (`DRAWVOICE_TEST_UI_GL=1`) rendering 7 named UI states at 800×450 and 1280×720 (14 PNGs + `manifest.json`) under gitignored `.local/ui-visual-regression/`. |

## 2. Before vs After Metrics

| Metric | M6 Pre-Frontend (`e0a1c9eb…`) | Phase 1 (`d5aa3c3d…`) | Phase 1b Final (`c2290707…`) |
| --- | --- | --- | --- |
| Default unittest suite (`discover -s tests`) | 403 ran / 397 passed / 6 skips | 413 ran / 406 passed / 7 skips | **416 ran / 409 passed / 7 skips** |
| Offscreen GL grid suite (`DRAWVOICE_TEST_GRID_GL=1`) | 6/6 OK | 6/6 OK | **6/6 OK** |
| Offscreen GL UI visual regression (`DRAWVOICE_TEST_UI_GL=1`) | None | 12 frames (6 states × 2) | **14 frames (7 states × 2)** |
| Minimum WCAG text contrast across chrome | 4.50:1 floor (8 pairs) | 4.65:1 floor (64 pairs) | **4.65:1 floor (tooltip 15.24:1)** |
| Minimum WCAG border / focus contrast | ≥3.00:1 (1 pair) | 3.27:1 border / 6.24:1 focus | **3.27:1 border / 6.24:1 focus** |
| Source files in `_source` fingerprint | 39 files | 42 files | **42 files** |

## 3. Offscreen GL Render Timings (`DRAWVOICE_TEST_UI_GL=1`, Phase 1b Final)

Measured via `tests.test_m6_ui_visual_regression` (`Camera` offscreen; cold glyph cache on first 800×450 frame, warm cache on 1280×720 frames):

| State | 800×450 build / paint (ms) | 1280×720 build / paint (ms) | Active Controls |
| --- | --- | --- | --- |
| `empty_idle` | 482.96 (cold) / 50.32 | 31.28 / 31.50 | 8 |
| `populated_selected_hover` *(+ Fit tooltip)* | 93.61 / 23.24 | 31.13 / 21.25 | 8 |
| `typing_draft_focus` *(125% zoom + Describe tooltip)* | 119.58 / 19.93 | 29.20 / 19.47 | 8 |
| `mic_listening` | 102.23 / 20.68 | 26.65 / 18.93 | 8 |
| `proposal_review` | 127.10 / 22.31 | 30.15 / 19.95 | 9 (`+approve`) |
| `toast_confirmation` *(floating SVG export toast)* | 146.46 / 21.18 | 29.55 / 19.15 | 8 |
| `presenting_mode` | 48.94 / 12.59 | 13.71 / 11.72 | 5 |

## 4. Source Fingerprint Progression & Freeze Readiness

- **Pre-frontend baseline:** `e0a1c9ebc553882d62c4fd3a40ff00f29c97d184582c358099d5aac5321cbf46` (39 files)
- **Phase 1 checkpoint:** `d5aa3c3dafd648a14339abc68d950e80633852a17886963c33832fe10bedbc78` (42 files)
- **Phase 1b final (product source frozen):** `c229070749c04d7619697b6ea11b16dd6952a00fd551714f6f6541a05c37ec20` (42 files)
- All 22 M6-pinned test & harness files remain untouched; only a product-source freeze successor is required.

## 5. Deferred Items (Explicitly Skipped in Phase 1b)

- **Clickable zoom popover (`50%`/`100%`/`Fit`):** Skipped — a button in the `-3.75` strip would fall below our 28px minimum tap-target height at 800×450 and would expand the pinned 8-control `self.buttons` contract; `⌘0` Fit, `⌘1` 100%, and `⌘= / ⌘−` already provide single-keystroke control.
- **Canvas minimap:** Skipped — draws inside `FRAME` (interferes with `_board_pixels` crop invariants) and duplicates the diagram `VGroup` in ManimGL GPU memory.
- **Post-M6 P2 backlog:** ModernGL SDF shader or `skia-python` chrome backend, Warm Charcoal dark theme toggle, fluid multi-aspect window responsiveness.
