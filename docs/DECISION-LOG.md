# draw.voice decision log

The build log records what happened and what was measured. This log records why the current path was chosen and what evidence would change it. Past milestone reports are kept as historical records.

## D01 | Keep the shipped Gemma-first drawing flow

**Status:** Shipped in M3 (`e647d3c`).

Send the complete finalized English utterance to local Gemma first. Validate its compact drawing instruction, then let the deterministic interpreter render it. The host owns identities, edit bounds, confirmation for destructive operations and rollback. It does not need to know every valid synonym or label to enforce those constraints.

Keep one working flow rather than maintaining rule-first, hybrid and opt-in model paths. M3's public native checks passed; the broader held-out bar did not. See [M3 changelog](M3-CHANGELOG.md).

## D02 | Make direct commands reliable before expanding conversation

**Status:** Accepted for M4; implementation and live gate open.

Two known M3 held-out misses were valid model proposals refused by the app. The shipped host also accepted some non-instructions when presented with an otherwise valid injected proposal. Fix and measure both error directions before changing Gemma or broadening automatic edits. Keep the fixed-three stack and target identity/direction invariants.

Use fresh held-out prompts scored by reviewers separate from implementation. Separate model proposals, validation outcomes and actual board changes. Evidence from simulated final transcripts is not a physical microphone measurement.

## D03 | Review and checkpoint each milestone before proceeding

**Status:** Accepted; M4 checkpoint pending.

After a milestone passes, separate reviewers compare the implementation and evidence against the gate, reconcile their findings, then reconsider the next milestone in [the roadmap](MILESTONES.md). Fix critical issues and rerun failed gates on unchanged or fresh evidence as appropriate. Record results in the [build log](BUILD-LOG.md), decisions here, and scope changes in the milestones. Keep milestone commits local; Mohit will push them together.

M5 is the next candidate for reviewable diagrams from ordinary architecture conversation. M6 is the offline installation and independent release check. Neither is certified or advanced by an M4 documentation update.

After each completed milestone, save an X draft and screenshots from that milestone's verified app behavior in the posts folder. Captions must distinguish live input from simulated transcripts. Drafts are not publication approval.

## D04 | Separate certain single edits from unresolved speech

**Status:** Agreed design for the next M4 experiment; not a release result.

Four candidates passed their public tests but independent injected replies still found wrong edits. Duplicate or incompatible direction cues and unsupported quantities or drawing styles could be misread as literal labels. Do not lower the gate or keep adding synonym and deny lists.

Keep Gemma first. Let the host auto-apply only one supported edit with independently verifiable complete argument roles, exact names and unique board targets. A clear named box or default stack needs no Apply step. When an otherwise supported drawing request lacks one resolved detail, clarify without changing the canvas or history. Do not offer substitute edits for clearly unsupported, read-only or compound instructions. A possible reviewable draft is separate from a confirmed edit; room for explanatory or multi-edit speech still belongs to M5.

Keep original compatibility checks and the preregistered M4 bar. If a clear supported request now needs clarification, count it as a miss. A held candidate is not a milestone, a commit or a publication event.

### D04 approval and scope

Mohit accepted instant clear edits and one brief question when genuinely uncertain. Keep the board unchanged until the user resolves the missing detail. Do not ask blanket confirmation for ordinary commands; continue receiving speech after declines. He delegated subsequent in-scope product decisions to dot, with reasons and measured consequences recorded here and reviewed by a separate fleet. This does not authorize external disclosures, new model purchases, microphone access or push.

M4 will report original one-turn compatibility, reviewed ambiguity recovery and unsafe mutation outcomes separately. Do not rewrite earlier failed evidence or silently reclassify the sealed cohort.

## D05 | Keep exact recovery separate; hold automatic M4 promotion

**Status:** Experimental recovery implementation verified with native fixtures at two sizes. Automatic release blocked.

Exact user-entered data in an explicitly opened label field is separate from a free-form drawing instruction, so it can resolve the already established slot without a second Gemma guess. It keeps the original transaction/freshness and one visible-frame acknowledgment. Normal typed and voice requests are Gemma-first. The fallback is not evidence that misses no longer occur in one-turn speech.

The safe-looking alternatives did not meet both usability and authority: quote-only lost ordinary names and captions, shortened prompts didn't fix the failing reply, and optional offline syntax parsing also missed the frozen public gate. Keep the original benchmark and unknown acoustic gate honest. Do not add the external parser, use more unbounded lexical rules, or publish this as M4. Wait for a materially different design proof before running the sealed set.

## D06 | A bounded reply does not confer direct edit authority

**Status:** Integrated into the local M4 experiment; direct M4 remains on hold.

Use the sixteen exact registered multiword values only after an independently established one-use label question. Match the whole user field to an exact ASCII case-insensitive model proposal and the active kind; use the user's exact spelling as data. Cancelled, stale or unrelated speech cannot fill it. Existing names on the board and general vocabulary hints confer no authority. Unknown ambiguous direct requests may be restated in full with an explicit name; do not prefill a guessed proposal or apply a partial edit.

This recovered three scoped software expectations. The broader six failures and known direct wrong-edit injections remain. The read-only real-model narrow test did not pass the preregistered bar. No further prompt/layout or lexical-veto loops, no lowering the automatic gate, and no opening the sealed cohort until a materially new candidate recovers the six direct positives and blocks independent adverse edits. Keep M5/M6 gated as agreed.

## D07 | Keep exact API Gateway support narrow and evaluate source-first verification

**Status:** Integrated and independently cleared only for the narrow local plain-box case. The general M4 gate is still open; candidate-blind verification is not implemented.

Use API Gateway because the shipped [systems vocabulary](SYSTEMS-VOCABULARY.md) documents it as one exact component name, distinct from Gateway and Gateway-2. Apply the same complete, modifier-free single-box check already used for CPU and RAM. Do not infer a role from previously drawn names, speech hints, a model label, or other entries in the glossary. This does not extend automatic handling of stacks, arrows, styles, or placement.

The independent fixture passed 4/4 new exact requests, 8/8 carryover cases, and 26/26 no-write controls. The full local suite ran 329 tests with four known failures (neat CPU, little CPU, bare Transit, and bare Event Archive). The public Kestrel/swap example still exposes an unquoted second instruction that can be staged as label text by an injected proposal. Nothing was published, and no live model, microphone, or native presentation was tested for this change.

Keep Gemma first. Evaluate a separate verifier that checks the original utterance and board without seeing the candidate's proposed label or operation. Requiring independently established complete roles and literal boundaries before comparing them with Gemma might prevent a proposal from deciding which words disappear into its label. It cannot be assumed to resolve identical wording with different intentions. Freeze independent controls for concealed instructions, ordinary new names, and false refusals before evaluating it. Preserve the current exact-input recovery path and count recoveries separately from automatic edits. Do not continue adding names or lower the existing M4 gate on this evidence.

Feasibility verdict: independent QA froze a no-model public diagnostic, but it was not run. The available local stack does not provide an eligible independent role verifier. User-supplied source evidence supports assisted edits only and earns no automatic credit. Close this round without a new verifier, score, or release. The four direct failures and the second-instruction blocker remain; do not advance M5 or M6.

## D08 | Keep the revised ambiguity gate; reject raw count overlap as edit authority

**Status:** Revised policy accepted; scratch V1 rejected, V2 not attempted. No automatic release or new writable clarification field.

Clear supported turns must still draw immediately. Ask one brief, field-specific question only when genuinely uncertain. A complete supported box or stack missing only its name may use the existing one-use exact input path. If a whole request is unclear, only a complete restatement can establish a new edit. No guessed label, preview approval, or bare “yes”; definite unsupported and compound requests must remain non-writes. Record the revised gate separately from earlier automatic scores, keep the independent acceptance set sealed, and do not count assisted recovery as automatic.

On the independent public mock contrast, V1 preserved 10/10 clear outputs and blocked 11/11 scoped controls (6/11 before). It withheld both ambiguous cases but earned 0/2 clarification credit. It still let numberless and unrecognized-unit cases stage: “Orchard downshift all connectors” and “tam shift five markers.” It also refused legitimate unquoted “Create Four Boxes” and “Quarterly Metric Four Rectangles.” A count plus a drawable noun does not tell us whether the surrounding words are label data or a second instruction, and counting the preceding words does not solve that. The original suite ran 329/eight errors; combined 334/eight, including the five new focused tests. Three errors were existing compiler fixtures with no channel provenance, not disproved by typed controller passes.

Do not integrate the heuristic, revise the frozen expectations, or replace it with a slightly different count or word rule. Continue exploring a separate no-ticket restatement flow only for an already-unresolved request. It must be evaluated independently and cannot fix the still-stageable second instruction by itself. The working compiler and M3 are unchanged; M4 is not ready, and M5/M6 do not advance.

## D09 | Ask for a complete caption request without keeping an edit

**Status:** Integrated only for one narrowly proven, already non-writing case in the local M4 candidate. It is assisted recovery, not automatic or release credit.

When Gemma returns no edit, ask “What should the arrow say?” only if the original request independently establishes a caption change on one existing, explicitly directed arrow and supplies no caption or extra tail. Resolve the exact ordered endpoints against the current board; reject same-direction duplicates, unknown targets, unsupported edges and unrelated or compound speech. The status may ask for the full caption command, but must not retain an arrow or proposed caption, create a text-entry scope, or suggest a substitute edit. The following full statement is independent and model-first. Bare yes/value, Apply, stale callbacks and cancelled turns authorise nothing.

Independent public software verified 3/3 questions, 3/3 complete direct edits, 20/20 refusal controls and 10/10 lifecycle checks. Testing with injected ambiguity on other requests proved only the no-ticket mechanics, not their semantic classification. Original tests 329/four known failures, combined tests 332/the same four, historical 20/20. No live model, microphone, native canvas, or unopened independent evaluation was run for this change.

This question leaves the wider unsafe stage cases open and does not solve automatic label compatibility. No new create UI, quote mandate, more count heuristics, or migration to the next milestones on this evidence. Test a future automatic verifier only if it can establish roles from source evidence without relying on the candidate's chosen literal boundary, and keep independently classified clear edits and no-write controls separate.

## D10 | Gemma owns interpretation; Python validates atomic batches

**Status:** Owner approved as the next local M4 development default. Not a release, milestone pass, or authorization to start M5/M6. Earlier single-edit language gates and diagnostic scores stay as evidence, not as a fallback parser in the normal app.

Final English ASR or typed input goes to pinned local Gemma before language interpretation. Gemma returns an ordered supported drawing plan or no edit. Python checks the statements against the frozen board as one transaction. In response to a syntax or structural fault, up to two repair calls can replay the unchanged original request and board with bounded error data. The failed response stays in user-side data, not system instructions. Three attempts is the absolute maximum; a call has up to two seconds inside the candidate's four-second turn cap. An obsolete in-flight RPC may finish but cannot stage, retry or publish. No write until a completely valid batch and matching ACK; Undo covers the entire batch.

This does not solve the semantic failure seen in the separate real Gemma experiments. The verdict-plus-plan comparison stopped on the existing deadline after 14 paired cases; both prompts proposed a plan on all eight completed non-clear paired cases. Intent-only completed all 12 and called all 12 a single edit, including eight non-clear cases. A plan that drops a requested operation or absorbs it into a label is wrong even when structurally valid. Keep original auto and supported-batch accuracy, modeled repair, model-native frame, and physical-ASR evidence separate.

## D11 | Post-Gemma source coverage may block, never author, an edit

**Status:** Owner approved an independent post-Gemma coverage check. Design and test candidate underway; not merged or released. Preserve D10's original raw prompt routing, model authority to author the plan, the three-attempt syntax/structure repair, and atomic frame acknowledgment/Undo. Coverage is a narrow additional veto before staging, not an alternate author or a host way to silently fix a plan.

The existing E2B produced both legal empty-operation verdicts byte-for-byte under the production response schema when explicitly asked. The separate effect-readback prompt still omitted a required width and a distinct unsupported edit on fresh public controls. It did not pass. No further prompt-only iteration or decoder-order test is justified on that evidence.

After a current Gemma result, independently check the original request for source evidence that the proposal must not silently erase. A witnessed unsupported requirement or unresolved label/action boundary can stop the turn before any stage; when a fresh full request is needed, retain no actionable draft. Do not build, rewrite, trim, or repair around that decision. Preserve deliberately literal names and captions and whole supported batches. Refusals on the existing clear positive cases count as misses. Hold independent disjoint/public and native gates until evidence warrants them.

## D12 | Label-addressed identity before further model work (28 December 2026)

**Status:** Implementation plan only. Owner's requested object identity is its visible label, including defaults for unnamed objects. Preserve immutable IDs internally. The current ordered transaction supports label references to nodes, but unnamed arrows retain empty labels, duplicate names can be staged, and arrow relabeling is addressed by endpoints. A valid structured plan may contain a swallowed instruction. The review reproduced these three cases in scratch board stages; no frame ACK or real-model claim.

Freeze current code. Build a transactional label namespace and allocator, preserve legacy boards and clarify collisions. Test full semantic coverage separately and retain the whole-turn, Gemma-first atomic commit architecture. No new language parser, model training, or successive word-list extensions without supporting evidence. The detailed U0–U4 plan and adjusted M5/M6 dependencies are in [MILESTONES.md](MILESTONES.md). Earlier compact-validator failures and physical evidence limits remain. No default promotion or milestone release.

## D13 | Registry in development; literal evidence is insufficient (28 December 2026)

Implemented the label namespace on the current whole-turn route. Names are case/whitespace-normalized for lookup, explicit duplicates refuse the transaction and do not trigger automatic repair. Missing names represented as BOX @ or STACK @ get host-assigned defaults. Uncaptioned arrows also get host names. RENAME refers to the current visible label or a backward batch alias, preserving IDs. Version 2 persists per-kind high-water marks; version 1 opens unchanged, with explicit typed normalization and confirmation for legacy ambiguous/empty names.

The offline source-alignment diagnostic accepted all eight valid proposals but blocked four of twelve incorrect injected claims. Exact literals alone cannot establish completeness, direction, requested role or retraction. Keep this code diagnostic-only. No alternate parser, mandatory quote workflow, or model promotion. Real runtime admission is unavailable in this session. See [unblock receipt](evidence/m4/unblock/README.md). M4 is still held.
