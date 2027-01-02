# Build log

A chronological record of actual work, including unsuccessful experiments. Public measurements distinguish application behavior, model inference, native rendering, and physical voice interaction.

## Before draw.voice — 24 December 2026

I started with an ambitious idea: an entirely local AI that teaches any technical subject on a whiteboard with diagrams, mathematical animations and spoken explanations. ManimGL could render validated scenes. The difficult part was generating correct new scenes and maintaining their state.

| Experiment | Observed result |
|---|---|
| Gemma 4 E4B, initial general drawing planner | 1/4 strict actual calls; numeric starts failed geometry, only the missing-data clarification passed. Teaching inference 17.57–17.89 s. |
| Qwen3.5 9B, first revised evaluation | 1/5 strict. The model improved some numbers but failed layout and follow-up checks. |
| Qwen3.5 9B, later varied cohort | 2/5 strict. Teaching inference 19.86–33.74 s. |
| Native Qwen shelf illustration | Initial presentation 30.517 s (26.756 s inference); model-free replay 96.592 ms. Follow-up failed focus visibility. |
| Specialized numerical lesson | Three public Kafka queue questions completed in a persistent native window. 492 software checks passed in the final revision. Strict blinded transfer remained unsuccessful; unrelated RabbitMQ was refused by the app's constrained schema. |

These are different model/planner revisions and sometimes different cohorts. They are not a controlled model ranking. The models were not asked purely to draw; they had to decide what to teach, calculate data, generate geometry and narration, and maintain a changing scene. The host also had failure modes: stale fitted coordinates, coarse completeness checks and restrictive domain/intent validation. Small model capacity was one suspected bottleneck, not the only established cause. Bigger weights alone would not solve the contract or layout issues.

The initial goal exceeded what I had demonstrated. I reduced the project to a testable primitive: convert the user's spoken requests into reliable edits on an existing canvas. The broader lesson prototype remains archived privately and is not shipped in this repository. This is a new, independent product, not a claim that the old project succeeded.

## 26 December 2026 — pivot and first prototype

- New drawing-only command state with bounded stable IDs, relative positions, transactional edits, directional and double-headed connections, deletion and undo.
- Shared deterministic geometry, orthogonal gutter routing, native ManimGL adapter and SVG export.
- Reused the on-device Apple speech recognition and VAD foundation. No lesson generation, TTS or autonomous desktop use.
- Created an explicit deterministic grammar baseline and a separate compact Gemma JSON action prompt. The same command validator is used for both.
- Prepared a LiteRT/Core AI NPU worker targeting the existing Gemma 4 **E2B** model bundle. The older E4B tutor ran through llama.cpp/Metal. E4B on ANE has not been demonstrated.

### Evidence, on M4 Pro 48 GB / macOS 27.3

| Check | Result |
|---|---|
| Python software tests | 13/13 passed, including atomic rejection, stale revision, rename, relative placement, undo, directional constraints, routing, baseline command chain and SVG escaping. |
| Public baseline demo | Five typed English commands executed; generated an SVG showing RAM, CPU, SSD and labeled arrows. No model inference or physical voice. |
| Native speech helper | Swift build and ad-hoc signing succeeded; synthetic VAD self-test passed. Deprecated AVAudioEngine tap API warning on macOS 27. No physical microphone or spoken accuracy run. |
| Actual local E2B NPU probe | Failed in 2.188 s before a ready response, Core AI reported missingMetalDevice and cache eviction permission failure. Zero completed model commands. The restricted execution environment is implicated; model instruction-following remains unmeasured. No CPU/cloud fallback. |
| Hidden native ManimGL fixture | Process aborted with exit 134 before a frame was saved. This is an unverified native path, not a visual pass. |
| Fresh-machine setup | Scripts provided, installation not yet independently reproduced. |
| Public launch | Local repository prepared; managed Git hook could not fetch its config in the restricted network environment. No commit/push claimed from this session. |

The sample SVG is real output of the deterministic baseline. It deliberately does not stand in for a model-generated or voice-powered demo.

Next experiment: run the exact pinned NPU probe and native fixture in ordinary local Terminal, with consented microphone trial only after the native canvas opens. Freeze a drawing-command workload before prompt tuning or fine-tuning. Publish the observed results, including failures.

## Future entry template

- Date and code revision.
- Hypothesis and change.
- Workload and version of model/runtime.
- Passing, incorrect and rejected commands; no silent fallback.
- Startup, inference and end-to-end latency; memory and swap where available.
- What failed and why, with evidence or clearly labeled hypothesis.
- Smallest next experiment.

## 26 December 2026, 12:29 IST | M1 kickoff and baseline

- **Scope and checkout.** Direct drawing only, on the M4 Pro (48 GiB). Starting revision `ca344f91bde63ce3e02b8e6d14222a8c6920160a`; the only initial untracked file was the owner's `docs/MILESTONES.md`. Preserve it. No commit, push, model load or microphone capture was requested for this check.
- **Software, 12:28:57 IST.** `python3 -B -m unittest discover -s tests -v` exited 0: 13 original tests passed in 0.001 s. This does not establish presentation, voice accuracy or latency. No memory or inference measurements.
- **Contracts and decision.** Freeze independent graph expectations and stage a candidate board before presenting it. Only a successful presentation can publish the revision and its undo entry. Keep the deterministic interpreter as the M1 default; model availability is not a prerequisite for explicit commands. This preserves a meaningful error boundary if an edge cannot be routed or a frame cannot be drawn.
- **Gate open.** Inspect helper, hidden and visible native fixtures, then evaluate typed edits and injected finals separately from the two real ten-turn speech trials. Explicit consent and personal signoff remain necessary for a physical pass. The test protocol is `docs/MILESTONES.md`, M1.4.

### 12:30 IST | M1.0 native boundary, original code

- **Target:** Apple silicon M4 Pro, macOS 27.3 (26C62), original revision `ca344f9`, clean `git archive HEAD` for reproducibility. No changes to the user's global software, permissions, model or audio route.
- **Typed/export:** the three-command RAM/CPU/Memory bus example in README, piped into `python3 -B scripts/draw-cli.py --baseline --output /tmp/drawvoice-m1-baseline-20261226.svg`, drew all three commands. The raw SVG SHA-256 was `8dc68e602bfed707c57f0751cee75b324b69767feba083d4b619ac9701644bcb`. This is not a native visual test.
- **Setup/helper:** the documented `.venv/bin/python` was initially absent (127). `./scripts/build-voice.sh` and `"./build/draw.voice Speech.app/Contents/MacOS/DrawVoiceSpeech" vad-self-test` both exited 0, with a deprecated tap API warning at build time; synthetic VAD passed with `physical_mic:false`. `uv venv --offline --python 3.13 .venv` succeeded in a temporary export. `uv pip sync --offline --python .venv/bin/python --require-hashes requirements-renderer-macos-arm64.lock` first failed (1, `addict` missing in default cache), then succeeded with the matching local wheel cache and identical lock SHA-256 `516aeb5908fd39c9f1f8e3398ef36e8d3379d105825d268bf690ad861fe734a0`. No network download.
- **Hidden native fixture:** `.venv/bin/python -B -X faulthandler -m drawvoice.app --fixture-png <temporary-output>.png` reproduced the previous exit 134 in restricted display enumeration. The same binary/fixture in an authorized graphical session went further, then exited 1 in `Camera.get_image()` with `ValueError: not enough image data`. Neither attempt produced a frame. Distinct blockers, not a model error. Next: check framebuffer pixel dimensions before treating the visible path as verified. No physical microphone, latency or memory measurement in this checkpoint.

### 12:30:50 IST | M1.0 native capture diagnosis; M1.1 fixture freeze

- **Hidden Metal/OpenGL fixture, no mic and no model:** in an isolated export of the original app, switching from `Camera.get_image()` to `Scene.get_image()` read the file framebuffer at its actual pixel dimensions instead of treating the window-sized buffer as the requested resolution. `python -B -X faulthandler -m drawvoice.app --fixture-png <temporary-dir>/native-scene-capture.png` then exited 0: 1200×675, 1,160 distinct RGB colors, PNG SHA-256 `d67cd7495dc1a56a211657203cfa805229b2b1f9b8395be4955250bd6c067844`. The initial exit 134 and the independent Retina readback error remain recorded above. This is an isolated fix on the old code, not a pass of the final window or its design. The repository `.venv` was populated offline from the same pinned wheels for repeatable integration checks.
- **Independent public expectation file:** `tests/fixtures/m1-transcripts.json` SHA-256 `e8e7b8992b6b6632f49d27d3c4013ba4861918a12bd04a303e6e2e95e6bc4e7b` contains 44 supported synthetic commands, 24 negative controls and the separate 10-turn chain. This freezes the workload, not a result or an unseen evaluation. Next: score actual graph changes, target identity and undo against the integrated parser/controller; verify the same views in ManimGL and SVG.

### 12:32 IST | M1.1 independent command review and visible baseline

- **Original native window** on macOS: the baseline `python -m drawvoice.app --baseline` smoke opened in the graphical session, completed three native frame swaps and exited 0 via its own test window. Requested 1200×675 logical points corresponded to 2400×1350 backing pixels. No microphone or model. The integration harness now records both dimensions rather than inferring optical latency from a framebuffer.
- **Two wrong-edit classes discovered independently** in the first grammar/board revision: unsupported conditions or placements could be swallowed into an unquoted label; moving an endpoint could contradict a previously explicit arrow direction. Examples on an empty board: `Draw a box labeled RAM if one is not already there.`; `Draw a box labeled RAM next to CPU.`; `Draw a box labeled RAM followed by a purple arrow.`. On the original RAM→CPU upward example, `Move CPU below RAM.` used to commit the new position while retaining the `up` edge constraint.
- **Fix and retest** in this working tree: three unquoted cases now clarify rather than mutate; both quoted condition/compound counterparts create the literal label. A conflicting move now refuses with guidance and leaves graph, history and revision intact. Regression source: `tests/test_m1_contract.py`; `python3 -B -m unittest discover -s tests` independently passed 98/98 tests (0.169 s). This intermediate suite includes the frozen graph cases and synthetic transcript tests, not physical voice evidence. Next: review integrated native frames, session lifecycle and cancellation. No inference or memory benchmark.

### 12:33 IST | M1.2/M1.3 integration: useful red tests

- **Native typed, real ManimGL, no device:** the integrated default interpreter proposed the first RAM edit. Rendering its text failed with `'Text' object has no attribute 'get_file_path_by_content'` in the pinned ManimGL/Pango text path. The app retained revision zero rather than publishing an invisible RAM. The native harness scored 0/10 at both 1280×720 and 800×450; nine downstream turns per run were blocked, not tested. Evidence: `.local/m1-native-checks/{desktop-typed-1,narrow-typed-1}/results.json`. Do not infer live input passed from the green CPU suite. Recheck the font/render adapter and rerun from a blank board.
- **Injected finals, no GPU or microphone:** when a valid first turn was staged, an oversized second final previously invalidated the first frame acknowledgement as well. Reproduction: stage “Draw a box labeled RAM”, deliver a 501-character second final, then acknowledge the original token; observed no RAM on the board. The contract requires rejecting the bad second turn without silently discarding an earlier accepted edit. This race does not require permission to reproduce with fake events. Retest after correction. No physical latency or memory measurement.

### 12:35 IST | M1.2 visual review and M1.3 ordering retest

- **Independent review, not just a passing graph.** After the native adapter fix, `scripts/check-m1-native.py --input typed --size 800x450 --scenario ten` and `--scenario pair` (with isolated `--out` directories under `.local/m1-native-checks/pass3-*`) produced correct turn data. However, inspecting actual `turn-08.png` and `pair/turn-02.png` side by side with rasterizations of their *own* SVGs showed a real text/stack mismatch. Comparing dark lettering bounds at 800×450 (PNG versus macOS `NSImage` raster of SVG): API 28×13 vs 27×12 px; CPU 30×13 vs 29×12; Redis 40×13 vs 38×12; **Gateway 36×8 vs 66×15; Workers 40×7 vs 64×12**. The rear stack strokes also crossed the count in the native view. Directions and named links agreed. The geometry-only and semantic-oracle passes cannot override this visual failure. Next: correct the native adapter and recheck both sizes; keep these first frames.
- **Speech lifecycle, device-free:** a staged RAM and queued CPU both now survive an oversized later final, with no duplicate or ghost edit. A delayed dependent connection is withheld until explicit recovery, then applies once. Retested independently. `python3 -B -m unittest discover -s tests` passed 121/121 in 0.275 s during integration. `tests/test_m1_voice.py` includes the adversarial arrival, clear confirmation, expiry, duplicate/focus/overload and fake subprocess cases. The Swift handoff now retains bounded input during the previous finalization, or reports failure rather than silently trimming it; no microphone was opened and this is not recognition evidence.

### 12:37 IST | M1 integration checkpoints, local Mac

- A clean *source export* (no `.git`, `.venv`, build products, repository caches or bytecode) passed 124/124 tests in 0.304 s using `python3 -B -m unittest discover -s tests`. Piping the API/Gateway compound, reverse-connection and undo commands through `python3 -B scripts/draw-cli.py --output <temporary-dir>/pair.svg` left exactly two correctly labeled nodes and one forward edge. This is not a fresh installation on another machine.
- **Scoped native controls:** `.venv/bin/python -B tests/native_m1_controls.py` passed 9/9 checks in 1.861 s in a hidden ManimGL window using pyglet events and a fake voice stream: invalid/multiline paste, typed Return, microphone button, Escape without quitting, explicit restart rejecting late callbacks, focus loss and keyboard undo. `"./build/draw.voice Speech.app/Contents/MacOS/DrawVoiceSpeech" vad-self-test` returned `passed:true`, `finalization_handoff:true`, `physical_mic:false`. The typed correction `Connect ID n5 to CPU` after a duplicate RAM now targets the explicitly selected newer RAM; the clarification names older/newer IDs. With that change the working-tree CPU suite passed 125/125 in 0.270 s.
- **Correctness before visual signoff:** intermediate synthetic native sequences with isolated temporary glyph caches completed both 10-turn scripted paths, including concurrent hidden 1280×720 windows, and the 3-turn opposite-arrow/undo case. These are not acoustic trials. More precise per-label pixel comparisons subsequently caught a roughly 5-pixel SVG/native vertical shift on the new font at 800×450 (RAM 34×12 px in each, but a different baseline). First visible run using that stricter oracle failed; see `.local/m1-native-checks/v4-visible-typed-800x450-ten/results.json`. The observed RAM edit was correct; no downstream turns count for that run. Review waits for corrected native/SVG parity captures.

### 12:39–12:40 IST | M1 technical acceptance: pass; physical acceptance: not yet run

The model-free, direct-command implementation passes the automated M1 gate on this Mac. The default launch is `.venv/bin/python -m drawvoice.app` from the checkout; it starts muted. This is **not** a meeting-readiness signoff.

- **Public software contract:** `.venv/bin/python -B -m unittest discover -s tests -q` independently passed **127/127** in **0.556 s** (separate full run: **0.307 s**). That includes original coverage, all 44 supported and 24 negative frozen inputs, ordered staged acknowledgements, and rejection without a ghost edit. The native-controls probe separately passed 9/9, not counted as 9 physical trials. On the duplicate-RAM turn the clarification names the older/newer IDs; choosing the newer ID targets that object, and the independent undo path restores only the prior committed content.
- **Native, end to end:** four complete ten-turn sequences and two three-turn compound/reverse/undo sequences: **46/46 correct outcomes**. Both logical sizes exercised synthetic typed input and injected recognized finals, and each sequence remained in one native window. Three of six sessions used real visible windows and read their own front buffers; three used hidden native windows. No microphone or model was started. See [full scores, per-turn timings and frame hashes](evidence/m1-native/results.json).
- **Presentation and export:** `.venv/bin/python -B scripts/check-m1-visual.py .local/m1-native-checks/final-*` independently found **46 frames, 232 label observations, 120 arrowhead observations, 32 stack observations, zero failures** ([machine-readable result](evidence/m1-native/visual-check.json)). Corrected the glyph outliers and vertical baselines, prevented rear-card strokes crossing the count, and compared color badges against their own ink rather than just black. At 800×450, Workers measured 64×13 vs 64×12 px (native/SVG), and ×3 measured 13×9 vs 12×8. Independent inspection of both viewport sizes, opposing arrow lanes, duplicate-RAM clarification, and actual front-buffer shots confirmed these changes. All nine persisted PNG, SVG and front-buffer artifact hashes match the manifest. Examples: [narrow native window](evidence/m1-native/narrow-duplicate-ram-front.png), [matching SVG](evidence/m1-native/narrow-duplicate-ram.svg), [opposing arrows](evidence/m1-native/narrow-reciprocal-front.png), [desktop after undo](evidence/m1-native/desktop-undo-front.png).
- **Last measurement boundary:** the colored ×3 first failed a black-only checker although it was visible. Changing the oracle to the badge's own expected ink was verified against the native/SVG pixel sizes above. The final window used no separate graphical/font patch outside the checkout. These are fixed, public synthetic cases, not a blind recognition evaluation.

Synthetic submission to observation of the acknowledged frame, **milliseconds**; nearest-rank p95 within each small run is its maximum. Includes harness observation and is neither acoustic nor at-the-eye latency; do not compare mixed window/load conditions as a renderer benchmark.

| Logical size | Input | Script | Window | Correct | Median ms | p95 ms |
|---|---|---|---|---:|---:|---:|
| 800×450 | Typed | Ten turns | Visible | 10/10 | 73.86 | 126.28 |
| 800×450 | Injected final | Ten turns | Hidden | 10/10 | 127.61 | 149.87 |
| 1280×720 | Typed | Ten turns | Hidden | 10/10 | 75.65 | 114.02 |
| 1280×720 | Injected final | Ten turns | Visible | 10/10 | 123.18 | 145.38 |
| 800×450 | Typed | Reciprocal + undo | Visible | 3/3 | 64.57 | 130.93 |
| 1280×720 | Injected final | Reciprocal + undo | Hidden | 3/3 | 112.85 | 198.82 |

**Open gate:** zero of the two required consecutive quiet-room, ten-command physical speech trials have been run. The user's 20 physical outcomes, misrecognitions, median/p95 speech-end-to-visible latency, Escape-to-actual-capture-stop time and real-user signoff are **unmeasured**, not zero. The [consent-based score sheet](../tests/fixtures/M1-PHYSICAL-TRIAL.md) records those outcomes against 1.5 s median, 3 s p95 and 250 ms capture-stop targets. No raw speech, raw meeting transcript, model timing or physical memory benchmark was collected. The next decision is the personal pilot after this trial; M2 and inference experiments remain out of scope.

### 13:02 IST | Real microphone pilot and user signoff

Mohit tested direct voice drawing with his Mac's microphone in an unscripted RAM, CPU and database walkthrough. He reported accurate transcription and working drawing and connections, used the clarification and resume flow, and called the overall pilot “working perfectly.” This is qualitative user signoff on the personal pilot, not a score for every command or evidence of meeting readiness. No raw transcript or audio was retained here.

The two exact, consecutive ten-command trials from the [physical score sheet](../tests/fixtures/M1-PHYSICAL-TRIAL.md) have not been run. Command-by-command accuracy, physical median/p95 speech-end-to-visible latency and Escape-to-capture-stop latency remain unmeasured. The earlier software and native-render scores are unchanged.

### 13:03 IST | M1 documentation handoff

The [M1 changelog](M1-CHANGELOG.md) summarizes what shipped, the key design decisions, the evidence and the remaining physical benchmark. This build log remains the chronological source of record.

## 26 December 2026 | M2: meeting reliability and correction

**Kickoff and gates.** M1 checkpoint `3bf13de` was present at local and origin/main before M2 changes. Work follows [the M2 sequence and original thresholds](MILESTONES.md#m2--meeting-reliability-and-correction); M3/model inference is out of scope. The independent [acceptance record](M2-ACCEPTANCE.md) freezes three fictitious scenarios, correction accounting, graph/export fidelity, and the separate physical measurements. M1's qualitative microphone pilot is not timed evidence. No microphone or speaker session is authorized by this automated work.

**Independent native rehearsal and visual regression.** A first accelerated silent run rendered the request path, worker fan-out and fresh-process handoff in the actual ManimGL app. Corrected graphs, graph IDs and SVG fidelity passed. Inspection of the real front buffer then found diagram ink leaking into the right screen margin after zoom. A pixel regression rejects both old captures (142 narrow and 368 wide exact drawing-color pixels in the right margin). This invalidates a visual release verdict on that first run; the corrected renderer must pass the right-margin and deliberately panned lower-HUD checks before a timed soak. These events do not count as physical meetings.

### 18:28 IST | Short native regression passed; physical gate remains open

Corrected right and lower margins passed in the native Mac window, including a deliberate pan across the bottom HUD. The independent visual reviewer passed the updated narrow and wide captures. [Three synthetic paths plus the additional wide-window run](evidence/m2-native/quick-rehearsals.json) passed. Each of four seeded mistakes was fixed in one action; fresh-process reopening preserved ordered graph structure and bytes of the final SVG. Three primary app-process RSS changes were approximately +119, +142 and +93 MiB in these brief runs (different frame-capture workloads). These are **not** meeting-length memory observations. Independent software run: 182 tests passed. Full write-up, physical worksheets and repeatable runner commands are in [M2 acceptance](M2-ACCEPTANCE.md).

### 18:28:57 IST | Bounded, silent meeting-duration soak launched

Three sequential, offscreen 1,200-second native sessions started from the same product-and-driver fingerprint as the quick run (`db3414b7…cbcb8b`). One additional unpaced anti-regression run uses the wider viewport. The supervisor writes local progress under `build/m2-20261226-soak01`, with no retry on failure; there is no system audio or microphone. The release gate that involves a physical route, realistic speaker audio and actual capture-stop timing remains open, independently of the soak.

### 18:32 IST | Timed run supervisor recovery

The first detached launch (`soak01`) stopped publishing at 60.04 seconds. Both recorded Mac PIDs were absent when checked, and there was no completed case report. Retained as **interrupted, 0/3**; the cause of process exit is unknown. The next attempt uses a supervised foreground session and a fresh ignored directory, `build/m2-20261226-soak02`. It started at 18:31:56 IST with the same fingerprint. No durations from the first attempt carry forward.

### 19:32 IST | Supervised 60-minute synthetic run passed; meeting beta awaits physical evidence

The supervised repeat exited 0 at 19:32:05 IST. Three full native sessions elapsed **1,200.006, 1,200.016 and 1,200.004 seconds**, plus a separate 1.757 s wide-window retest. Graph outcomes were checked in the actual application, including fresh-process reopen with identical graph identity/order and byte-identical SVG (1/1). Four seeded corrective actions across the primary sessions took **one interaction each**; zero observed lost accepted edits, unintended destructive edits and duplicate commands. Window RSS grew **124.2 / 152.3 / 91.9 MiB** respectively (peak **420.7 / 449.2 / 387.5 MiB**, 40 samples per primary session). These include rendering/capture allocations and are not an isolated leak measurement. Image hashes verified; both size-specific checks passed for numbered targets, four selection corners, live simulated indicator and uncluttered margins. [Full audited result](evidence/m2-native/paced-rehearsals.json).

**Verdict:** remaining gates require a consenting human at the Mac: M1’s two independent consecutive scored ten-command runs, and M2’s three real meeting rehearsals with ordinary speaker audio, physical route-change/restart, acoustic-to-visible and Escape-to-actual-capture-stop measurements. No live mic or speaker was used in the automated suite. The software is ready for those trials; neither meeting beta nor hardware targets are claimed passed.

## 2026-12-26 21:33 IST | M2 review and M3 design

Reviewed dirty M2 over 3bf13de. No implementation or release change. Tested whether the board can recover from ordinary spoken corrections and whether a model fallback on parser failure would cover remaining errors.

- `.venv/bin/python -B -m unittest discover -s tests -q` passed 182/182. `./build/'draw.voice Speech.app'/Contents/MacOS/DrawVoiceSpeech vad-self-test` passed synthetic detection. The helper's `status` returned speech and mic denied and on-device US English unavailable in this execution context. Local `say` yielded no usable audio. No physical speech or speech timing scored.
- `.venv/bin/python -B scripts/check-m2-rehearsals.py --out build/review-ypuj8K` aborted with SIGABRT in A before any pass. Cause unresolved. The prior [paced record](evidence/m2-native/paced-rehearsals.json) matched the current product_digest() from scripts/check-m2-rehearsals.py. Checked all 11 recorded PNG hashes against reports. `.venv/bin/python -B scripts/check-m2-viewport-frames.py build/m2-20261226-soak02 build/m2-20261226-soak02/large` passed both widths. Prior primary trials had 11, 12 and 6 steps over 20 minutes each. Internal p95 was 117.10, 122.31 and 143.99 ms. RSS grew about 124, 152 and 92 MiB respectively. These sparse sessions cannot establish sustained interactive performance or a leak.
- Ad hoc Python replay through Controller.receive(VoiceEvent), advance, baseline.propose, resolved and simulated ack. Fresh RAM and CPU for each case. 12/18 expected outcomes. Passed no-edit checks for unconfirmed delete and clear, failed compound and speculative conversation, 3/4 numbered replies, explicit compound, stack, double-headed connection, undo and redo. The six misses are recorded in [M3.0](MILESTONES.md#m30--reproduce-the-failures-and-lock-the-baseline). Deliberately difficult development examples only. No accuracy estimate for users.
- Two false accepts bypass a rejection-only fallback. Add a pre-parse guard and compare the hybrid against revised rules. Start offline M3 evaluation after checkpointing M2. Reproduce the native launch on a normal desktop, run physical M1 and M2 trials and resolve unintended edits before meeting beta. Keep [M2 acceptance](M2-ACCEPTANCE.md) open.

## 2026-12-26 | M3 baseline: preserve the direct board before adding a model

Verified the local checkout and its tracking ref both point to the M2 checkpoint `874dabd864d336c1e07d24e9573e6804d0a6f335`. The existing M2 plan review above is retained. M3 is an experiment in explicit drawing requests, not open-ended conversation or a change to the default model.

The evaluator reproduced all six previously reported bugs on frozen M2. In the [public replay traces](evidence/m3/eval/m2-public-repro.json), the two retracted/deferred commands each added an unwanted box. A numbered follow-up retained a choice but did not connect its second displayed ID; a rejected two-action compound left no transaction, so the subsequent Undo removed CPU instead. Neither polite connection nor reverse connection drew its requested edge. These six known cases are development regressions, not held-out accuracy data. This replay uses injected final transcripts and simulated frame acknowledgements, not acoustic or screen latency. M2's [physical release gate](M2-ACCEPTANCE.md) remains separate.

### Public development review | A proposed edit must be the one the user meant

An independent reviewer tested the working M3 router without opening the held-out corpus or starting a model. These cases are now **public development evidence**, not a measure of model accuracy.

| What went wrong before the fix | What the reviewer verified after it |
|---|---|
| Unquoted “I changed my mind” and “take that back” could be swallowed into a box label. | Both now make no edit. The quoted label “I changed my mind” is still accepted literally. |
| A schema-valid pretend worker could label a RAM → CPU edge “CPU” without being asked, name a requested Cache box “box”, or omit its requested red color. | All three incorrect suggestions are rejected. The correct unlabeled edge, red Cache box and a box literally named “Not red” are accepted as proposals. |
| With both RAM and RAM Cache on the board, the shorter label could match the longer spoken name. | A request for RAM Cache no longer accepts RAM; a quoted request for RAM still resolves to the shorter name. |
| If a controller caller submitted “apply” before the suggestion existed, a late model result could be staged on the next dequeue. | A typed or spoken “apply” is not consent. The native button supplies the identity of the displayed suggestion. A changed selection (even if selected back), a replacement document, a failed render or a repeated acknowledgement cannot publish stale or duplicate work. |

The three-line Gateway/Redis example in the README produced Workers at (2, 0), three instances, and the sole edge Workers → Redis; one Undo restored precisely the two seed nodes and no edges. A full independent software run at this point passed **227 tests in 2.419 s**. These are host-side and simulated-result checks, not a real-worker or real-voice score.

### First frozen comparison | Higher pass rate did not mean safer drawing

In the [independent comparison](evidence/m3/eval/README.md), frozen M2 scored **33/100** clean positives and **31/100** paired recognition positives. Revised rules scored **37/100** and **34/100**, with **0 control mutations** in both sets of 30. M2 had three control mutations in the recognition variant. Both candidates retained all twenty familiar clean commands. Revised rules still failed the 95/100 minimum; their whole sessions were 0/3 complete. A further issue would have been invisible if we had compared only pass counts: some positive requests that M2 safely declined instead created the wrong object.

Without opening held-out examples, the reviewer reproduced that *class* of error with new public inputs: “Could you draw a box labeled Store directly above Gateway?” created a box literally named “Store directly”; “Please draw a box labeled Archive west of Gateway” included the placement instruction in the name and placed it by default. Frozen M2 declined both. Treat any fix as a later candidate. It cannot alter the published score, and replaying the same suite would not constitute independent validation.

The follow-on safety change now requires explicit quoted label boundaries for polite free-form creation. Independent production-controller retest: all three public modifier examples made zero edits, an explicitly quoted name retained placement, and the documented Workers compound retained its exact stack and edge. Post-fix software suite: **228/228** in 2.594 s. These results are public regressions only, not retrospective improvements to V1 or a declaration of release readiness.

### Runtime decision | A valid return from E2B is not a correct edit

Pinned E2B returned for six prompted and six schema-constrained trials of **one public development request**. Neither condition produced its exact edit (0/6 each). Every observed response missed the one-second interactive deadline. Warm medians were **3.016 s prompted** and **3.714 s constrained**. Prompted rejected the proposal format; constrained rejected an operation-count mismatch. No registered swap growth. Process RSS is available, not physical placement or total model-stack memory. See [cold/warm timings, raw evidence and environment boundaries](M3-CHANGELOG.md#e2b-on-the-target-mac). Until the independent accuracy and timing gates pass, one real inference is not grounds to ship a model-backed default.

### Separate safety set | No new wrong edits relative to M2, but an older issue surfaced

A new independent safety set was frozen separately from the main V1 evaluation. Both M2 and the post-V1 candidate got **12/12 familiar** commands right, declined **24/24 varied positives** (no utility credit), and passed **19/20 controls**. Neither should claim all controls safe. Both mistakenly published one control's unsupported placement words as part of a name. The [post-V1 evidence](evidence/m3/eval/README.md#separate-post-v1-safety-review) records the original result without rerunning it.

Independent public reproduction on M2 and the then-current candidate: “Draw a circle called Relay northeast of Gateway” and “Draw a box named Audit across from Gateway” created labels including the spatial phrase. “North Gate” and “West Coast” are legitimate names; banning compass words globally would damage valid instructions. These public examples, not the sealed cases, are the regression inputs.

The post-V2 host repair rejects unsupported compass/diagonal or across-from placements instead of creating their words as a label. Independent public retest: **3/3 wrong-edit probes** produced neither a board change nor a model request, and all **3/3 literal-label controls** produced the exact requested names. The current software suite passed **229 tests in 2.560 s**. These tests add no new evidence about acoustic latency or frozen V1 accuracy.

On the frozen V1 target-device [interactive model comparison](evidence/m3/eval/interactive-vs-rules.json), just one eligible call reached the real worker before it timed out at its one-second budget; it produced no accepted proposal. Late output could not be applied. Subsequent submissions used the direct board where possible. The combined result tied revised rules at **37/100 clean, 34/100 recognition**, with **0/30 control mutations** in either variant, **0/3** full six-turn sessions in each, and **zero** net paraphrase benefit. Do not describe the other 259 submissions as tests of the model's understanding.

### V3 verdict | Stop tuning isolated words

A fresh targeted probe confirmed that individual guards help but do not solve the boundary between a free-form name and a placement instruction. The follow-on candidate and M2 each passed **16/16 familiar/quoted controls** and declined **8/8 difficult positive requests**. The repaired candidate made **9 wrong edits in 24 nonmutation controls**, versus **11/24** on M2, with zero newly introduced wrong edits on that set. [Frozen V3 results](evidence/m3/eval/README.md#v3-legacy-unsupported-spatial-prose). Do not promote M3. The next design decision is how to delimit speech: explicit literal boundaries or confirmation of the name and anchor **before** an ambiguous edit. This broader guard is not implemented and must not be represented as a passing rerun.

### Prompted E2B offline | More time did not recover the missing edits

In the [eight-second prompted diagnostic](evidence/m3/eval/offline-prompted-vs-rules.json), the model received 89 of 260 isolated submissions (46 clean, 43 paired-recognition); it returned on every call. Twenty-seven proposals matched the exact requested graph, and 62 were refused by the validator. Count both as model-plus-validator outcomes; a refusal is not proof the model misunderstood the user. Scored positives: **16/100 clean**, **13/100 recognition**. Both sets of thirty controls stayed unchanged, and neither variant completed a six-turn session. The model-reaching median was 704 ms, max 2.58 s across this different prompt mix; this excludes startup, speech and presentation and does not contradict the slower repeated public compound. Keep the eight-second diagnostic distinct from the one-second production cutoff.

### M3 closeout | Keep rules as default; no model or meeting promotion

The [schema-constrained offline ablation](evidence/m3/eval/offline-constrained-vs-rules.json) scored **19/100 clean**, **18/100 synthetic recognition**, **0/30** control edits on each variant, and **0/3** complete six-turn sessions per variant. Of 89 actual model calls, 35 led to exact proposals, 54 to rejected proposals. Median model-call time was **1.59 s**, p95 **2.00 s**, with no new swap. The standalone comparison under the longer eight-second diagnostic deadline is still worse than revised rules; it is not an interactive pass.

In the separate [public live cancellation test](evidence/m3/runtime/cancel-recovery.json), cancellation returned to the caller in 1.479 ms, the child exited in 44.798 ms, no cancelled text returned and the board was unchanged. Explicitly opting in again made the worker ready in 4.007 s. None of this proves physical mic shutdown latency.

**Independent verdict:** the engineering comparison is complete; M3's quality threshold is not. The normal rules board remains available without model weights. Keep E2B experimental and do not market varied speech or meeting readiness on this evidence. The [M3 changelog](M3-CHANGELOG.md) compares all five conditions, records V2/V3 safety findings separately and identifies the next UX decision. No commit or push is part of this closeout.


### 26 December 2026 | M3 continuous voice: one Start, independent commands

The reported failure was repeatable: a rejected utterance could leave capture enabled but block later speech until the user said “resume listening.” A refusal now drops that turn, not the session. A later, explicitly named instruction can edit the board. The app does not treat a partial transcript as a command or let an ambiguous “it” operate on a target from a missed instruction. Deliberate Stop and device or permission failures still close capture. No model is needed; Space and the optional F8 push-to-talk mode have not changed.

**Verification:** At the full-suite checkpoint, 239 tests passed. The rebuilt Swift helper passed its no-device endpoint and error-classification checks. The native regression (`evidence/m3/archive/legacy-mode-native/native_m3_continuous.py`, archived; removed from the tree) then exercised the real rules-only ManimGL window with injected speech: one Start, draw RAM, reject unrelated speech, pause, drop an incomplete turn, ignore stale transcripts, draw CPU, connect RAM to CPU, and Stop. The board and frame stayed unchanged for dropped turns; Stop rejected later speech. Both window sizes passed, each in 16 frames with one Start (800×450: 3.450 s; 1280×720: 2.434 s). These are rehearsal runtimes, not microphone latency. No mic, acoustic recognition, or model was used in the native run; the earlier model and meeting-readiness verdicts stand.

**Reproduce:** In Apple’s Terminal from the repo, run `./scripts/build-voice.sh && .venv/bin/python -m drawvoice.app --baseline`. Click Mic once and try the [three spoken turns](../README.md#try-it). No “resume listening” between turns. For a no-microphone run, use `.venv/bin/python -B tests/native_m3_continuous.py --size 800x450`.

**Label-first follow-up:** The transcript `Draw a RAM labeled box` previously needed the label after the shape. The rules now accept the singular label-first phrase without a model, including hyphenated and British spelling variants. This is deliberately one bare name or a quoted literal with no trailing placement; negation, conditions, retractions and unsupported compounds still make no edit. Three targeted tests (`tests/test_m3_label_first.py`, archived; removed from the tree) passed: exact box-only plans, no changes from unsafe variants, and one acknowledged edit from a simulated final after an ignored phrase. No model or physical microphone was used.


### 26 December 2026 | Compact stack preview: test the boundary, not the model at large

The first two versions of the separate opt-in `--stack-preview` pilot narrowed Gemma 4 E2B to extracting a new stack's label and count. In both versions Python witnessed the label and count in the original final transcript or the user's bare count reply. Missing counts are still asked by the app without calling the model. No board contents or object IDs go to the model in this compact request. The host compiles one ordinary stack command, revalidates it against the current board, and waits for a click on **Apply** and a frame acknowledgement. Direct commands still bypass the worker. The pilot's 2-second request cap does not change the original hybrid mode's 1-second deadline.

**Application checks:** At this checkpoint, 252 software tests passed. An independent 28-check harness covered accepted phrases, wrong model output, stale and repeated replies, cancellation, and keeping the mic session armed after a dropped turn. Real ManimGL windows at 800×450 and 1280×720 passed the four grouped UI checks (`evidence/m3/archive/legacy-mode-tests/native_m3_stack_preview.py`, archived; removed from the tree) using simulated speech and a test worker. Both sizes showed the question before accepting a count, left the board unchanged before Apply, and rejected spoken Apply and late responses.

**[First local-model run](evidence/m3/runtime/stack-compact-native.json):** Real Gemma plus native ManimGL completed 2 of 3 scenarios. It proposed DB×3 and, after the host asked for the missing count and received “Four,” DB×4. The third request asked for Gateway×2; Gemma returned DB×2 and the host rejected it without changing the board. The three worker calls took 1.277, 1.297 and 1.231 s, so 3/3 fit the pilot cap and 0/3 fit the original 1-second deadline. The simulated final-to-preview or refusal times were 1.493, 1.384 and 1.347 s. Peak worker RSS was 3.68 GiB; sampled swap did not grow. These are development timings, not acoustic recognition or microphone latency. This run did not qualify the pilot.

**[Second local-model run](evidence/m3/runtime/stack-compact-native-v2.json):** The prompt no longer supplied a fixed example label. All three unseen counted cases were exact (Saffron×4, Juniper×7 and Quartz Relay×2), and the DB×4 clarification still passed. The original DB×3 case regressed: Gemma returned “DB boxes” for the label and the host rejected it. Overall 4/5, with no wrong edits. All five worker calls were 1.275–1.336 s; 0/5 meet the original target. Native final-to-result was 1.410–1.523 s and sampled swap did not grow. The source fingerprint changed during this run, so it is diagnostic and cannot certify the checkout. The independent software checkpoint reached 261 passing tests. The pilot is still unqualified.

**[Third local-model run](evidence/m3/runtime/stack-compact-native-v3.json) ([source fingerprint](evidence/m3/runtime/stack-compact-native-v3-sources.json)):** The model now returns only stack intent and count. The host owns the exact label from the user's words. It rejects a model-supplied label rather than accepting it or trimming a suffix. On a source-stable native run, all 5/5 cases passed: DB×3, DB×4 after one visible count question, and three fresh prompts (Topaz×8, Circuit Relay×12 and Osprey×3). Every board was unchanged before Apply; each click added exactly one stack. The visible question took 0.198 s from synthetic final, made zero model calls, and used the same listening session. The explicit rules command also used zero model calls.

V3 warm model calls took 1.230–1.305 s (median 1.247 s; 5/5 under the pilot's 2-second cap; 0/5 under the original 1 second). Native injected-final-to-preview was 1.326–1.496 s, excluding startup and acoustic transcription. Guarded startup took 3.666 s with an existing compile cache. Peak worker RSS was 3.87 GiB, starting swap did not grow, and the LiteRT-LM log reported NPU prefill selection; exact physical placement is not established. This clears the narrow opt-in stack pilot, not ordinary speech interpretation, general M3 model promotion or meeting readiness. No physical microphone was opened.


### 26 December 2026 | Fixed three cards, no count question or Apply

The product decision supersedes V3's count-and-preview interaction. “Draw a stacked box with name DB” now draws one three-card group through rules alone. A request for a different explicit count makes no edit. An independent check reopened a saved five-card stack, added one new three-card stack, and exported both without changing the legacy count. “Make a connection from CPU to RAM” now produces a directed CPU → RAM arrow through the rules when both existing names resolve. Missing endpoints, duplicate names and unspecified direction are not guessed.

The opted-in Gemma 4 E2B pilot, still launched with `--stack-preview` and labeled **Stack assist**, now returns only whether the request is a stack. The host independently verifies the single non-destructive add, exact label and fixed size, and applies it only with a successful frame acknowledgement. There is no intermediate question or Apply panel. This does not authorize other model edits or change the default rules, destructive confirmations or the older hybrid modes.

**Native UI checks with simulated input:** All five grouped checks passed in the real ManimGL test (`evidence/m3/archive/legacy-mode-tests/native_m3_stack_preview.py`, archived; removed from the tree) at 800×450 and 1280×720 (4.600 s and 4.621 s per run). A common stack request drew three without the fake worker, a four-card request left the board unchanged, an injected eligible reply drew without an Apply dialog, and forced render failure retained the prior frame and history. Clear still required confirmation. Worker expiry did not stop capture, and the next direct command succeeded. This test did not open the microphone or load the model.

**[Source-stable V4 live run](evidence/m3/runtime/stack-fixed-three-native-v4.json) ([sources](evidence/m3/runtime/stack-fixed-three-native-v4-sources.json)):** 10/10 checks passed at 800×450. The held request “Make a pile of boxes called Hemlock” used one real E2B call and drew one three-card group on the native frame, without asking for a count or showing Apply. The call took 1.176 s and injected-final-to-visible was 1.339 s: inside the 2-second pilot cap, not the original 1-second target. “Draw a stacked box with name DB” (150 ms) and “Make a connection from CPU to RAM” (110 ms) used zero model calls. The five-card request and the undirected connection were rejected, the previous five-card diagram was preserved, and the one simulated session stayed on. Sampled swap did not grow, and peak worker RSS was 3.50 GiB. The final software suite was 266 passing tests; the independent 84-check review covered non-three sizes, exact directed edges, stale and malformed replies, and legacy stack round trips. No real microphone was used. This qualifies the narrow optional stack assist and the direct commands, not general M3 model promotion or meeting readiness.

### Experiment D: a model-first drawing command

The previous stack pilot did not test whether Gemma could recognize reordered box or connection instructions: ordinary parser hits never reached it. D instead gives the complete finalized drawing transcript to the local model, then lets the existing interpreter stage a single checked canonical command. Stop and protected controls remain host-owned. The default board and earlier opt-in experiments remain separate.

Independent controller tests injected model replies and inspected the resulting **board**, not just a label string: equivalent CPU phrasings had to produce one ordinary box, one history entry, no arrow, and no mutation before the frame acknowledgment. A delayed reply after Stop could not edit the board. Negative checks covered a model mixing up an explicit stack and a plain box, a truncated quoted label, negation, an invented label, and an ambiguous choice. These checks identified an overly strict validation of “draw a labeled box CPU.” Injected tests are not evidence of actual model interpretation or microphone accuracy.

The exact “draw a labeled box CPU” regression was fixed before the live run. [Real Gemma with injected transcripts, public V2](evidence/m3/runtime/experiment-d-public-native-v2.json): **13/13** checks in ManimGL, including seven equivalent CPU requests and preservation of the complete API Gateway label. Injected transcript to visible edit took **1.318–1.477 s** on completed edits, with no measured swap growth. [Held-out V1](evidence/m3/runtime/experiment-d-held-native-v1.json) on the previous frozen candidate was **7/8**, with one correct model translation withheld by the host and zero wrong edits. No repeat of the V1 fixture was counted against the current build. Public V2 software checkpoint: **292 passing tests**. The runs used English transcripts, not the physical microphone, and do not establish arbitrary-language or general drawing support.

**Exact two-word label:** In a [separate native live run](evidence/m3/runtime/experiment-d-reverse-proxy-native.json), “Draw a box called reverse proxy” made one real E2B call and displayed exactly one new ordinary box with the intact label `reverse proxy` in **1.499 s**. The worker exited cleanly after the test. No physical microphone was opened.

### M3 architecture correction and default rollout

The initial rules-first fallback was the wrong direction for varied speech: canonical instructions could skip the model and unfamiliar phrasing could fall out of the rules before learning reached the canvas. The corrected contract sends each finalized drawing request to local Gemma before interpreting it; model output is data, and graph validation, native publication and host controls stay deterministic. D is the selected development default, with `--baseline` as the explicit model-free path and legacy experiment flags retained. This changes the product direction, not the historical experimental scores or the meeting gate. The [milestones](MILESTONES.md#m3--model-first-interpretation-of-drawing-commands) define the scoped software, native, live and physical evidence separately.

Independent QA on the current candidate: **307 passing software tests (3.236 s)**. Typed and injected-final input preserved a multiword label, and a declined command did not stop listening. The “here” suffix no longer entered or blocked a valid name, and unsupported rounded styling safely declined. The glossary is recognition context only: 48 entity/role terms, 24 connection cues, 12 spoken-variant groups, and a fixed 358-byte prompt hint. No automatic label rewriting or alias inference. The prior user microphone pilot was qualitative; acoustic verification on this candidate remains separate.

**Release gate blocked, sealed semantic matrix V1.** The [real E2B native run](evidence/m3/runtime/experiment-d-semantic-matrix-native-v1.json) passed **24/32 checks**: 12/16 with typed input and 12/16 with injected finalized speech, with identical outcomes and verbatim model input. Per input mode, a correct box choice and a correct directed-edge choice were withheld by host validation; a wrong model operation on a relabel request was blocked; and an unsupported shape incorrectly drew a plain box. Labeled arrow creation passed in both modes. The wrong edit means the software score does not clear the release gate. D is the intended default, but that change is not cleared for staging or release on this evidence. No physical microphone was used. This set is retired from future release scoring; the next candidate gets an independent disjoint set.

**V2 improved safety, not release readiness.** In the [next independent native matrix](evidence/m3/runtime/experiment-d-semantic-matrix-native-v2.json), all six public examples passed (CPU box, labeled arrow and relabel, typed and injected-final). The fresh sealed set passed **14/20**, or **7/10 per channel**, with **zero wrong mutations**. Two supported requests missed at the model layer; one correct relabel was blocked by host validation. All four no-op controls per channel preserved the board. All **26** requests went verbatim to local Gemma 4 E2B and returned a native decision in **1.216–1.563 s**, under the 2-second deadline, without swap growth. No audio was captured. The gate remained closed because exact supported edits did not pass consistently. A separate fixture was frozen for the next candidate; V1 and V2 remain unchanged.

**V3 final closeout: not promoted.** The [frozen native result](evidence/m3/runtime/experiment-d-semantic-matrix-native-v3.json) passed **6/6 public checks** and **16/20 fresh sealed checks (8/10 per input channel)** with **zero wrong edits**. Both missed cases had correct Gemma outputs; host checks refused the directed connection as contradictory or compound and refused the relabel as unclear intent. The current software suite passed **312 tests**. Real Gemma received **26 exact requests**; native decisions took **1.215–1.540 s** (all 26 under 2 seconds, none under 1 second). The 45.523-second run had no new swap, did not use the physical microphone, and reaped its worker. The candidate defaults to D in the working tree, but it was not promoted, staged, committed or pushed. M4 is unchanged.

### One public app

The historical mode rollout above has been superseded. The only public launch uses local Gemma first, then the checked deterministic interpreter. The app no longer presents a lettered mode name or a selector for rules-only drawing, hybrid preview, shadow or stack assist. Former test and experiment artifacts are retained as history; retired mode fixtures are outside the current test suite. If Gemma is unavailable, drawing is unavailable rather than silently changing behavior. The historical live-quality failures still block promotion; no staging, commit or push was performed.

The current one-app software suite independently passed **264 tests in 3.155 s**. It checks that former public mode flags and native fixture launch are rejected, that an unavailable worker cannot produce an edit, and that the correlated Gemma transport fails closed on timeout, malformed output or cancellation. A separate offline historical-contract suite passed **20 tests** and is not counted in current app acceptance.

**Single-launch live smoke passed.** The [public native result](evidence/m3/runtime/single-launch-native-public.json) passed **16/16 checks**: eight typed and eight injected English finals, using the sole app launch without a mode flag and real pinned Gemma 4 E2B. The complete utterance reached Gemma; checks covered an ordinary box, multiword labels, a three-card stack, labeled arrow creation, arrow relabeling, and rejection of malformed output. Native decisions took **1.278–1.589 s**: all 16 under 2 seconds, none under 1. No physical mic was used, swap did not grow, and the worker was reaped. The current software suite passed 264 checks and the archival suite passed 20 separately. This public smoke did not rerun or supersede the broader **16/20** held-out result. The current build remains a working-tree candidate, not staged or promoted. M4 is unchanged.

## 27 December 2026, 01:22 IST | M4 kickoff: plan against the M3 that shipped

**Starting point.** Verified local HEAD `e647d3c17c8881550d7ff027fb36fdcf6feb649a`, M2 `874dabd`, M1 `3bf13de`. This is a new planning decision, not a rewrite of the earlier working-tree observations: Mohit pushed the M3 checkpoint to personal GitHub. One local Gemma-first path shipped. Its [native public smoke](evidence/m3/runtime/single-launch-native-public.json) was 16/16, using eight typed and eight injected-final requests. The prior [semantic holdout](evidence/m3/runtime/experiment-d-semantic-matrix-native-v3.json) remains 16/20 across both channels, no wrong edits; two distinct correct model proposals were declined by the host. These are **prior measurements**, not M4 passes. The physical and meeting gates remain as recorded in [M2 acceptance](M2-ACCEPTANCE.md).

**Decision.** Replace the original “train a model next” sequence with [M4 explicit edit reliability, M5 connected speech, M6 reproducible install](MILESTONES.md#delivery-order). Changing model size does not remedy these two observed host decisions. Keep the model-first boundary and fixed-three stacks; judge a change by the visible graph, not a parsed model string. The planning edit changes no runtime code. The M6 install gate still needs an independent machine; mocked audio and a clean checkout on the same Mac are not substitutes.

**Kickoff checks:** `git status --short --branch` (clean before the planning edit); `git rev-parse HEAD`; `git log -3 --oneline`; inspected the M3 public/held-out evidence, current command reference, renderer comparison, and prior delivery plans. No new model, audio, renderer or physical trials in this planning stage.

**Next unchecked task:** freeze independent M4 scoring and fixtures, fix the existing connect-vs-relabel validation boundary, and verify positive and adverse outcomes through real Gemma and the native UI. Save the exact result and outstanding TODO before independent review. The user owns the eventual push.

### M4 candidate 1 independent review

- Frozen candidate passed 268 active tests and 20 archival checks. Both known M3 validator misses passed with recorded model replies. The scripted narrow and wide ManimGL baseline used fixtures, not a physical mic.
- A separate reviewer found three reproducible wrong mutations when injecting incorrect proposals: a longer unknown endpoint collapsed to a shorter known name, a question changed an edge label, and a mixed request silently applied only one part. This is a host safety failure, not a measured live-model error rate.
- The independent native evaluator stopped before any blind request was sent or scored. Gemma initialization had started in a guarded hidden process; there is no real-model result for this candidate. Held-out cases remain sealed. M4 has not passed, no milestone commit was made, and M5 did not start.
- Next: account for complete endpoint names, distinguish questions from edit directives, and reject partial compound edits. Add public reproductions, re-review a frozen candidate, then run the sealed gate.

### M4 candidate 2 independent review

- Candidate `dd3f5a1c` passed 271 active tests. The reviewer reproduced remaining false edits on instructions about monitoring, document/mock creation, and drawing constraints outside the supported action. These were injected reply tests. Passing the targeted regressions did not close the broader authority problem.
- The review kept the blind live run sealed. Next candidate will require the proposed drawing artifact to be the object of a direct request and account for its full argument phrase, instead of relying on a drawing word and a shape mention somewhere in the sentence. Clearly unsupported or ungrounded requests leave the board unchanged. Gemma still receives the full original utterance first.

### M4 candidate 3 independent review

- Candidate `ff029fd9` passed 274 active tests. Independent software checks verified the earlier blockers and kept the typed and synthetic-final edit journeys green. Both reviewers found unsafe direction inference remained: an outbound verb with a source but no recipient could be interpreted as an arrow into the subject. Unquoted unsupported qualifiers, counts and competing names could still be mistaken for the label, and some valid direction/quoted-caption forms were refused.
- The gate remains open. One targeted pass will tighten verb/direction agreement and distinguish opaque quoted labels from unquoted modifiers or counts. If the same classes recur after that, recheck the policy boundary between auto-applied direct edits and user-reviewed uncertain drafts rather than layering more phrase patterns onto the model-first path.

### M4 candidate 4 independent review

- Candidate `dc0123fc` passed 277 active tests. Both independent reviewers reproduced prior fixes. Fresh injected-reply cases still wrongly committed: an unsupported style or quantity became a label, and conflicting source markers became a directed edge or an existing edge caption change. These were not live-model or microphone results.
- Kept the blind set sealed. Preserved the V4 work in a local snapshot; no milestone commit or push.
- Decision: stop layering English phrase patterns on this candidate. Review a narrow automatic edit path with independently witnessed fields, plus clarification or a non-mutating draft for unresolved but supported intent. Ordinary clear supported edits should remain immediate. Treat a draft as distinct from a completed edit in evaluation. Do not start M5 until M4 is verified and committed.

### M4 candidate 5 compatibility experiment

- Candidate `b5e63c7` binds each directed endpoint once, blocks repeat links from the direct path, and asks for an explicit name where an implicit label may hide a modifier. The unchanged full suite ran 280 tests with seven errors. Six are natural attributive forms that were supported before; one fixture uses a duplicate connection to construct an ambiguous pre-existing board. Tests were not revised to count the refusals as passes.
- This candidate remains unpromoted. The stricter witness is not acceptable on its own if it removes ordinary M3 speech. Independent reviewers will recommend the smallest way to recover that workflow. A public, non-mutating real-Gemma diagnostic can distinguish what the model actually proposes from the deliberately wrong replies used in authority tests. The held-out release set stays sealed.

### M4 public real-model diagnostic and decision checkpoint

- [Public diagnostic](evidence/m4/PUBLIC-DIAGNOSTIC.md): 28 guarded E2B calls, no board mutation or physical mic. Compact 6/14 exact proposal outcomes, experimental typed 3/14; both proposed edits for all eight abstain/clarify controls. All calls were under two seconds, zero swap growth. This was not a release run.
- The scratch noun-role probe restored six bare-label positives but misclassified six of 27 adverse requests. Independent reviewers recommend clarifying only when a phrase could be an unsupported modifier, quantity or ambiguous literal, with clear edits drawing immediately. The original M4 gate remains open; choosing a narrower automatic scope requires explicitly documenting it and keeping the original regressions visible.
- Pause milestone promotion on that product choice. The shipped M3 commit is unchanged; working experiments and evidence are local. No milestone commit, push, publication or M5 implementation.

### M4 resumed with targeted clarification

Mohit chose the narrow clarification flow. Separate compiler and controller work started on at most one unresolved literal slot, no board mutation before a clear answer, and instant behavior for clear commands. The independent evaluation will check refusal, cancellation, stale state and normal workflow alongside recovery. Earlier candidate results remain unchanged.

### M4 integrated clarification candidate (V6)

- Implemented one short label question for an independently clear unnamed box or fixed-three stack. Scoped next finalized reply can resolve that one slot; no edit before a grounded answer and visible frame acknowledgment. Clear supported commands still have no Apply step. New commands, control changes, stale or expired state discard the question.
- Nine new simulated controller checks and 20 historical checks passed. Full active suite ran 292 checks with the same seven prior compatibility errors (six bare-label commands and one parallel-edge seed fixture). Independent review is in progress; no newer real Gemma, native screen, acoustic, or sealed result is claimed.

### M4 V6b scoped answer and frame freshness

- Independent V6 injected tests found that punctuationless instructions, such as a second drawing command after a label, could be swallowed as the label. V6b requires one exact bare token or an explicitly delimited complete literal for a scoped answer. Direct unambiguous multiword naming remains separate; the next command still goes to Gemma as written. The UI checks freshness before swapping candidate renderables and again at acknowledgment.
- Full suite: 298 checks, two failures and eight errors. The original six bare-label misses and the duplicate-edge setup error remain. Three V6 bare-multiword clarification expectations also still fail and were not weakened. Exact one-word, quoted, cancellation and preflight checks passed. No screen, microphone, sealed run or release pass.
- Independent re-review and strict non-mutating public E2B attribution follow. Explicit speech quotation is evidence for boundary safety, not proof the resulting interaction is natural enough.

### V6b read-only attribution and next validator pass

The [public Gemma diagnostic](evidence/m4/PUBLIC-DIAGNOSTIC.md#v6b-public-clarification-attribution) traced the six legacy misses to host rejection of correct model proposals. Independent injected review passed scoped compound-reply containment but found the same boundary bug in direct named boxes and captions. Share one literal-boundary witness across both paths and measure compatibility against the existing bar. No sealed automation, milestone commit or push.

### V7 review and next bounded proof

V7 fixed the original direct-label tail examples, but independent injected tests found that second actions using quantified nouns could still become labels or captions. Focused scoped clarification passed; full suite 299 with 10 known compatibility issues. The glossary scratch comparison restored one of six legacy positives, not enough to resolve the regression. The [17-call public comparison](evidence/m4/PUBLIC-DIAGNOSTIC.md#v7-scoped-context-projection) did not fix the written-quote failure; keep transport unchanged. Proceed only with a scratch proof of positively delimited labels and captions; preserve old automatic results, and don't use another list of residual phrases to claim authority.

### V8 strict delimiter proof, scratch only

The proof stopped 22/22 adverse cases, versus 19/22 for V7, including all three quantified residuals. On matched public name and caption cases, automatic unquoted results fell from 25/26 to 5/26. All 26 equivalents with exact written delimiters and all 26 with exact spoken delimiters passed with injected correct proposals. The unchanged 299-check suite increased from 10 to 26 issues. The proof is not a usable replacement; it was not merged to the working source and does not establish what live Gemma will return on quotations.

Next, test one independently witnessed direct boundary without a phrasebook, and separately a scratch exact label field when the user has authorized the whole edit and just one datum is missing. Text entered into a dedicated label field is data and is not a second diagram request. Neither recovery nor structured input counts as first-turn voice automation. Keep the sealed gate untouched.

### M4 optional exact-label recovery

The preregistered offline clause-witness ablation stopped at prerequisites. No suitable clause/dependency parser was available in the checked local environments. macOS lexical tagging is not evidence of clause boundaries; earlier lexical tests admitted six adverse cases. No dependency was downloaded, no new model was invoked and no score was claimed.

A separate exact-label field passed independent scratch proof (eight focused tests), then was integrated into the local M4 experiment behind an explicit blank `Type label` action for a current single-slot question. Enter writes literal text only after the normal frame acknowledgment, without a second diagram inference. Ordinary commands remain Gemma-first. The 13 focused checks passed and the full software suite ran 312 with the same 10 broader issues.

Independent app event review exposed one gap before a real window trial: focus could leave and return before repaint, allowing late field text into the normal command editor. Keep cancelled field input quarantined until explicit return to commands, then re-review and test hidden ManimGL with fixture inference at both sizes. This is recovery-only evidence and does not satisfy the automatic milestone gate.

### M4 exact-label native fixture diagnostic

On manifest `495ad39e` the hidden ManimGL workflow passed all seven scoped checks at 800×450 and 1280×720. Four publications per window were explicitly acknowledged after a real GL draw. Exact text produced the intended label with no additional model call, Undo recovered the canvas, cancelled and expired fields did not apply, and ordinary typed and injected-final requests returned to the model-first fixture. An inactive GL repaint followed by stale Return and text before a focused repaint did not escape the exact-field fence. Setup used synthetic command data, a fake model and a fake recognizer, not actual spoken input or E2B. The first narrow-window fault was preserved separately.

Evidence: [800×450 receipt](evidence/m4/label-field-native/800x450/result.json) and [1280×720 receipt](evidence/m4/label-field-native/1280x720/result.json), with synthetic screenshots. This validates only optional recovery UI. No automatic voice gate, sealed suite, milestone completion, commit or push is claimed.

### M4 independent syntax witness rejected

The [frozen offline syntax probe](evidence/m4/PUBLIC-DIAGNOSTIC.md#independent-offline-dependency-witness) fell well below the public gate and allowed a definite conflicting count in one input form. Do not add a syntax-model runtime or continue tuning it against these public cases. The optional exact-label field remains useful separately; neither this probe nor its CPU timing improves the automatic voice score. M4 remains on hold and M5 has not started.

### Test fixture integrity and overnight checkpoint

The old parallel-edge relabel test seeded a pre-existing duplicate using the current user-facing connect route. That route now refuses a duplicate. Test setup now seeds the same persisted shape through trusted low-level board operations. An independent reviewer verified identical graph, edge order, IDs, allocator and history, with the actual relabel assertions unchanged. A separate test verifies new blank/captioned duplicates refuse but reverse edges are allowed. Another fixture verifies a persisted parallel graph containing directed and unheaded edges round-trips. Production file hashes did not change in this pass.

Latest full software: 314 checked, 9 genuine compatibility failures (six legacy bare-name forms and three bare-multiword clarification expectations); historical 20/20. Optional exact-label field: 7/7 per hidden window size with fake Gemma and synthetic input. The larger automatic feature remains on hold: none of grammar extensions, strict quoting, shorter prompt or standalone dependency parsing cleared the coverage and wrong-edit checks together. Do not spend the sealed test set, switch defaults, claim acoustic or live-native success, or start M5. Shipped M3 remains `e647d3c`. M4 work and test evidence stay local, with no commit, push or X release post.

Resume automatic work only on a materially different small, reviewable design that preserves ordinary requests and independent no-write checks. Preserve the option to enter an exact label for an otherwise established edit without automatic credit. Checkpoints do not count as milestone commits.

### Dec 27 M4 restart: registered values in an explicit pending slot

Independent baseline reproduced 314 active checks with nine incompatibilities, 20/20 historical and 14/14 exact-field. A fresh public injected panel scored 7/12 exact positive and 13/16 no-write before changes. Existing/reopened board labels did not confer authority in a new utterance. Two scratch shared-veto ideas caught those three controls but left six of twelve fresh adverse cases able to stage wrong edits at best; one also withheld a valid name. Do not integrate them or open the held-out gate.

An isolated new design fills a live one-use box/stack name slot only on an expressly addressed reply, exact entire supported term and matching Gemma proposal. It is not global speech vocabulary or authority from board history. Independent scratch tests recovered the three historical scoped expectations. Integrated locally: 317 active checks, six unchanged direct bare-name errors; historical 20/20. The broader safety cases were unchanged. Independent review found two scoped edge cases (exact `load balancer` blocked by an out-of-slot host word check, and Unicode confusables in the model proposal); targeted correction and re-review pending. No actual model, acoustic, native acceptance or milestone promotion in this pass.

Scoped correction keeps exact `load balancer` valid only as a complete literal for an existing label slot, and rejects Unicode model/source confusables before ASCII case-insensitive matching. Independent software: 318 active with six unchanged direct errors; 20/20 historical. The [frozen real-Gemma read-only diagnostic](evidence/m4/PUBLIC-DIAGNOSTIC.md#dec-27-explicit-known-name-reply) scored 8/9, short of its 9/9 bar. No board edit, live native window, microphone, acceptance, commit or push. Do not generalize this reply result to direct speech.

### Real synthetic speech file to canvas

A standalone app obtained Speech Recognition permission, then the sample audio returned an actual Apple on-device final without opening the mic. The [one-turn composed test](evidence/m4/file-asr-canvas/README.md) forwarded that exact final to real E2B and hidden ManimGL: one box, one native frame acknowledgment and one undo entry. Final to canvas 1.388 s (not acoustic latency). Independent public audio cohort preparation follows; no M4 release or M5/M6 re-plan gate yet.

### Ten-case public synthetic file audio diagnostic

The [frozen public set and results](evidence/m4/file-asr-canvas/public-ten/) scored 3/10 strict intended outcomes: one of five explicit edits, zero of two plain-name compatibility cases and two of three no-edit controls. On-device recognition returned all ten finals; normalized exact words in three, aggregate nine word errors over 83 reference tokens. One deviation was a missing article that still led to the right drawing; others included a misheard label, endpoint, or verb. All actual finalized bytes went to Gemma without correction. Two exact rendered edits relative to actual transcripts; both observed visually. No control wrote to the board, but one of those controls was misheard and did not earn strict success. All three control proposals were non-abstentions from Gemma, one malformed. No audio-loop device or physical microphone was used.

Median ASR launch-to-exit 0.338 s (recorded file, not acoustic), median Gemma RPC 1.224 s and final-to-settled native 1.387 s. No timeout, swap growth or guard breach. The public diagnostic failed; this does not loosen direct-command authority or change the sealed gate. Next, independently audit which recognition errors changed intent, then consider one small preregistered contextual-vocabulary comparison using fresh audio; protect directions and quantities and do not correct transcripts with test answers.

### Paired recognition-hint diagnostic

The [frozen contextual-hints result](evidence/m4/file-asr-canvas/context-ab/README.md) improved individual words, not exact positive commands. One invalid audio generation attempt was preserved and scored zero observations; all ten corrected source clips were independently verified before any recognition. We ran 20 on-device finals on identical clips per pair. Hints gave 19 to 13 word errors out of 81, 2/5 exact positive results in both arms, and two of five protected controls versus one at baseline. Three controls remained incorrect in both arms; no new role substitution was seen. The preregistered gate failed. No hint or dependency change was made.

An SDK review found potential alternate transcription and token-range metadata, but it is not guaranteed on-device and is not present in the approved probe's receipts. Do not assume confidence is calibrated or silently replace the best final. Any future metadata-only diagnostic needs a fresh cohort, trustworthy exact spans, and no false vetoes on clear commands; count only actual wrong stages a safe veto would prevent. This does not solve the six direct text failures or open M5/M6.

### Durable offline regression replay

Preserved the exact public R1 sources, synthetic audio and Apple finals in a local ignored replay archive with a checked ledger. An independent default offline check matched 25 source files, ten audio inputs, ten historical recognizer receipts and ten in-memory graph expectations. No recognizer, inference, window or input hardware started. Real replay still needs an explicitly supplied, already-authorized identical helper and pinned model under the usual guard; a replay is not a fresh corpus. The 3/10 strict R1 result and the contextual-hints no-go stand. No production change or release.

Decision: M4 remains gated by first-turn direct-command authority and coverage (six active direct-name failures plus independent wrong-edit injections); the file-based harness is now ready to measure a genuinely changed candidate without live microphone access. No further runs on the same inputs to improve the score. M5 and M6 stay gated.

### M4 counted-command guard

The restarted fleet evaluated a non-publishing single-hole direction chooser in mock only. It passed transaction checks with an injected authority witness, but there is no production transcript witness for the unordered phrase. No UI or automatic benefit was integrated. The optional missing caption field likewise does not address the direct-command gate.

The separate counted-residual guard now rejects an unquoted proposed literal if it swallows a recognized drawing predicate with its own count and drawable argument. It reuses the existing role inventory, keeps exact quoted literals, and changes neither Gemma's input nor the presentation/ACK gate. First scratch candidate missed one mandatory control; that result stays failed. After using the shared role inventory for counted plurals, a **fresh** independent public mock set preserved 8/8 valid numeric or quoted labels and blocked 11/11 registered controls (7/11 before); only 1/4 exploratory broader controls passed. The three still-stageable cases use unrecognized verbs. That is a narrow improvement, not automatic safety.

Integrated only the reviewed local compiler `202da47e` and the focused public tests. Independent same-checkout run: 322 active, six unchanged direct-name misses, 20/20 archival, index empty and diff check clean. No live Gemma, mic, held-out test, committed release, push or next milestone. Keep broader automatic M4 on hold until a materially different candidate achieves compatibility and independent no-write checks together.

### M4: exact API Gateway plain-box request

Added only the documented [API Gateway](SYSTEMS-VOCABULARY.md) spelling to the existing independent plain-box check for CPU and RAM. It recognizes the complete English two-word name, compares the proposed name case-insensitively in ASCII, and keeps the casing supplied by the user. Extra modifiers, placement, counts, aliases, and compounds do not qualify for this rule. It adds no authority for a stack, a connection, or other names from the glossary.

The frozen independent mock gate passed **4/4** exact new requests, **8/8** carryover cases, and **26/26** no-write controls. Eight older frozen panels remained unchanged. The local working tree ran **329 tests with four known direct-request failures**: neat CPU rectangle, little CPU rectangle, bare Transit box, and bare Event Archive box. Focused tests passed 3/3 and historical checks passed 20/20. Compiler `022abb30`; focused tests `8f3313c6`.

The broader safeguard still fails a public injected-reply control: “Draw a box named Kestrel swap four rectangles” can stage a box with the swallowed second instruction in its label when the model proposes precisely that. This was an in-memory stage, not a published canvas edit. No native window, physical microphone, live model, sealed test, release or push was part of this increment. M4 remains held. The next verifier direction is a research question, not a shipped change; see the [decision log](DECISION-LOG.md).

An independent review froze a fresh no-model public diagnostic for that direction but did not run it. The available local stack has no eligible independent role verifier; deliberate source evidence can support the assisted exact-input route, not an automatic pass. No candidate-blind score was recorded. Stop this M4 round with the four known direct failures and the broader safety blocker still open. M5 and M6 remain gated.

### Revised M4 gate: source-count experiment rejected

The user approved a separate gate: keep independently clear commands automatic; for genuine ambiguity, leave the board unchanged and ask one focused question. A safe restatement or later exact entry is assisted, not automatic credit. Known unsupported or compound commands must not acquire edit authority. The revised independent acceptance set remains unopened; earlier automatic results and the M3 checkpoint are unchanged.

Scratch V1 (`aeea5c49`) measured counted drawable roles in the untouched utterance before comparing a proposed label. It also tested host input provenance without changing the model request: typed literal quotes can bound exact data, but punctuation in an ASR final could not exempt a conflicting count. The independent public mock packet retained **10/10** positives and blocked **11/11** scoped adverse cases, versus **6/11** before the change. Both ambiguous samples left the board unchanged, but neither received the required question: **0/2 clarification credit**. No canvas was published.

The guard still let the numberless “Orchard downshift all connectors” and unsupported-unit “tam shift five markers” become labels under injected proposals. It also withheld legitimate authored titles “Create Four Boxes” and “Quarterly Metric Four Rectangles”; the latter has two words before the count, so a prefix-length rule would not fix the collision. The original suite ran **329 tests with eight errors**; the independent combined run, including five new focused tests, ran **334 with the same eight errors**. Those were the four pre-existing direct misses, three old compiler API tests for deliberate quoted text that supply no input provenance, and the unquoted “Create Four Boxes” regression. Typed controller success did not turn those compiler API checks into passes. Historical tests passed 20/20. No expectation changed.

**No-go.** V1 stays in scratch and V2 was not attempted. A separate design for one neutral complete restatement without an editable draft is pending. That interaction must not be credited with fixing unsafe stage behavior. No integrated compiler or prompt change, live model, native window, microphone, release, stage, commit, or push. M4 is still open, and M5/M6 remain gated.

### M4: one restatement for a genuinely missing arrow caption

The local experiment now asks one status-only question after Gemma abstains when the original request independently establishes an explicit caption change on exactly one existing directed arrow and supplies no caption. The host verifies both exact, unique endpoint names and their order, the existing edge, and the empty tail. A reverse-direction twin does not block a uniquely identified arrow; same-direction duplicates and unsupported requests do. No ticket, draft, target or candidate text is retained by the question. A complete answer starts a new Gemma-first command; bare labels, “yes”, Apply and old callbacks do not inherit authority.

Independent public software checks passed **3/3** such questions, **3/3** already-complete direct edits, **20/20** no-question/no-write controls and **10/10** lifecycle checks, including synthetic frame acknowledgements. A separate development harness injected the ambiguity disposition for three different requests and verified no-scope mechanics only; it did not establish the host's ability to recognize those requests. The working-tree rerun held the original **329 tests with four known failures**; with the three new focused tests it ran **332 with the same four**. Historical tests passed 20/20. Reviewed compiler `82c7728a`, planner `7b01b8d5`, tests `3d269f1b`.

This is one assisted software path, not an addition to the automatic score or a native result. Neat CPU rectangle, little CPU rectangle, bare Transit box and bare Event Archive box still fail. The earlier Kestrel/swap and numberless swallowed-command counterexamples still block broader safety. No live model, physical speech, window, sealed evaluation, stage, commit, or push. M4 remains open; M5/M6 stay gated.

## M4 | Local default: Gemma plans an ordered transaction, with bounded repairs

Owner-approved development candidate, not a milestone pass or release. Normal launch uses Gemma for the original typed or finalized English drawing request. Python validates the ordered plan against a frozen board, uses bounded structured feedback for up to two repairs, then stages the entire valid transaction once. One matching frame acknowledgment publishes it; one Undo reverses it. There are at most three calls, two seconds per call and four seconds total from acceptance for publication. No unconsumed operation prefix is rendered or written on validation failure. Earlier user and model output stays in bounded user-side data during a repair, not trusted instructions. A canceled call already admitted to the worker may finish, but cannot trigger a repair or publish.

The pinned successor (`1bb8e682` manifest) passed **56 independent software checks**: 40 controller, repair and timing; 4 pre-render Canvas routing; 10 busy, cancellation and failure; and 2 deliberate transcript review. All 15 new repository tests passed. The full active run had 347 cases with the same four historical compact-route errors, and the archival run passed 20/20. Two independent source reviews confirmed the harness and lifecycle boundaries. These were injected software checks; no live model, physical microphone, native frame or sealed run exercised this version.

Known limits: eight statements is a structural upper bound, not a promise that multi-step intent fits existing board geometry, response bytes or the local worker's 64-token output cap. A structurally valid but wrong Gemma batch can still omit a requested edit or turn part of it into a label. The old automatic failures, earlier real shadow failures, and synthetic wrong-plan stages are kept separate (wrong-plan diagnostics were not acknowledged). Remains gated on exact intent and native evidence. Nothing staged in Git, committed, pushed or released; M3 and M5/M6 unchanged.

Owner pilot follow-up: Mohit reports that the new Gemma-first path passed all four exact prompts that the historical compact validator rejected. Record this as an owner-reported spot check, not an independently scored or held-out run. Keep the four failing historical test rows intact. The full automatic and native gates remain open.

### 28 December 2026, 12:44 IST | Independent M4 unblock review

Reviewed uncommitted M4 over e647d3c. `.venv/bin/python -B -m unittest discover -s tests -q` ran 352 cases in 8.169 s: 348 passed, four historical compact-route errors (neat CPU rectangle, little CPU rectangle, Transit, Event Archive). Owner reports four equivalent production commands passed; not independently repeated. `git diff --check` clean before doc edits. Scratch `model_authority.compile_plan` and `Board.stage` accepted BOX Kestrel swap four rectangles, two BOX CPU statements, and a Queue/Store/CONNECT batch with blank arrow name. No frame was acknowledged. The earlier 3/10 file-ASR diagnostic is on a different candidate; no real model, native UI, microphone, or sealed evaluation rerun in this review.

Added the label-addressed identity and semantic coverage unblock plan M4.U0–U4 to MILESTONES.md, recorded D12, recalibrated M5 to reuse the namespace and atomic plan, and M6 to validate migration and label-addressed installation smoke. No application changes, commit, or push. Next unchecked task: freeze the source/fixtures, agree the label namespace and migration contract, and implement/test M4.U1. Keep M4 release and M5/M6 implementation held pending independent acceptance.

### 28 December 2026, 13:25 IST | M4.U0 and U1 developer checkpoint; U2 diagnostic held

Frozen pre-change source/test archive and hash manifest in [unblock receipt](evidence/m4/unblock/README.md). Baseline 352 tests, four historical compact-route errors. Implemented host label registry across nodes/stacks/arrows on the model transaction path, unnamed BOX/STACK marker and automatic Arrow numbering, label-addressed RENAME with internal batch aliases, duplicate and ambiguous-name refusal without automatic repair, transaction-owned monotonic counters and version-2 persistence with version-1 reads. A typed explicit normalization plus confirmation prepares reversible legacy label changes without modifying a loaded file. No model-authored delete authority. Intentional contract-related tests were updated; their original text is archived. No application model fallback or new pre-model parser.

Eight new registry software cases passed; final full run 360 cases in 8.376 s, 356 passed and the same four known compact-route errors. Git diff check clean. Native fake-worker fixture launched for both sizes but did not produce a verdict; a narrow retry with writable temporary cache aborted with exit 134. Model preflight twice denied host memory counters; no live Gemma, native acceptance, or mic used. Public real runtime/native harness prepared but only its blocked admission step ran.

M4.U2 preliminary source-alignment diagnostic froze 20 public hand-authored plan/claim pairs. 8/8 positives and 4/12 adverse cases passed; eight wrong plans remained admissible, including omitted and swallowed instructions, incorrect count/type/direction. Reject this verifier as edit authority, no production integration. No sealed cohort opened. U0 complete, U1 software checkpoint ready for native/independent review, U2 unresolved, U3 access blocked and U4 held. Next unchecked task is a materially distinct independent role/coverage experiment, followed by native fixture and real model smoke on supported desktop once admission is available. Keep M5/M6 held. No commit/push.

### 28 December 2026, evening IST | Scoped M4 acceptance and memory investigation

The unchanged app completed the approved technical-box suite: **268/268 exact edits and Undo**, using one real Gemma E2B across typed input and simulated speech transcripts at two native window sizes. The earlier broad run's misread label and arrow/caption limits remain [separate evidence](M4-CHANGELOG.md). The owner accepted a local M4 release for this narrower scope and deferred physical-mic testing. No broader or held-out pass is inferred.

Two different memory issues appeared. First, early runs stopped when the test guard added an estimated 7.49 GB reserve to sampled host memory. That was not draw.voice using 36 GiB or evidence of a leak. With the owner's 45 GB measured-memory guard, the original full box suite completed. Then the app/renderer process's 5.12 GB peak prompted a separate leak investigation.

The native diagnostic repeated the same CPU box and Undo 72 times. After warm-up and matched GC checkpoints, the stock scene index held **58,593 objects outside the visible scene** and app footprint grew **948 MB** over 60 edits. A Canvas-local weak registry reduced the retained count to zero after GC and growth to **209 MB**. A second, context-bound cleanup of discarded native graphics resources reduced growth to **13 MB**. No installed renderer library was patched. All 72 edits and Undos were exact on each build. The final 268-case regression was 268/268 again, with app-process peak RSS down from **5.12 GB to 0.63 GB**. Gemma ran separately; no new swap was observed. See [the matched memory evidence](evidence/m4/render-memory.md) for exact samples, report hashes, and limits.

The scoped checkpoint (`841840f`), renderer fix (`260eb48`), and release notes are on personal origin/main at `d2c2602`. Mohit posted the M4 thread. M5 was paused during the investigation and is now explicitly resumed. **Next unchecked task:** freeze and test the first opt-in connected-speech proposal with one repeated named entity and one directed link; no stage before explicit approval, one acknowledged transaction and one Undo. Keep M4 command mode unchanged. Run development and independent QA separately. M6 calibration only; no M6 implementation or live mic claim.

### 28 December 2026, late evening IST | First M5 opt-in proposal review

The first detached M5 candidate (`d32ac5e9` manifest) passed 103 developer software methods against the published M4 baseline. For the public request example, the preview reused the existing API Gateway, proposed one new Inventory Service box and one directed arrow, staged nothing before approval, and returned to the seed with one Undo after acknowledgement. These methods injected model replies and simulated frame acknowledgements.

Independent QA scored 32 cases frozen before reviewing the candidate: 6 direct passes, 5 safe rejections of intentionally wrong replies, 4 misses on ordinary phrasing outside the narrow source witness, 15 blocked lifecycle checks, and 2 failures without opt-in. A matched-template supplement passed 27 lifecycle or control tests and rejected all 5 deliberately wrong plans. Exact stock M4 behaved the same on the two failing Commands cases: with an injected valid-looking narrative proposal and simulated acknowledgement, it can publish without Describe opt-in. This did not prove a new regression, but it blocks calling M5's authority boundary safe. No real model, native M5 window, or acoustic trial was run.

Review also found that some legacy non-box nodes could appear in preview as a box, and that first-pass new labels could lose exact capitalization. Fix the narrow named-endpoint contract in a separate candidate and keep the original results. Next unchecked step: independently rerun software cases and finish the real preview-to-approval native harness. The M6 [offline installation acceptance plan](M6-OFFLINE-ACCEPTANCE.md) is planning only.

### 28 December 2026, 23:50 IST | M5 frontend moves first

Mohit set the native [editorial frontend refresh](M5-FRONTEND-THEME.md) as M5's top priority, using the approved light M4 benchmark chart as the visual reference. The refresh is UI-only. The existing connected-speech work and M6 calibration remain separate and otherwise unchanged. No shipped code or behavior changed. Next unchecked step: review a detached theme candidate and confirm label fit, contrast, controls and native frames at both window sizes.

### 28 December 2026, late evening IST | M5 factory execution

Mohit asked to use the complete software-factory workflow for M5. Run from separate frozen candidates: one writer per lane, independently frozen QA, exact fingerprints around verification, fresh source and native review, and a scoped local checkpoint. The installed `codex-evals` baseline scan and `git diff --check` passed on the project before accepting any UI source. The managed launcher’s default role models do not match Mohit’s Astra 6.2 Extra High requirement; use the same deterministic gates with the explicitly approved fleet rather than starting the default launcher or a second writer. No global settings were changed.

The editorial frontend is first. The connected-speech proposal and combined Commands trial remain separate, and M6 stays at planning. Native and real-model outcomes must be reported independently of headless software tests.

### 28 December 2026, 23:55 IST | First M5 editorial render

The detached visual candidate (`ba1225e2` manifest) changed native paint and typography only. Independent headless checks matched the M4 reference in both window sizes for graph geometry, hit targets, saved/reopened board bytes, frame ACK and Undo; 24 toolbar mock states matched, and 52 selected checks passed with 3 renderer-dependent skips. Separate author checks were 77/77. The initial hidden native fixture rendered both 800 × 450 and 1280 × 720 with synthetic CPU/RAM boxes and a Memory bus, no model or microphone. The preview showed the expected paper palette, Georgia wordmark, direct labels and bidirectional arrowheads. This is native paint evidence, not a foreground interaction or memory-regression pass. A first screenshot was sent for review. Next unchecked step: focused own-window captures and live interaction-state/behavior checks on the exact source; no integration or push before those gates.

### 29 December 2026, just after midnight IST | Foreground UI evidence and M5 continuation

The detached paint-only candidate and exact published M4 reference each captured five states at both 800 × 450 and 1280 × 720: blank, CPU/RAM with direction and caption, selection, Present/Edit, and muted error. All four receipts verified the fixture's own focused Cocoa drawable and fresh GL_FRONT, without Gemma or microphone access. This is structural and visual-crop evidence, not real-input or full release acceptance. Mohit checked the existing rounding in the running fixture and asked to keep it; the extra rounding idea was canceled. Independent optical review remains separate.

Mohit asked the factory to continue the rest of M5 until complete. The technical-box automatic and broader-reviewed detached trial remains separate from the visual patch. It does not yet cover arbitrary valid links, and independent review reproduced a draft arriving during inference that could leave an old proposal visible after the draft was erased. It still needed explicit approval, but violates the stale-draft rule. Next: freeze an isolated fix, retest independently, run the scoped native/one-worker workflow, and finish the broader acceptance gates before marking M5 complete. No release or push authorized for this work.

Two independent reviewers verified all four foreground receipts, 20 states and 60 decoded crop hashes for the exact paint candidate. Both gave a scoped optical pass at 800 × 450 and 1280 × 720: readable title, status and labels, one RAM-end arrow tip, distinct selection corners, and readable error/retry copy. The outer Mic border and top divider were not fully inside the header crop. This is a native appearance pass, not native command/Undo or memory evidence. Keep the approved control styling unchanged; next run the separate paired memory and exact technical-box regression before the UI checkpoint.

The separate Commands/Describe candidate now has a draft-generation fix (`17f1c3e4` manifest). Developer checks reproduced the prior stale preview in captured typing callbacks; the successor withheld the old review after typing and erasing a draft, while preserving the tested automatic technical-box path. Independent frozen testing and a native exact-pin rerun are still pending. No backend or proposal logic is being folded into the visual patch.

### 29 December 2026, 00:16 IST | Editorial native regression and M5 diagnostic start

The exact editorial candidate passed **268/268** live technical-box presentations with one real Gemma, typed and simulated-final at both sizes, with one exact Undo each. The app process peak RSS was 0.59 GB and sampled host use was 32.94 GB with no swap growth. Worker cleanup verified. A separate 72-cycle memory comparison ended on loss of window focus: 58 exact, one interrupted, 13 unrun. No memory limit tripped, and all sampled post-GC registry counts outside the visible scene were zero. This is a partial trace, not an exact 72-cycle memory pass.

Independent M5 software checks passed all 26 stale-draft controls and all 44 reviewed-rename controls on their respective pins. The 24-story held-out set is frozen and unrun. A native adapter review caught an evidence defect: an expired plan could be scored as a passive veto. The revised adapter requires a genuine current terminal decision and passed 21 offline checks. The 20-case scoped M5 diagnostic then began on a separate pinned source after the UI worker exited. No physical mic, held-out run or M5 release.

The first M5 native diagnostic ended with 20 planned: 2 structurally exact pending optical review, 2 failed Commands-link review cases, 1 interrupted Describe case and 15 unrun. The typed technical box added one box and undid correctly; the typed passive narrative reached the authority refusal without a stage. Both explicit link attempts returned a compiled model plan containing a caption operator despite no requested caption; neither produced a review, stage or ACK. Describe did not establish a valid proposal before the third call was interrupted with an unavailable worker-memory reading. The worker and owner cleaned up; the 45 GB cap was not reached. Preserve this run; do not rewrite the model's plan to make it pass. Next: diagnose output contract and runtime telemetry in separate detached work, then independently rerun an exact successor only.

The fresh editorial 72-cycle retry completed **72/72 exact with Undo**, zero focus or memory interruption, and verified owner/worker cleanup. App physical footprint after diagnostic GC rose **9.26 MB** from cycle 12 to 72 (638.37 to 647.63 MB), compared with **13.25 MB** in the published M4 memory-fix baseline. The outside-visible registry stayed zero after every GC; graphics cleanup was armed and no swap grew. This clears the matched memory check, not all possible memory behavior. Full report SHA-256: `9764053a5ba053c36a21e0e9e4ecb7cf92a9300196480fc8273220708edef339`. The exact native technical-box regression was **268/268** with Undo, report SHA-256 `d7c0bf9f19daf08166d0afa2f71e13b7255ad6741133ac2053f77dccd5e8a813`.

Applied only the four verified editorial frontend files to the local checkout. The exact manifest still verifies, editor/memory/persistence/viewport checks pass, and the factory regression scan is clear. The user's current button styling is unchanged. This is the local UI checkpoint only; no commit or push, and no behavior candidate mixed in. M5's connected-speech and review acceptance remains separate and open.

### M5 frontend consistency audit
- Aligned divider endpoints and literal-entry text to the existing rails, named separate border and padding roles, and replaced duplicate idle guidance with one instruction and “Ready.” The approved buttons, type, icons, hit targets and backend were not changed.
- Two independent reviewers passed the five foreground fixture states at 800 × 450 and 1280 × 720; all 60 crop hashes verified and all ten paired graph crops were pixel-identical. The complete findings and limits are in [M5-DESIGN-AUDIT.md](M5-DESIGN-AUDIT.md). This is not the connected-speech acceptance gate.

### M5.0 | Public native Commands and Describe fixture pass (29 December)
- Compact Describe product freeze `3eba43329e0d218aea1b1a15387f529d6814fb0dc5e11a81def1504101eda5cc`; native adapter `4982074c8d474d9ef12d6531af1cf7047635c4a49d49ba9c14bf1d3b3fca8667`; unchanged 20-case design. Owner receipt digest `b18dbe1a526bc5447af6cf20d2992dcd59c6d661da14b11a2811b3caa7d12c23`.
- Earlier live attempts each stopped after four structural passes: Describe rejected an unbound literal reference before generating a valid plan, then exhausted the original deadline. The longer cue did not fix this and regressed the prompt-size limit on dense boards. The shorter cue states `CONNECT` only for two existing boxes, and `BOX` first then `CONNECT` when one is new; the interpreter, explicit approval, three-attempt maximum and four-second turn limit are unchanged. Both prior dense first-request cases fit the original cap; the larger matched retry still fails closed.
- Exact compact run: 20/20 structurally correct, zero failed, interrupted, or unrun. Independent review passed all 20 retained visual journeys across 800 × 450 and 1280 × 720, using typed and injected finalized transcript inputs. All 78 stored crop hashes verified. Each of four Describe routes showed the right box and arrow before approval, applied only after approval and restored the original graph with one Undo. Passive and Stop controls made no graph edit. One Gemma worker served both sizes and reaped normally; 32.29 GB peak sampled host non-file usage, unchanged 45 GB guard, zero swap growth.
- Scope: this is the public bounded M5.0 fixture, not full M5 acceptance, microphone/ANE evidence, or release. Next independently verify the combined UI and multi-edit/correction candidate, including save/reopen and export, then evaluate a frozen separate corpus without tuning against it.

### M5 | Combined UI and multi-turn diagnostic (29 December)
- Combined product `538a238763b49d155bbc5cc2ae00bfc81f523e34d5f2599544a06f9725a90caf` passed 58/58 independently frozen offline presentations, plus the separate M4 checks. This does not replace the earlier one-link native result. Both ordinary multi-turn native tests used the approved refreshed UI; old UI is reserved for labeled comparison only.
- Native typed 800 × 450 J2 sentinel with the combined product (owner receipt `c5a1314d7f60fe29fa375ad26d659b1e21a1fa50da347ac330478edcb64310c1`) rendered the automatic DNS Resolver seed, then rejected an unknown literal reference at operation three on two Describe replies. Third attempt hit the original deadline. No chain preview, approval or edit; correction, Undo and file steps were not reached.
- One follow-up trial with exact repair-only adapter `7ed1d230b687582b73068229af0b5654c169efe24bd0223faa28f92dbc708c74` (owner receipt `ddb56c7035ba9b7c88ce74e6a37df9e7bdaa15431bc73a361ebe0906dfbdf3de`) repeated the result. Each run is 0 verified whole journeys, 1 interrupted, and 3 planned scope cases unrun. Both verified the owned worker and group were reaped, with no memory guard stop. The error identifies a failing reference, not the emitted name.
- Stop prompt-only retries for this chain. Investigate a distinct board-bound handle representation offline before considering another native test. Connected-speech acceptance, physical microphone and held-out testing remain open. No release or scope reduction is implied.

### M5 | Chain handle and structured-output observations (29 December)
- A board-index handle pilot passed the independent software and compatibility gates, then stopped before chain preview in the native typed sentinel. Both replies failed the handle contract; the final retry expired. The exact DNS Resolver seed remained the only acknowledged edit. Zero completed journeys, one interrupted, three unrun. Owner receipt digest: 627e86da582549a07177a45840e7a44e0500826c4e0c50eb33f13e75f4bb1efd.
- A separate, headless fixed JSON diagnostic returned a conforming shape for the conflicting-format case. This is observational, not proof of decoder enforcement. For the unchanged public J2 chain Gemma returned a well-shaped JSON object with a non-plan verdict and nonempty effects. The whole-response verifier rejected it; no board, preview, release action or fallback. Both responses returned, guard did not trip, worker reaped and private cache removed. Owner receipt digest: a8cecf73316f3909b9dba2f2bfb3a4f2ecb2521533386b43e5a3a8cb44c173bc.
- Full M5 still requires multi-link Describe at the owner's direction. No replay of unchanged failed pins. Further feasibility work distinguishes mutually exclusive decisions and effects at the decoder boundary without forcing a plan or weakening the whole-request validator.

### M5 | Disjoint plan or abstention diagnostic (29 December)
- One guarded, no-stage diagnostic used a strict two-arm JSON schema with independent Unicode checks. The conflicting-format row returned a well-formed effect-free clarification; the exact public J2 chain returned an effect-free `none`. These are two observed conforming shapes, not proof that the native decoder enforced the schema. The supported J2 request still failed semantically.
- Zero whole diagnostic qualifications; both model replies returned, verified reaping and private cache removal, no memory guard trigger. No board preview, edits, native UI test, or held-out credit. Owner receipt digest: 6eb21191d38cf350ed8ec99d969336f8465394746c41cc3d1924568a97abee16. Do not rerun this pin, force the model to plan, or change the M5 scope. Evaluate a materially different approach before another live session.

### M5 | Two separately authored links (29 December)
- Tested an observe-only alternative to asking for a complete chain in one reply: one guarded E2B worker may explicitly author each of two links, with one shared four-second budget and a complete independent verifier. No partial preview, no board writes, no third call, no altered default.
- The public J2 request returned a shape-valid abstention for the first link. By design the second call remained unrun. Zero completed chains, no guard/transport error, clean reaping and cache removal. Receipt digest: 0bb3407933b8032b71cdbe6840bef3f0234251ebdbf74cd0ecaee770ea297802.
- No justification to relax memory/deadline, force a plan, or retry identical variants. The full multi-link gate stays required. A one-off test of the already installed E4B on Metal would be a separate model and backend diagnostic, not default approval, and is pending owner decision.

### M5 | Isolated installed E4B on Metal (29 December)
- Owner approved one isolated launch. Guarded startup was initially held for another model worker and then for desktop headroom. The reviewed one-shot diagnostic subsequently ran with verified Metal offload. No app, board, or defaults were changed.
- Both replies abstained with no effects. The supported public J2 chain failed (641.84 ms); the unsupported control correctly abstained (656.31 ms). The 2-second response limit and 45 GB measured host ceiling held, peak 35.83 GB, no additional swap, clean worker and cache cleanup. No app or release credit. Owner receipt SHA-256: 86d061b381d9f024420bc410da9ef6022256e45efbefa47959fe41b7435e7a07. The one-off is consumed; full M5 remains blocked on multi-link Describe.
- The owner requested one identical reproduction. Same fixtures, inference, scoring and safeguards, distinct one-shot permit independently reviewed. E4B returned the same effect-free `none` for both requests again: supported J2 miss at 574.84 ms; unsupported no-op exact at 591.18 ms. Peak sampled host use 34.57 GB; no guard failure, clean worker/cache retirement. Receipt SHA-256: 51c88488e3e1ae1996844056e3e57f24446b9510f467c05424e351879aa46062. No default changed or further identical rerun authorized.

### M5 | Gemma-only repeat and indexed-chain diagnostic (29 December)
- The owner canceled the rule-based fallback and directed Gemma-only interpretation with a clear repeat prompt when no valid plan can be produced. The repeat-message candidate passed independent offline review. The separate Gemma-only entry-point candidate was held for broader compatibility and live gates. No production code or repository refs were changed.
- The one-time detached E2B indexed-effects diagnostic (exact bundle `9b2f5cfae4346730e3ef3f1de6d1ae285da9a785fd2836358412364208207006`) stopped at worker readiness with `unverified_ready` / `competitor_probe_failed` after a clear read-only admission check. Neither public row was scored; this is not a chain or model-accuracy result. The receipt reports owned reaping and cache removal; the process-census completeness issue is being checked separately. No app, board, or default model changed, and the one-shot allowance remains consumed. Receipt digest: `1d9fb92bbc553371a182e1307bc5d0f4b88f6e9757e431f213d6f8577159921c`.

### M5 | Scoped native technical-box regression (29 December)
- One independently reviewed, guarded native run of the detached Gemma-only candidate booted with one real E2B worker. Of 268 frozen cases, 49 exact typed compact cases passed with native frame evidence and direct Command-Z. One typed request ('Create a box labeled Stack') produced no exact edit; another stopped before a score when worker continuity could not be verified. 217 cases were unrun. No memory guard failure, about 35.67 GB measured peak, zero swap growth, verified owned reaping and scratch cache emptied.
- This is a blocked scoped regression, not a multi-link, microphone, full M5 or ship result. No default, production board or Git ref changed. Owner receipt SHA-256: `a633f08222e5d41c7adf064ec0bcb9bf77bcd7653fde26eaddff70578e58de75`.

### M5 | Sequential native workflow and shutdown checks (29 December)
- Current scope: build the connected diagram from separate finalized statements. The previous one-shot paragraph diagnostics above are historical, not release tests. Public coverage uses three automatic boxes, two separately approved arrows against the existing boxes, and one Undo of the second arrow. Four journeys cover typed and injected-final input at 800 × 450 and 1280 × 720; no physical microphone was used.
- The first native attempt stopped on focus loss. The authorized restart drew all three boxes, then rejected a duplicate-label proposal before the first arrow could preview or change the board. The prompt correction explicitly tells Gemma to emit only a link when both boxes already exist.
- Two subsequent native runs each recorded 20 exact first-reply stages and frame acknowledgments plus four exact Undos. Both independent reviewers verified all 44 captured images from the first completed workflow, including the visible approval previews, arrow directions, and restored graph. Neither runner exited successfully: its competing-process census could not verify the worker during shutdown. No competing model was reported; both runs verified owned cleanup and no swap growth. Receipts: `76dc6328e6792704b5f6415e0df5c574e3ef22bf2d26eaa7996b858f7a121e7f` and `5d282fac8fb86acf9d49bbf8cd8d8e3ed389cac9b1fc8827d2e0b1e73998e4c4`.
- The second receipt narrowed the failure to a mismatched command line in the shutdown census; it did not identify the exact operating-system cause. A detached runner revision passes independent offline checks by completing ordinary censuses before and after bounded owned shutdown rather than sampling across the transition. Product, frozen cases, and scoring are unchanged. At the 19:00 IST check the projected desktop reserve blocked another live run. No clean suite pass or M5 release-readiness claim.

### M5 | Friday integration and acceptance status (29 December)

The local checkout now contains the sequential candidate. All 26 product modules match the previously exercised product aggregate `79efa500f7d5e1bb934869fda1acb471eff01d0901b51f4b1380ff37cd690706`. The native app uses Gemma for finalized requests. The former rules-based CLI exits without editing. Historical controller fixtures select their archived mode explicitly.

- Friday managed check `576775e3fec77fcc2a6ecdf58eb8ab079c5e433df147aebd359faace80e1c4c5` passed independent review and 35/35 M5 tests. Replay with `.venv/bin/python -B -m unittest discover -v -s tests -p 'test_m5*.py'`. The [frozen journey](../tests/fixtures/public-sequential-m5-v1.json) uses injected model replies and simulated frame acknowledgments. It covers both input routes, proposal replacement, stale approval and frame rejection, Undo, persistence and SVG direction. A separate temporary-file check saved and reopened the complete two-link graph before Undo on both routes. Node IDs, edge IDs, allocation counters and exported arrow directions matched.
- The M4 replay passed 67/67 technical boxes per input route with injected replies and Undo. Full discovery ran 481 tests with 15 failure events and 6 errors. Their names match the detached Entry6 suite. Four compiler errors predate Entry6. Remaining discrepancies include the retired CLI, typed migration confirmation and earlier automatic transaction expectations. These remain visible in discovery.
- Prior native receipt `5d282fac8fb86acf9d49bbf8cd8d8e3ed389cac9b1fc8827d2e0b1e73998e4c4` records four repetitions of one public journey. Before repair, 12/12 requested nodes and 8/8 directed links matched with no extras (100% precision and recall on these repetitions). All 20 requests reached frame acknowledgment, including eight reviewed proposals. Four Undos restored the prior graph. Median model dispatch to reply was 1.419 s. Median reply to automated approval staging was 0.131 s. Neither measures human or acoustic latency. The shutdown failure still blocks that receipt.
- Revised native runner `abb40d0bff124ca2c9407673ffcc687e37ea96dbeffe8257093b71c70c75f314` passed six shutdown tests and offline adapter verification. The live admission check found no competing model and an unused permit, but projected less than 7 GiB desktop reserve. No new launch. A clean native run, live correction and file round trip, native M4 regression, independent controls and acoustic evidence remain open. No promotion or release.

### M5 | Sequential native pass and Friday refresh, 29 December

[Native receipt summary](evidence/m5/sequential-native.json) for the pre-refresh product. The revised runner exited cleanly. One local E2B completed four repetitions of the same public scenario, with 20/20 first replies acknowledged and 4/4 Undos. All 12 requested boxes and eight directed links matched without extras. Median dispatch to model reply was 1.359 s, reply to automated approval staging 136 ms. Peak sampled host use was 31.84 GB with no swap growth. All 44 decoded crops matched the prior independently reviewed captures byte for byte. No fresh independent optical verdict. Each completed graph round-tripped through file APIs offline with identical SVG output.

Friday reproduced 15 failures and six errors. The repair updates obsolete CLI, approval and batch expectations, preserves the original 481 test IDs, and separates compiler coverage from mutation authority. Friday's last repair review caught implicit finish modifiers and capitalized label markers. Both reproduced and passed after local fixes. The UI review requested native proof. [Compact](evidence/m5/friday-800x450.png) and [large](evidence/m5/friday-1280x720.png) static native renders show the new masthead and controls. The paper is solid to keep the drawing surface clear. Integrated discovery passed 488/488 and historical discovery 20/20. Neither managed run issued a final CHECKED verdict.

Still open on the combined revision are live correction, save/export/reopen, M4 native regression, independent held-out evaluation and acoustic timing. No release or promotion.

## 1 January 2027: M6 development, not release

- Implemented build/diagnostic identity, explicit app-owned offline provisioning,
  literal box/stack handling, separate arrow captions, reviewed renames, and a
  view-only dotted grid.
- Independent offline review found stale queued corrections and misleading
  legacy rename previews. Added fences and regression tests, including Stop
  receipts and exact existing numeric handles.
- The public injected dense-design replay completed only 3 of 12 statement
  orders. Caption/route congestion remains; no real Gemma or microphone pass
  was claimed. See [M6 status](M6-STATUS.md) for the evidence and open gates.

### M6 | Local runtime, routing and native smoke

- Imported the owner-approved, fingerprinted local E2B artifact and worker
  packages into the app-owned runtime. The source cache was unchanged.
- Restored continuous host/worker memory supervision with atomic write and
  ACK fences. Independent probes found and then verified fixes for retirement
  races, including a positive RSS/identity sample immediately before exit.
- Reproduced the public stacked-DB miss: Gemma returned `BOX DB`. The host
  rejected it without a write. A generic plain-versus-stack example in the
  initial prompt then passed the focused native smoke at both sizes:
  40/40 steps, 44 captured frames, four independent visual reviews, clean
  worker shutdown and no swap growth. This used injected speech finals, not
  the physical microphone.
- Bounded routing, caption leaders and an immutable prefix memo improved the
  ideal public replay to 10/12 complete orders (243/248 statements). Two
  Stripe orders remain unresolved; no partial result is release acceptance.
- Native matrix evidence/launch verification, fresh independent acceptance,
  physical speech and a second-Mac distribution check remain open. No release,
  commit or push was made.

### M6 | Dense layout and isolated native qualification

- The approved re-layout preserves manual anchors, presents all automatic
  moves with the link, and restores the whole change in one Undo. A dense
  Stripe replay exposed a marginal 0.9-second placement search. Bounded
  geometry hot-path optimization preserved eight paired geometry/SVG outputs
  and brought that case below the unchanged deadline.
- The full public injected matrix passed 48/48; the default suite passed 388
  tests with six opt-in skips, and the offscreen grid suite passed 6/6.
  [Offline checkpoint](evidence/m6/public-offline-59c951fe809c.json).
- A real isolated same-Mac worker import verified 1,247 files and the model,
  refused overwrite, and preserved sentinels. It is not a portable install or
  a second-Mac qualification. [Receipt](evidence/m6/real-import-rehearsal.json).
- The original checkout path triggered a stalled native bootstrap. A
  byte-matched, self-contained temporary snapshot avoided a new Documents
  permission grant. Real Gemma reached turn 10; the rendered three-card
  stack was correct, but the test verifier rejected its two-line label. The
  run remains failed and uncredited; worker cleanup was verified.
  [Diagnostic](evidence/m6/native-diagnostic-59c951fe/diagnostic.json) ·
  [Frame](evidence/m6/native-diagnostic-59c951fe/turn-10-ack.png).

### M6 | Public native matrix and offline packaging gap

- Source `78565eac1b6db5e6e9fa59dbf0955b41936640c53493c0f66c0e8b7aaff4994b`
  passed all 48 public native journeys (1,040 turns, 1,672 frames, 12 layout
  previews). Both independent visual reviews passed with the compact thumbnail
  readability caveat. Every worker and watchdog cleaned up without swap growth.
  [Native summary](evidence/m6/native-public-78565eac.json) ·
  [Visual review](evidence/m6/native-visual-review-78565eac.md).
- Warm input-to-visible p95 ranged from 1.71 to 1.76 s on the public harness.
  This excludes acoustic and click-to-frame timing. [Timing](evidence/m6/native-timing-78565eac.json).
- Independent local archive inventory found 20/65 exact renderer and 6/9
  exact worker wheels. The existing-Mac worker import succeeded, but the
  portable offline bundle is incomplete. [Missing archives](evidence/m6/offline-wheel-gap.txt)
  and [hash sets](evidence/m6/offline-wheel-gap.json). No network download,
  reconstructed wheel or second-Mac install was used.
- Fresh independent source-backed acceptance, consented physical speech and
  independent portable distribution checks remain open. Nothing was staged,
  committed, pushed or released.

## 2 January 2027 (UTC): M6 polish, wheelhouse and eval baseline

- Working tree on `b5adc45268f5c89eab3c9db80cb3bb567c24664d`, dirty. Qualified
  source `e0a1c9ebc553882d62c4fd3a40ff00f29c97d184582c358099d5aac5321cbf46`.
- Item 1 shutdown drain: focused planner-close and watchdog suite 12/12, no
  skips; independent read-only review passed. No native credit.
  [Queue](../learning.md).
- Item 2 software recheck: default suite 400 ran, 394 passed, 6 opt-in skips;
  public structural replay 48/48 cells, 992 turns, 0 failures.
  [Software](evidence/m6/software-e0a1c9eb.md). After restoring
  `tests/test_m3_continuous_wire.py` from `HEAD` (3 tests) the tree runs 403
  tests: 397 passed, 6 skips.
- Wheelhouse: 48/48 missing originals fetched and hash-verified (45 renderer,
  3 worker), 62,967,805 bytes staged in the ignored `.local/wheelhouse-staging/`,
  0 SHA-256 mismatches. A verified original now exists for 65/65 renderer and
  9/9 worker pins. [Availability](evidence/m6/wheelhouse-availability.md) ·
  [Fetch](evidence/m6/wheelhouse-fetch.md).
- Notices draft: 74 package rows, 71/74 ship licence text, 3 flagged. No legal
  review. [Draft](evidence/m6/third-party-notices-draft.md).
- Offline bundle and disposable rehearsal: 74 wheels assembled in the ignored,
  uncommitted `.local/offline-bundle/` — renderer 65 wheels (81,830,636 B),
  worker 9 wheels (46,834,243 B), 128,664,879 B total; 74/74 SHA-256 match the
  lock digests; `SHA256SUMS-renderer.txt` / `SHA256SUMS-worker.txt` at the
  bundle root (bare filenames, verify from inside each wheel directory);
  `BUNDLE.md` and `NOTICE.md` (827 KB, 74 rows: 71 verbatim, 3 missing text,
  17 flagged verify-before-redistribution). PyPI `coreai-core==1.0.0` accepted
  by the owner as this pin's source. A `mktemp` HOME/TMP clean-install
  rehearsal of a working-tree copy (dir deleted) passed: `setup.sh --wheelhouse`
  exit 0 (CPython 3.13.16, 65 packages, `pip check` compatible, Swift helper
  built and ad-hoc signed); `setup-npu.sh --wheelhouse --model-file` exit 0 once
  the manifests sat at the bundle root (model SHA-256 OK, 3,199,664,784 B,
  9 packages, READY written). [Bundle](evidence/m6/offline-bundle-2027-01-02.md) ·
  [JSON](evidence/m6/offline-bundle-2027-01-02.json) ·
  [Renderer log](evidence/m6/offline-bundle-2027-01-02-rehearsal-renderer.log) ·
  [Worker log](evidence/m6/offline-bundle-2027-01-02-rehearsal-worker.log).
  Not run: app launch, GUI, inference, READY handshake, microphone, offline
  functional smoke, the M6.1 independent clean-install gate and a second
  physical Mac.
- Evolving eval harness baseline on `e0a1c9eb`: default 394/400, replay 48/48,
  runner checks 233/233, 3/3 adversarial cases E001-E003; no fingerprint change.
  The final-tree entry (`2027-01-02T13:56:29Z`, after `tests/test_m3_continuous_wire.py`
  was restored) records default 397/403, replay 48/48, 233/233, 3/3, fingerprint
  unchanged. [Latest](../../codex-workflow/drawvoice-m6/evals/latest.md) ·
  [Ledger](../../codex-workflow/drawvoice-m6/evals/eval-ledger.jsonl).
- Not run: native Computer Use qualification, live model, physical microphone,
  and any install into a real environment or runtime (the bundle rehearsal ran
  only in a deleted `mktemp` directory). Nothing was staged, committed, pushed
  or released.
