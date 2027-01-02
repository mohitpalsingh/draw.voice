# draw.voice M6 changelog (DRAFT)

Adapted on 2 January 2027 (UTC) from [the release notes draft](evidence/m6/release-notes-draft.md). Kept as a draft until the open gates close and the release is declared by the owner.

> **DRAFT — NOT A RELEASE ANNOUNCEMENT. M6 is not released.**
> These notes describe what the M6 source carries today so that the final
> wording can be finished quickly once the open gates close. They must not be
> published, tagged, or pointed at as a release. Status source of truth:
> [M6-STATUS.md](M6-STATUS.md) and
> [release-readiness-2027-01-02.md](evidence/m6/release-readiness-2027-01-02.md).

- **Build under discussion:** `draw.voice` working tree on `b5adc45`, source
  fingerprint `c229070749c04d7619697b6ea11b16dd6952a00fd551714f6f6541a05c37ec20`
- **Notes drafted:** 2 January 2027 (UTC)
- **Release state at drafting:** development checkpoint, **not** committed,
  **not** tagged, **not** distributed

---

## What M6 adds

M6 turns the M5 "draw a system" flow into a one-instruction-at-a-time drawing
surface for real architecture conversations. Everything below is in the working
tree and exercised by the software suite; native and physical-speech status is
in **Known limits**.

### Drawing surface

- **Dotted canvas.** A subtle Excalidraw-style dot grid that anchors to board
  coordinates, pans with the content and never creates nodes, changes hit
  testing, dirties the board or consumes Undo. It has a view toggle (**Grid
  on / Grid off**) and is on at launch; presentation view and SVG export stay
  clean.
- **Literal labels.** A lowercase `ram` stays `ram`; a case-only model change is
  preserved or asked again, never silently rewritten. A request for a stacked
  box labelled `DB` stages one logical three-card stack, not three nodes.
- **One supported edit per turn, with approval.** **Commands** stages a plain
  box or a fixed three-card stack directly; **Describe** shows the proposed
  connection and direction, and nothing changes on the board until **Approve**.
  Starting another request, stopping capture or changing modes invalidates the
  previous proposal.
- **Safe automatic re-layout.** When a link cannot fit, the app may show a
  previewed, bounded re-layout of *automatically positioned* nodes only —
  manually placed boxes never move — with the same single **Approve** and **one
  Undo** restoring the whole change ("Board retained until you release
  Approve."). Strict collision, fit and deadline limits are unchanged.
- **Routing and callouts.** Orthogonal routing with bounded search, late bays,
  neutral dashed caption leaders, semantic captions distinct from generated
  arrow handles, and an exact memoised prefix cache that preserves identical
  geometry.
- **Undo / Redo / Fit / Present.** Command-Z undoes one accepted change
  (Shift-Command-Z redoes), Command-0 fits the view, Command-Shift-P toggles the
  presentation view, Command-S / Command-O / Command-E save, open and export
  SVG. An invalid open leaves the board and history untouched.
- **Rename by label.** Nodes, stacks and arrows are addressable by their visible
  label through one shared namespace, with legacy shapes never misrepresented as
  boxes.

### App and runtime

- **One local worker, still.** One launcher (`.venv/bin/python -m drawvoice.app`),
  the pinned Gemma 4 E2B LiteRT NPU worker, no alternate CLI, model selector or
  fallback. The app starts muted; typed use works with the microphone refused.
- **Clean shutdown.** Closing the app now drains the worker it owns, with a
  bounded deadline and a watchable timeout (`item 1`, `e0a1c9eb`). Cancel and
  watchdog callbacks stay non-blocking; an unrelated PID is never signalled.
- **Build identity you can copy.** **About** shows the build ID and offers
  **Copy Build ID** and **Copy Receipt**. Receipts carry checkout, interpreter,
  worker source, expected model hash, launch time, mode, channel and model
  state — never commands, audio or board content. `python -m drawvoice.app
  --ptt` (hold F8), `--review-voice`, `--reveal` and `--size 1280x720|800x450`
  only change interaction or display, never the backend.
- **Explicit, offline provisioning (`runtime-v1`).** The updated checkout has no
  usable worker until it is provisioned on purpose. `scripts/setup.sh --online`
  (renderer) and `scripts/setup-npu.sh --wheelhouse … --model-file …` (worker)
  refuse to overwrite existing content, verify every wheel and the model, and
  leave user boards and caches alone. The developer-Mac
  `--import-installed` path copies the previously qualified 1,247-file
  inventory and never executes the source interpreter.
- **Legacy documents survive.** v1 and v2 boards open without rewriting source
  bytes; numbering continues monotonically; a blank legacy caption on an
  unambiguous edge has a one-edge remediation with Undo. Frozen fixtures ship
  in `tests/fixtures/m6_legacy/`.

### Evidence and tooling shipped alongside

- Offline wheelhouse research and a hash-verified staging fetch.
- A third-party notices **draft** inventory for both Python environments.
- An evolving eval harness (`../../codex-workflow/drawvoice-m6/evals/`) that
  records a ledger line per run against the source fingerprint.

---

## Evidence summary (with numbers)

All counts are from this Mac and this checkout unless stated. Nothing here is a
release acceptance.

| Area | Result | Source |
| --- | --- | --- |
| Source fingerprint | `e0a1c9eb…` on the current dirty tree (39 files, none missing) — unchanged before and after this audit | `drawvoice.build_info._source` |
| Default software suite | **400 ran, 394 passed, 0 failures/errors, 6 opt-in skips**, ~15 s; **403 ran, 397 passed, 6 skips** after restoring `tests/test_m3_continuous_wire.py` (3 tests) on 2 January | [software-e0a1c9eb.md](evidence/m6/software-e0a1c9eb.md); re-verified in the readiness audit |
| Public structural replay | **48/48 unique cells**, 992 turns, 0 failures; Undo / round-trip / SVG all 48/48 | [software-e0a1c9eb.md](evidence/m6/software-e0a1c9eb.md); re-verified |
| Item-1 shutdown/watchdog focus | **12/12**, no skips | [learning.md](../learning.md) line 11; re-verified |
| Offline runner checks | **233/233** (17 coordinator/access, 196 adapter, 20 QA), 49-action plan | `../codex-workflow/drawvoice-m6/evals/latest.md` |
| Evolving adversarial cases | **3/3** (E001 invalid-JSON open, E002 valid open staged until ACK, E003 save/export exact files) | eval ledger entry 1, 2027-01-02 |
| **Earlier build** native matrix (`78565eac`) | 48/48 journeys, 1,040 turns, 1,672 frames, 12 re-layout previews; all workers/watchdogs cleaned up, no swap growth; peak worker RSS 4,356,423,680 bytes | [native-public-78565eac.json](evidence/m6/native-public-78565eac.json) — **superseded for `e0a1c9eb`** |
| **Earlier build** timing (`78565eac`) | warm p95 input-to-visible **1.71–1.76 s** at both sizes and channels (harness timing, not acoustic or click-to-frame) | [native-timing-78565eac.json](evidence/m6/native-timing-78565eac.json) |
| Wheel originals | **48/48** missing archives obtainable and fetched hash-verified; 45 renderer + 3 worker; **62,967,805 bytes**; **0** SHA-256 mismatches → verified original for **65/65 renderer + 9/9 worker** pins | [wheelhouse-availability.md](evidence/m6/wheelhouse-availability.md), [wheelhouse-fetch.md](evidence/m6/wheelhouse-fetch.md) |
| Third-party licence inventory | **74 package rows** (numpy/pillow/psutil counted once per environment); **71/74** ship licence text; 3 flagged without text (`pyobjc-core`, `ai-edge-litert-sdk-apple-coreai-nightly`, `litert-lm-api-nightly`) | [third-party-notices-draft.md](evidence/m6/third-party-notices-draft.md) |
| Same-Mac worker import rehearsal | 1,247 worker files and the exact model verified; overwrite refused | [real-import-rehearsal.json](evidence/m6/real-import-rehearsal.json) |

---

## Known limits (read before announcing anything)

1. **No physical speech run.** The microphone has not been exercised on M6. Both
   reported commands and the six public scripts have only run as typed and
   injected-final input. Nothing here is an acoustic, recognition or
   meeting-readiness claim.
2. **Native Save/Open is blocked.** Every guarded launch on this source ended in
   Computer Use `-10005` and/or loss of window focus before a real Save, SVG or
   Open dialog could be witnessed. All attempts are preserved and uncredited.
   The owner has authorized a stable test-host identity design followed by one
   owner-granted foreground attempt; that gate is still open.
3. **The earlier 48/48 native matrix does not carry over.** The shutdown change
   invalidated native qualification for earlier builds; `78565eac`'s native and
   timing results are history, not evidence for `e0a1c9eb`.
4. **No fresh held-out acceptance.** Independent QA's 48-journey held-out set
   has not run; no spent holdout may be reused.
5. **Distribution is incomplete.** There is no redistributable wheel bundle yet
   (the 48 fetched originals sit in an ignored staging folder, not a bundle), no
   NOTICE file (draft inventory only, no legal review), no approved upstream
   model terms, an undecided `coreai-core==1.0.0` source question, no clean
   install by an independent operator, and **no second physical Mac**.
6. **Nothing is qualified on other hardware.** Tested host is Apple silicon,
   macOS 27.3 arm64, CPython 3.13, ManimGL 1.7.2, Swift 6.4.4. That is a
   reference host, not a proven minimum.
7. **Welcome-screen/ML limits unchanged.** One worker, bounded single-edit
   contract, no arbitrary labels or general meeting transcript processing, no
   model download on launch, no alternate drawing CLI.
8. **The release decision is the owner's.** Publication, tagging, pushing and
   the final "released" wording are owner-controlled and must wait on the
   gates above.

---

## Suggested announcement skeleton (fill only after the gates close)

> draw.voice M6 — draw a real system, one instruction at a time.
> On Apple silicon macOS 27+, draw.voice adds a dotted canvas, literal labels
> (`ram`, a three-card `DB` stack), reviewed connections, safe previewed
> re-layout of automatically placed boxes, copyable build receipts and an
> explicit offline worker installer. Local Gemma 4 E2B on the NPU, one worker,
> one launcher, no cloud.
> Verified on source `e0a1c9eb…`: __ tests, __/48 native journeys on this build,
> physical speech __, clean install on a second Mac __.
> Not included: <whatever remains open at that time>.
