# M3.4: public development hardware probe

These are real local E2B measurements, **not** a held-out score. The public question was the milestone’s Workers/Gateway/Redis compound. Every repeat started from the same two-node graph. The verifier checked one stack with count three to the right of Gateway, only Workers → Redis, preserved original objects, one revision and one undo. It did not accept a JSON-shaped response as success.

## Device and method

- Apple M4 Pro, 48 GiB unified memory, macOS 27.3 (26C62), ARM64. Python 3.13.16; LiteRT-LM 0.21.0.dev20261217 + Apple CoreAI 2.6.0.dev20261218. The existing 3,199,664,784-byte file matched SHA-256 `219d577d9d0b4c41a73af8adeb9a1762ddab1326183daaf543f8c39bc71a3772`. No model download or fallback.
- Three independent process/engine starts; the last worker then executed one declared same-input warmup and three timed, fresh conversations. The OS/compiler cache was present and was never evicted. These are process-cold, not clean-machine cold measurements. Same input in warm trials can reuse runtime caches.
- Native logs reported Apple CoreAI dispatch, NPU prefill selection, and successful token counters. The backend reported that per-operation profile summaries are unimplemented for the LiteRT NPU compiled-model executor. In the constrained run, the native log reported that the LLGuidance tool-call constraint provider was created and the SDK generation call used the response schema. Exact physical ANE/GPU/CPU placement of each operation is **unknown**.
- Admission reserves the file size + 4 GiB for the worker, enforces ≤75% of physical capacity and preserves ≥7 GiB desktop headroom. Baseline existing swap is not itself growth. Separate host polling tracks swap, pressure, and distinct VM memory buckets (anonymous, wired and occupied compression). Worker RSS is sampled, not added to host memory. Actual dedicated accelerator or whole-stack residency is not available. No other app is terminated. In the restricted environment, the preflight correctly refused to load without permission to read counters.
- The first prompted cold sample overlapped a short, independent native renderer QA session. It also incurred 116.24 s in SDK initialization. Do **not** treat the 120.58 s result as a controlled cold-speed comparison. The subsequent prompted warm cohort and the constrained cohort did not overlap that earlier QA window.

## Results

| Public question, n=3 cold + 3 warm (warmup excluded) | Prompted | JSON-schema constrained |
|---|---:|---:|
| Process start to first full result, three independent launches | 120.582 / 7.270 / 5.945 s | 6.598 / 6.594 / 6.611 s |
| Warm response median / nearest-rank p95 (n=3) | 3.016 / 3.070 s | 3.714 / 3.783 s |
| Complete exact edits / timed trials | 0/6 | 0/6 |
| Missed 1 s interactive deadline (diagnostic responses allowed up to 30 s) | 6/6 | 6/6 |
| Distinct raw output digests across 6 timed calls | 1 | 1 |
| Input / output tokens per call | 408 / 160 | 408 / 146 |
| Warm SDK TTFT / decode speed, median | 0.100 s / 54.70 tok/s | 0.105 s / 54.31 tok/s |
| Maximum sampled worker RSS | 3.42 GiB | 3.86 GiB |
| Observed increase in swap | 0 | 0 |
| Failure classification | Bounded proposal rejected | Proposal operations did not match requested changes |

Every timed inference returned text. Both failure classes above are **post-inference** outcomes. The hardware and artifact are reachable; constraints alone did not fix the requested graph. A 1 s UI deadline is not a performance claim based on these offline responses. Do not describe the renderer's synthetic or simulated ACK as speech-end → visible latency. No microphone, real ASR finalization, interactive queue or native frame presentation was measured here. Null fields in the raw output are intentional. Worker time-to-first-token and throughput, logical validation/staging time, host admission and sampled headroom are in the raw JSON; per-operation trace and isolated accelerator residency were unavailable. With only three warm observations, p95 is the slowest measured sample.

**Reproduce:** from the repository root, use separate **new** output files and run one process at a time:

```sh
.venv/bin/python scripts/probe_model.py --preflight
.venv/bin/python scripts/probe_model.py --output .local/m3-prompted-fresh.json
.venv/bin/python scripts/probe_model.py --constrained --output .local/m3-constrained-fresh.json
```

The CLI checks known read-only installs by default. To override locations, supply all three of `--python`, `--model`, and `--cache`; artifact and runtime pins still apply. Reproduction requires the authorized native Mac counters and accelerator. Do not lower admission limits on denial.

Raw: [native preflight](mac-preflight.json), [restricted preflight](restricted-preflight.json), [prompted](prompted-development.json), [constrained](constrained-development.json). The independent held-out comparison is reported separately; none of these six repeated inputs are novel examples.

## Cancellation and explicit recovery

A separate [real worker check](cancel-recovery.json) cancelled one in-flight public request: cancel returned in 0.131 ms, the blocked caller returned without model text in 1.479 ms, and the owned child had exited by 44.798 ms. The board did not change. A new, explicit opt-in (no automatic retry) took 4.007 s to verify assets and prewarm; a different, short public request then returned text in 0.642 s. That last timing demonstrates transport recovery, not semantic or acoustic correctness. No swap growth in either session. Reproduce with `.venv/bin/python scripts/probe_m3_cancel.py --output .local/m3-cancel-fresh.json`. The 250 ms physical Escape-to-microphone-stopped requirement is a **separate** test.

## Separate stack-only pilot

The narrow native preview uses pinned E2B and production ManimGL with a synthetic microphone event source. It checks that an actual model-backed proposal appears on a real frame, the board remains unchanged before Apply, and acceptance publishes exactly one stack with the right literal name and instance count. It also checks a missing-count question, a genuine model call only after the answer, and a canonical rules-only control. This pilot has its own **2 s** deadline; measured worker returns under the unchanged broad preview’s **1 s** deadline are reported separately. Native result timing starts at injected final transcript, not speech or recognition.

- [V1](stack-compact-native.json): Two original DB flows passed, but a fresh Gateway request was rejected after the model copied the example label `DB`. All three worker responses took 1.231–1.297 s. No swap growth.
- [V2](stack-compact-native-v2.json): The three independent fresh names passed and the count follow-up passed, but the original counted DB phrasing was refused after a proposed label of `DB boxes`. A concurrent source edit also invalidated this as a qualification run. All five worker responses took 1.275–1.336 s; no swap growth.
- [V3](stack-compact-native-v3.json), [immutable sources](stack-compact-native-v3-sources.json): **5/5** exact on a hidden 800×450 ManimGL canvas using real E2B. The worker proposed only the intent and count; trusted code preserved the exact names. Both original DB workflows and all three new independent labels worked. The missing-count prompt appeared in 198 ms without a model call; the follow-up generated DB ×4. All accepted edits were reviewed and committed once, with no pre-Apply mutation. Synthetic-final-to-proposal was 1.326–1.496 s. Worker responses were 1.230–1.305 s (median 1.247 s): 5/5 under the scoped 2 s deadline; 0/5 under the broad preview’s unchanged 1 s deadline. Peak sampled worker RSS was 3.87 GiB; no swap growth.

Use `.venv/bin/python scripts/freeze_m3_stack.py` to create an immutable source snapshot and manifest. Then invoke that snapshot’s `scripts/probe_m3_stack.py --fresh-case-file <synthetic-json> --output <new-json>` with the repository’s existing `.venv/bin/python`. The private fixture file contains three `[transcript, expected label, count]` arrays drawn from independently selected synthetic cases. The probe uses the installed checkpoint and existing compile cache only and never opens a physical microphone.

## Fixed-three, no-Apply stack pilot (current)

[V4 real native result](stack-fixed-three-native-v4.json) and [immutable source manifest](stack-fixed-three-native-v4-sources.json). This supersedes the historical count-and-Apply workflow above. Ten checks passed in a hidden 800×450 window. One independently withheld paraphrase, `Make a pile of boxes called Hemlock.`, reached the pinned local worker and returned only `{"intent":"stack"}`. The host bound the original label and exactly three boxes, then committed once after the native frame without an Apply click or a count question. That single RPC took 1.176 s (under the scoped 2 s cap but over the unchanged general 1 s cap); its synthetic final-transcript-to-board latency was 1.339 s. This is a single causal model case, not a new broad accuracy benchmark.

Both literal user phrases took the default direct path without any model requests: `Draw a stacked box with name DB` produced DB ×3 (149.5 ms) and `Make a connection from CPU to RAM` produced a single CPU → RAM arrow (110.2 ms). The run also passed canonical stack creation, rejection of an explicit five-box request, refusal to guess a connection direction, and preservation of an existing five-box stack on reopen. No swap growth, no physical microphone, no external model or service. The worker was reaped after the window exited.

Use the same frozen checkout procedure and invoke the snapshot’s `scripts/probe_m3_stack_fixed.py --fresh <synthetic-fixture> --output <new-json>` with the repository’s existing interpreter. The independently selected fixture is one UTF-8 line of the form `transcript|exact label|3`. Each result records the fixture and immutable source hashes.
