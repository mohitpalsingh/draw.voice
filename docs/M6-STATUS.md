# M6 development status

**Not release-ready.** The app-level permission-free lane passed live on
3 January (16/16 steps) and the default headless suite is green on the current
source, but the strict 49-action native-dialog qualifier, fresh independent
held-out acceptance, consented physical speech and portable distribution remain
open. This commit is a development checkpoint, not a release: no tag, bundle or
download exists.

## Current working tree

Source `c2290707…` (42 files) is the frozen product source behind the 3 January
[permission-free app-level pass](evidence/m6/permission-free-e2e-2027-01-03.md)
and the [frontend rearchitecture](evidence/m6/frontend-rearchitecture-2027-01-02.md).
Earlier native qualification (`78565eac`) and software checks (`e0a1c9eb`) belong
to previous source checkpoints; nothing native or physical-speech credits this
source. [Native preflight is blocked](../learning.md).

## Earlier native checkpoint

- Previous source SHA-256: `78565eac1b6db5e6e9fa59dbf0955b41936640c53493c0f66c0e8b7aaff4994b`.
  A second reviewed routing optimization preserves exact geometry and reduces
  dense placement time. The native evidence verifier now compares canonical
  RGB crops with RGBA front readback, without changing contrast or hash checks.
- The formerly failing Stripe native journey passed on this source, including
  its 10- and 9-move previews, Undo and clean worker/watchdog shutdown.
  [Scoped checkpoint](evidence/m6/public-checkpoint-78565eac.json).
- The full public native matrix passed **48/48** exact journeys, 1,040 turns,
  1,672 frames and 12 re-layout previews on this same source. All 48 distinct
  workers and watchdogs cleaned up; no swap growth was observed. Peak sampled
  worker RSS was 4,356,423,680 bytes. [Native summary](evidence/m6/native-public-78565eac.json).
  The hash-verified raw evidence is stored locally under
  `~/Library/Application Support/draw.voice/m6-qualification/78565eac-public-rgb/`;
  it retains the original disposable-snapshot launch paths. No physical mic
  was used. [Two independent visual reviews](evidence/m6/native-visual-review-78565eac.md)
  passed with a small-window thumbnail readability caveat. Fresh held-out
  acceptance, physical speech and portable distribution remain open.
- At `78565eac` the default suite ran 396 tests (390 passed, 6 opt-in skips),
  the public injected matrix passed 48/48, and the offscreen grid suite passed 6/6.
- The hash-bound public native observations had warm p95 input-to-visible
  times of 1.71–1.76 s across typed and injected-final lanes at both sizes.
  This is harness timing, not acoustic latency or click-to-frame evidence.
  [Timing report](evidence/m6/native-timing-78565eac.json) ·
  [Reproduce](../scripts/report-m6-public-timing.py).
- An independent local archive audit verified 20/65 renderer and 6/9 worker
  wheels. The missing 45 renderer and 3 worker original archives block a
  portable offline bundle, not this Mac's provisioned runtime. No download
  or wheel reconstruction was performed. [Gap manifest](evidence/m6/offline-wheel-gap.json)
  and [owner checklist](evidence/m6/offline-wheel-gap.txt). A second supported
  physical Mac and consented speech remain separate gates.
- A separate guarded public scout booted the real app and Gemma but stopped
  before the first action receipt. Worker and watchdog cleanup passed with no
  swap growth. The test adapter's active-worker guard is under correction;
  this attempt earns no acceptance credit. [Diagnostic](evidence/m6/native-scout-r3-incomplete.json).
- The corrected scout reached 38/49 actions, including a real re-layout and
  approval. At action 39 the actual preview was observed in 3.894 s, before
  the original 4 s deadline; test evidence packaging finished at 4.122 s and
  was incorrectly counted against that deadline. The worker and watchdog
  cleaned up, and the failed run remains uncredited. [Diagnostic](evidence/m6/native-scout-r5-incomplete.json).
- The next scout passed 43 actions, including both re-layouts, Undo, Redo and
  Stop. The test-only native file-panel bridge failed at Save before any file
  was selected. Cleanup passed; the incomplete run is not credited.
  [Diagnostic](evidence/m6/native-scout-r6-incomplete.json).
- A short public file diagnostic isolated the Save refusal to the native
  panel's occlusion state. No file was selected or written; the guarded worker
  cleaned up. A bounded passive visibility wait is under review, not a passed
  file or release gate. [Diagnostic](evidence/m6/native-file-diagnostic-r8-incomplete.json).
- The latest diagnostic reached the actual Save action, but macOS rejected
  programmatic `NSSavePanel.ok:` with `NSGenericException`. Apple documents
  this restriction on macOS 10.15 and later. No file was written; cleanup passed.
  Real visible-dialog confirmation and independent held-out acceptance remain
  open. [Diagnostic](evidence/m6/native-file-diagnostic-r12-incomplete.json) ·
  [Apple API documentation](https://developer.apple.com/documentation/appkit/nssavepanel/ok%28_%3A%29).

## Previous source checkpoint

- Previous source SHA-256: `066d13413ce2f9ab9d868aad504b69c62361c8b503b3bc721da8253878c042de`.
  The default suite passed 389 tests with 6 opt-in skips; all 48 public
  injected configurations passed. [Checkpoint](evidence/m6/public-checkpoint-066d1341.json).
- A previous native run completed 12/48 journeys, then rejected an unwitnessed
  Uber arrow. A separate public Gemma diagnostic substituted Rider App for
  Driver App; the host retained the board. The reviewed generic prompt now
  copies explicit endpoints verbatim. One new real-model diagnostic produced
  the exact proposal and cleaned up. This is not native acceptance.
  [Failed run and diagnostic](evidence/m6/native-uber-source-substitution-59c951fe.json).
- The complete native matrix on the current source, followed by independent
  visual and fresh held-out acceptance, is still required. No release credit
  is inferred from the earlier 12 journeys or the isolated diagnostic.

## Prior candidate checkpoint

- Source SHA-256: `59c951fe809c5e2e2a8b5c873bfd5bd589b6aa895794c6867b9b50b4fb682e59`.
  The reviewed routing optimization preserves the existing collision, fit and
  deadline checks. Eight paired cold geometry and SVG outputs were identical.
- The default software suite passed (388 tests, 6 opt-in skips). The full
  public **injected** matrix passed 48/48 configurations; the offscreen grid
  checks passed 6/6. These do not establish live model or visual acceptance.
- A real isolated same-Mac `--import-installed` rehearsal passed, with all
  1,247 worker files and the exact model verified and overwrite refused.
  [Scoped receipt](evidence/m6/real-import-rehearsal.json). A portable wheel
  bundle and second physical Mac remain unverified.
- A direct native diagnostic reached the real worker but could not establish
  a frontmost/key window, and cleaned up. A signed launch stalled before Python
  bootstrap on the protected checkout path. Neither run is credited. A scoped
  self-contained test snapshot is being prepared without changing permissions.
- Independent synthetic protocol R10 passed its 549 checks but a subsequent
  review found a transactional malformed-input issue. Its successor is under
  review. Synthetic checks cannot award native or release credit.

The older checkpoints below are historical, not results for the current source.

## Historical candidate before the latest public matrix

- That app source SHA-256 was `816ae5381777ece127c7ffc97a452496596221a43ef7fa66e0142adc0469d67b`.
  The last focused native smoke used
  `ce53e077f80f1908babdaab72fe3d527af41b54c011f4b9f5345ce8733d35234`.
  The later worker source-cache isolation needs fresh live evidence.
- One production launcher and one Gemma E2B backend. The app-owned model is
  3,199,664,784 bytes, SHA-256
  `219d577d9d0b4c41a73af8adeb9a1762ddab1326183daaf543f8c39bc71a3772`.
  The approved local import preserved the original cache; no network was used.
- About and diagnostics expose build provenance; exact labels, stacks, directed
  links, approval, Undo and stale-input fences use the same production path.
- The dotted grid is view-only. Routing uses bounded search, neutral dashed
  caption leaders and an exact, bounded immutable-prefix memo. No existing or
  manually positioned node is moved by automatic placement.

## Evidence and limits

- Current default software suite: 421 tests ran, 413 passed, 8 explicit opt-in
  skips, 0 failures (3 January, source `c2290707…`). The earlier `e0a1c9eb`
  software recheck (400 ran / 394 passed / 6 skips) is preserved at
  [software-e0a1c9eb.md](evidence/m6/software-e0a1c9eb.md).
- Prior-build native focused smoke: 20/20 steps at 800×450 and 20/20 at 1280×720, using real
  E2B and typed or **injected** speech finals. The 22 captures per size passed
  two independent visual reviews at each size. All image hashes matched.
  All model-authored steps used the first attempt, and each run cleaned up its
  one worker without swap growth. This is not physical microphone testing.
  [800×450 evidence](evidence/m6/native-smoke-ce53e077f80f-800/report.json) ·
  [1280×720 evidence](evidence/m6/native-smoke-ce53e077f80f-1280/report.json).
- Prior native attempts remain failed, not recredited: a foreground startup
  timeout; then a public stack request for which Gemma returned `BOX DB`.
  The latter was rejected without an edit. The reviewed generic shape contrast
  in the initial prompt corrected the focused smoke without changing validation.
  [Rejected public diagnostic](evidence/m6/native-smoke-be425ba5cf6f-800/report.json).
- Public injected geometry: 10/12 complete orders, 243/248 statements on this
  candidate. Both Stripe orders remain blocked: forward turn 24 and alternate
  turn 23. Strict collision, fit and deadline checks remain in force. These
  are ideal injected plans, not native model acceptance. The ten complete
  orders passed identity, Undo, export and reopen checks in the detached
  comparison. Prefix memoization preserved exact geometry and reduced the
  twelve-order comparison from about 25.0s to 11.0s, with about 1.3 MiB more
  peak process RSS in that measured run.
  The full [48-cell injected test](evidence/m6/public-injected-ce53e077f80f.json)
  passed 40/48; all eight failures are the two Stripe orders across channels
  and window sizes.
- Offscreen grid GPU checks: 6/6 at both sizes and 1×/2× backing. This is not
  a native visual or end-to-end latency result.
- Synthetic offline install/migration audit: 55 checks passed, including
  interruption, refusal, rollback and preserved user-owned sentinels. The
  wheelhouse uses inert synthetic wheels and stubs the Swift build. It does
  not establish distribution acceptance with the real pinned wheel bundle.

## Remaining gates

1. Re-observe the automatic re-layout preview natively on `e0a1c9eb`; 12
   previews were observed on `78565eac`. The owner approved a previewed,
   reversible re-layout of automatically positioned nodes when a link cannot
   otherwise fit. Manually positioned nodes must remain fixed; the same link
   approval must show every move, and one Undo must restore the whole change.
   The reviewed implementation is in the working tree and its isolated
   injected runs completed all 12 orders. Do not weaken collision, fit or
   deadline limits. Finish and independently verify the public native
   matrix's evidence and LaunchServices handoff, then run all 48 journeys
   serially on the frozen build. Review actual frames, correction/Undo,
   re-layout previews and file round trips.
2. Freeze the app and runner, obtain independent fresh holdout custody, then
   evaluate without exposing future turns or answers to Gemma. Old sealed or
   failed runs must not be reused for acceptance.
3. Physical speech needs separate explicit consent and measured microphone
   results. Independent distribution requires two clean offline installs,
   including another supported physical Mac. Neither is established here.

See [the M6 acceptance plan](M6-OFFLINE-ACCEPTANCE.md) and
[provisioning and provenance](M6-PROVENANCE.md). A smoke pass is not a release
verdict. Publication and final release remain owner-controlled.


## 2 January: file-flow follow-up

- 26 focused software checks passed: persistence (11), SVG export (1),
  identity workflow (8), and offline-install audit (6). These are not native
  dialog or microphone evidence.
- Two public disposable Save-panel attempts stopped without a saved file.
  The first did not expose the temporary app in the Computer Use inventory;
  the second requested app-specific Computer Use access and timed out. No
  permission was bypassed. Both workers, app processes and watchdogs were
  verified cleaned up; failed attempts remain uncredited.
- The full prospective external-dialog runner preserves the 49-action public
  qualifier and 48-cell independent gate. It is not qualified or applied to
  the product. Real UI access, independent public qualification, fresh
  held-out evaluation, physical speech and portable installation remain open.
  A split acceptance protocol needs explicit owner and independent QA approval.


## External-dialog candidate: offline review complete

The prospective full-gate adapter and evidence loader passed two independent
narrow offline reviews. The adapter passed 155 inert tests and the QA wrapper
passed 18 inert tests. These are not native qualification or release results.
The candidate is archived in the app-owned M6 qualification folder as
`external-gate-candidate-3d66fa82-cd5e4dc6-fs96tufa`, with pinned patches,
manifests and launch metadata. Production source and staging were not changed.

The strict gate still requires a genuine 49-action public qualification,
independent visual review and 48 fresh held-out journeys. Real dialog access
timed out in the two short diagnostics. The owner was asked whether to retain
the strict gate or prepare a separately reviewed split; neither is approved
by default. Physical speech and portable second-Mac installation remain open.


## Strict 48-journey gate selected

The exact current source, portable manifests and candidate pins matched in a fresh disposable checkout. The 49-action public plan and 18 synthetic QA checks passed offline. No native or private run was started; fresh app-specific Computer Use access and independent public visual reviews are still required before the 48-cell held-out gate. See [preflight](evidence/m6/strict-48-preflight.json).


## Strict public qualifier: stopped at Save

The single owner-authorized public attempt accepted 43 of 49 actions, then stopped at Save because no actual native dialog selection was witnessed. Five later actions did not run. Computer Use access timed out; no file was saved. The worker and watchdog exited cleanly with no swap growth. The exact stale claim was reconciled after verification; the failed run stays uncredited. No private evaluation began. [Result](evidence/m6/strict-public-qualifier-incomplete.json).

## 2 January: isolated software recheck at `78565eac` (390 passed of 396)

The `78565eac` source passed 390 of 396 default software tests, with 6 explicit opt-in skips and no failures. The isolated run used a temporary HOME/TMP and no native, model or microphone opt-ins. It is not native or release acceptance. [Summary](evidence/m6/default-software-2027-01-02.json) · [Log](evidence/m6/default-software-2027-01-02.log). Current source `e0a1c9eb`: [software-e0a1c9eb.md](evidence/m6/software-e0a1c9eb.md).

The 48 missing originals were fetched and hash-verified on 2 January (65/65 renderer, 9/9 worker verified originals; 62,967,805 bytes staged, 0 mismatches): [wheelhouse-availability.md](evidence/m6/wheelhouse-availability.md), [wheelhouse-fetch.md](evidence/m6/wheelhouse-fetch.md), [third-party-notices-draft.md](evidence/m6/third-party-notices-draft.md). The earlier gap manifest is a pre-fetch snapshot, kept as history: [offline-wheel-gap.json](evidence/m6/offline-wheel-gap.json). The [supplemental Stripe source](evidence/m6/stripe-redirect-source-2027-01-02.md) supports the example redirect; the Netflix service attribution and historical vLLM hash remain unverified.

## 2 January: wheelhouse, notices and eval baseline

- Originals complete; offline bundle assembled and sha256-verified (74/74 wheels, gitignored in `.local/offline-bundle/`, not committed); NOTICE.md drafted with 3 missing licence texts, 17 rows flagged verify-before-redistribution and model/toolchain terms out of scope; a disposable clean-install rehearsal passed for `setup.sh` and `setup-npu.sh` (no app launch or GUI). M6.1 independent gate, notice/licence sign-off and second-Mac install remain open. [offline-bundle-2027-01-02.md](evidence/m6/offline-bundle-2027-01-02.md) · [offline-bundle-2027-01-02.json](evidence/m6/offline-bundle-2027-01-02.json) · [rehearsal renderer log](evidence/m6/offline-bundle-2027-01-02-rehearsal-renderer.log) · [rehearsal worker log](evidence/m6/offline-bundle-2027-01-02-rehearsal-worker.log). The 48 fetched originals sit in the ignored local staging wheelhouse: `.local/wheelhouse-staging/` ([STAGING.md](../.local/wheelhouse-staging/STAGING.md)); nothing was installed into a real environment.
- [wheelhouse-availability.md](evidence/m6/wheelhouse-availability.md) · [wheelhouse-fetch.md](evidence/m6/wheelhouse-fetch.md) · [third-party-notices-draft.md](evidence/m6/third-party-notices-draft.md) (74 package rows, 71/74 with licence text, 3 flagged).
- Eval harness baseline on `e0a1c9eb`: default 394/400, replay 48/48, runner checks 233/233, 3/3 adversarial cases; `../../codex-workflow/drawvoice-m6/evals/latest.md`. The final-tree ledger entry (`2027-01-02T13:56:29Z`, after the restored `tests/test_m3_continuous_wire.py`) records default 397/403, replay 48/48, 233/233, 3/3, fingerprint `e0a1c9eb` unchanged.


## 3 January: permission-free app-level harness PASSED live (16/16)

A new opt-in harness drives the real app with injected speech, no Gemma worker,
owned front-buffer captures, PID/NSWindow-number OS binding, and an explicitly
scripted in-process AppKit modal seam. It covers real Open, Save, SVG Export,
cancel/error paths, unsaved alerts, close-save, painted controls, pointer edits
and frame acknowledgment without Computer Use or other TCC grants.
See [method, limits, results and command](evidence/m6/permission-free-e2e-2027-01-03.md).

**Live run 3 Jan 2027, 00:38 IST (owner-authorized, single timed launch): PASSED
— 16/16 steps, 16 scripted AppKit modal requests, 8 front-buffer frames matching
the receipt SHA-256, OS window bound to the app PID 49503 / NSWindow 33479 at
startup and finish, model-free (0 worker spawns), no audio device opened, unittest
5 tests in 4.958 s exit 0.** The prior phase-0 modal-script failure is superseded;
the JSON receipt now holds the passing run. Fixture creation is deferred until
after NSWindow creation; warmed caches and any new pre-window CoreText call fail
closed; the modal seam survives a later-tick request until consumption or the
next frame. Four headless regression checks pass and the 16-step state machine
completed an offline dry-run. This is an application-level pass only: real
AppKit NSOpenPanel/NSSavePanel/NSAlert widgets were scripted in-process, not
operated externally, and it earns no strict 49-action native-dialog credit.

Default headless suite: **421 tests: 413 passed, 8 explicit opt-in skips, 0
failures** (re-run after the live pass). Product source remains
`c229070749c04d7619697b6ea11b16dd6952a00fd551714f6f6541a05c37ec20`
(42 files, no bridge mismatches); only tests/docs changed. This app-level pass
does not replace the strict 49-action public qualifier, held-out 48-journey gate,
physical speech or distribution gates.
