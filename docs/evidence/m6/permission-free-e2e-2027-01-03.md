# Permission-free E2E — PASSED live, 16/16 steps (3 January 2027, 00:38 IST)

**Status: PASSED — application-level only.** One owner-authorized live run on
3 January 2027 at 00:38:52–00:38:57 IST (19:08:52–19:08:57 UTC),
elapsed 5.34 s wall (unittest: 5 tests in 4.958 s, exit 0):
`steps_passed: 16 / 16`, `appkit_requests_count: 16`, `passed: true`,
`failure: null`, eight owned front-buffer PNG captures whose SHA-256 values all
match the [JSON receipt](permission-free-e2e-2027-01-03.json), `model_free: true`,
`worker_spawn_attempts: 0`, `audio_device_opened: false`,
`coretext_order_guard: {ready: true, release_count: 1}`, OS window bound to the
app's own PID 49503 / NSWindow 33479 (1280×720 requested, 2560×1440 backing) at
both startup and finish. Product source unchanged:
`c229070749c04d7619697b6ea11b16dd6952a00fd551714f6f6541a05c37ec20` (42 files).

The earlier failed receipt (`passed: false`, phase 0 `Unconsumed scripted AppKit
modal(s): panels=1, alerts=0`, 23:54 IST) is superseded and has been replaced
in place by the passing receipt.

What this pass does and does NOT establish is scoped under
[What this method proves — and does not prove](#what-this-method-proves--and-does-not-prove).
It is not native-dialog qualification and earns no M6 acceptance credit beyond
the application-level lane.

## Scope and frozen source

The opt-in harness runs the real application through
`app.run_app(app.options(["--size", "1280x720"]))`. It uses `InjectedVoice`,
disables `LocalPlanner.start`, and refuses planner worker `Popen`. Only the
in-process AppKit panel/alert/pasteboard module seam is scripted. Rendering,
front-buffer ownership, persistence, export, controller staging/publication,
pointer dispatch, and process-owned NSWindow binding are not reimplemented.

The product source fingerprint was rechecked after the harness edits:

- SHA-256: `c229070749c04d7619697b6ea11b16dd6952a00fd551714f6f6541a05c37ec20`
- Inventory: 42 files; bridge mismatches: none
- `drawvoice/**` was not edited. No commit or push was made.

## Initialization and modal fixes

The supplied `Python-2027-01-02-235050.ips` signature confirms an
`NSInvalidArgumentException` for
`-[__NSCFType initWithTypefaceInfo:key:renderingMode:]`, reached through NSWindow
initialization, NSButtonCell and `+[NSFont systemFontOfSize:width:]`. The harness
had initialized CoreText while materializing fixtures before Cocoa created the
NSWindow. This is a harness-ordering fix, not a claim of an Apple-side fix.

The revised harness:

1. Defers `save_board(build_fixture_*())` until phase 0, after the native window
   and first owned frame exist.
2. Rejects pre-warmed `_core_text`/`_measure` caches at entry and before
   `run_app`, then installs fail-closed wrappers around both functions. The
   wrappers release exactly once at stock `Scene.__init__`, only after the
   app-created NSWindow is verifiable and before the Canvas constructor's first
   geometry build.
3. Keeps a scripted AppKit action installed if its key callback returns before
   the modal is requested. `settle()` closes it after consumption, or fails
   closed on the next owned frame and restores the previous module. Failure and
   exit paths also restore AppKit.
4. Waits for a subsequent painted frame before asserting `MIC OFF`, and compares
   graph state independently of the intentionally monotonic session revision.

## Offline verification

Four headless regression tests passed:

```text
.venv/bin/python -B -m unittest \
  tests.test_m6_permission_free_e2e.PermissionFreeHarnessOfflineTest -v
Ran 4 tests ... OK
```

They verify warmed-cache rejection, fail-closed `_measure`/`_core_text` wrappers
(including `advance` and `ink_baseline`), single release, delayed modal
consumption, and next-frame failure/restoration. A separate headless state-machine
dry-run using the real Board, Controller, persistence, geometry and viewport code
completed all 16 logical steps, 16 scripted modal requests and eight synthetic
frame records. It did **not** launch Cocoa and is not native-render evidence.

The complete default headless suite passed:

```text
.venv/bin/python -B -m unittest discover -s tests -v
Ran 421 tests in 18.191s
OK (skipped=8)
```

That is **413 passed, 8 skipped, 0 failures**. Skips: full public graph geometry;
two offscreen grid tests; full public injected replay; real-Gemma native smoke;
this opt-in permission-free E2E; wall-clock public reflow; offscreen UI visual
regression. Full output: `.local/permission-free-e2e-2027-01-03/default-suite-2027-01-03.log`.

## The timed live run (done, 3 January 2027 00:38 IST)

Run only with an explicit coordinated launch grant. This exact command was run
once, after the owner answered "Go — run it now":

```bash
DRAWVOICE_TEST_M6_PERMISSION_FREE_E2E=1 \
DRAWVOICE_M6_SIZE=1280x720 \
DRAWVOICE_M6_PFE2E_FRAMES_DIR=~/Documents/personal/engineering/draw.voice/.local/permission-free-e2e-2027-01-03 \
DRAWVOICE_M6_PFE2E_REPORT=~/Documents/personal/engineering/draw.voice/docs/evidence/m6/permission-free-e2e-2027-01-03.json \
.venv/bin/python -B -m unittest tests.test_m6_permission_free_e2e -v
```

Result: `Ran 5 tests in 4.958s — OK`, exit 0, elapsed 5.34 s. The opt-in live test
passed alongside the four headless guard tests. The 16 live steps:

| # | Step | Result |
| --- | --- | --- |
| 1 | `startup_window_bound` | passed |
| 2 | `open_fixture_a` | passed |
| 3 | `save_cancel` | passed |
| 4 | `save_ok` | passed |
| 5 | `export_cancel` | passed |
| 6 | `export_svg_ok` | passed |
| 7 | `painted_controls_grid_and_present` | passed |
| 8 | `controls_modals_and_injected_voice` | passed |
| 9 | `real_drag_edit_unsaved` | passed |
| 10 | `open_unsaved_alert_cancel` | passed |
| 11 | `open_panel_cancel` | passed |
| 12 | `open_unsaved_alert_replace` | passed |
| 13 | `open_invalid_file_rejected` | passed |
| 14 | `drag_undo_redo_fit_roundtrip` | passed |
| 15 | `close_unsaved_cancel` | passed |
| 16 | `close_unsaved_save_and_exit` | passed |

OS window evidence (startup and finish): window 33479, owner PID 49503,
owner `Python`, bounds 1280×752 at (224, 166), layer 0, on screen, key,
visible, not miniaturized, occlusion state 8194; matches process PID and
NSWindow number; title redacted and not read. After exit: no `Python` windows
remain on screen and no harness processes are running.

Captured frames (`.local/permission-free-e2e-2027-01-03/`, SHA-256 verified
against the receipt):

| Frame | SHA-256 |
| --- | --- |
| `01-startup-empty.png` | `521148c7fd3274f086ff6f4c9adae2e548fddf6c58fe09a298a25723e20c2757` |
| `02-open-fixture-a.png` | `530703d81da50eb8453db497521be622486fdc2a13807d2eeae588cd391f9d19` |
| `03-saved-local.png` | `c8fd5714fe7f27514a47f2e4112e6518948dd96b16afa0580b633bd7b36c3a3d` |
| `04-exported-svg.png` | `4fc0f400df97d8cab58ad34d80a6a78172b7a94924489d248cea8b8feab604dc` |
| `05-presenting-mode.png` | `67968d3fa49617992dc18222215050fcbdccc82d5a46c0bac6b27579c356728c` |
| `06-after-drag-unsaved.png` | `7122f3d578dffb1bd7a66bbd710780b14d79be2678456a9f2e34edd7f36ce3fd` |
| `07-opened-fixture-b.png` | `cb29257bff63d763586da07f5423394078ebfd67962ab79778c962e4af512ad5` |
| `08-final-before-close-save.png` | `221606e08a823addcfed27cee789df039a1f6b61e248b182d3a5ba03235a3788` |

The superseded failed receipt's startup capture
`b170368c0eaf0fa7c18ded1c1445f7d049b5f80aff0985d817eca3989a931413` is no
longer part of the receipt.

Known residual seam (from the worker hand-off, not exercised by this run):
production `file_action` still rejects input that arrives during controller
`staged`/`active`; the deferred-panel seam cannot test that race without a
product change.

### Coverage the timed run checked

- Real Open of two fixtures, Open-panel cancel, invalid-JSON rejection, and
  unsaved Open alert Cancel/Replace.
- Save cancel and success (`Saved this diagram locally.`), Export cancel and
  valid SVG output, and unsaved close Cancel/Save.
- Status `File selection cancelled; board unchanged.` and exact file/board
  preservation at cancellation and rejection boundaries.
- Painted Grid, Present, Describe, About/Copy Build ID, Shortcuts, paste,
  InjectedVoice MIC ON/OFF, real pointer drags, Undo/Redo and Fit.
- `CGWindowListCopyWindowInfo` binding by process PID and NSWindow number,
  without reading the redacted title, plus front-buffer capture via
  `read_front_frame`/`glReadPixels`.

## What this method proves — and does not prove

The passing run proves the above **application-level behavior in the real
in-process app** with an explicitly scripted modal seam. It does not prove that
AppKit's real NSOpenPanel/NSSavePanel/NSAlert widgets can be operated by an
external automation client. Those native widget interactions remain unproven.
It also does not prove physical microphone capture, acoustic recognition, Gemma
worker behavior, strict 49-action public qualification, 48-journey held-out
acceptance, second-Mac installation, or release readiness. No Accessibility,
Screen Recording, Automation Mode, Computer Use, microphone, TCC, UI scripting,
CGEvent injection, or Automation permission is used or requested.
