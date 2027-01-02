# draw.voice M6 release-readiness audit — 2 January 2027

**Status: read-only audit. Not an acceptance result and not a release declaration.**
M6 is **not release-ready**. This document scores every M6 gate, lists the
statements that are stale or inconsistent, lists what must not be committed,
and checks the user-facing docs against shipped behaviour. Companion documents:
[draft release notes](release-notes-draft.md) and
[polish backlog](polish-backlog.md). Nothing was installed, committed, staged,
pushed, or launched; no GUI, model or microphone ran.

## What was audited

| Item | Value |
| --- | --- |
| Repository | `draw.voice/` (own git repo) |
| `HEAD` | `b5adc45268f5c89eab3c9db80cb3bb567c24664d` (M5 checkpoint), dirty |
| Dirty paths (`git status --porcelain=v1`) | **188** = 97 deleted, 41 modified, 50 untracked entries (164 files with `-uall`) |
| Qualified source | `e0a1c9ebc553882d62c4fd3a40ff00f29c97d184582c358099d5aac5321cbf46` |
| Source fingerprint on the current tree | **`e0a1c9eb…` — matches** (39 files, none missing), verified by `drawvoice.build_info._source(Path.cwd())` |
| Evidence date | 2027-01-02 (UTC) |
| Runner / QA | `../codex-workflow/drawvoice-m6/` (not modified by this audit) |

### What this audit re-ran itself (all under an isolated `$TMPDIR` HOME/TMP)

| Check | Command | Result |
| --- | --- | --- |
| Default software suite | `.venv/bin/python -B -X pycache_prefix=/dev/null -m unittest discover -s tests` | **Ran 400 tests, OK (skipped=6)**, 14.993 s — matches [software-e0a1c9eb.md](software-e0a1c9eb.md) and the eval ledger baseline |
| Item-1 focused shutdown/watchdog tests | `.venv/bin/python -B -m unittest discover -s tests -p "test_m6_*py" -k PlannerClose -k Watchdog -v` | **Ran 12 tests, OK**, 0.150 s — matches `learning.md:11` |
| Public 48-cell structural replay | the inline script in [software-e0a1c9eb.md](software-e0a1c9eb.md) | **48/48 cells, 992 turns, 0 failures**; `recovery` (Undo/round-trip/SVG) all true |
| Source fingerprint | `build_info._source(Path.cwd())` | `e0a1c9eb…`, 39 files, `missing=[]` |
| Markdown links (46 docs) | relative-link existence scan | 9 broken, 1 git-ignored target (see §3) |
| Stray-artifact scan | `*.orig *.rej *.bak .DS_Store *~ *.pyc __pycache__` | 1 real stray (`geometry.py.orig`), rest covered by `.gitignore` |

Skipped by this audit: the GUI, the model, the microphone, the native
Computer Use qualifier, `scripts/setup*.sh`, and the runner's 233 offline checks
(last recorded green in `../codex-workflow/drawvoice-m6/evals/latest.md`).

---

## 1. Gate scoreboard

Legend: **DONE** = recorded with evidence for the current source · **PARTIAL** =
some evidence exists, gate definition not met · **BLOCKED** = waiting on access
or consent · **OPEN** = not started.

| Gate | Status | What is proven | What is open | What closes it | Evidence |
| --- | --- | --- | --- | --- | --- |
| **Item 1** — shutdown drains its owned worker | **DONE** (`e0a1c9eb`) | Old race reproduced with a fake child; bounded wait on owned retirement; focused suite 12/12 (re-verified by this audit); independent read-only review passed; app ignores the return value; timeout stays visible in `memory_receipt` | Native credit (not part of this gate) | Nothing — maintain as regression (`tests/test_m6_planner_close.py`, `tests/test_m6_runtime_watchdog.py`) | `learning.md:9-11`; re-run 12/12 |
| **Item 2** — recheck app behaviour on the resulting source | **DONE** (`e0a1c9eb`, software only) | Default suite 400 ran / 394 passed / 6 opt-in skips; 48/48 structural cells; literal `ram`, three-card `DB`, directed links, approval, automatic-node re-layout, one-step Undo, Save/Open/SVG on disposable files, invalid Open leaves the board unchanged | These are software checks — no native dialog, model or microphone credit | Nothing for the software scope; native dialog behaviour is item 3 | `learning.md:20-26`, [software-e0a1c9eb.md](software-e0a1c9eb.md); re-verified above |
| **Item 3** — qualify real app Save/Open natively | **BLOCKED** | Offline prep only: 233/233 runner checks, freeze hashes, inert tests. Repeated live attempts (R1/R2/R3, two guarded retries, prewarm) all stopped at Computer Use `-10005` / focus loss; every attempt is preserved, uncredited, and cleaned up | Any genuine native window + dialog evidence on `e0a1c9eb`. **All earlier native qualification (48/48 on `78565eac`) is invalidated for this source** (`learning.md:7`, `M6-STATUS.md:11`) | Owner authorized (2 Jan) a **stable test-host identity design first**, then **one owner-granted foreground attempt**. Design file `docs/evidence/m6/native-access-design.md` is being written by another worker — do not duplicate. Closing needs 49/49 public actions, real Save/SVG/Open dialogs, two independent reviews | `learning.md:28-106`; `M6-STATUS.md:13-67`; `native-*.json` |
| **Item 4** — fresh held-out M6 acceptance | **OPEN** (blocked behind item 3) | Only preparation: strict 48-journey preflight, 18 synthetic QA checks offline | 48 fresh unseen journeys on the frozen build with zero unsafe edits; independent QA owns cases and scoring; no spent holdout may be reused | Item 3 pass → freeze app+runner → independent QA custody → 48/48 with visual review | `learning.md:108-112`; `strict-48-preflight.json` |
| **Item 5** — physical speech | **BLOCKED** (owner-only) | Nothing; no microphone run on M6 | Both literal commands (`draw a box labelled ram`, `draw a stacked box with label DB`) and one full public script per design by a consenting owner | Owner runs [M6-OWNER-ACCEPTANCE.md](../../M6-OWNER-ACCEPTANCE.md) §Physical speech and records first attempts | `learning.md:114-118`; `M6-OWNER-ACCEPTANCE.md:7-22` |
| **M6.0** — provenance and packaging | **PARTIAL** (moved forward 2 Jan) | Manifest, pins, tested-host inventory and ownership/rollback rules: [M6-PROVENANCE.md](../../M6-PROVENANCE.md). Lock hashes confirmed: renderer `516aeb59…`, worker `a60937c6…`. **Packaging blocker removed**: 48/48 missing originals obtainable and fetched hash-verified (45 renderer + 3 worker, 62,967,805 bytes, 0 SHA-256 mismatches); verified original now exists for **65/65 renderer + 9/9 worker** pins. License inventory drafted: 74 package rows, 71/74 ship licence text; 3 flagged (`pyobjc-core`, `ai-edge-litert-sdk-apple-coreai-nightly`, `litert-lm-api-nightly`) | No redistributable bundle has been assembled; the **NOTICE file does not exist** (draft only, no legal review); model terms unapproved; `coreai-core==1.0.0` source provenance undecided (PyPI bytes equal the locally built pin); the 48 fetched archives sit in the **ignored** `.local/wheelhouse-staging/`, not in a shippable bundle | Owner decision + build the bundle from the 65+9 verified originals; write NOTICE from the 74-row inventory incl. the 3 flagged rows; decide `coreai-core` source; update M6-PROVENANCE with the new evidence | [wheelhouse-availability.md](wheelhouse-availability.md), [wheelhouse-fetch.md](wheelhouse-fetch.md), [third-party-notices-draft.md](third-party-notices-draft.md), `M6-PROVENANCE.md:39-54` |
| **M6.1** — baseline install smoke | **OPEN** | Only the synthetic temp-HOME offline-install audit (6 checks in the default suite) and the same-Mac `--import-installed` rehearsal, 1,247 files verified, overwrite refused ([real-import-rehearsal.json](real-import-rehearsal.json)) | No clean install by an independent operator from the public instructions; no cold offline run of the documented launcher with real weights | After a frozen bundle: independent operator, offline, documented launcher only — muted boot, explicit provisioning, CPU box, Undo, save/reopen/SVG | `M6-OFFLINE-ACCEPTANCE.md:90`; `M6-PROVENANCE.md:116-125` |
| **M6.2** — document compatibility and lifecycle | **PARTIAL** | Frozen legacy fixtures now exist: `tests/fixtures/m6_legacy/` (v1 + v2 boards, `expected-topology.svg`, `SHA256SUMS`, README) exercised by 3 tests (reverse/blank-caption/duplicate names/number continuation, exact blank-edge remediation + Undo, invalid legacy input never changes source bytes or live board); rollback/reinstall/removal exercised synthetically | Fixture files are untracked; no replay against a provisioned real worker; lifecycle checks remain synthetic (inert artefacts, stubbed Swift build) | Commit fixtures; run the same clone-and-compare on a real provisioned install during M6.1/M6.3 | `tests/fixtures/m6_legacy/README.md`, `tests/test_m6_offline_install_audit.py:222-320` |
| **M6.3** — full workflow | **OPEN** | Software-level identity/rename/undo/export coverage (`test_m6_identity_workflow.py`, 8 tests) | Fresh sessions with real local Gemma on a clean install: unnamed node/arrow, refer/rename by label, correction, no change before approval, one Undo, export/reopen — scored apart from box smoke | Needs M6.1 plus a live model session; no acoustic claim without item 5 | `M6-OFFLINE-ACCEPTANCE.md:92` |
| **Independent distribution decision** | **OPEN** (owner + independent) | Nothing beyond the local archive inventory and wheelhouse research | Two independently executed clean installs, one on **another supported physical Mac**; offline receipts from both; a second temp HOME is a rehearsal only | Owner chooses the bundle/distribution path, then two clean-install receipts | `M6-OFFLINE-ACCEPTANCE.md:93`; `M6-OWNER-ACCEPTANCE.md:24-36` |
| *Evolving eval harness (supporting, not an M6 gate)* | **Baseline green** | Ledger entry 1 on `e0a1c9eb`: default 394/400 (+6 skips), replay 48/48, runner checks 233/233, 3 adversarial cases E001–E003 pass; no fingerprint change | Only one ledger entry so far; runner skip-name list records two skip *reasons* instead of test names (see backlog) | Keep adding cases per `codex-workflow/drawvoice-m6/evals/CASES.md` | `../codex-workflow/drawvoice-m6/evals/latest.md`, `eval-ledger.jsonl` |

**Bottom line.** Software gates for `e0a1c9eb` are green and reproducible. The
four gates that stand between this tree and "released" — item 3 native, item 4
held-out, item 5 speech, and the distribution decision — are all outside what
software tests can prove, and three of the four need the owner or an independent
operator.

---

## 2. Stale or inconsistent statements

Counted: **16** (10 stale numbers/claims in §2 + the 6 wrong or broken link rows in §3).
Each row is `file:line` → what it says → what is true → the one-line fix.

| # | Location | Says | Reality | Recommendation |
| --- | --- | --- | --- | --- |
| 1 | `docs/M6-STATUS.md:124` | "Current default software suite: **349 tests, 344 passed and 5 opt-in skips**." | Current source runs **400 tests, 394 passed, 6 opt-in skips** | Replace with 400/394/6 and cite `software-e0a1c9eb.md`, or delete the bullet — it is two checkpoints old. |
| 2 | `docs/M6-STATUS.md:225` | "**The current source** passed **390** default software tests … [Log]" | That evidence JSON is `source_sha256: 78565eac…` (discovered 396, passed 390) — the *previous* checkpoint, not `e0a1c9eb`; the linked `.log` is **git-ignored** (see §3) | Retitle the section to the 78565eac checkpoint, link `software-e0a1c9eb.md` as current, and make the log committable. |
| 3 | `docs/M6-STATUS.md:227` | "A fresh local-only archive search **still verified 20/65 renderer and 6/9 worker wheels. The missing originals remain** listed in the gap manifest." | 48/48 missing originals were fetched and hash-verified 2 Jan; a verified original now exists for **65/65 renderer + 9/9 worker** | Replace with the availability/fetch outcome and link `wheelhouse-availability.md`, `wheelhouse-fetch.md`, `third-party-notices-draft.md`. |
| 4 | `docs/M6-STATUS.md:32` | "The **final** default suite passed 390 tests with 6 opt-in skips" | 390 was the 78565eac checkpoint; current is 400/394/6 | Say "at 78565eac the default suite ran 396 tests (390 passed, 6 skips)". |
| 5 | `docs/M6-STATUS.md:157-165` (Remaining gate 1) | Reads as if no native re-layout preview has ever been observed ("actual native preview … remain open") | The 78565eac matrix **did** observe 12 re-layout previews (`M6-STATUS.md:23`); what is missing is the preview on the current source | Fold gate 1 into gate 2 ("re-layout native preview again on `e0a1c9eb`"). |
| 6 | `docs/M6-STATUS.md` (whole file) | No mention of the 2 Jan packaging work | `wheelhouse-availability.md`, `wheelhouse-fetch.md`, `third-party-notices-draft.md` and `.local/wheelhouse-staging/` exist and are cited nowhere in the status, provenance, learning or README docs | Add a short "2 January: wheelhouse and notices" section linking the three files and the staging path. |
| 7 | `learning.md:3` | "**No further launch is authorized.**" | Owner answered on 2 Jan: design a stable test-host identity first, then **one owner-granted foreground attempt** | Update the header to the owner's decision; keep "no launch without a new grant". |
| 8 | `learning.md:34` | "Next: **if the owner chooses**, assess a stable dedicated test-host identity…" | The owner chose it | Reword to "Owner chose this; see `docs/evidence/m6/native-access-design.md`" once that file lands. |
| 9 | `learning.md:120-122` | "The verified wheelhouse is left as-is; **no install rehearsal is authorized by this queue**" and its distribution paragraph reads as if nothing was fetched | 48 hash-verified originals now sit in `.local/wheelhouse-staging/` (authorized separately); the verified bundle itself is still untouched | Add one line: staging wheelhouse exists under `.local/`; nothing installed; the verified bundle is unchanged. |
| 10 | `learning.md` (queue body) | No record of the eval harness, the notices draft or the staging fetch | All three landed 2 Jan from this warp | Add a short "2 January supporting work" block, or point at `M6-STATUS.md`. |
| 11 | `docs/BUILD-LOG.md` (end of file) | Last entry is the 78565eac native matrix; **zero mentions of `e0a1c9eb`** | Item 1 shutdown fix, item 2 400-test recheck, the 48-cell replay, wheelhouse availability/fetch, notices draft and the eval baseline are all unrecorded — against the rule in `docs/MILESTONES.md:340` | Add one "2 January 2027" BUILD-LOG section with the counts and evidence links (see backlog). |
| 12 | `docs/MILESTONES.md:29` | M6 status cell: "…**: dense layout, native and offline gates remain open**" | Dense layout was addressed and the 48/48 matrix passed on 78565eac; what is actually open is native qualification on the current source, held-out acceptance, speech and distribution | Reword the cell to the four real open gates. |
| 13 | `docs/M6-PROVENANCE.md:48` (Licenses row) and `:52-54` | "A redistributable, complete wheel bundle with its notices remains an independent prerequisite" / "Review … all third-party notices before redistribution; approval not established" | Still true as *approval*, but now a 74-row draft inventory and a complete set of verified originals exist | Link `third-party-notices-draft.md`, `wheelhouse-fetch.md` and say "originals complete; bundle and NOTICE not built; `coreai-core` source undecided". |
| 14 | `docs/M6-OFFLINE-ACCEPTANCE.md:17-18` vs shipped app | Nothing here is *wrong*, but the delivered app now shows Grid on/off, About with Copy Build ID / Copy Receipt, Present and Fit, and a re-layout approval sheet — **none of it is documented** in README or COMMANDS | Shipped UI outruns the user docs | Document these in README (see backlog should-fix). |
| 15 | `docs/COMMANDS.md:11` | "**Commands** can automatically add **one supported technical box** at a time." | The M6 Commands lane also stages the fixed three-card stack, and an approved link may now show a **previewed automatic re-layout** sheet ("Board retained until you release Approve.", `drawvoice/app.py:1143`) | Add one sentence each for stacks in Commands and the re-layout approval. |
| 16 | `docs/COMMANDS.md:15` | "The local candidate retires the rules-based CLI. It exits without reading input or writing an SVG." | Written as if a CLI candidate still shipped; there is no CLI in the tree (`scripts/draw-cli.py` is deleted in this dirty tree) and README:4 says there is no alternate CLI | Rewrite as "The app is the only interface; there is no drawing CLI." |

---

## 3. Broken and ignored link targets

Scanned all 46 markdown files in the repo (README, `learning.md`, `docs/**`);
9 broken relative links and 1 link to a git-ignored file.

| Location | Link | Problem | Fix |
| --- | --- | --- | --- |
| `docs/evidence/m6/wheelhouse-availability.md:165` | `../M6-PROVENANCE.md` | Wrong depth — resolves to `docs/evidence/M6-PROVENANCE.md` | `../../M6-PROVENANCE.md` (new file, fix before commit) |
| `docs/M6-STATUS.md:225` | `evidence/m6/default-software-2027-01-02.log` | File is excluded by the owner's global `*.log` ignore → would not be committed | See .gitignore gap #1 in §4 |
| `docs/MILESTONES.md:104` | `../drawvoice/baseline.py`, `../scripts/draw-cli.py` | Both files deleted in this dirty tree | Retarget to `drawvoice/board.py` / delete the CLI reference |
| `docs/BUILD-LOG.md:223`, `:234`, `:251` | `docs/evidence/m3/archive/legacy-mode-*/native_m3_*.py` | Deleted archived files | Mark as "archived, removed from tree" or restore the two files |
| `docs/BUILD-LOG.md:227` | `../tests/test_m3_label_first.py` | Deleted test file | Same as above |
| `docs/M3-CHANGELOG.md:117` | `../tests/test_d_independent_flow.py` | Deleted test file | Same |
| `docs/SYSTEMS-VOCABULARY.md:37` | `../drawvoice/design_vocabulary.py` | Deleted module | Same (or point to the M3 changelog note) |

All eight deletion-caused links are stale references to code removed in this
dirty tree — they are symptoms of the 97 deletions in §4, not new breakage.

---

## 4. Files that must not be committed (and .gitignore gaps)

### 4.1 Stray files

| Path | Finding | Action |
| --- | --- | --- |
| `drawvoice/geometry.py.orig` | **Untracked and NOT ignored.** 20,991-byte leftover of an older `geometry.py` (differs from the shipping file: no `OrderedDict`/`Lock`/`monotonic` imports, no `padded_span`, older polyline logic). It sits inside the shipped package directory | **Delete before any commit.** Never add `*.orig` by accident |
| `tests/fixtures/m6_legacy/` | Legitimate and wanted: 5 files (`README.md`, `legacy-v1.drawvoice.json`, `legacy-v2.drawvoice.json`, `expected-topology.svg`, `SHA256SUMS`), 20 KB, consumed by `tests/test_m6_offline_install_audit.py:222` | Keep — it is the M6.2 frozen fixture set |
| `learning.md` | Untracked and **not** ignored. It is an internal agent work queue: local `/private/tmp/dv-m6-*` paths, PIDs, Computer Use operator notes, "Friday" references. Nothing here is secret, but it is not user-facing | Owner decision: commit as the working log, or move under `.local/` / ignore it |
| `.local/wheelhouse-staging/` (49 files, 62 MB) | Correctly ignored via `.local/`; contains the 48 fetched wheels + `STAGING.md` | Must stay out of the commit; lives only on this Mac |
| `build/`, `__pycache__/`, `.venv/`, `posts/` | Present on disk, all ignored | No action |
| `.DS_Store` | None present in the working tree; already ignored | No action |
| `docs/evidence/m6/**` PNGs | 50 PNG frames, ~4.9 MB total in `docs/evidence/m6/` | Owner decision: commit as evidence, or keep only JSON/MD in git |
| Secrets scan (`sk-`, `ghp_`, `AKIA`, `api_key=`) over docs, tests, `drawvoice/`, `scripts/`, `learning.md` | No matches | No action |
| Personal absolute path | `docs/evidence/m6/wheelhouse-availability.md:230` embeds `~/Documents/personal/engineering/…` in an appendix script | Replace with `"$WORKSPACE/draw.voice/docs/evidence/m6/offline-wheel-gap.json"` (M6-PROVENANCE:17-18 says absolute paths should be redacted before sharing) |

### 4.2 `.gitignore` coverage

Current `.gitignore` (12 lines): `.venv/`, `__pycache__/`, `.pytest_cache/`,
`build/`, `.cache/`, `*.litertlm`, `*.gguf`, `*.pyc`, `.DS_Store`, `.local/`,
`/posts/`. Verified with `git check-ignore -v`.

| Gap | Why it matters | Proposed line |
| --- | --- | --- |
| 1. `*.log` is ignored **globally** (`~/dotfiles/git/.gitignore_global:28`), not by this repo | `docs/evidence/m6/default-software-2027-01-02.log` — the log linked from `M6-STATUS.md:225` — is silently excluded from `git add`; the same applies to `docs/evidence/m4/unblock/*.log` | Add `!docs/evidence/**/*.log` (parent dirs are not ignored, so the negation works) |
| 2. `*.orig` not ignored | `drawvoice/geometry.py.orig` is exactly the leftover that would slip in | Delete the file **and** add `*.orig` / `*.rej` |
| 3. No coverage for common tool droppings | `.coverage`, `.ruff_cache/`, `.mypy_cache/`, `*.egg-info/`, `.idea/`, `.vscode/`, `*.swp` are all unignored | Add them, or accept the risk explicitly |
| 4. `*.whl` not ignored (only `build/` and `.local/` are) | A wheel accidentally downloaded into the repo would be committed | Optional: `/*.whl` (root only, so fixtures stay unaffected) |

---

## 5. The largest untracked risk: 44 deleted test files

`git status` shows **97 deleted paths**, of which **44 are under `tests/`**
(42 test modules plus `tests/historical/` pair and 3 helper scripts). Measured
from `HEAD` (`git show HEAD:<path>`, no checkout):

| Measure | `HEAD` b5adc45 | Working tree |
| --- | ---: | ---: |
| Test files matching `test_*.py` | 59 | 47 (20 kept from HEAD + 27 new `test_m6_*` / `test_single_runtime` / `test_approval_swap_independent`) |
| `def test_` methods | 441 | 400 |
| Methods in the 44 deleted files | **277** | — |
| Methods added by M6 files | — | **235** |

Of the 44 deleted files, **7** (29 methods) only imported modules that no longer
exist (retired M4 semantic/embedding experiments) — those deletions are clearly
intentional. The other **37 files (248 methods)** import modules that still ship:
`board`, `controller`, `voice`, `app`, `geometry`, `planner`, `planner_contract`,
`persistence`, `export`, `runtime_guard`. Examples:
`tests/test_m2_board.py` (8), `tests/test_m4_edit_authority.py` (24),
`tests/test_m2_corrections.py` (12), `tests/test_m1_voice.py` (14),
`tests/test_m4_clarification_controller.py` (14),
`tests/test_m3_runtime.py` (5, `runtime_guard`, which only 2 remaining test
files touch).

The default suite is green at 400, so nothing currently fails. But this audit
cannot confirm that the removed 248 methods are redundant with the kept/M6
coverage, and a reviewer will immediately notice that 42 test files vanish from
the diff. **Do not commit until each deletion is either restored or justified in
one line** (see backlog must-fix #2). This is the single biggest risk to a
"polished release" commit.

---

## 6. Polished-app checks: docs vs shipped behaviour

Everything below was verified by reading source and running the software suite —
no GUI. The parts that are *accurate* are listed first so the backlog stays
scoped.

**Accurate as written**

- README:31 `.venv/bin/python -m drawvoice.app` is the single launcher; matches `M6-PROVENANCE.md:11`.
- README:37-38 `--ptt`, `--review-voice`, `--reveal`, `--size` all exist with those exact names (`drawvoice/app.py:32-35`); `--size` choices are `1280x720` (default) and `800x450`.
- README:34-36 starts muted, Mic toggle, Escape/Stop ends capture, focus change stops capture — matches `drawvoice/app.py:130` (`MIC OFF` initial badge) and `app.py:489-492`.
- README:51-52 Command-Z undo / Command-S save / Command-O reopen / Command-E export — all bound in `app.py:504-514` (Shift-Cmd-Z is Redo, undocumented but harmless).
- README:9 "Apple silicon macOS 27 or later" matches `M6-PROVENANCE.md:43` (tested macOS 27.3 arm64).
- README:19-20 `./scripts/setup.sh --online` and `./scripts/setup-npu.sh --wheelhouse … --model-file …` match the usage strings in `scripts/setup.sh:5` and `scripts/setup-npu.sh:5`.
- README:62 `.venv/bin/python -B -m unittest discover -s tests` runs and passes (400 ran, OK, 6 skips).
- `M6-OWNER-ACCEPTANCE.md:9-14` matches shipped behaviour: About shows a build ID with **Copy Build ID** and **Copy Receipt** (`app.py:410-418`), the canvas really is dotted at launch (`DotGrid.enabled = True`, `drawvoice/grid.py:67`), and the badge reads **MIC OFF**.
- `M6-OWNER-ACCEPTANCE.md:15-16` public script location exists: `tests/m6_support/public/` has `youtube`, `uber`, `vllm`, `ray`, `netflix`, `stripe` `.json` + `.dot` + `SHA256SUMS`.
- `M6-PROVENANCE.md:44,46` lock SHA-256 values both match the files on disk (`shasum -a 256`).
- `LICENSE` is MIT, "Copyright (c) 2026 Mohit Pal Singh" — matches the notices draft.

**Drifted or missing (see backlog)**

- README never mentions the M6 canvas at all: **Grid on/off** button (`app.py:1098`), **About**, **Present** (Cmd-Shift-P), **Fit** (Cmd-0), zoom keys, or the re-layout approval sheet. The docs read as the M5 app.
- README "Checks" gives no hint that six tests are opt-in, nor which variables enable them (`DRAWVOICE_TEST_GRID_GL`, `DRAWVOICE_TEST_M6_NATIVE`, `DRAWVOICE_TEST_M6_NATIVE_MATRIX`, `DRAWVOICE_TEST_M6_PUBLIC_MATRIX`, `DRAWVOICE_TEST_M6_GEOMETRY`, `DRAWVOICE_TEST_M6_PRIVATE_NATIVE`). A reader sees `skipped=6` and has no way to run them.
- README never points at `docs/M6-STATUS.md`, `M6-PROVENANCE.md` or `M6-OWNER-ACCEPTANCE.md` from the top-level flow; a user provisioning a worker has to find the provenance link mid-paragraph.
- COMMANDS.md describes the M5 contract only (see §2 rows 15-16): no stack in Commands, no re-layout preview, stale CLI sentence.
- `docs/example.svg` is still an illustration, not a reopenable board; M6.2 now has real fixtures in `tests/fixtures/m6_legacy/`, so the docs could point there.

---

## 7. Release verdict

| Question | Answer |
| --- | --- |
| Can this tree be committed as the M6 checkpoint once the must-fix backlog is done? | **Yes**, as a **dirty-work checkpoint that says "M6 in development"** — source `e0a1c9eb`, 400/394/6, replay 48/48. |
| Can M6 be declared released? | **No.** Item 3 (native Save/Open) is blocked, item 4 (held-out 48) and item 5 (physical speech) have not run, and the distribution decision plus two clean installs (one other Mac) are open. |
| What would embarrass us most at release? | (1) committing 42 deleted test files without justification; (2) committing `drawvoice/geometry.py.orig`; (3) a status doc that says 349 tests and "the missing originals remain" after both were resolved on 2 Jan; (4) user docs that do not describe the grid, About or re-layout approval that users will actually see. |

## 8. Exact commands used for this audit

Run from `draw.voice/`; all with `HOME` and `TMPDIR` pointed at a private
`$TMPDIR/dvaudit/…` directory so no user state was touched.

```sh
git rev-parse HEAD
git status --porcelain=v1 | awk '{print substr($0,1,2)}' | sort | uniq -c
git status --porcelain=v1 -uall | grep '^??' | wc -l
git check-ignore -v docs/evidence/m6/default-software-2027-01-02.log \
  docs/evidence/m4/unblock/u0-tests.log drawvoice/geometry.py.orig \
  tests/fixtures/m6_legacy/ .pytest_cache/x .coverage build/x.whl
find . -path ./.venv -prune -o -path ./.git -prune -o -path ./.local -prune \
  -o \( -name '*.orig' -o -name '*.rej' -o -name '*.bak' -o -name '.DS_Store' \
  -o -name '*~' -o -name '*.pyc' -o -name '__pycache__' \) -print
diff drawvoice/geometry.py.orig drawvoice/geometry.py
shasum -a 256 requirements-renderer-macos-arm64.lock requirements-worker-macos-arm64.lock
env HOME="$TMPDIR/dvaudit/home" TMPDIR="$TMPDIR/dvaudit/tmp" \
  .venv/bin/python -B -X pycache_prefix=/dev/null -m unittest discover -s tests
env HOME="$TMPDIR/dvaudit/home" TMPDIR="$TMPDIR/dvaudit/tmp" \
  .venv/bin/python -B -m unittest discover -s tests -p "test_m6_*py" -k PlannerClose -k Watchdog -v
env HOME="$TMPDIR/dvaudit/home" TMPDIR="$TMPDIR/dvaudit/tmp" .venv/bin/python -B - <<'PY'
import sys
sys.path.insert(0, "tests")
from m6_support.scoring import load_corpus, public_matrix
from m6_support.replay import injected_replay
corpus = load_corpus(); cells = list(public_matrix(corpus))
assert len(cells) == len(set(cells)) == 48
turns = 0
for i, (key, variant, channel, size) in enumerate(cells, 1):
    r = injected_replay(corpus[key], variant, channel, size, files=True)
    turns += len(r["score"]["turns"])
    assert not r["failure"] and r["score"]["public_graph_exact"]
    assert all(r["recovery"].values())
    if i % 8 == 0: print(i, key, turns)
print("OK 48/48 turns", turns)
PY
env HOME="$TMPDIR/dvaudit/home" TMPDIR="$TMPDIR/dvaudit/tmp" .venv/bin/python -B -c "
import sys, pathlib; sys.path.insert(0,'.')
from drawvoice import build_info
print(build_info._source(pathlib.Path.cwd()))"
git ls-tree -r --name-only HEAD tests | grep -c 'test_.*\.py$'
git grep -E "def test_" HEAD -- tests | wc -l
grep -rhE "def test_" tests --include='*.py' | wc -l
# relative-link scan over all 46 markdown docs (inline python, no repo write)
```

Results: `e0a1c9eb` fingerprint unchanged · 400 tests OK (6 skips) · 12/12
focused · 48/48 replay (~38 s) · 9 broken links · 1 stray `.orig` · 2 ignore
gaps that matter. No existing file was edited; this audit wrote only the three
documents named at the top.
