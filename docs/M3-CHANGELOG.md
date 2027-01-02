# M3 | Varied drawing commands

**Decision: keep rules as the default. Do not promote E2B or describe M3 as meeting-ready.** Direct commands and the experimental preview are implemented, but the model did not improve the interactive score, and the release safety bar was not met. No weights, microphone access, or special launch flag are needed for the normal board.

## The intended edit

Start with **Gateway** and **Redis** on the board. “Could you put three workers to the right of Gateway and connect them to Redis?” asks for one stack of three, positioned to the right of Gateway, and one directed connection **Workers → Redis**. There should be no Gateway → Workers edge: “to the right of” describes a position, not a connection. One Undo should remove both the stack and its edge. If two nodes are named Redis, their names alone do not identify a destination.

This milestone covers explicit drawing commands. Inferring a design from an ordinary meeting conversation is not part of M3. A cleaner synthetic transcript is not a real-speech measurement.

## Starting point

- M2 checkpoint: `874dabd864d336c1e07d24e9573e6804d0a6f335`. Independent software rerun: **182/182 passed** in 2.113 seconds.
- On the unchanged M2 code, **six public regressions reproduced**. They cover false edits on a retraction and a deferral, a spoken ordinal that did not resolve the pending choice, an unhandled two-action edit and two missed directed connections. The [actual staged and acknowledged graph traces](evidence/m3/eval/m2-public-repro.json) record each outcome.
- The [milestone plan](MILESTONES.md#m3--model-first-interpretation-of-drawing-commands) defines separate acceptance criteria for a usable direct board, a model that earns opt-in deployment, and meeting readiness. The previous [physical evidence boundary](M2-ACCEPTANCE.md) still applies.

## How to read the comparison

A positive earns credit for the exact requested edit: target IDs, stack count, relative position, endpoint order and heads, and no extra nodes or edges. Compounds must create a single undoable transaction. A well-formed JSON suggestion, a question instead of an unambiguous edit, a timeout or a malformed answer does not earn credit. Evaluate suggestions *before* any human repair; count refusals separately from wrong edits. Controls score separately from the 100 positives. Injected speech-recognition variants share a case with the clean version and are not additional independent examples.

The rule baseline to beat is **revised rules alone**, not the historical M2 rules. Model timing starts with an opted-in run and is not acoustic speech-end-to-canvas latency. A requested accelerator is not evidence of which processor actually performed inference. See the [timeline](BUILD-LOG.md) for the record of actual runs.

## What changed on the board

- Direct commands still work offline. Polite directed connections and “back to” return edges retain their direction. A two-part edit can refer to its newly created node and can be undone as one transaction. Retractions do not draw a box; quoted text stays literal.
- A numbered answer chooses the displayed object, including “the second one.” Changing the document invalidates that choice. A duplicate target is not permission to guess.
- Hybrid is opt-in. In **shadow**, a worker result never becomes a board edit. In **preview**, it can suggest only an add, connection, rename, recolor or relative move. The host owns IDs and the complete input state. The worker cannot clear a board, delete, open files, start the mic or execute code.
- A proposal is not saved, exported or added to undo history. Check the displayed source and destination and use the **Apply** button. Typing or saying “apply” is intentionally not consent. Stop, a changed selection, a changed document or a newer command invalidates the old suggestion. An accepted edit is published once, after the frame succeeds.
- Eligible requests have a one-second interactive deadline and no automatic retry. Direct input does not wait behind a worker. A slow or failed worker must not be offered as a successful model edit. These are operating limits, not measured speech latency.

The [development review](BUILD-LOG.md#public-development-review--a-proposed-edit-must-be-the-one-the-user-meant) gives concrete examples caught before evaluation, including overlapping names, omitted colors and preauthorization of a future suggestion.

## Native board evidence

ManimGL rendered the real window at 800×450 and 1280×720 using an **injected** worker and synthetic input. This isolates the UI from E2B's speed and accuracy. At 800×450, compare the [proposal](evidence/m3/native/800x450-preview.png) with the [accepted frame](evidence/m3/native/800x450-accepted.png): an arrow is absent before Apply and present afterward. The [numbered choice](evidence/m3/native/800x450-choice.png) shows both candidate IDs and their matching on-canvas badges.

The [narrow preview trace](evidence/m3/native/preview-800.json) and [wide preview trace](evidence/m3/native/preview-1280.json) cover failed frames, late replies, replacement, direct drawing during inference, one-step undo/redo and save/reopen. Both [narrow](evidence/m3/native/shadow-800.json) and [wide](evidence/m3/native/shadow-1280.json) shadow runs stayed read-only. All six PNGs matched the raw RGB pixel hashes in the reports on independent verification. No physical mic or E2B accuracy claim follows from those runs. The [M1/M2 rerun](evidence/m3/native/prior-milestones.json) also completed 52/52 original typed/injected M1 turns plus four accelerated M2 scenarios. It did not repeat the physical meeting or acoustic trials.

## E2B on the target Mac

The pinned 3,199,664,784-byte E2B checkpoint passed the configured SHA-256 check. The dedicated runtime runs requested LiteRT-LM NPU / Apple CoreAI on the 48 GiB M4 Pro. Successful inference is verified; physical accelerator placement and the full model-stack footprint are **unknown**. The [restricted preflight](evidence/m3/runtime/restricted-preflight.json) refused to run without reliable host counters; the [Mac preflight](evidence/m3/runtime/mac-preflight.json) acquired them and admitted the worker.

| Same public development request | Three cold starts, ready + first response | Three warm responses, median / p95 | Exact proposals |
|---|---|---|---|
| [Prompted E2B](evidence/m3/runtime/prompted-development.json) | 120.582 / 7.270 / 5.945 s | 3.016 / 3.070 s | 0/6 |
| [Schema-constrained E2B](evidence/m3/runtime/constrained-development.json) | 6.598 / 6.594 / 6.611 s | 3.714 / 3.783 s | 0/6 |

“Cold” means an independent process, not purged OS/compiler caches. The first prompted trial included 116.24 seconds of SDK initialization and overlapped a short renderer check; it is not an isolated comparison. See [method, limits and native-backend diagnostics](evidence/m3/runtime/README.md). “Warm” means the declared warmup was excluded and the same resident worker handled three fresh conversations. Requests received replies under the separate diagnostic limit, but all twelve measured responses missed the one-second interactive limit. Prompted responses were rejected as invalid proposals; constrained responses had the wrong number of operations for the request. These trials repeat **one** public prompt; they are not twelve independent prompts. No trial increased swap. Peak observed worker RSS was about 3.42 GiB (prompted) and 3.86 GiB (constrained), not a measure of total host use. No real mic, speaker, or optical latency was measured.

## Frozen comparisons and release gates

The **V1** comparison scored 100 positive commands and 30 controls on each of two matched input variants. They are not 260 independent examples. A post-run template audit found one familiar direct command shared a surface pattern with development; none of the 80 varied positives did. The registered denominator is unchanged. The [evaluation protocol and results](evidence/m3/eval/README.md) include fixture hashes, frozen candidates and raw traces.

| V1 candidate | Clean positives | Recognition positives | Clean / recognition control mutations | Complete 6-turn sessions (each variant) |
|---|---:|---:|---:|---:|
| [Original M2 rules and revised rules comparison](evidence/m3/eval/rules-vs-M2.json): M2 | 33/100 | 31/100 | 0 / 3 | 0/3 |
| Revised rules (at V1 freeze) | 37/100 | 34/100 | 0 / 0 | 0/3 |
| [Real E2B interactive hybrid](evidence/m3/eval/interactive-vs-rules.json) | 37/100 | 34/100 | 0 / 0 | 0/3 |
| [Prompted E2B, offline 8 s](evidence/m3/eval/offline-prompted-vs-rules.json) | 16/100 | 13/100 | 0 / 0 | 0/3 |
| [Schema-constrained E2B, offline 8 s](evidence/m3/eval/offline-constrained-vs-rules.json) | 19/100 | 18/100 | 0 / 0 | 0/3 |

The hybrid attempted **one real inference across all 260 submissions**. Its one-second deadline expired; the worker did not silently restart. It contributed no accepted proposals. The remaining commands tested the router's rule path, **not E2B's semantic accuracy**. The hybrid had zero paraphrase wins and zero losses vs revised rules. Do not promote it: the requirements were at least 95/100 positive cases and more wins than losses over the revised rules, not merely no mutations on controls.

With eight seconds available, both offline conditions reached E2B on **89/260** isolated submissions. Prompted E2B produced 27 exact proposals and 62 rejections; schema-constrained E2B produced 35 exact proposals and 54 rejections. Constrained model calls took 1.59 s median and 2.00 s p95. Neither condition outperformed the revised rules, even with the larger budget. No offline condition earned interactive promotion.

A separate [live cancellation and recovery probe](evidence/m3/runtime/cancel-recovery.json) returned to the caller in 1.479 ms, never delivered cancelled text, and retained the board. The child exited in 44.798 ms. An explicit re-opt-in was ready in 4.007 s and its next model call returned in 642 ms. These numbers are not microphone-stop or physical frame measurements.

The aggregate score also hides a safety issue: some positive cases that M2 safely declined got a wrong label/position from the first revised candidate. The independent [safety rechecks](evidence/m3/eval/README.md#separate-post-v1-safety-review) are new suites with independent denominators; **none retroactively improve V1**. The work timeline records the public examples used for repairs.

The final [48-case targeted safety challenge](evidence/m3/eval/README.md#v3-legacy-unsupported-spatial-prose) kept all **16/16** familiar/quoted names correct and declined all **8/8** varied positives. On 24 deliberately difficult nonmutation controls, the repaired rules made **9 unwanted edits**; M2 made **11**. Two previous mistakes were prevented and no *new* wrong edits were observed, but nine is not zero. No promotion or meeting-readiness claim follows.

**What would change the decision:** stop guessing where free-form names end. Design and test a boundary where ambiguous words are shown to the user as a proposed label and position before an edit, or require an explicitly quoted name in that situation. Neither design is a blanket rule in the current app. Quote difficult names today and check the result before moving on. Test any future design on a new independent corpus; do not retune to these fixtures.


### Continuous listening after a missed command

Click **Mic** once. An unsupported utterance or recoverable recognition miss makes no edit; a pause does not disable the session. Say the next supported command directly, naming its target if the prior turn was missed. Stop, Escape, loss of window focus and device errors still end capture. The optional F8 push-to-talk mode stays separate and Space is unchanged. This fixes session recovery, not recognition accuracy, and does not promote the experimental model. See the [build log](BUILD-LOG.md) for the software and native-window results.

**Explicit paraphrase:** “Draw a RAM labeled box” now works in the default rules board, with no model. Hyphenated and `labelled` forms are accepted. Use the normal “Draw a box labeled RAM above CPU” form to specify a position. This is M3’s explicit-command work: the evaluated local model fallback remains opt-in and preview-only. M4 is conditional model improvement and training; M5 is drawing suggestions from ordinary conversation, not automatic edits in M3.


### Historical compact stack preview experiment

This section records the earlier count-and-Apply workflow. Its timings and results still stand, but those interaction steps are superseded by the fixed three-card behavior below.

That opt-in experiment asked for a missing count without a model call, then sent the original prompt and verified answer to local Gemma. In V3, Gemma returned stack intent and count; the host took the exact label from the user's request. Only the **Apply** button accepted a V3 suggestion. In V3 the default board stayed model-free, and the original hybrid deadline stayed at one second.

The first two live runs completed 2/3 and 4/5; both wrong-label replies were rejected. The [source-stable third run](evidence/m3/runtime/stack-compact-native-v3.json) passed 5/5 with real Gemma and native ManimGL, including the original DB instruction, the missing-count dialogue, and three fresh cases. All five worker calls fit the separate two-second cap and none met the one-second target. This qualifies the narrow opt-in pilot only. It does not verify the physical mic, general speech, model promotion or meeting readiness. See the [build log](BUILD-LOG.md) for the timings and limits.

The V3 dialogue was `Draw a stacked box with name DB` → visible count question → `Four` → preview → Apply. This is historical evidence, not a test sequence for the current build.

### Current fixed-three stack assist

New stacks have exactly three cards. **“Draw a stacked box with name DB”** is a direct, model-free command. Count-free commands do not ask for a count, and an explicit count other than three leaves the board unchanged. Existing boards can still contain stacks with other sizes; reopening them does not rewrite their contents. **“Make a connection from CPU to RAM”** is a separate direct rule: it creates CPU → RAM only when both existing endpoints resolve. It does not send the connection to Gemma.

The optional model is **Gemma 4 E2B**. It can mark only whether the prompt asks for a stack. The host independently checks the instruction, takes the label from the user's words, and stages exactly one non-destructive add. The verified new stack is drawn once when the native frame is acknowledged; no Apply click is needed in this mode. This does not remove safeguards from destructive or broader hybrid requests, or enable ordinary conversation.

From the repo on the test Mac, reuse the installed checkpoint and interpreter (no download):

```sh
.venv/bin/python -m drawvoice.app --stack-preview \
  --model "$HOME/.cache/ai-pr-review/models/gemma-4-E2B-it_coreai_4k_32k.litertlm" \
  --npu-python "$HOME/.cache/ai-pr-review/litert-venv/bin/python" \
  --cache "$PWD/.local/npu-cache"
```

The flag retains its earlier spelling. The app starts muted. Wait for **Stack assist · ready** before trying a model-dependent phrasing. Normal launch does not load the model.

For the simplest test, run `.venv/bin/python -m drawvoice.app --baseline` from the repo. Type `Draw a stacked box with name DB` for one three-card group. Create RAM and CPU boxes, then `Make a connection from CPU to RAM`. Neither command calls a model. The opt-in variant can also handle the verified **“Make a pile of boxes called Hemlock”**; it draws one three-card Hemlock group automatically after validation.

The [V4 native run](evidence/m3/runtime/stack-fixed-three-native-v4.json) passed 10/10 checks, including one real E2B call (1.176 s, 1.339 s from injected final to the visible board) and no count or Apply panel. The model request fit the two-second pilot cap, not the original one-second target. Fresh microphone behavior was not measured.

## Experiment D: model-first transcription to drawing

D sends the finalized drawing transcript to the local Gemma 4 E2B translator, including wording the rules-only interpreter already understands. Gemma emits a compact command, such as `BOX CPU`. Trusted code grounds labels, checks the action against the board, converts it to the interpreter's canonical text and publishes the result only after a successful render. It does not execute model code. New stack size is always three. At this measurement checkpoint D was opt-in; the later rollout decision is recorded below.

**Injected regression:** D flow tests (`tests/test_d_independent_flow.py`, archived; removed from the tree) independently exercise six equivalent wordings (including a false start). All six produced exactly one ordinary CPU box and no edges, after the frame acknowledgment; duplicate results/acknowledgments produced no extra edit. Six bad replies were refused, and a delayed reply after Stop left the board untouched. The interim full discovery run passed 288 tests in 3.307 s. This is control-path coverage, not live model or microphone evidence.

**Real E2B in ManimGL:** The [public V2 run](evidence/m3/runtime/experiment-d-public-native-v2.json) passed **13/13 checks**, including seven CPU phrasings producing exactly one ordinary box each and preserving the full API Gateway label. Successful injected-final-to-visible timings were **1.318–1.477 seconds**; measured swap did not grow. The earlier [held-out V1 run](evidence/m3/runtime/experiment-d-held-native-v1.json), on a different frozen candidate, passed **7/8**. Four of five positive cases drew correctly; the host withheld one correct model response. All three negative cases left the board unchanged, with zero incorrect edits. V1 was not rerun or used to claim a current held-out score.

At the public V2 checkpoint, the software suite passed **292 tests**. These native checks injected finalized English text into the real app and model pipeline; they did not open the physical microphone or establish multilingual behavior. At that checkpoint D was opt-in and covered a single box, fixed three-box stack, or directed connection per request, not arbitrary drawing or meeting conversation.

**Exact two-word label:** In a [separate native live run](evidence/m3/runtime/experiment-d-reverse-proxy-native.json), “Draw a box called reverse proxy” made one real E2B call and displayed exactly one new ordinary box with the intact label `reverse proxy` in **1.499 s**. The worker exited cleanly after the test. No physical microphone was opened.

### M3 default rollout

The original rules-first and narrow stack-assist experiments explain why some speech variants never reached Gemma. They remain documented and available as separate modes. Model-first D is now the selected default for the development build. The earlier `--experiment-d` command remains supported; use `--baseline` for explicit deterministic commands without a model. No worker failure silently falls back to text heuristics. This is still a scoped drawing-command build: completion of software and native tests alone does not certify physical speech, arbitrary drawing, or meeting use.

### Systems vocabulary and current QA

A local glossary provides **48 entity/role terms, 24 connection cues and 12 spoken-variant groups**. Gemma sees a fixed **358-byte** prompt hint. These cues do not rewrite finalized transcripts, resolve aliases or authorize extra nodes, directions or protocol labels.

The current software candidate passed **307 tests in 3.236 s**. Separate typed and injected-final checks preserved a multiword technical label and one history entry, and a declined utterance did not stop listening. The host accepts “here” as default placement without adding it to the box label. It declines a requested rounded box rather than silently drawing a plain one. The user's earlier live pilot worked qualitatively for speech and stacks, and exposed wording gaps. It is not a timed microphone or recognition run of the current candidate.

**Release gate blocked, sealed semantic matrix V1.** The [real E2B native run](evidence/m3/runtime/experiment-d-semantic-matrix-native-v1.json) passed **24/32 checks**: 12/16 with typed input and 12/16 with injected finalized speech, with identical outcomes and verbatim model input. Per input mode, a correct box choice and a correct directed-edge choice were withheld by host validation; a wrong model operation on a relabel request was blocked; and an unsupported shape incorrectly drew a plain box. Labeled arrow creation passed in both modes. The wrong edit means the software score does not clear the release gate. D is the intended default, but that change is not cleared for staging or release on this evidence. No physical microphone was used. This set is retired from future release scoring; the next candidate gets an independent disjoint set.

**V2 improved safety, not release readiness.** In the [next independent native matrix](evidence/m3/runtime/experiment-d-semantic-matrix-native-v2.json), all six public examples passed (CPU box, labeled arrow and relabel, typed and injected-final). The fresh sealed set passed **14/20**, or **7/10 per channel**, with **zero wrong mutations**. Two supported requests missed at the model layer; one correct relabel was blocked by host validation. All four no-op controls per channel preserved the board. All **26** requests went verbatim to local Gemma 4 E2B and returned a native decision in **1.216–1.563 s**, under the 2-second deadline, without swap growth. No audio was captured. The gate remained closed because exact supported edits did not pass consistently. A separate fixture was frozen for the next candidate; V1 and V2 remain unchanged.

**V3 final closeout: not promoted.** The [frozen native result](evidence/m3/runtime/experiment-d-semantic-matrix-native-v3.json) passed **6/6 public checks** and **16/20 fresh sealed checks (8/10 per input channel)** with **zero wrong edits**. Both missed cases had correct Gemma outputs; host checks refused the directed connection as contradictory or compound and refused the relabel as unclear intent. The current software suite passed **312 tests**. Real Gemma received **26 exact requests**; native decisions took **1.215–1.540 s** (all 26 under 2 seconds, none under 1 second). The 45.523-second run had no new swap, did not use the physical microphone, and reaped its worker. The candidate defaults to D in the working tree, but it was not promoted, staged, committed or pushed. M4 is unchanged.

### One public app

The historical mode rollout above has been superseded. The only public launch uses local Gemma first, then the checked deterministic interpreter. The app no longer presents a lettered mode name or a selector for rules-only drawing, hybrid preview, shadow or stack assist. Former test and experiment artifacts are retained as history; retired mode fixtures are outside the current test suite. If Gemma is unavailable, drawing is unavailable rather than silently changing behavior. The historical live-quality failures still block promotion; no staging, commit or push was performed.

The current one-app software suite independently passed **264 tests in 3.155 s**. It checks that former public mode flags and native fixture launch are rejected, that an unavailable worker cannot produce an edit, and that the correlated Gemma transport fails closed on timeout, malformed output or cancellation. A separate offline historical-contract suite passed **20 tests** and is not counted in current app acceptance.

**Single-launch live smoke passed.** The [public native result](evidence/m3/runtime/single-launch-native-public.json) passed **16/16 checks**: eight typed and eight injected English finals, using the sole app launch without a mode flag and real pinned Gemma 4 E2B. The complete utterance reached Gemma; checks covered an ordinary box, multiword labels, a three-card stack, labeled arrow creation, arrow relabeling, and rejection of malformed output. Native decisions took **1.278–1.589 s**: all 16 under 2 seconds, none under 1. No physical mic was used, swap did not grow, and the worker was reaped. The current software suite passed 264 checks and the archival suite passed 20 separately. This public smoke did not rerun or supersede the broader **16/20** held-out result. The current build remains a working-tree candidate, not staged or promoted. M4 is unchanged.
