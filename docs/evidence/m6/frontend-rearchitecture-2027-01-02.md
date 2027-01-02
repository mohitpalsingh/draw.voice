# draw.voice Frontend Architecture & Design Specification — 2 January 2027

**Status:** **ACCEPTED — M6 Baseline (Option A)** · Companion Phase 1/1b evidence: [frontend-phase1-2027-01-02.md](frontend-phase1-2027-01-02.md) · [frontend-phase1-2027-01-02.json](frontend-phase1-2027-01-02.json)

**Owner Decisions (2 January 2027):**
- **Q1 (Dependencies) — DECIDED: Option A.** Stay on ManimGL + pyglet + AppKit (zero new wheels, no lockfile re-lock, no offline-bundle churn). Phase 1 accepted as the M6 frontend baseline, with bounded zero-dep Phase 1b polish.
- **Q2 (Scope) — DECIDED: Polish only.** Keep voice-first authority (`command → proposal → explicit human Approve`), deterministic host geometry, and existing direct-manipulation affordances (endpoint drag, undo/redo, save/open/export, fit, zoom, grid, present, proposal/reflow sheets). No freehand pen, drag-to-create, inline text editing, or Excalidraw import/export. `docs/EXCALIDRAW-COMPARISON.md` stays unchanged.
- **Q3 (Typography) — DECIDED: System fonts only.** Use verified Pango-installed macOS faces (`Charter` / `Avenir Next` / `Menlo`); no bundled font files and no webfont dependency.

---

## 1. Toolkit Decision Record (Q1 — DECIDED: Option A)

### Selected Architecture: Option A — Modular 5-Layer Frontend on ManimGL + pyglet + AppKit
- **Packages added:** None (0 new wheels; existing 74-wheel offline bundle, `requirements-renderer-macos-arm64.lock`, and `M6-PROVENANCE.md` stay intact).
- **Why Option A won for M6:** Because Q2 is polish-only (~8 toolbar controls, command input card, status line, proposal/reflow sheets, native macOS dialogs — no inspector sidebars or rich-text editors), Option A delivers the warm earthy editorial upgrade while preserving single-FBO `observe_frame()` foreground swap receipts, `read_front_frame()` optical evidence, `Camera` offscreen GL testing, and exact ManimGL ↔ SVG export parity.
- **Future zero-dep option (post-M6):** Replace Pango→SVG chrome rebuilds (~13–36 ms warm on discrete state transitions; cached on idle frames) with a ModernGL SDF rounded-rect shader + Pillow/CoreText glyph atlas using already-locked `moderngl` + `pillow`.

### Considered and Rejected for M6 (Revisit Post-M6 Only)
All alternatives below were audited against Python 3.13 / macOS arm64 PyPI metadata and rejected for M6 to avoid bundle re-assembly and FBO/event-loop risk:
- **`skia-python==144.1` (BSD-3-Clause, 12.14 MiB `cp313-macosx_11_0_arm64` wheel):** Strongest post-M6 candidate if sub-millisecond hover repaints and Gaussian elevation shadows are later desired; renders chrome to an RGBA texture composited onto the same ModernGL FBO (preserves `observe_frame()` and `Camera` tests; ~4–6 days + bundle re-lock).
- **`pywebview==6.2.1` + `pyobjc-framework-WebKit==13.1` (BSD-3-Clause + MIT, ~0.55 MiB + macOS PyObjC deps):** Rejected — WKWebView over `NSOpenGLView` breaks single-FBO `observe_frame()` / `approval_paint` verification, and rewriting the diagram canvas risks SVG parity (2–3 weeks, high risk).
- **`imgui-bundle==1.93.101` / `dearpygui==2.3.1` (MIT, 11.10 / 1.91 MiB):** Rejected — `dearpygui` owns its own window loop (incompatible with pyglet); ImGui's tool aesthetic requires heavy custom skinning to match editorial paper.
- **`PySide6-Essentials==6.12.1` (LGPL-3.0 / GPL / Commercial, 110.82 MiB universal2):** Rejected — non-permissive LGPLv3 license, +110 MiB bundle bloat, and `NSRunLoop` conflict with pyglet/ManimGL.

---

## 2. Before vs After Frontend Architecture

### Before (M5/M6 baseline)
```
drawvoice/app.py (1,219 LOC monolith)
├── Canvas.on_mouse_motion()  ──► pass (no hover, no cursor feedback)
├── Canvas.on_key_press()     ──► shortcuts only (no Tab focus traversal)
├── Canvas.refresh_strip()    ──► 180 lines inline: raw RoundedRectangle/Rectangle/Text/Line
│                                 reading flat constants from ui_theme.py; no trays,
│                                 no command field surface, no proposal card, no zoom %
└── render.selection_group()  ──► 4 raw L-brackets; no hover halo, no drag state cue
```

### After (Option A — 5-Layer Modular Frontend)
```
┌─────────────────────────────────────────────────────────────────────────┐
│ 1. Token Layer — drawvoice/ui_tokens.py (+ ui_theme.py facade)          │
│    Palette · Semantic surfaces · WCAG contrast helper · Typography      │
│    scale (Charter/Avenir Next/Menlo) · Spacing · Radii · Variants       │
└───────────────────────────────┬─────────────────────────────────────────┘
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ 2. Interaction & State Layer — drawvoice/ui_state.py (pure, headless)   │
│    UIState: hover + tooltip dwell / press / Tab focus (approve excluded)│
│    cursor kind · auto-dismissing toast · status tones · zoom_percent()  │
└───────────────────────────────┬─────────────────────────────────────────┘
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ 3. Component & Layout Engine — drawvoice/ui_chrome.py (backend-agnostic)│
│    ChromePrimitives adapter · Flush masks · Toolbar island trays ·      │
│    Elevated buttons w/ status dots & focus rings · Hover/focus tooltips │
│    Command field + caret · Floating toast · Proposal & reflow cards     │
└───────────────────────────────┬─────────────────────────────────────────┘
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ 4. Canvas Affordance Layer — drawvoice/render.py + grid.py + reveal.py  │
│    Excalidraw bounding box + warm vellum corner handles · Soft Slate    │
│    hover halo · Dragging destination feedback · DotGrid · Reveal ticks  │
└───────────────────────────────┬─────────────────────────────────────────┘
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ 5. Native Window & Paint Backend — drawvoice/app.py                     │
│    ManimGL/ModernGL single-FBO canvas · pyglet pointer/key/NSCursor ·   │
│    AppKit NSSavePanel / NSOpenPanel / NSAlert (About, Shortcuts, Close) │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Design-Token Specification

### 3.1 Color Palette (Earthy Paper + Claude Editorial Accents)
Core diagram palette (`PAPER`, `INK`, `RUST`, `SLATE`, `FOREST`, and all 7 semantic `OUTLINES`/`FILLS`) is preserved verbatim. Chrome surfaces move from stark `#FFFFFF` + purple `#7051DB` to a warm parchment → vellum → sand hierarchy with terracotta accents.

| Token | Hex | Role | Verified WCAG 2.1 Contrast |
| --- | --- | --- | --- |
| `PAPER` / `CHROME_PAPER` | `#F8F6F0` / `#F4F1E9` | Diagram canvas / chrome strip parchment | Backdrop |
| `SURFACE_SUBTLE` | `#ECE7DC` | Recessed toolbar island trays & status pill | `CHROME_INK` 12.80:1, `SECONDARY` 5.04:1 |
| `SURFACE_CARD` | `#FAF8F3` | Reflow preview sheet / floating toast card | `CHROME_INK` 14.87:1, `RUST` 6.14:1 |
| `CONTROL_FILL` | `#FCFBF7` | Warm vellum control surface (idle) | `CHROME_INK` 15.24:1, `RUST` 6.30:1 |
| `CONTROL_HOVER` / `CONTROL_PRESSED` | `#F2EDE2` / `#E7E0D2` | Warm sand hover / tactile press | `CHROME_INK` 13.52:1 / 12.02:1 |
| `SHADOW_TINT` | `#DDD6C8` | 2.3px warm drop-shadow offset (flattens on press) | Decorative elevation |
| `FIELD_FILL` / `FIELD_WASH` | `#FDFCF9` / `#F3EFE6` | Command input bar (idle / listening & review) | `CHROME_INK` 15.38:1 / 13.75:1 |
| `PROPOSAL_WASH` | `#F2EFE6` | Proposal review card fill (+ `FOREST` left stripe) | `CHROME_INK` 13.73:1, `FOREST` 6.43:1 |
| `PRIMARY_FILL` / `PRIMARY_HOVER` / `PRIMARY_PRESSED` | `#24212D` / `#353142` / `#18161E` | Deep charcoal primary CTA & tooltip surface | `CONTROL_FILL` 15.24:1 / 12.15:1 / 17.30:1 |
| `APPROVE_FILL` / `APPROVE_HOVER` / `APPROVE_PRESSED` | `#246047` / `#1D4F3A` / `#163D2D` | Explicit Forest approval CTA | `CONTROL_FILL` 7.14:1 / 9.09:1 / 11.66:1 |
| `MIC_WASH` / `MIC_HOVER` / `MIC_PRESSED` | `#E5EDE4` / `#D8E5D6` / `#CBDCC9` | Active mic sage wash | `FOREST` 6.19:1 / 5.67:1 / 5.15:1 |
| `DANGER_WASH` / `DANGER_HOVER` | `#F7E7E2` / `#F2DBD4` | `Stop` hover / pressed terracotta wash | `RUST` 5.43:1 / 4.92:1 |
| `CHROME_INK` / `SECONDARY` / `MUTED` | `#24212D` / `#666059` / `#726B63` | Primary / secondary / quiet ink | 13.98:1 / 5.50:1 / 4.65:1 on `CHROME_PAPER` |
| `PERIOD` / `RUST` | `#A13D2D` | Terracotta wordmark period & error/cancel ink | 5.78:1 on `CHROME_PAPER` |
| `RULE` / `CONTROL_RULE` / `CONTROL_RULE_HOVER` | `#D6D0C4` / `#847E73` / `#5B564E` | Structural dividers / control borders | `CONTROL_RULE` 3.57:1 on `CHROME_PAPER`, 3.27:1 on `SURFACE_SUBTLE` |
| `FOCUS_RING` / `SELECTION_HOVER` | `#315C82` / `#5C7F9E` | WCAG keyboard focus ring / canvas hover halo | `FOCUS_RING` 6.24:1 on `CHROME_PAPER` |

### 3.2 Typography (Claude-Like Editorial on Verified macOS Pango System Fonts)
| Role | Fallback Chain | Rationale |
| --- | --- | --- |
| `headline` | `Charter` → `Georgia` → `Baskerville` → `Palatino` → `serif` | Warm editorial serif (Copernicus equivalent on macOS); sturdy strokes stay sharp at 800×450 and 1280×720. |
| `body` | `Avenir Next` → `Helvetica Neue` → `Arial` → `Liberation Sans` → `sans-serif` | Clean humanist sans (Styrene equivalent) for controls, command input, status copy, tooltips, telemetry, and diagram labels. |
| `meta` | `Menlo` → `Monaco` → `DejaVu Sans Mono` → `monospace` | Crisp tabular metrics for `Gemma · ready` and shortcut hints. |

**Modular Type Scale** (`TYPE_SCALE`, design-px `font_size`): `display` 34 bold (`-0.04em` tracking) · `empty_title` 26 regular (`-0.01em`) · `heading` 24 bold (`-0.02em`) · `input` 24 regular · `control` 21 semibold · `body` 21 regular · `meta` 19 regular · `status` 18 regular · `caption` 17 medium (`Avenir Next`, legible at 800×450).

### 3.3 Spacing, Radii, Elevation, Motion, States & Cursors
- **Spacing rhythm (4px base grid, 1 scene unit = 90 design px):** `SPACE_1 = 4/90`, `SPACE_2 = 8/90`, `SPACE_3 = 12/90`, `SPACE_4 = 16/90`, `SPACE_6 = 24/90`.
- **Radii:** `RADIUS_SM = 0.08`, `RADIUS_MD = 0.11`, `RADIUS_LG = 0.14`, `RADIUS_XL = 0.16`.
- **Elevation & strokes:** `DIVIDER_STROKE = 1.15`, `TRAY_STROKE = 1.00`, `CONTROL_STROKE = 1.35`, `FIELD_STROKE = 1.45`, `FOCUS_STROKE = 2.25`, `FOCUS_OUTSET = 0.045`, `SHADOW_OFFSET_Y = -0.026`.
- **Motion & Timers:** `MOTION_INSTANT = 0.0`, `MOTION_FAST = 0.10`, `MOTION_BASE = 0.16`, `MOTION_REVEAL = 0.14` (0 under Reduce Motion); `TOOLTIP_DELAY = 0.35s` (immediate on keyboard focus); `TOAST_DURATION = 3.0s`.
- **Interactive & cursor states:** Every variant (`default`, `toggle_on`, `primary`, `approve`, `danger`, `mic_idle`, `mic_active`) maps `idle`/`hover`/`pressed`/`disabled` + optional `focused` ring; native cursors map `default`/`pointer`/`text`/`grab`/`grabbing`.

---

## 4. Component Inventory & Verified Metrics

| Component | Before (Baseline) | After (Phase 1 + Phase 1b) |
| --- | --- | --- |
| **Window Frame Masks** | 4 rectangles with corner seams | Flush non-overlapping `CHROME_PAPER` masks (`stroke_opacity=0`) |
| **Wordmark** | Helvetica Neue ultrabold + purple `#7051DB` dot | Editorial **Charter Bold** + warm terracotta `#A13D2D` period |
| **Runtime Status Badge** | Floating bare `Menlo` text | Recessed `SURFACE_SUBTLE` pill + semantic status dot (Forest/Slate/Rust) |
| **Toolbar Controls & Trays** | Flat `#FFFFFF` boxes, no grouping/hover/focus | Recessed island trays (`[About \| Grid \| Describe]`, `[Fit \| Undo]`), elevated vellum buttons with drop shadows, live dots, hover/press/focus states |
| **Hover / Focus Tooltips** | Absent | Dark charcoal pill (`PRIMARY_FILL` / `CONTROL_FILL`, 15.24:1) with shortcut chip (`Fit · ⌘0`, `Undo · ⌘Z`, `Grid · ⌘G`, `Present · ⌘⇧P`, `Mic · ⌃V`, `Stop · Esc`); shown on keyboard focus or after 0.35s hover dwell; never blocks `Approve` |
| **Command Input Bar** | Bare Arial text floating on background | Tactile `FIELD_FILL`/`FIELD_WASH` card, focus/mic/error borders, placeholder vs active ink, live typing caret |
| **Status Line & Floating Toast** | Plain gray/red status text only | Semantic status tones (`FOREST`/`SLATE`/`RUST`/`SECONDARY`) at exact `-6.70, -3.40` rail + non-blocking 3s auto-dismiss floating confirmation toast on Save/Export/Open/Copy/Grid/Present |
| **Proposal & Reflow Sheets** | Bare rows / plain rectangle | Forest-striped `PROPOSAL_WASH` card + elevated `SURFACE_CARD` reflow sheet (exact 2-primitive `native_matrix` contract preserved) |
| **Zoom & Shortcut Telemetry** | Absent | Crisp `Avenir Next` medium telemetry (`100% · ⌘0 Fit · ⌘± Zoom · ⌘S Save · ⌘/ Keys`) at both 800×450 & 1280×720 |
| **Empty Canvas State** | Blank beige rectangle | Quiet centered Charter / Avenir Next / Menlo hint (deterministic on empty boards; disappears on first node) |
| **Canvas Selection & Hover** | 4 L-brackets only | Soft Slate hover halo + Excalidraw bounding frame & 4 vellum corner handles + Forest drag cue + edge endpoint dots |
| **Native Modals (`About`, `Shortcuts`)** | Flat About text; no shortcut guide | Structured About modal + read-only `⌘/` / `?` Keyboard Shortcuts `NSAlert` sheet |

**Key Verified Metrics** (full tables in [frontend-phase1-2027-01-02.md](frontend-phase1-2027-01-02.md) and [frontend-phase1-2027-01-02.json](frontend-phase1-2027-01-02.json)):
- **WCAG 2.1 contrast:** Text floor **4.65:1** (`MUTED` on `CHROME_PAPER`), tooltips **15.24:1**, UI borders **≥3.27:1**, focus ring **6.24:1**.
- **Hit-target & evidence parity:** All 8 stock control hit boxes, `Approve` `(1.03, -3.25, 1.90)`, proposal rails, refusal rail, endpoint slot, and reflow 2-primitive contract preserved verbatim.
- **Offscreen GL visual regression (`DRAWVOICE_TEST_UI_GL=1`):** Named UI states rendered at both `800×450` and `1280×720` into gitignored `.local/ui-visual-regression/` with SHA-256 manifest.

---

## 5. Excalidraw-Level Gap Table

| Capability | Status | Priority / Tag |
| --- | --- | --- |
| Design tokens, WCAG contrast matrix & Charter/Avenir Next/Menlo typography | Shipped (Phase 1) | **P0 — Done** |
| Toolbar island trays, elevated buttons, status dots, real hover/press & cursors | Shipped (Phase 1) | **P0 — Done** |
| Tab focus traversal & Slate focus ring (`approve` excluded) | Shipped (Phase 1) | **P0 — Done** |
| Tactile command bar + caret + semantic status + Forest-striped proposal card | Shipped (Phase 1) | **P0 — Done** |
| Excalidraw selection frame + corner handles + hover halo + empty canvas hint | Shipped (Phase 1) | **P0 — Done** |
| Live zoom `%` telemetry (`Avenir Next`), `⌘G` Grid, `⌘1` 100%, 1.08× scroll | Shipped (Phase 1 + 1b) | **P0/P1 — Done** |
| Hover/focus tooltips with shortcut chips (`0.35s` dwell / immediate on focus) | Shipped (Phase 1b) | **P1 — Done** |
| Read-only `⌘/` (`?`) Keyboard Shortcuts native sheet | Shipped (Phase 1b) | **P1 — Done** |
| Non-blocking auto-dismiss floating confirmation toast (`3.0s`) | Shipped (Phase 1b) | **P1 — Done** |
| Offscreen GL visual regression harness (`DRAWVOICE_TEST_UI_GL=1`) | Shipped (Phase 1 + 1b) | **P0 — Done** |
| Clickable zoom popover (`50%`/`100%`/`Fit`) | Deferred — <28px tap target at 800×450 & expands `buttons` contract | **P2 — Deferred** |
| Canvas minimap | Deferred — occludes `FRAME` pixels (`_board_pixels`) + VGroup overhead | **P2 — Deferred** |
| Sub-millisecond chrome backend (ModernGL SDF shader or post-M6 `skia-python`) | Post-M6 optimization | **P2 — Post-M6** |
| Warm Charcoal dark theme toggle & non-16:9 responsive aspect ratios | Post-M6 | **P2 — Post-M6** |
| Freehand pen, drag-to-create, node resize, inline text edit, `.excalidraw` I/O | Excluded per Q2 & `EXCALIDRAW-COMPARISON.md` | **Out-of-scope-by-design** |

---

## 6. Non-Negotiable Visual & Authority Invariants

1. **Earthy paper identity:** Warm parchment (`#F8F6F0` / `#F4F1E9`), espresso-charcoal ink (`#20241F` / `#24212D`), terracotta (`#A13D2D`), forest (`#246047`), slate (`#315C82`).
2. **System editorial typography (Q3):** `Charter` / `Avenir Next` / `Menlo` — zero bundled font files.
3. **Authority boundary (Q2):** All board mutations remain host-validated and pointer-verified on `Approve`. Keyboard focus, tooltips, shortcuts sheet, and floating toasts can never gate, obscure, or trigger `Approve`.
4. **Canonical evidence rails:** All M6 hit boxes, proposal/reflow/refusal rails, and `FRAME` board pixels remain exact.
