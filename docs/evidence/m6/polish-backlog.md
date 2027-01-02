# draw.voice M6 polish backlog — 2 January 2027

**Closed after audit (2 January 2027, second pass):** NH2 and NH3 are now in
`README.md`; NH6 needed no edit (the caveat already reads "harness timing, not
acoustic latency or click-to-frame evidence" at `docs/M6-STATUS.md:35-37` and
`docs/M6-CHANGELOG.md:108`).

Prioritized, minimal change list from the
[release-readiness audit](release-readiness-2027-01-02.md). Each item names the
file and the exact edit. Nothing here has been applied: this file is a proposal
for the owner. Priority: **P0** = do before committing · **P1** = do before
anyone else reads the tree · **P2** = polish.

Scope note: the source fingerprint `e0a1c9eb…` is the qualified one. **No item
below changes `drawvoice/**`, `tests/**` or any lock file** — every item is a
doc, ignore-rule or leftover-file change, so `e0a1c9eb` stays valid after all
of them. (Restoring deleted tests, MF2, restores *test* files and does not
change the production source fingerprint either.)

---

## A. Must-fix before commit

| ID | Pri | Item | File / exact change |
| --- | --- | --- | --- |
| **MF1** | P0 | Delete the stray backup inside the shipped package | `rm drawvoice/geometry.py.orig` (20,991-byte leftover of an older `geometry.py`). It is untracked, un-ignored, and sits in `drawvoice/`. Then add two lines to `.gitignore`: `*.orig` and `*.rej`. Verify: `git check-ignore -q drawvoice/geometry.py.orig` must now exit 0, and `find . -name '*.orig' -not -path './.venv/*'` prints nothing. |
| **MF2** | P0 | 44 deleted test files (277 test methods) vs `HEAD` are unexplained | Decide per file: `git status --porcelain=v1 \| grep '^\.D' \| grep ' tests/'` → 44 paths. 7 files only touched retired modules (`test_m4_semantic_*`, `test_m2_qa_score.py`) — those deletions are fine. The other 37 (248 methods) import modules that still ship (`board`, `controller`, `voice`, `app`, `geometry`, `planner`, `planner_contract`, `persistence`, `export`, `runtime_guard`), e.g. `tests/test_m2_board.py`, `tests/test_m4_edit_authority.py`, `tests/test_m2_corrections.py`, `tests/test_m1_voice.py`, `tests/test_m3_runtime.py`. Either restore them (`git checkout HEAD -- <path>`, then re-run the default suite and record the new total) **or** write `docs/M6-TEST-RETIREMENT.md` with one line per file: which M6 test supersedes it. Do not commit 42 silent test deletions. |
| **MF3** | P0 | Evidence log is silently excluded from the commit | Repo `.gitignore` gains `!docs/evidence/**/*.log` (the owner's global `~/dotfiles/git/.gitignore_global:28` has `*.log`, which currently swallows `docs/evidence/m6/default-software-2027-01-02.log`). Then `git status` should show the file. Alternative if the log should not be tracked: `docs/M6-STATUS.md:225` drops its log link and points at the JSON only. |
| **MF4** | P0 | Status numbers a reviewer reads first are wrong | `docs/M6-STATUS.md:124` → replace the bullet with "Current default software suite: 400 tests ran, 394 passed, 6 opt-in skips; see evidence/m6/software-e0a1c9eb.md." `docs/M6-STATUS.md:227` → replace with "The 48 missing originals were fetched and hash-verified on 2 January (65/65 renderer, 9/9 worker verified originals; 62,967,805 bytes staged, 0 mismatches): evidence/m6/wheelhouse-availability.md, evidence/m6/wheelhouse-fetch.md, evidence/m6/third-party-notices-draft.md." `docs/M6-STATUS.md:225` → retitle "2 January: isolated software recheck" to "2 January: isolated software recheck at `78565eac` (390 passed of 396)" so it stops claiming the current source. `docs/M6-STATUS.md:32` → "The final default suite passed 390 tests" → "At `78565eac` the default suite ran 396 tests (390 passed, 6 opt-in skips)". |
| **MF5** | P0 | `learning.md` still says no launch is authorized; the owner authorized a design-first path | `learning.md:3` → "**Item 3 is blocked on genuine Computer Use access. Owner decision 2 Jan 2027: design a stable test-host identity first, then one owner-granted foreground attempt. No launch without a new explicit grant.**" `learning.md:34` → "Next: owner chose this. See `docs/evidence/m6/native-access-design.md` (another worker) before proposing the single grant." `learning.md:122` → append "A separate 48-wheel staging wheelhouse now exists at `.local/wheelhouse-staging/` (ignored); nothing was installed and the verified bundle is unchanged." |
| **MF6** | P0 | Broken link in brand-new evidence | `docs/evidence/m6/wheelhouse-availability.md:165` → the path `../M6-PROVENANCE.md` becomes `../../M6-PROVENANCE.md`. |
| **MF7** | P0 | `BUILD-LOG.md` has zero entries for the 2 January stage, against `docs/MILESTONES.md:340` | Append to `docs/BUILD-LOG.md` one section "2 January 2027 (UTC)" listing: source `e0a1c9eb…`; item 1 shutdown drain (12/12, independent review); item 2 default suite 400 ran / 394 passed / 6 skips and replay 48/48 (992 turns); wheelhouse 48/48 fetched, 62,967,805 bytes, 0 mismatches; notices draft 74 rows; eval ledger baseline (394/400, 48/48, 233/233, 3/3). Link each evidence file. Mark native, model, microphone and install as not run. |
| **MF8** | P0 | New evidence files are orphaned from the status doc | Add one "2 January: wheelhouse, notices and eval baseline" section to `docs/M6-STATUS.md` (after line 227) linking `wheelhouse-availability.md`, `wheelhouse-fetch.md`, `third-party-notices-draft.md` and `.local/wheelhouse-staging/STAGING.md`, with the sentence "Originals complete; bundle, NOTICE and installs still open." |
| **MF9** | P1 | Personal absolute path in an evidence appendix | `docs/evidence/m6/wheelhouse-availability.md:230` → replace `"~/Documents/personal/engineering/draw.voice/docs/evidence/m6/offline-wheel-gap.json"` with `"$WORKSPACE/draw.voice/docs/evidence/m6/offline-wheel-gap.json"` (README-level rule from `M6-PROVENANCE.md:17-18`). |

Must-fix in one line each: delete `.orig`; resolve 44 deleted tests; un-ignore
the evidence log; fix four stale status numbers; update `learning.md:3/34/122`;
fix the `wheelhouse-availability.md:165` link; add the 2 January BUILD-LOG
entry; link the new evidence from `M6-STATUS.md`.

---

## B. Should-fix (before anyone outside reads the tree)

| ID | Pri | Item | File / exact change |
| --- | --- | --- | --- |
| SF1 | P1 | README describes the M5 app; users will meet M6 controls they were never told about | `README.md`, in **Draw a connected diagram** (after line 52) add a short "What you will see" list: **Grid on / Grid off** (dotted canvas, view-only, never edits the board), **About** with **Copy Build ID** / **Copy Receipt**, **Present** (⌘⇧P), **Fit** (⌘0), ⌘= / ⌘− zoom, Shift-⌘Z redo, and the **re-layout preview sheet** ("Board retained until you release Approve."). |
| SF2 | P1 | Six opt-in skips with no way to run them | `README.md:59-67` **Checks**: add "The default suite skips six opt-in tests. Enable them explicitly with `DRAWVOICE_TEST_M6_PUBLIC_MATRIX=1`, `DRAWVOICE_TEST_M6_NATIVE=1`, `DRAWVOICE_TEST_M6_NATIVE_MATRIX=1`, `DRAWVOICE_TEST_M6_GEOMETRY=1`, `DRAWVOICE_TEST_M6_PRIVATE_NATIVE=1`, `DRAWVOICE_TEST_GRID_GL=1`; none loads a model or opens a window unless its name says native." |
| SF3 | P1 | README never links the M6 status/provenance/owner docs | `README.md:12-14`: add a line: "Current evidence and open gates: `docs/M6-STATUS.md` · `docs/M6-OWNER-ACCEPTANCE.md`." |
| SF4 | P1 | COMMANDS.md under-describes shipped M6 behaviour | `docs/COMMANDS.md:11` → add two sentences: "**Commands** also stages a fixed three-card stack when you ask for a stacked box. If a link cannot fit, the app may show a preview of moving only automatically placed boxes; manually placed boxes never move, the board is retained until you release **Approve**, and one Undo restores everything." |
| SF5 | P1 | Stale CLI sentence in COMMANDS.md | `docs/COMMANDS.md:15` → replace "The local candidate retires the rules-based CLI. It exits without reading input or writing an SVG. Use the native app for drawing and export." with "The native app is the only interface. There is no drawing CLI: earlier experimental command-line drafts are archived, not shipped." |
| SF6 | P1 | Eight links to deleted files | `docs/MILESTONES.md:104` → drop the `../drawvoice/baseline.py` link and the `../scripts/draw-cli.py` link from the sentence (keep `board.py`). `docs/BUILD-LOG.md:223,227,234,251`, `docs/M3-CHANGELOG.md:117`, `docs/SYSTEMS-VOCABULARY.md:37` → append "(archived; removed from the tree)" to the link text or convert to plain code spans so the scanner is clean. |
| SF7 | P1 | MILESTONES M6 status cell lists the wrong open gates | `docs/MILESTONES.md:29` → change the status cell text to "`In development` (M6-STATUS.md): native Save/Open qualification, held-out acceptance, speech and distribution remain open". |
| SF8 | P1 | Provenance doc predates the wheelhouse work | `docs/M6-PROVENANCE.md:48` Licenses row → append "Draft inventory: `evidence/m6/third-party-notices-draft.md` (74 rows, 71/74 with licence text; 3 flagged)." `:52-54` → append "Originals now cover 65/65 renderer and 9/9 worker pins (`evidence/m6/wheelhouse-fetch.md`); a bundle and NOTICE file do not exist yet." |
| SF9 | P1 | Gap manifest still reads as the current state | `docs/evidence/m6/offline-wheel-gap.txt` / `.json` → do not edit the data; add a first line / new key `"status": "pre-fetch snapshot; all 48 resolved — see wheelhouse-fetch.json"`, or reference it only as history from `M6-STATUS.md:227`. |
| SF10 | P1 | M6-STATUS remaining-gate 1 is superseded by its own line 23 | `docs/M6-STATUS.md:157-165` → merge into gate 2: "Re-observe the automatic re-layout preview natively on `e0a1c9eb`; 12 previews were observed on `78565eac`." |
| SF11 | P2 | No M6 changelog exists although M1–M5 each have one | Add `docs/M6-CHANGELOG.md` (or a M6 section in `docs/BUILD-LOG.md`, MF7) from [release-notes-draft.md](release-notes-draft.md) once the gates close. |
| SF12 | P2 | `learning.md` is untracked and un-ignored with internal ops notes | Decide: commit it as the working log, or add `learning.md` to `.gitignore` and move it under `.local/`. The file contains `/private/tmp/...` paths, PIDs and Computer Use operator notes. |
| SF13 | P2 | Evidence weight in the repo | `docs/evidence/m6/**` carries 50 PNGs (~4.9 MB). Decide whether the frames stay in git (they are the native receipts) or the commit keeps JSON/MD and points at the app-owned qualification folder, as `M6-STATUS.md:26-27` already does for `78565eac`. |

---

## C. Nice-to-have

| ID | Item | File / exact change |
| --- | --- | --- |
| NH1 | `.gitignore` hardening | Append `.coverage`, `.ruff_cache/`, `.mypy_cache/`, `*.egg-info/`, `*.swp`, `/*.whl`, `.idea/`, `.vscode/` to `.gitignore`, and keep the `!docs/evidence/**/*.log` negation from MF3. |
| NH2 | README failure guidance | In **Try it**, add one line: "If the worker is not provisioned the app still opens muted and shows the missing prerequisite; nothing is downloaded on launch." |
| NH3 | README's example SVG note | Add "(the `docs/example.svg` file is a rendered illustration, not a reopenable board; reopenable fixtures live in `tests/fixtures/m6_legacy/`)." |
| NH4 | Eval ledger skip names | In `../codex-workflow/drawvoice-m6/evals/run_evals.py`, the skip list records two skip *reasons* ("Scene-group rendering…", "Check the pinned renderer…") where `test_m6_grid.OffscreenGL.*` test names belong. Parse `unittest`'s `skipped` entries as `(test name, reason)` — runner-side, frozen file, do it only in the runner's own change window. |
| NH5 | M6 owner-checks cross-link | `docs/M6-OWNER-ACCEPTANCE.md:26` link the wheelhouse evidence next to the provenance link: `evidence/m6/wheelhouse-availability.md` · `evidence/m6/wheelhouse-fetch.md`. |
| NH6 | Timing wording | Wherever 1.71–1.76 s is quoted (`M6-STATUS.md:34-36`), keep the existing caveat "harness timing, not acoustic or click-to-frame"; add the same words to the release notes (already there). |
| NH7 | `docs/M6-OFFLINE-ACCEPTANCE.md:97` "At review time…" | Leave as history, but add "(historical — the runtime no longer resolves the shared cache; see M6-PROVENANCE §4)" so a new reader does not look for `~/.cache/ai-pr-review` at runtime. |

---

## D. Owner-only (no agent can close these)

| ID | Decision or action | Why only the owner | Unblocks |
| --- | --- | --- | --- |
| OO1 | **Commit path:** local commit → push → release, only after the polish backlog is applied | Owner said "no commit yet — finish the polished app first, then local commit → push to origin → M6 release" (2 Jan) | MF1–MF9 must land first |
| OO2 | **`coreai-core==1.0.0` provenance:** accept the identical PyPI wheel as the source, or require only the local build | It changes what the lock/provenance claims; the wheel scientist flagged it in `wheelhouse-availability.md` "Caveats and owner decisions" | M6.0 bundle |
| OO3 | **Item 3 live attempt:** read `docs/evidence/m6/native-access-design.md`, then grant one foreground window and approve the Computer Use card promptly | Computer Use approval is per app and must be granted live | Item 3 → item 4 |
| OO4 | **Physical speech (item 5):** consent to the mic, run the two literal commands and six public scripts, record first attempts | Explicit consent required; no agent may enable the mic | Item 5 |
| OO5 | **Distribution decision:** approve assembling a wheel bundle + NOTICE from the 65+9 verified originals, and name the second Mac + independent operator | Redistribution and licensing are owner/legal decisions | M6.0/M6.1/independent distribution |
| OO6 | **Model terms:** review and approve the exact upstream Gemma 4 E2B licence for redistribution | Legal acceptance, not an engineering check | M6.0 NOTICE |
| OO7 | **Trusted test-host identity:** approve the stable identity design that trades fresh-per-run bundle IDs for a reusable grant | Security-relevant identity choice | Item 3 |
| OO8 | **`learning.md` and evidence PNGs:** decide what ships in git (SF12, SF13) | Repo-history and privacy preference | final commit contents |
| OO9 | **Global `*.log` ignore:** the rule lives in the owner's dotfiles (`~/dotfiles/git/.gitignore_global:28`); the repo negation (MF3) is the agent-safe fix | Owner's global config | MF3 |

---

## Suggested order of work

1. **MF1** delete `.orig` (1 min).
2. **MF2** decide the deleted tests (the only large item; start here because it
   may change the suite total that MF4 and MF7 quote).
3. **MF3 + MF8 + MF6** gitignore, status links, link fix (5 min).
4. **MF4 + MF5 + MF9** stale numbers, `learning.md` decision, path redaction (10 min).
5. **MF7** BUILD-LOG entry with final counts (10 min).
6. **SF1–SF10** docs (30–40 min).
7. Re-run the readiness audit's verification block (`default suite`, focused
   12, replay 48/48, fingerprint `e0a1c9eb`, link scan = 0 broken, stray scan = 0)
   and attach the result to the commit message.
8. Hand OO1–OO9 to the owner; do not commit until OO1 is given.
