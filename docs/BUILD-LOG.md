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
