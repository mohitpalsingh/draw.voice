# draw.voice | From spoken commands to a meeting whiteboard

**Execution roadmap · revised 28 December 2026 · starting checkpoint `e647d3c` (M3)**

## Product decision

Mohit is explaining a system while sharing a window. Drawing must keep up with the explanation. Start with “Draw a box labeled RAM” and “Draw an upward arrow to another box labeled CPU.” Eventually “The gateway sends requests to three workers, and they all read from Redis” should produce a useful diagram without a drawing verb. The learner or speaker supplies the ideas. Keep lesson generation, narration, desktop control and autonomous architecture advice outside this product.

The first release earns trust by drawing exactly what was requested, making uncertainty visible, and letting the speaker reverse any mistake quickly. Keep microphone, transcript processing, board state and inference on the Mac. A meeting participant should see a clear whiteboard with an original hand-drawn aesthetic inspired by Excalidraw. Preserve the native ManimGL direction and portable SVG export.

## Where to start

**Current baseline.** M1 (`3bf13de`), M2 (`874dabd`) and M3 (`e647d3c`) are committed. M3 is on personal GitHub. It shipped **one** Gemma-first drawing path. The earlier rules-first/hybrid and stack-only experiments are evidence, not user-selectable alternatives. The software and native checks do not establish meeting readiness.

- Start with the [M3 public native result](evidence/m3/runtime/single-launch-native-public.json): 264 active software checks passed at that checkpoint; real Gemma passed 16/16 public cases (eight typed, eight injected English finals). The [earlier sealed V3](evidence/m3/runtime/experiment-d-semantic-matrix-native-v3.json) was **16/20**, or **8/10 unique prompts through each channel**, with no wrong board edits. In the two misses, Gemma proposed the right edit and the host withheld it. The public smoke did not supersede that result.
- Keep native ManimGL, editable local boards and standalone SVG. The app uses the installed local Gemma 4 E2B with deterministic validation **after** model interpretation. Do not add a synonym table ahead of it, an alternate drawing mode, generated Python execution, or an implicit model download. The [command reference](COMMANDS.md) is the current user contract; this plan describes what to build next.
- Keep the existing target Mac admission checks: 48 GiB unified memory, at most 75% for the model stack, a 7 GiB desktop reserve, no new swap. One local model worker at a time. Treat a denied preflight as a blocked run, not permission to relax limits.
- Physical speech signoff is separate. Earlier qualitative microphone use was positive; [M2 acceptance](M2-ACCEPTANCE.md) records formal acoustic and real meeting gates. No live microphone is needed for software, native injected-input, or offline package checks.

### Delivery order

| Checkpoint | Outcome | Status / next decision |
|---|---|---|
| M1 | Direct voice drawing in one window | Committed; recorded pilot is not a timed acoustic trial |
| M2 | Correct, drag, present, save and reopen | Committed; physical meeting gate remains separate |
| M3 | Varied English drawing requests go to Gemma first | Committed; limited action vocabulary and unseen misses remain |
| M4 | Reliable explicit edits and label-addressed identity | Held at U2. Native registry fixtures passed. Unsafe label boundaries remain. |
| M5 | Build and revise a small systems diagram from connected speech | After M4; reuse label namespace and whole-plan contract, review conversational proposals |
| M6 | Reproduce the complete offline experience outside the development checkout | Release engineering and independent installation, not an automatic public release |

M4–M6 below govern new work. M1–M3 sections preserve historical proposals and results; their earlier CLI flags, configurable stack counts, and default parsers are not current launcher instructions. [Research roadmap](ROADMAP.md) describes alternatives, not an additional release dependency. The [build log](BUILD-LOG.md) records gate results; the [decision log](DECISION-LOG.md) explains why the plan changed.

## Shared action design

Use the same command pipeline for typing and finalized local speech. Keep recognition, intent interpretation, state mutation and presentation independently testable.

```mermaid
flowchart TD
    S["On-device speech"] --> F{"Final transcript?"}
    F -->|No| P["Display partial text"]
    F -->|Yes| I["Interpret against visible board"]
    T["Typed command"] --> I
    I --> V{"Valid and unambiguous?"}
    V -->|No| Q["Clarify or reject without mutation"]
    V -->|Yes| L["Stage operations and route edges"]
    L --> R{"Presentation succeeds?"}
    R -->|Yes| H["Acknowledge revision and undo entry"]
    R -->|No| K["Retain previous board"]
    H --> I
```

### Contract to freeze in M1

Extend the existing revision + ops structure in [board.py](../drawvoice/board.py). The following is a proposed example at revision 1, where n1 already represents RAM. Allocate IDs deterministically in the host. The parser can use temporary references that the host resolves once per transaction.

```json
{
  "revision": 1,
  "ops": [
    {"op": "add", "id": "n2", "kind": "box", "label": "CPU", "anchor": "n1", "direction": "up"},
    {"op": "connect", "id": "e1", "from": "n1", "to": "n2", "heads": "end", "label": "Read"}
  ]
}
```

| Intent | Proposed behavior |
|---|---|
| Add | Box, circle or free text. Preserve spoken label casing as transcribed. Quoted text is literal. An unanchored first node appears centered. Later nodes default to the next open space on the right. |
| Stack | One box node with integer instances 1–12. Draw up to three offset outlines plus the exact count when greater than one. A connection targets the logical group. An individual replica needs explicit expansion in a future version. |
| Connect | Resolve source and target first. Use heads end for one-way, both for double-headed and none for a line. “Forward” places a new target to the right. Up/down/left/right are spatial constraints. A conflicting existing placement requires clarification. |
| Label and rename | Match a unique node or a uniquely identified edge. Preserve its ID and other connections. Ask which edge if parallel connections make the reference ambiguous. |
| Move and color | Apply relative placement or a supported color to an existing object. Reroute incident connectors. Reject invalid constraints before publishing. |
| Delete and clear | Delete a named object and its incident edges atomically. Require explicit confirmation of a spoken clear. Undo restores the entire transaction. |
| Control | Undo, cancel, stop listening and export are host actions. Never ask a model to interpret a keyboard shortcut. |
| Clarify | Return a short actionable question with candidate labels or highlights. Keep the board and its revision unchanged. A clarification is never an undo entry. |

**Reference semantics.** In M1, “this box” means the most recently created surviving box and “previous box” means the one created immediately before it among surviving boxes. Creating an edge does not change either reference. Explicit names win, using normalized case and whitespace for matching only. Duplicate labels require clarification. For a compound command resolve references at each clause against the staged graph. Preserve quoted labels containing words such as “then” or “and”. If any clause fails, publish none of them. One utterance creates at most one undo entry.

**State ownership.** Keep the existing bounds of eight operations per transaction, 24 nodes, 48 edges and 40 undo entries initially. State includes stable IDs, labels, creation order, counts, edges, positions, active revision and pending clarification. Validate every model or parser result. Reject stale revisions, expired capture sessions, dangling references, impossible layouts and oversized requests. Never evaluate generated code. A layout or rendering error must not leave an invisible mutation that a later command can target.

## M1 | Direct voice drawing

**User story.** Open a blank window, turn on listening once, speak a sequence with short pauses, see each command draw in order and undo a whole command when needed. The deterministic path is the default proposal here. It makes this first deliverable independent of NPU availability and gives the model a measurable baseline later.

### M1.0 | Establish the native environment first

1. Record the revision and working tree. Run the original tests before changes. Inspect the pinned renderer lock and setup scripts. Use a real macOS graphical session for the native smoke test.
2. Split the checks into Python state, SVG export, native hidden fixture, visible window, Swift helper, physical microphone and complete spoken flow. Report the first failing boundary and the exact exit status. Reproduce the previous exit 134 before attributing a cause.
3. Keep a no-device test path with injected transcripts and a controllable frame acknowledgement. Run renderer-independent work even if the Mac display check is blocked. Do not count SVG output as a native pass.

Existing commands, from the repository root after the documented prerequisites are available:

```sh
python3 -B -m unittest discover -s tests -v
./scripts/build-voice.sh
"./build/draw.voice Speech.app/Contents/MacOS/DrawVoiceSpeech" vad-self-test
.venv/bin/python -m drawvoice.app --fixture-png /tmp/draw-voice-m1.png
# M1 checkpoint only: this former flag is not part of the current app.
.venv/bin/python -m drawvoice.app --baseline
```

### M1.1 | Freeze the command language and independent tests

- Start in [baseline.py](../drawvoice/baseline.py), [board.py](../drawvoice/board.py) and [the CLI](../scripts/draw-cli.py). Define accepted phrasing and unsupported cases in a small public command reference before expanding the grammar.
- Support draw/create/add, title/label/called, arrows to new targets, connections between existing objects, relative placement, one-way and double-headed connectors, stack counts spoken as numbers or words, edge labels, rename and undo. Parse from a bounded grammar with full input consumption. Never absorb an unparsed second command into a label.
- Freeze at least 40 supported transcript cases and 15 negative controls with expected graph changes. Include punctuation, alternate phrasing, prior references, quoted labels, duplicate names, contradictory directions, ambiguous pronouns, malformed counts, stale edits, background conversation and one valid clause followed by an invalid one. Compare graph meaning and edit targets, not string equality of generated IDs.
- Add a dry-run trace containing intent, resolved IDs, validation outcome and rejection reason for synthetic commands only. Keep real meeting transcripts out of logs by default.

### M1.2 | Make the diagram readable when screen-shared

- Extend [render.py](../drawvoice/render.py) and [export.py](../drawvoice/export.py) through a shared geometry description. Track node bounds, measured label bounds, connector paths, arrowheads, stack offsets and label positions. Compute geometry in application code.
- Use a light warm canvas, dark ink, restrained pastel fills, readable hand-drawn lettering with a licensed system fallback, and subtly irregular outlines seeded by stable IDs. Text, ports and arrowhead tips stay sharp and stationary. Do not copy a proprietary interface or ship unlicensed fonts.
- Reserve gutters and route around unrelated boxes, stacked outlines and labels. Position connector labels beside the longest clear segment. Fix the existing vertical Memory bus example at the renderer. No manual correction to acceptance images.
- Preserve unaffected positions across edits. If space runs out, fit only while labels remain readable. Otherwise offer a smaller diagram or repositioning. Avoid global rescaling on every turn. Make a short reveal optional and honor reduced motion.
- Keep one compact input strip with listening status, transcript, undo and stop. Hide diagnostics and export controls until needed. Check a 1280×720 shared window plus 800×450. Require no obscured labels or false connections in the trial. Inspect representative native frames and matching SVGs side by side.

### M1.3 | Continuous, explicitly enabled speech

- Modify [voice.py](../drawvoice/voice.py), [app.py](../drawvoice/app.py) and only necessary parts of [the Swift helper](../native/main.swift). The helper already emits multiple turns. The Python wrapper currently breaks after the first final transcript. Reuse the session and its native turn IDs.
- Start muted. Control-V or a visible microphone button starts or stops listening. Display preparing, listening, applying, review and error states. Require consent for microphone access. Keep on-device US English recognition, typed input and transcript review available. No automatic mic start, no raw audio persistence and no cloud fallback.
- Treat partial transcripts as display-only. Deduplicate finals by session and turn. Serialize accepted commands in order, resolving each against the most recently acknowledged board. Bound the pending queue to two and signal overload. On ambiguity pause dependent commands and show what needs repeating. Never silently drop or reorder a command.
- Escape, focus loss, device loss and session expiry close capture, invalidate queued or in-flight work and preserve the last acknowledged board. Show that listening has stopped. A new session starts only on explicit action. Support spoken “stop listening” and “undo that” with exact command matching.
- Normal launch should work without model weights. Keep explicit model mode and existing baseline invocations compatible. Show the active interpreter. Avoid silently switching modes when a model fails.

### M1.4 | Acceptance script and exit gate

Run the following in order on a blank board. Use typed input, then injected final transcripts, then physical speech. Verify each turn before proceeding. Score downstream turns as blocked when a previous failure prevents evaluation.

| Turn | Say | Expected result |
|---|---|---|
| 1 | Draw a box labeled RAM. | One RAM box. |
| 2 | Draw an upward arrow to a box labeled CPU. | CPU above RAM. RAM → CPU. |
| 3 | Draw a stack of three boxes labeled Workers. | One three-instance group, to the right of CPU. |
| 4 | Connect CPU to Workers with a double-headed arrow labeled Jobs. | CPU ↔ Workers, Jobs label readable. |
| 5 | Draw a box labeled Cache below Workers. | Cache below Workers without obscuring RAM. |
| 6 | Connect Workers to Cache with a one-way arrow labeled Read. | Workers → Cache only. |
| 7 | Rename Cache to Redis. | Same ID and incoming edge, updated label. |
| 8 | Draw a box labeled RAM. | A second RAM with a distinct ID. |
| 9 | Connect RAM to Redis. | Ask which RAM. No change. |
| 10 | Undo that. | Second RAM removed, first RAM and earlier connections retained. |

Separately test “Draw a box labeled API, then a forward arrow to another box labeled Gateway”, then “Connect this box to the previous box with a one-way arrow.” Expect two distinct directions, visible separately. One undo removes only the return edge. Test Escape mid-utterance, late callbacks after restart, accidental conversation, conflicting names and a failed second clause.

**Proposed M1 pass criteria**

- Original regressions and all frozen supported text cases pass. All negative controls leave state unchanged. One undo restores prior graph content while revision remains monotonic.
- Two consecutive 10-turn physical runs in a quiet room on the target Mac. All 20 intended outcomes including clarifications, zero wrong edits and zero duplicate actions. Count misrecognitions separately even if corrected. A retry is a new trial.
- For the physical runs report every duration, median and p95 from speech end to visible update or clarification. Aim for median ≤1.5 s and p95 ≤3 s. Measure Escape to stopped capture separately, targeting ≤250 ms. Internal timestamps alone cannot establish acoustic or optical latency. Label unavailable measurements.
- One uninterrupted window, legible captured frames at both sizes, working undo, stop and restart, matching SVG output. Record a real-user signoff before describing M1 as meeting-ready. If a gate fails, publish the partial score and exact blocker.

## M2 | Meeting reliability and correction

Add click selection and numbered disambiguation, drag-to-adjust with persistent anchors, undo/redo, zoom, fit, save/reopen and export. Preserve stable links during moves. Add an optional keyboard shortcut for push-to-talk in noisy rooms. Keep a conspicuous mic state while sharing. Save diagrams locally on explicit action, without raw speech. Provide an atomic save and versioned load validator.

**Gate.** Three 20-minute rehearsals, including speaker audio, a route change and a restart. Compare saved graph identities and final exports, count unintended edits and corrections, and report memory growth. Require no lost accepted edits, no unintended destructive actions, no active mic after stop and a correction within two interactions for every seeded mistake.

How I would execute Milestone 2
I agree with the direction in your existing MILESTONES.md. I would sequence it as follows.
Phase	Deliverable	Priority
M2.0	Destructive-command safeguards, clarification fixes, physical M1 measurements	P0
M2.1	Click selection, numbered ambiguity resolution, contextual corrections	P0
M2.2	Drag and reposition, persistent anchors, undo and redo	P0
M2.3	Pan, zoom, fit-to-screen, intelligent canvas centering	P0
M2.4	Local save, reopen, crash-safe persistence, export	P0
M2.5	Push-to-talk, microphone state, interruption recovery	P0
M2.6	Typography, visual hierarchy, interaction feedback, presentation mode	P1
M2.7	Three realistic 20-minute meeting rehearsals	Release gate
My proposed M2 quality bar
Metric	Target
Speech end to visible drawing, median	≤1.5 s
Speech end to visible drawing, p95	≤3 s
Escape to microphone stopped	≤250 ms
Lost accepted edits	0
Unintended destructive edits	0
Duplicate commands	0
Correction effort	≤2 interactions
Save and reopen fidelity	100%
Meeting rehearsal duration	3 × 20 minutes

## M3 | Model-first interpretation of drawing commands

**Goal.** A speaker should not have to learn the interpreter’s word order. The same request said as “draw a labeled box CPU,” “create a CPU labeled box,” or “create a box with label CPU” must add exactly one ordinary box named CPU. The model interprets the whole finalized request; the existing interpreter runs only after the model produces a predictable command. No growing list of replacement phrases in front of Gemma. Ordinary conversation is not a drawing command; meeting inference remains M5.

**What changed.** M3 initially sent only rule misses to an optional model and later limited the pilot to stack intent. That meant common requests could bypass the model while unfamiliar wording failed before it could help. Preserve those runs as evidence, not as the architecture for M3. The former Experiment D is the sole public launch, not a promoted release. Historical mode selectors have been removed; the deterministic interpreter remains internal after model translation.

### M3.0 | Lock the interaction and drawing contract

1. Start muted. Once started, listening remains on between commands, including declines and unclear recognition; a partial transcript never changes the board. Stop/focus loss and permission or device failures remain explicit controls.
2. Send finalized English input (typed or recognized) to local Gemma. The compact response represents one supported action or no edit: plain labeled box, fixed three-card stack, or a directed connection between unique existing labels. Support an explicit label on the new arrow and renaming an existing uniquely matched arrow without changing its identity. Do not infer an endpoint, direction, label, or count the speaker did not authorize.
3. Validate the response, input evidence, and applicable graph revision. Then drive the existing interpreter and stage the exact edit. A successful native frame commits one undoable edit; failure, cancellation, silence, stale reply, or ambiguity never leave a partial edit. Host controls and destructive safeguards stay outside model authority. No model-authored code, cloud fallback, or silent switch to baseline if the worker is unavailable.

### M3.1 | Independent evaluation before tuning

Freeze graph seeds, utterances, expected outcomes, scoring rules, candidate source hashes and a private held-out split. Keep public regressions separate. Exercise all routes independently: actual keyboard entry, injected finalized ASR text, and the physical microphone where explicitly opted in. Scores must measure exact labels/case, ordered endpoints, edge-label and identity preservation, plain versus three-card stack, absence of extra edits and single undo, not just well-formed model output. Include duplicates and missing nodes, parallel or ambiguous edges, missed recognition, retractions and ordinary background speech, as well as system-design vocabulary, multiword names and disfluencies.

### M3.2 | Release gate and handoff

- Pass the complete software regression suite, including independent deterministic interpreter regressions and rejecting all removed mode flags. Failed/unsupported cases should retain the prior board; stop, timeout, or malformed replies should not affect the next turn.
- Run native ManimGL with real local Gemma and independently scored typed and injected-final scenarios. Verify actual frames and graph/history at the supported window sizes. Record model-vs-host disagreements, rejected correct replies, timings, peak memory and swap. Normalize neither the held-out score nor the result after seeing the answers; newly exposed cases become public regressions.
- V3 passed 312 software tests and 6/6 public native checks, but 16/20 sealed native checks without wrong edits did not clear this gate. The later single-launch checkpoint shipped in e647d3c; recording a source checkpoint did not waive the quality gate. Do not claim physical-mic latency, all-language understanding, or meeting readiness from text injection. Physical opt-in and the separate M2 meeting gate remain distinct; further model work goes into M4 only when evidence identifies the model as the bottleneck.
- Append measured data and remaining gaps to the [build log](BUILD-LOG.md) and [M3 changelog](M3-CHANGELOG.md). Review the scoped changes before staging them; do not use model experiments as permission to stage unrelated files.

## M4 | Make explicit model-first edits reliable

### Current development architecture | Gemma plans, Python validates the whole turn

**Owner-approved local development default.** On a normal launch, final on-device English speech recognition text, or submitted typed text, is the original user request for the pinned local Gemma. Gemma is the only language interpreter. With the drawing system prompt and a bounded view of the current board, it emits an ordered plan of up to eight supported statements, asks for a fresh complete request, or emits no plan. The statement limit is not a promise that every eight-statement plan fits token, payload or board limits. Deliberate host controls such as Undo, Redo and Stop remain separate; the model cannot run file commands, Clear or Delete.

- Python interprets the structured statements, not the English. Validate the entire batch against one current board binding, including the permitted shapes, the fixed-three stack, exact directed references and backward-only batch aliases. A bad later operation cannot publish a valid prefix.
- For a repairable syntax or structural rejection only, replay the same original request and board context with a bounded machine error and the failed result as user-side data. Use **three model attempts total**: the initial attempt and up to two repairs. Each attempt has the existing two-second RPC cap, clipped to a four-second absolute accepted-turn cap in this development candidate. This cap guards staging and publication; it is not an animation duration, and it does not meet the original latency target by definition.
- On cancellation, invalidation, timeout, exhaustion, or no plan, preserve the previous board and history. A fully validated batch stages once, publishes only on its matching frame acknowledgment, and gets one Undo. An obsolete bounded RPC may finish but cannot publish or trigger a repair.
- Track the exact requested graph and the exact acknowledged result, not just parse success. A wrong Gemma plan can still be structurally valid after swallowing or dropping an instruction. Keep original singleton results and run separately preregistered batch, repair and negative cohorts. The previous real shadow trials did not solve false single-edit verdicts. This candidate has not passed M4 or started M5/M6.

### Historical M4 scope and acceptance record

The following records the earlier single-edit design and its frozen baseline. It is not a second mode in the normal app. Keep the original benchmark and failures intact when evaluating the new development path.

**Deliverable.** On the same canvas, create two named boxes, create a directed link with a caption and change that caption without replacing the link. Someone varying the wording should not have to remember which synonym makes the validator happy. Keep the original plain-box, fixed-three stack and uncaptioned-edge cases working. Do not convert a compound, negation, quoted example, unsupported shape or absent target into a plausible-looking partial edit.

1. **Freeze the evaluation first.** A test owner independent of the implementation freezes the candidate inputs, seeded boards, expected final graph, expected history delta and scoring rules before running a candidate. Keep case text and per-case answers separate from developers until the test retires. Do not call public examples or revised cases “unseen”. Report unique utterances and channel repetitions separately.
2. **Attribute before fixing.** On public or retired examples, record whether the whole transcript reached E2B, its proposed action, the host decision, and the post-frame graph. Separate wrong proposal, right proposal withheld, invalid/ambiguous request, stale response, runtime timeout and render failure. Use synthetic data for saved transcripts. A failed layer is not evidence against the other layers.
3. **Prove the authority for the exact edit.** Gemma proposes one action in the compact command format. A separate, post-model host check must witness the requested action and its complete fields, not merely find the model's proposed words in the utterance. Do not decide intent ahead of Gemma or expand a list of prohibited adjectives as the product parser.
4. **Test the whole path.** Through normal launch, type an edit, then submit an equivalent finalized speech transcript. Confirm drawing, caption, Undo/Redo, continued listening after a miss, save/reopen and SVG identity. At 800×450 and 1280×720, verify arrow direction and caption placement from real native frames. Inject stale, canceled, malformed and failed-render cases; graph, history and visible canvas must remain unchanged. A native screenshot using a stub does not measure model interpretation.

### M4 authority amendment | One Gemma-first path, three possible outcomes

**Approved direction; automatic release gate held.** The independent authority checks found wrong edits even when the software suites were green. Some unsupported dimensions, shapes and counts could become part of an inferred name. For instance, a rounded box called Redis is not an ordinary box called “rounded Redis.” A supported box explicitly named “rounded Redis” may use those words literally. The distinction is positive evidence for the whole request, not a safety blacklist, a confidence threshold, or a bigger model. The [public proposal diagnostic](evidence/m4/PUBLIC-DIAGNOSTIC.md) did not qualify either output representation or change the held-out result.

| Result | Required evidence | Effect |
|---|---|---|
| Apply directly | A complete, explicit request to make one supported edit, with all material fields independently witnessed. A node label has a clear boundary, such as a marked name in either word order or a quoted name attached to the requested shape. Preserve natural phrasing when the host can prove the full name; title case, model confidence or a glossary match alone are not proof. A directed edge uses two unique, ordered board IDs. A requested caption has its own literal boundary. Relabel requires evidence of updating one unique existing directed edge and retains its ID, endpoints and heads. | Stage and publish the single deterministic edit only on frame acknowledgement. Ordinary complete commands need no confirmation. |
| Clarify one missing detail | A request is positively identified as one supported ordinary box or fixed-three stack, but its label is the only missing field. If the utterance could be asking for an unsupported shape, modifier, count or extra edit, ask for a fresh, explicit full request if helpful, without holding context for a short reply. No positive proof of a plain box or the supported stack means no recovery context. | Ask one short question, such as “What should I call the box?” Do not show a proposed shape, add an undo entry or change saved/exported content. |
| Leave the board alone | Background speech, a quote or example being discussed, a factual question, conditional instruction, retraction, compound request, unsupported shape/count/style, missing target, or no evidenced user-directed edit. A polite request to make an edit is not a factual question. | Explain the specific limit when useful. Do not offer a substitute edit or an actionable confirmation. |

Keep literal names case-preserving, including a marked name that happens to contain operation words. Words outside the name/caption boundary still constrain the requested edit. Neither a modifier nor a count becomes part of a guessed label. A new stack defaults to exactly three when the **stack request** is unambiguous and no count is requested; an explicit unsupported count is not ignored. Do not treat distinct captions, a reverse arrow, or relabeling as interchangeable. Missing, stale and ambiguous graph references cannot be made valid by a follow-up name answer.

**Safe reply.** A new, complete drawing command supersedes the earlier question and is validated on its own. A scoped reply can provide one exact label, for example `Name it Relay`, `Name it: "API Gateway"`, or a spoken phrase with explicit “quote … end quote” boundaries. The full finalized reply still reaches Gemma first with only the unresolved box/stack kind as extra context. The host checks the original kind and exact literal, tied to the current document, board revision and capture/session generation. A bare “yes,” “apply,” a model guess, or a reply containing other edits cannot authorize this. An ordinary clear command does not require quotation; the delimiters are for isolating a multiword **scoped answer**, not a general language rule.

In the local candidate, **Type label** is an optional way to resolve that same valid, current question. The isolated field starts blank. Typed label text is data, not a new diagram instruction, and does not call the model. It is not a preview or a second drawing mode. Press Return in the field to submit the label, or use **Commands** to cancel. The one validated edit appears only after frame acknowledgement. Do not serialize the draft. Cancel, a newer command, invalid or unrelated response, Stop, Undo/Redo, Clear, file open, board/document/selection/session changes, focus loss, restart or expiry invalidate the relevant recovery context. Cancelled field text must not leak into the ordinary command editor. A failed render retains the prior board and history. Host destructive confirmations are unchanged.

**M4 gate.** Preserve the original automatic compatibility cases and their results. Pre-register at least 20 independent supported prompts and separate adverse controls. Require ≥95% exact automatic edits **per channel**, all canonical public checks and the two previously withheld edit patterns to pass, zero wrong mutations, zero changes from negative controls, and no lost or duplicate accepted edits. Score a supported, unambiguous positive only after the exact automatic edit reaches the rendered graph. A preview, clarification, refusal or timeout on that positive stays a miss, even if a later rephrase works. Do not remove positives or recategorize misses after seeing results.

Use a separate, independently preregistered **ambiguity and recovery cohort**. Check that the missing-label question causes no mutation; that one explicit reply or independent rephrase draws exactly the intended shape once; and that bare assent, invalid replies, stale callbacks, concurrent input and intervening controls cannot reuse the context. Exercise typed and injected finalized speech, including Stop with late results and expiry. Negative and unsupported controls must not show an actionable confirmation. Report automatic exact, withheld correct, no-op, correct clarification, completed recovery, and wrong mutations separately; never add recovery success to the automatic denominator. Report native p50/p95, longest duration, timeouts against the existing two-second model deadline, memory, swap and window sizes. Native synthetic-final timing is not speech-end latency. Preserve failed rows; close critical findings and use a fresh disjoint set after tuning. A software-only fix or the M3 smoke cannot clear M4.

**Why not train now?** The last two unique held-out misses were host rejections of correct model commands. Only reconsider an adapter or other backend after repeatable **model** errors on unambiguous requests remain with a working host. Record the proposed gain, cost, license, deployment feasibility and matched evaluation first. Keep pinned E2B unless separately justified and authorized; a lack of training is not a failure.

### M4 checkpoint | Recovery verified with fixtures; automatic gate held

- **Shipped M3 is unchanged:** `e647d3c` is still the working checkpoint. In one local M4 candidate, the optional exact-label field passed **7/7** [narrow](evidence/m4/label-field-native/800x450/result.json) and **7/7** [wide](evidence/m4/label-field-native/1280x720/result.json) native ManimGL fixture checks. Those runs used simulated Gemma and simulated speech, not real inference or a microphone. They verified precise label entry, one acknowledged graph edit, Undo, expiry, focus interruption and return to normal command routing. They did not improve the one-turn automatic score.
- **Compatibility still fails:** the full local software rerun ran **314 tests with nine issues** (seven errors and two failures). After a test-only fix to seed the pre-existing parallel-edge fixture, six ordinary direct-name cases and three bare multiword scoped answers still fail. No sealed M4 result exists; the cohort remains sealed. Do not reclassify a clear supported command as ambiguous to turn a miss into a pass.
- **Do not promote the ablations:** the strict quotation proof stopped tested wrong edits but rejected too many normal unquoted commands. No mandatory quote-only workflow. The [frozen disposable offline dependency-parser probe](evidence/m4/PUBLIC-DIAGNOSTIC.md#independent-offline-dependency-witness) missed its public gate and allowed a conflicting count to become a stack label. Do not add that runtime or substitute a remote service. More broad regex rounds or counting manual label entry as automatic recovery do not address either failure.
- **Prerequisite to resume:** review a materially different proposal, authority check or interaction design that keeps one local Gemma-first path and accepts ordinary supported names and captions without mistaking an unsupported modifier, count or second edit for literal text. Define the evidence needed for a complete edit and freeze a public test that checks both compatibility and rejection before implementation. After independent review and clean public/native regressions, run the unchanged sealed gate. M5 and M6 remain gated; this is not an M4 completion, release or commit.

### M4 unblock plan | Label-addressed objects and complete request coverage (28 December)

**Review verdict.** M4 remains held. The current uncommitted default is the ordered model transaction, superseding the earlier compact route for normal requests. Independent review ran 352 software tests, 348 passed and four historical compact-route errors remained (neat CPU rectangle, little CPU rectangle, Transit box, Event Archive box). Mohit's successful spot check of those four on the new route is useful but not an independently measured native pass. The earlier real file-ASR ten-case diagnostic scored 3/10 on a different candidate. Neither result establishes current automatic accuracy.

The new compiler can stage three valid-looking but problematic candidates in isolation: `BOX Kestrel swap four rectangles` (absorbed instruction), `BOX CPU; BOX CPU` (two indistinguishable names, supplied as two statements), and a two-node connection with an empty edge label. These were in-memory probes, not acknowledged edits or live model responses. The problem has shifted from guessing English with host rules to establishing object identity and ensuring the entire model plan matches the request. Label-only identification resolves the first, not the second.

**Owner direction (27 December).** Every drawable object must have a visible, addressable label. If no explicit label is supplied, assign a default by object type. All spoken references for editing or deleting an object use its label. Internal immutable IDs continue to exist for graph links, persistence, frame acknowledgements and undo. They are never a required spoken reference. Keep one Gemma-first interpretation path; do not add another grammar or mode.

| Work package | Deliverable | Exit evidence |
|---|---|---|
| M4.U0 | Freeze current source, test list and standalone compact-route history. Separate active-path results from historical failures without deleting or weakening assertions. | Source hash, exact 352-test baseline and four failure IDs; record the owner spot check separately. |
| M4.U1 | Implement a label namespace and transactional default allocator. | Exact graph and history tests for names, collisions, aliases, rename, save/load, undo/redo and unacknowledged stages. |
| M4.U2 | Extend the model transaction to label-addressed operations and independently check whole-request coverage. | Frozen public positive/ambiguity/adverse contrast passes jointly; no stage for unsupported or incompletely covered actions. |
| M4.U3 | Measure the real model and actual native application on the public development suite, including correction/expiry and repaired batches. | Exact acknowledged graph, visible label, one Undo, timing, memory and no partial edits at both window sizes. |
| M4.U4 | Run one fresh independent release gate after the candidate is frozen; retain the existing sealed and historical results. | Meet M4's existing ≥95% per-channel automatic target and zero wrong mutations; see the separate cohorts below. |

#### M4.U1 | Stable, visible identity

- Use a single case-insensitive, whitespace-normalized namespace across nodes, stacks and arrows. Preserve the requested display spelling. An explicitly unnamed ordinary box becomes Box, then Box 1, Box 2 and so on. An arrow becomes Arrow, then Arrow 1, Arrow 2. Use Stack for the logical three-card group. Default names are allocated by the host only when the structured plan explicitly requests an unnamed object. A missing or unclear intended name is a clarification, not evidence of an unnamed request.
- Reserve defaults in operation order within a scratch transaction, accounting for explicitly named objects and planned renames. Allocate monotonically within a document, persist the counters and do not reuse an allocated name after an acknowledged deletion or Undo. Failed or cancelled staging consumes nothing. A single stack has one logical label. No automatic conversion of an arbitrary count into three cards.
- One canonical user-visible label per object, including arrows. An explicit arrow caption is its label. Renaming changes that label while retaining object ID, direction and endpoints. Reference by exact current label; never silently choose by endpoint pair, nearest object, suffix, pronoun, or a hidden ID. The model may use backward-only internal batch aliases for objects just created within its own plan. Resolve them to the same namespace in the host.
- If a user explicitly requests a duplicate name, ask for a distinct name or a complete corrected command. Never silently suffix a user-specified name. Existing saved diagrams may contain duplicates and blank edge captions. Preserve their IDs, geometry, captions, history and data during load. Propose an explicit, reversible normalization for duplicate or unnamed objects before label-addressed voice edits; do not overwrite the original file on open. Existing unique objects remain addressable. Make the document-format and SVG label changes explicit and versioned; test old files and exact round-trips.
- Start with box, fixed-three stack, directed arrow, node/arrow rename, and host-confirmed deletion by label if explicitly supported. A node deletion must report incident arrows and require the existing destructive confirmation. Clear, Undo, Redo, file actions and mic controls stay host-owned. Do not authorize model-authored destructive operations through the batch format. Unsupported shape types stay out of M4.
- Tests: unnamed repeated creations, one batch with two unnamed nodes and an arrow, explicit Box 1 collision, duplicate across shape types, case/whitespace collision, rename then reference in a later turn, parallel/reverse edges, existing legacy duplicates, stopped/late model response, failed frame, reopen plus continued numbering and SVG label visibility. Verify the actual board and history, not just the allocator's output.

#### M4.U2 | Semantic coverage and a bounded fallback to clarification

The smallest useful plan is a complete supported transaction with explicit object names or a default-name marker, unique references, direction, and operation type. Retain the existing eight-statement structural maximum, 64 generated-token constraint, two-second call and four-second absolute turn caps until measured changes are justified. Do not assume eight statements can fit. Make the transaction representation versioned; compare token counts for typical singleton and three-operation plans. Never truncate a tail.

- Freeze public contrasting pairs before implementation. Include literal titles containing verbs or counts, unsupported shape and style, negation, retraction, numberless and counted extra actions, wrong endpoint/direction, omitted second edits, ambiguous label boundaries, deliberately unnamed objects and normal unquoted multiword names. Include the four known failures and adverse Kestrel example as public regressions. A single host interpretation based on word lists or a substring of the model's label is insufficient.
- Candidate A: Gemma emits operations plus source evidence of requested action and field boundaries (compact ranges or equivalent exact substrings). Host checks original-text binding, supported operations, full material coverage, and deterministic graph constraints. Evidence from the same model is not independent proof of semantics; challenge it with intentionally wrong but well-formed plans. Do not let the host rewrite the plan or discard a failed operation.
- If candidate A cannot meet both clear-command recall and no-write safety, compare a materially distinct post-Gemma veto/clarification design on a fresh public contrast, e.g. a separately evaluated compact semantic coverage classifier or a field-specific clarification for genuinely unresolved boundaries. Profile the actual runtime before adding another model; do not add a dependency or second worker merely to test a premise. The earlier dependency-parser and isolated word guards failed. Preserve clear automatic requests and ordinary unquoted names. A safe assisted result is recorded separately. No blanket mandatory confirmation or quote-only mode. No actionable draft for an unsupported request.
- Only structure/schema/board errors may initiate the bounded automatic repair. Semantic uncertainty asks one focused question or requests a complete restatement; no repeated guessing or repair that drops a clause. Cancel/Stop/newer input/document change invalidates all work. Each independently validated whole batch publishes once on a matching frame acknowledgment.
- If neither alternative passes, stop the automatic release lane and document the tradeoff for Mohit: an explicit assisted workflow could be useful, but it requires a product decision and separately frozen acceptance criteria; it cannot pass the current automatic gate. Training is warranted only for repeatable, attributed model errors after the identity and transport contract is sound. No prompt-tuning loop against a retired evaluation.

#### M4.U3–U4 | Measurements and gate

Use real E2B on the target Mac one worker at a time. First run public smoke for named and unnamed objects, arrow addressing, rename, compound, clarification and Stop, actual 800×450 and 1280×720 windows. Record transcript, request/response, verdict, normalized graph diff, repair attempts and render ACK for synthetic cases; no private meeting speech. Measure per attempt prefill/decode when available, tokens, first final to acknowledged frame, p50/p95, longest and timeout rates, memory and swap. Include worker ready/unavailable/recovered and actual cancellation. Respect memory admission.

An independent QA owner then freezes a disjoint acceptance packet with at least 20 clear supported utterances (preserve original singleton expectations; include default-name creation and batch/rename cases), separate adverse and ambiguity cases, and multi-turn label-addressed board sessions. Score *both* typed and injected-final channels on identical initial states. Add at least one synthetic file-ASR run, report separately. Preserve the existing sealed gate and run it on the appropriate contract without retroactively changing expected results; add a new sealed cohort if the revised naming contract requires different expectations. Report 95% automatic exact per channel, zero wrong edits and negative mutations, 100% exact label/ID integrity for accepted edits, no duplicate or lost accepted edits, and separately scored correct clarification and assisted recovery. Require all active production regressions and historical canonical expectations on the applicable route; keep the four old compact-route failures as history and demonstrate their production equivalents with independent tests, not a skipped suite. Real model/native timing cannot establish physical speech latency. Complete physical opt-in and M2 acceptance before meeting-ready claims. Stop on the first wrong acknowledged edit and preserve evidence.

**Agent handoff.** One implementation owner for schema/board/persistence, one for model contract/controller, one independent QA owner for frozen public and sealed checks, and one runtime owner (may be the same person as a software owner). Freeze interfaces before parallel changes; review the allocator and migration first. No sealed evaluation before the public contrast passes, no M5 implementation before an independent M4 decision and local checkpoint, no push without Mohit. Current state is a plan, not a pass.

### Owner-approved M4 local checkpoint | Technical box drawing (28 December)

Mohit accepted the unchanged app for single-box technical drawing after [268/268 exact native presentations and Undo](M4-CHANGELOG.md). The two input routes were typed and injected finalized speech; physical-mic testing was deferred by the owner for this checkpoint. The earlier broad U3/U4 and held-out criteria above are preserved as historical and future evidence, not marked passed. The new scope does not resolve caption/voice-label identity or long-caption routing. No publish or push is authorized.

## M5 | Draw and revise a system from connected speech

**Owner scope update (29 December): sequential statements.** The live M5 acceptance journey builds a connected diagram from separate finalized user statements, one logical edit per turn, against the last acknowledged graph. Gemma interprets each statement; the host only validates and applies an authorized result. Keep the existing automatic technical-box and explicit review rules. Do not require Gemma to extract an entire diagram from a paragraph or complete a multi-link chain in one response. The older paragraph example and one-shot experiments below remain historical, not release gates. Verify exact directed links, stable node identity, no speculative edits, correction, Undo of the last accepted edit, and export/reopen on the completed diagram.

**Priority 1: [Editorial frontend refresh](M5-FRONTEND-THEME.md).** Match the approved M4 benchmark chart’s typography, palette and restrained graphics on the existing native canvas. This priority is UI-only; all connected-speech milestones and their acceptance gates below remain in place.

**Recalibrated dependency (28 December).** The owner-approved local M4 checkpoint lets M5 start with a bounded proposal-and-review fixture. The 67 single-box requests are the verified baseline. Do not treat the earlier broad U4 gate as passed or rely on unverified captioned arrows or label migrations. Close those prerequisites in the relevant M5 slice, using the existing board and frame-ACK contracts. Do not build a second graph or resolve targets by positional guesses.

- M5.0: replay accepted label-addressed M4 sessions, including renamed and default-named arrows. Freeze a fresh connected-speech corpus with a separate no-commit control set.
- M5.1: opt-in bounded architecture listening. Ground every named entity and relationship in the current session; repeated name mentions resolve existing objects. Unnamed entities get a host default only if the proposed creation is justified. Ambiguous repeated references ask for their label; never auto-merge independent objects merely because they share a name.
- M5.2: derive one reviewable whole transaction from connected speech. Show proposed nodes, labels and directed connections before approval. Reuse the M4 validator, namespace and frame ACK. Distinguish speculation, correction and unsupported edits; approve explicitly, cancel stale proposals. Test revisions, fan-out, and direction before increasing operation limits.
- M5.3: real-model native multi-turn sessions with saved/reopened diagrams. Report precision/recall against the frozen corpus and exact journey completion, user corrections, proposal acceptance time and acoustic latency separately. Preserve M4 safety and performance.

**Deliverable.** Keep the single Gemma-first app. An explicitly enabled architecture-listening interaction may interpret a description without a drawing verb; ordinary background conversation must not acquire edit authority. “The gateway sends requests to three workers, and they send read requests to Redis” should propose exactly Gateway, one three-card Workers stack, Redis, Gateway → Workers and Workers → Redis. The latter is a request edge, not Redis’s response or data flow. For less precise speech such as “the workers read from Redis,” make the edge meaning explicit in the proposal or ask which flow to show; do not guess the arrow orientation. Do not invent a queue, replicas of Redis or a reverse arrow. This opt-in conversational interpretation is separate from M4’s bounded batches of explicit drawing instructions. Unambiguous explicit M4 requests still draw without an Apply click.

- Start with stable node corrections and supported geometry; then add one bounded multi-edit proposal. Test a node rename with its incident edges intact, simple relative layout, and fanout or fan-in. Expose a shape or operation only when the same semantics survive native layout, export and reopen. [Excalidraw comparison](EXCALIDRAW-COMPARISON.md) outlines which visual affordances matter. This is not a claim of freehand or file-format parity with Excalidraw.
- Ground names and references in the acknowledged graph. Keep proposals transient and distinguish explicit facts from speculation, corrections and alternatives. Review the whole conversational proposal before publishing one transaction. A duplicate mention must not add a second node. Stale confirmation, refusal, Stop or failed rendering leave the last acknowledged board and history unchanged.
- A new stack is three cards. “Actually make that five workers” cannot silently change it, create five ordinary boxes, or overwrite an existing saved non-three stack. If a future product decision changes stack semantics, version and test it explicitly.
- Freeze an evaluation of at least 20 independent, consented or synthetic conversation excerpts before tuning. Include a coherent narrative, follow-up correction, reordered or repeated facts, implicit referents, a quoted alternative and an unrelated topic. Do not train or prototype against that held-out set.

**M5 gate.** Score exact completed user journeys as well as node and directed-edge precision/recall **before human repair** (targets ≥90% precision and ≥80% recall on unambiguous facts). Report denominators and clarify-vs-reject misses; require no unauthorized mutations, speculative commits or duplicate entities. Confirm one Undo restores the entire prior graph after accepting a proposal. Check screen-share-sized native frames and exported SVG for detached leads, unreadable labels and misleading crossings. Use the app from a blank board through edit, correction, export and reopen with real local Gemma; run M4 regressions again. Do not claim arbitrary English or meeting readiness from a finite benchmark.

## M6 | Reproducible local release

See the [offline installation acceptance plan](M6-OFFLINE-ACCEPTANCE.md) for prerequisites, clean-machine gates, and what can be prepared before M5 acceptance.

**Recalibrated dependency (28 December).** Start the packaging acceptance plan with the verified single-box flow from a clean, muted local launch. Keep the following broader workflow distinct from that smoke. Packaging design can be reviewed without changing product behavior. Full release validation depends on the accepted M5 scope; do not advertise conversational understanding if M5 fails. A smaller explicit-command release would need Mohit's separate decision. Include the versioned label namespace and numbering policy in the published format/migration contract. Test old boards with blank or duplicate labels and confirm safe repair, stable IDs, SVG labels, and numbering after restart. Installation smoke must include an unnamed node, unnamed arrow, rename by label, correction, undo, reopen and export using actual local inference. Retain M1/M2 physical acceptance as a separate gate and document the actual verified macOS/runtime and hardware requirements.

**Deliverable.** A new user on supported macOS can inspect the first-run prerequisites, install intentionally, start muted, confirm local model readiness, draw, correct, save, reopen and export. Before weights are installed, the app may open a saved example and report the missing prerequisite; it must not secretly parse new requests without Gemma or download weights on launch.

1. Document supported versions, verified model fingerprint and size, license and dependency notices, explicit setup/download steps and removal boundaries. Preserve user-owned boards, caches and any existing installation on failure or removal. Declined mic permission must leave typed use available; missing model must leave drawing unavailable rather than fabricate a demo.
2. Test through the documented launcher on a clean installation, not by injecting local paths, using the developer's cached imports, or supplying an unlisted fixture. Prove offline use after setup. Check install, failure, reinstall, rollback and safe removal.
3. Require two independent clean installations including one on a supported Mac other than the developer's; complete the agreed board workflow with only the published instructions. Record platform, runtime, outcome and limitations with no private meeting content. A clean temporary HOME or second worktree is valuable but not evidence of another machine.
4. Attach the final report to a reviewed local milestone checkpoint. Report software, real model, native window, independent machine, physical speech and meeting trials in separate rows. If external-hardware or consented live-audio evidence is absent, leave that gate open. Do not publish, tag a release, or push on the user's behalf.

## Checkpoint and review procedure

- For each milestone: **plan → implement → regressions and native trial → fresh independent review → fix and retest → local checkpoint**. Independent reviewers did not author the changes and use their own acceptance evidence, not just the authors' checklists. After each gate, they compare findings and agree whether to retain or revise the next milestone's method. Document their recommendation in the [decision log](DECISION-LOG.md), and record any scope change here. Do not implement the following milestone before the current one is reviewed and committed locally.
- Keep one owner per source file and one runtime owner on the target Mac. Parallelize software-only implementation and QA. Do not load competing model copies, bypass a managed hook, add an external service or touch unrelated changes to make a checkpoint.
- After each meaningful stage update [BUILD-LOG.md](BUILD-LOG.md): time and timezone, exact revision/dirty state, hypothesis and decision, files changed, commands, data origin, counts, latency/memory if measured, evidence location, open defects, **next unchecked task**. Mark tests not run and why. Keep a recoverable local working snapshot. Per-milestone commits are local only; Mohit pushes after the project is ready.
- If an allowance is exhausted, retain the last verified checkpoint and TODO, pause there, and use the same task/model upon capacity returning. If review or real-world evidence depends on access or consent that is genuinely unavailable, mark it blocked. Do not count a stopped or unmeasured trial as a pass.

**Current handoff (28 December, factory run).** [Evidence and chart](evidence/m4/unblock/README.md). U1 desktop fixtures passed at both sizes. U2 failed three extra safety probes and one valid title despite 52/52 public cases. Freeze multiple competing plans per utterance including omitted and absorbed retractions in the next independent evaluation. Automatic specialization approved. The [embedding comparison](evidence/m4/unblock/embedding.md) blocked 126/126 unsafe proposals but retained only 48/69 valid ones. The [role-aware comparison](evidence/m4/unblock/role.md) failed independent review with two unsafe approvals. The [sentence classifier](evidence/m4/unblock/context.md) retained 78/99 clear proposals and allowed 7/204 unsafe ones. Retire source-only vetoes. Next compare source and proposal together while preserving host constraints. Freeze code before fresh QA and retain first-run output. Keep automatic editing and the strict gate. U3 preflight passed, inference held. U4 sealed. After independent M4 acceptance and commit, pick M5.1 and test correction scope before longer narratives. Start M6 only after M5, beginning with offline installation and legacy board migration. Keep independent hardware and physical trials separate.

**Latest handoff (28 December).** The owner-approved [scoped M4 checkpoint](M4-CHANGELOG.md) supersedes the old hold only for technical box drawing. Next: M5.0, a public connected-design proposal with one repeated entity and one directed edge, an explicit no-commit-before-review check, and one Undo after approval; keep its independent held-out evaluation closed until the public contract is frozen. M6 starts from muted clean-install box smoke and keeps broader validation separate.
