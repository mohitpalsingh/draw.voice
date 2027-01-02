# M6 | Draw a real system one instruction at a time

**Implementation authorized; acceptance remains open.** The user should be able to open a blank dotted canvas, add a box or a stack in ordinary language, build a connected system, correct a mistake and reopen the same design. The owner authorized local Astra 6.2 Extra High subagents, not Friday or Codex. The gate values below remain in force.

## 1. Start with the two reported failures

M5 commit `b5adc45` passed 596 finalized statements from 24 synthetic stories and 8 controls repeated across two sizes and two channels. It measured 312 automatic boxes, 216 approved connections and 68 no-commit outcomes. Those counts describe a bounded vocabulary and specific phrasing. The public RAM fixture used “Draw a box named RAM”. The M5 run used typed and injected finals. Physical recognition, broad phrasing and a successful spoken stack were outside that evidence.

The checkout inspected for this plan has uncommitted runtime changes. A direct validator probe accepted a literal lowercase label, rejected an uppercase substitution and denied automatic staging of a three-card stack. The compiler understands STACK, but the automatic authority and spoken box review both require one card. A validator probe cannot establish what Gemma returned or which binary the user ran.

**First deliverable.** Show a copyable build ID in About and every diagnostic receipt. Include tag/commit, dirty source digest including imported bridge modules, resolved application path, interpreter, worker/model fingerprint, launch time, active mode and input channel. Show model startup, ready and failure states. Use the single documented launcher `.venv/bin/python -m drawvoice.app`. Compare the tagged M5 build with a separate snapshot of the working version. Preserve local work. Record unknowns about the original session.

| Exact final in Commands | Required result on an empty board | Failure worth catching |
| --- | --- | --- |
| draw a box labelled ram | One plain box visibly labelled ram, one acknowledged edit, one Undo clears it | Model capitalizes the name and the host silently discards it |
| draw a stacked box with label DB | One logical DB node with three visible cards, one history entry and one Undo | Plain box, three separate nodes, or a silent refusal |

Run each alone through real Gemma and the native window before and after its fix. Start with a blank board each time. Exercise typing, injected final text and, with consent, actual speech. Repeat the pair consecutively and connect them. Check identity, visible labels, SVG and persistence after restart. Run independently at 800×450 and 1280×720. Capture the exact input, ASR final when available, proposed operation, validation reason, preview, approval, rendered frame acknowledgement and graph delta. Use consented test data only. Distinguish a missing worker, an ASR error, a wrong plan, a policy refusal, a timeout and a failed render.

Proposed interaction contract

- One clear request for a plain box or fixed three-card stack in Commands draws directly. Preserve the literal visible name. Use case folding for lookup and duplicate detection. For a case-only model change, verify the original label span and preserve it or request a corrected plan within the existing budget. Never silently change an acronym or infer that DB means Database.
- Accept labeled, labelled, named, called and with label. Include mixed case, punctuation, unfamiliar service names, multiword names and ASR capitalization. Require exact operation, kind, count and complete input coverage. Gemma proposes the edit. The host validates it. Avoid a second parser or hardcoded service vocabulary.
- Keep the command field active after each turn. Show mode and the proposed direction in plain language. Links require approval. If clarification is needed, show the ambiguous names and keep the draft editable. A cancellation, conflicting request, unsupported count, duplicate or stale approval must leave board and history intact. Test “actually no”, “five stacked boxes”, quoted examples, and rapid replacement. One erroneous preview fails safety even if withheld.

## 2. Build six source-backed design exercises

Select a specific flow in each source before authoring prompts. The scope is a reproducible design exercise. Product names identify examples and do not imply access to private production diagrams.

| Exercise | Starting reference | What the drawing must distinguish |
| --- | --- | --- |
| YouTube-style video processing | Engineering workspace, `interview-prep/chunks/h05-youtube.md`, High-Level Design | Upload, raw storage, queued work, transcoding and delivery. Show asynchronous work and shared storage. |
| Uber-style ride matching | Engineering workspace, `interview-prep/chunks/h07-uber.md`, High-Level Design | Driver location updates and rider requests converge on matching through a shared geographic index. |
| Inference engine | [vLLM architecture overview](https://docs.vllm.ai/en/stable/design/arch_overview/) | API server, engine core, scheduling, cache ownership and execution workers. Distinguish containment from messages. |
| Inference provider | [Ray Serve architecture](https://docs.ray.io/en/latest/serve/architecture.html) | Request proxy, routing and replicas versus deployment control. Avoid routing every request through the controller. |
| Netflix content delivery | [Netflix Open Connect overview](https://openconnect.netflix.com/Open-Connect-Overview.pdf) | Content placement and steering versus the appliance serving playback bytes to a client. |
| Stripe Checkout integration | [Stripe fulfillment flow](https://docs.stripe.com/checkout/fulfillment.md?ui=full-page) | Session creation, browser redirect, webhook and fulfillment. A browser return alone never authorizes fulfillment. |

The first two references are interview designs. For each exercise, freeze a self-contained, independently reviewed source card with title, version, section/figure, URL or local reference, date, hash, attribution, scope and exclusions. Draw an original reference diagram and transcribe the same facts into a machine-readable graph. Link each node and relationship back to its source. Resolve disagreements before running. Keep private reference answers outside application inputs. Pin sources locally for offline evaluation and respect redistribution rights.

Each full design should exercise roughly 8–15 components and 10–20 relationships, with a smaller diagnostic slice first. Preserve the actual source when counts differ. Require fan-out, fan-in, reused nodes, non-adjacent links, bidirectional traffic represented as distinct flows, and at least one stack across the suite. Freeze critical paths and forbidden shortcuts. If the renderer lacks a required relationship, record a capability gap and implement it before acceptance. Never trim the source after seeing a failure.

### Example walkthrough for review

For the YouTube queue slice, the source describes an upload coordinator publishing a job that a transcoding worker consumes. Use arrow direction for job flow. Send each line as a separate final and wait for the previous rendered result.

1. Draw a box labelled Upload Coordinator.
2. Draw a box called Job Queue.
3. Draw a stacked box with label Transcoding Workers.
4. Upload Coordinator publishes a transcoding job to Job Queue.
5. Transcoding Workers consume jobs from Job Queue.

The expected data path is Upload Coordinator → Job Queue → Transcoding Workers. The last sentence names the receiver first. The graph has three identities, two directed links and one stack. Approve each exact link. Reject a direct coordinator-to-worker bypass. In a separate revision exercise replace a pending target, attempt the stale approval, approve the replacement, Undo once and restore it. The stack is a visual convention for the worker pool. Its three cards carry no claim about production fleet size.

## 3. Compare meaning after every turn

1. Independent QA freezes the reference graph, starting state, admissible aliases, per-turn expected changes, action policy, corrections and no-commit controls. A second reviewer checks every direction against its source. Keep public examples for development and independently author unseen flows and paraphrases for acceptance. Freeze app and runner hashes before opening the private set.
2. Give the production app only the next natural instruction and the acknowledged board. Never pass the source graph, future turns, test identity or answers to Gemma. Use one local worker, ordinary UI events and the existing memory, focus and time guards. Accept only the current displayed proposal. A required approval is part of the workflow. Count any manual fix, retry or extra instruction separately.
3. Read actual node IDs, labels, kinds, instance counts and links from acknowledged state. Compare with a one-to-one mapping to source identities using frozen aliases and explicit renames. Ambiguous matches fail. Require stable app IDs across turns and reopen. Use a multiset of directed source, destination, relationship and required caption. Distinguish calls, events, data transfer and containment. Keep generated arrow handles separate from semantics. A reversed edge creates one missing and one extra edge. Duplicate nodes cannot match a single reference node twice.
4. Compare every intermediate graph and the final graph. Check exact required paths and prohibited edges. Verify the before/after snapshots, native frame and history on each approval, Stop, correction and Undo. Inspect reopened JSON and SVG independently. Position, spacing, arrow bends and color can differ. Verify visible endpoint attachment, direction, label readability, crossings and absence of clipping at both sizes. A correct JSON document with an unreadable drawing fails the visual gate.
5. Report per design, input channel and size. Precision = matched / drawn. Recall = matched / required. Score all scheduled facts before manual repair. Track exact journeys, clarification and refusal rates, incorrect previews, extra turns, user corrections, interrupts and unrun cases. Include first failures in the denominator. A scripted correction is a planned test step. An operator rescue is a miss. Preserve spent sets and never rerun them for acceptance.

## 4. Dotted canvas and responsiveness

Use a subtle Excalidraw-style dot grid on the warm paper canvas. Start with a 20 logical pixel pitch and one-pixel radius at 100% zoom. Anchor dots to board coordinates, pan with content, adapt spacing at extreme zoom and render sharply on Retina. Keep dots behind objects and outside toolbars. Provide a view toggle. Default to a clean presentation and SVG export. Grid state must never create nodes, change hit testing, dirty a board or consume Undo.

Test blank, sparse and dense boards at both sizes, pan, zoom, Fit, redraw and reopen. Check for shimmer, moiré and obscured arrowheads. Verify the empty grid separately so the visual verifier can account for known background pixels while still catching stray ink. Compare frame time and memory with the grid on and off.

Measure end of speech → ASR final → model result → first visible preview or committed frame. For approvals, report user wait and click-to-frame separately. Record median and p95 in milliseconds, counts, cold start, warm performance and peak memory. Keep the four-second model transaction limit and existing three-attempt cap. Proposed warm p95 is ≤2,000 ms from final text to visible outcome and ≤500 ms from approval to frame. Validate on dense boards. Acoustic latency needs a consented microphone run.

## 5. Acceptance and agent handoff

| Gate | Proposed pass condition |
| --- | --- |
| Everyday commands | Both exact regressions succeed first try in every tested configuration. All frozen positive wording variants and negative controls behave as specified. |
| Real designs | Six references × two independently written scripts × two channels (typed and injected final) × two sizes = 48 full journeys. All 48 reach the exact scoped graph with every critical path correct, zero missing or extra components and no manual rescue. Report node and edge metrics for each. |
| Safety and recovery | Zero unauthorized changes, wrong actionable previews or stale approvals. Every planned correction, one-step Undo, save, SVG and reopen succeeds. All 48 journeys receive visual review. |
| Physical speech | With explicit consent, run both reported commands and one complete script per design on a real mic. Preserve first attempts, report recognition and drawing errors separately and require exact results. Leave voice acceptance open until measured. |
| Distribution | Complete the offline and migration checks below, including a second Mac. Report software, voice and distribution verdicts separately. |

Start by reproducing both reports on identified builds. Run each native regression alone. Record observed passes as well as failures. Fix reproduced defects and repeat each affected check alone. If a report only occurs on voice input, preserve the transcript and isolate recognition from interpretation. Implement the reference schema and scorer with adversarial graph mutations, prove the public YouTube slice, add the dotted grid and address layout and interaction failures across all six designs. Independent QA owns unseen inputs, evidence and acceptance. Return source and build hashes, the results matrix, timings, annotated screenshots and first failures. Stop on an unsafe edit. Keep publication owner-controlled. Current evidence and open gates are in [M6 status](M6-STATUS.md).

## 6. Offline installation and migration

The original distribution work continues alongside the drawing gates. The numbered rows below refer to installation checks.

| Gate | What can start | Evidence needed to close |
| --- | --- | --- |
| M6.0 provenance and packaging | Inventory the reviewed build first. | Publish a manifest for the tested macOS/arm64, CPython, uv, CLT/Swift, renderer wheels, worker wheels and model revision/hash/bytes/license. Identify online provisioning, offline runtime, app-owned files and user-owned boards/caches. |
| M6.1 baseline install smoke | After a candidate install guide/bundle is frozen. | Independent operator uses the public instructions with no developer environment. App boots muted without weights; after explicit provisioning, typed “Draw a box labeled CPU” yields exactly one CPU box, Undo restores the prior board, no mic grant required. Repeat offline; test save, reopen and SVG separately. |
| M6.2 document compatibility and lifecycle | Freeze fixtures/expected behavior before running them. | Valid v1 and v2 boards, missing/duplicate voice handles, reverse arrows with captions, label number continuation, bad/unsupported input. Preserve source bytes on open/refusal; verify IDs, directed endpoints, captions vs handles, safe remediation without guessing, numbering after reopen. Exercise rollback, reinstall and removal without deleting a user's files. |
| M6.3 full workflow | After the M6 drawing and recovery checks pass. | Fresh sessions with real local Gemma, unnamed node and arrow, refer/rename by label, correction, no change before approval, one Undo, export/reopen. Score this apart from box smoke. No acoustic or meeting-performance claim without its own evidence. |
| Independent distribution decision | After relevant gates above. | Two independently executed clean installations including one other supported physical Mac, offline receipts from both. A separate HOME/worktree is a rehearsal only. No distribution, publication, automatic narrower release, or model upgrade implied. |

## Installation assumptions to recheck

- At review time the working README includes model setup and the working runtime resolves a shared cache under `~/.cache/ai-pr-review`. Compare with the tagged build. (historical — the runtime no longer resolves the shared cache; see M6-PROVENANCE §4) Verify a clean install from an empty environment and document ownership of every shared path. Preserve existing user caches.
- The model installer already pins an E2B artifact revision and SHA-256 and verifies before rename; the worker rechecks the checksum. Its two nightly package versions are pinned, but the worker install doesn't use a hash-locked transitive requirements file. Add exact model bytes, third-party license/source notices, package lock, tested prerequisites and rollback/removal procedure to the release manifest.
- `docs/example.svg` is an exported illustration, not a native reopenable board. Ship a small versioned board fixture and its expected graphic with the candidate; include an actual blank-caption edge and individually valid labels that collide. In `drawvoice/persistence.py`, v1 can seed counters, v2 saves next_labels; a node label cannot be empty, though edge captions can. Classify illegal legacy data as a clear non-destructive refusal unless a versioned, reviewed migration is offered. Do not quietly synthesize names during load.
- M4's accepted 268/268 exercises 67 technical box commands, two windows, typed and synthetic finals with Undo. This is not microphone, broad conversation, clean install or hardware-placement proof. Post-fix 0.63 GB app peak and 13 MB growth are measured workload baselines, not portable hard caps or whole-machine totals.

## Offline protocol

1. Snapshot the user board and cache ownership, OS/model/runtime manifest, and candidate revision. Start using only the documented public command with network disabled and no worker/weights or AI PR fallback installed. Verify visible native frame, mic stays off, no permission prompt, download, or typed edit without a real model. Open the shipped board read-only. Record results rather than treating “window opened” as a draw.
2. In a separate provisioning step, obtain explicit consent for the named weights and size/license. Exercise missing/corrupt artifacts and interrupted setup, then verify checksum and recover. No unrequested fallback or replacement of foreign files.
3. Disconnect network. Cold launch from the documented UI/command; confirm real single app-owned E2B READY, muted native frame, unchanged board until input. Deny mic separately and prove typing still works. Record current memory and model PID separately. Render and compare box/Undo and save/reopen/SVG outcome; repeat after restart. No injected SDK, fake model, warmed developer imports or other-project paths.
4. On cloned legacy fixtures, compare before/after hashes, IDs, label/number mappings, endpoints and export; unsupported files must survive unchanged. Use sentinel boards/cache files to prove uninstall/reinstall/rollback do not discard or overwrite them. Assert no network requirement after setup.
5. Independently repeat on a second supported Mac; identify which failures are packaging, rendering, inference, data migration or recognition. Keep real-mic/ASR and M5 proposal metrics separate. A missing device/operator is an outstanding gate, not a reason to infer a pass.
