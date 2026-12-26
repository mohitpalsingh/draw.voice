# draw.voice | From spoken commands to a meeting whiteboard

**Design handoff · 26 December 2026 · baseline ca344f9 · all milestones proposed**

## Product decision

Mohit is explaining a system while sharing a window. Drawing must keep up with the explanation. Start with “Draw a box labeled RAM” and “Draw an upward arrow to another box labeled CPU.” Eventually “The gateway sends requests to three workers, and they all read from Redis” should produce a useful diagram without a drawing verb. The learner or speaker supplies the ideas. Keep lesson generation, narration, desktop control and autonomous architecture advice outside this product.

The first release earns trust by drawing exactly what was requested, making uncertainty visible, and letting the speaker reverse any mistake quickly. Keep microphone, transcript processing, board state and inference on the Mac. A meeting participant should see a clear whiteboard with an original hand-drawn aesthetic inspired by Excalidraw. Preserve the native ManimGL direction and portable SVG export.

## Where to start

**26 December review.** M1 is checkpointed at 3bf13de. See [M2 acceptance](M2-ACCEPTANCE.md) for meeting trial status. The next design starts at M3.0. The original prototype notes below describe ca344f9.

Read [README](../README.md), [build log](BUILD-LOG.md) and [research roadmap](ROADMAP.md). This document defines delivery order. Existing measurements remain historical evidence. Recheck the current branch before implementing.

- There are 13 passing software tests at this snapshot. The rule path accepts a narrow typed grammar. A five-command SVG exists. The app currently requires explicit baseline selection or a configured model. The speech wrapper ends after one final utterance.
- The Swift helper built and passed synthetic voice activity detection. The native fixture aborted before saving a frame. The first E2B Core AI initialization failed with missingMetalDevice and a cache permission issue. Neither failure establishes model accuracy. A working voice-to-canvas session is still unverified.
- Use the M4 Pro with 48 GB as the first target. Keep the 75% model-stack ceiling and 7 GiB desktop reserve. The current NPU candidate is Gemma 4 E2B. E4B has prior Metal experience elsewhere and needs its own deployment proof.

## Milestone map

| ID | Outcome the user can demonstrate | Depends on | Release decision |
|---|---|---|---|
| M1 | Speak precise commands, draw a readable diagram and correct it in one window | Existing prototype | Personal pilot after physical trial |
| M2 | Use the board during a real system design meeting and recover from mistakes | M1 | Meeting beta |
| M3 | Turn varied explicit speech into checked, predictable drawing commands | M1 action contract, M2 evaluation traces | One Gemma-first app candidate; physical and meeting gates separate |
| M4 | Specialize a small model and compare inference backends | M3 failure analysis | Promote only a measured improvement |
| M5 | Suggest diagrams from ordinary explanatory speech | M2 interaction model, M3 or better planner | Opt-in conversational pilot |
| M6 | Install, use and evaluate the product outside the developer's Mac | M2 for explicit mode, later features gated separately | Open-source release |

M1 is the only initial implementation assignment. Benchmark work may proceed independently once the action contract is frozen. M4 is conditional. M6 packaging can start after M2 without waiting for training. Every number below is a proposed acceptance target unless explicitly identified as an observation. No calendar deadlines are assumed.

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
- The single public launch is in the working-tree candidate. V3 passed 312 software tests and 6/6 public native checks, but 16/20 sealed native checks without wrong edits does not clear this gate. Do not stage or promote on that result. Do not claim physical-mic latency, all-language understanding, or meeting readiness from text injection. Physical opt-in and the separate M2 meeting gate remain distinct; further model work goes into M4 only when evidence identifies the model as the bottleneck.
- Append measured data and remaining gaps to the [build log](BUILD-LOG.md) and [M3 changelog](M3-CHANGELOG.md). Review the scoped changes before staging them; do not use model experiments as permission to stage unrelated files.

## M4 | Model specialization and inference engineering

Proceed only if M3 reveals repeatable errors that justify training. Group failures by speech, target selection, action, validation, layout and rendering. Fix host bugs in code. For model errors build verified transcript + state → action examples, include abstentions, split by graph family and speaker, and keep final tests sealed. Use synthetic and explicitly consented data only. Track dataset lineage, model revision, training recipe, seed and licensing.

Start with a small supervised adapter experiment. Compare base, adapter, quantized and device-exported versions on the same evaluation. Treat Apple Neural Engine conversion as an independent feasibility check. Profile startup, prefill, decode, memory and application latency separately.

**Gate.** Require a repeatable held-out gain, no increase in wrong actions, and measured deployment within device limits. Keep the simpler model when training adds no practical benefit. Publish failed conversions and regressions.

## M5 | Draw from conversational intent

Example: “The gateway sends requests to three workers, and they all read from Redis.” Produce a proposed gateway, one three-instance worker stack and Redis. Show Gateway → Workers and a Workers → Redis read request. Avoid inventing additional infrastructure.

Start with an explicit “listen for architecture” mode. Segment speech into claims and detect negation, tentative alternatives, corrections and repetitions. Maintain a session-local entity map. Deduplicate paraphrases. Preview uncertain additions as temporary outlines. Accept, modify or dismiss the proposal as one transaction. “Actually make that five workers” updates the existing count. “We might add Kafka later” must not silently create a permanent node. Keep speculative changes separate from the confirmed board.

**Gate.** On at least 20 previously unseen, consented or scripted meeting excerpts, report entity and directed-edge precision/recall, incorrect commits, duplicate entities, correction effort and latency. Target ≥90% precision and ≥80% recall on unambiguous facts. Zero unapproved destructive edits. Keep ambiguous proposals reviewable.

## M6 | Repeatable open-source release

Ship a documented install, model-free first run, device preflight, sample commands, privacy controls, sample SVG, dependency notices, model setup and removal instructions, tested version matrix, reproducible benchmark and known limitations. Provide a fallback to typing when local speech is unavailable. Clearly distinguish stable explicit drawing from experimental model capabilities.

**Gate.** Two independent clean installations including one outside the developer's Mac. Each user can draw, correct, export and reopen a diagram using only the documentation. Verify offline operation after setup, publish the supported matrix and retain a rollback release.

## Agent assignment and work log

| Owner | Scope | Handoff |
|---|---|---|
| Lead | Freeze semantics, ownership, acceptance cases and integration order | Resolve tradeoffs. Review cross-module changes and own the timeline. |
| Sol A | Grammar and board transactions | Parser, state and independent expected graph tests |
| Sol B | Layout, native visuals and SVG | Shared geometry, captures and collision checks |
| Sol C | Speech session and controller | Transcript ordering, cancellation and fake-clock tests |
| Terra | Public command examples, test matrix and reproducibility checks | Score sheets, missing evidence and documentation |

Freeze the wire contract and fixtures first. Then run parser, renderer and speech work independently. One owner per file. Merge in that order, rerun the entire suite, inspect a physical session and append the gate decision. Use the user’s current model preferences when assigning actual work.

Use [BUILD-LOG.md](BUILD-LOG.md) as the single chronological timeline. During implementation append an entry at kickoff, every meaningful decision, failed experiment, fix, measured checkpoint and handoff. Never rewrite failed outcomes as successes. Each entry must include:

- Actual local date/time and timezone, milestone, code revision or dirty state and responsible component.
- Hypothesis, alternatives considered, decision, reason and conditions for revisiting it.
- Exact commands, workload, environment, results, failure counts, latency and memory where measured.
- Evidence paths, distinguishing synthetic, typed, native, model-backed and real speech runs.
- Gate status, remaining blockers and smallest next action. Omit private meeting content and credentials.

**Next assignment when implementation is authorized.** Start with M3.0 and M3.1. Keep the physical M2 gate visible in the acceptance record.
