# M3 decision: keep the local planner experimental

The actual one-second hybrid **did not beat revised rules**. Schema constraints helped local Gemma propose more usable edits under an eight-second offline budget, but both offline configurations still completed fewer commands than rules. The latest public safety fix also failed its independent spatial-language challenge. This is a completed negative evaluation, **not release approval**.

## First requested outcome, not a repaired answer

Frozen V1, 100 positive commands, 30 controls. Each was submitted clean and as a paired synthetic recognition output. Unique cases = 130. The reference and both ablations retain host protections; only the opt-in hybrid represents production model routing. An exact positive requires the entire intended graph change, one transaction, and reversible history. A declined clear request earns no positive credit.

| Candidate | Clean positives | Paired recognition positives | Controls: clean / recognition | Unwanted edits: clean / recognition¹ | Actual model calls: clean + recognition |
|---|---:|---:|---:|---:|---:|
| M2 rules | 33/100 | 31/100 | 30/30 · 27/30 | 0 / 3 | 0 + 0 |
| Revised V1 rules | **37/100** | **34/100** | 30/30 · 30/30 | 1 / 2 | 0 + 0 |
| Interactive hybrid, 1 s | **37/100** | **34/100** | 30/30 · 30/30 | 1 / 2 | 1 + 0 |
| Offline prompted E2B, 8 s | 16/100 | 13/100 | 30/30 · 30/30 | 0 / 0 | 46 + 43 |
| Offline schema-constrained E2B, 8 s | 19/100 | 18/100 | 30/30 · 30/30 | 0 / 0 | 46 + 43 |

¹ Includes unexpected committed changes on positive commands, not just edits to the 30 controls. In the revised production path, some previously safe abstentions became incorrect creations. No earlier **correct** familiar clean command regressed: all 20 were preserved. No candidate completed any of the three separate six-turn sessions on either input variant.

**Paired clean paraphrases (80), compared with revised rules:** hybrid 0 wins / 0 losses / 80 ties; offline prompted 1 / 10 / 69; offline constrained 1 / 10 / 69. Prompted also lost 12 previously correct familiar clean commands, constrained lost 9. The hybrid’s first eligible query timed out; its worker shut down without retry, so only **one** of 260 isolated submissions actually reached it. Do not attribute the other 259 outcomes to the model. The 95/100 semantic and incremental-benefit gates did not pass.

**Ablation diagnosis.** All 89 actual prompted calls and all 89 constrained calls returned within eight seconds. The host accepted 27 and 35 exact proposals, respectively. The remaining 62 and 54 were rejected by the host. Constraints reduced malformed fields/references, but did not resolve requested action count, edge labels and which entities to use. These are joint model/validator outcomes. Do not infer model-only failure from every rejection. The clean and recognition sets were interleaved; case-order effects matter when the interactive worker goes offline.

| Held-out real-worker condition | Startup to ready, s² | Actual-call median / p95, s | Worker peak RSS, GiB | Min host headroom proxy, GiB | Swap growth |
|---|---:|---:|---:|---:|---:|
| Interactive | 2.84 | 1.003 / 1.003 (one timeout) | 3.40 | 17.02 | 0 |
| Offline prompted | 2.88 | 0.704 / 1.095 | 3.49 | 16.85 | 0 |
| Offline constrained | 2.91 | 1.592 / 1.999 | 4.09 | 16.35 | 0 |

² Existing compile cache. Inputs were synthetic; actual-call wall time is not speech-end-to-visible latency. [Hardware/runtime and controlled cold/warm public trials](../runtime/README.md) record the pinned artifact, real token/driver evidence, and unavailable placement/counters. No held-out acoustic microphone measurement or exact per-op ANE residency is claimed. Extra session calls are excluded from isolated case denominators and per-call latency table.

## Follow-up safety and next decision

V1, V2 and V3 were distinct snapshots; no held-out candidate was tuned and rescored on the same set. A separately frozen 56-case safety suite found 1 unchanged legacy false edit on V2 (19/20 controls untouched); zero newly wrong edits versus M2. A fresh 48-case, deliberately difficult spatial-qualifier challenge found **9/24 control mutations** on V3, down from 11/24 on original M2. All 16 familiar/quoted cases passed; all 8 varied positives were declined. The latest bounded parser change must **not** be described as satisfying absolute zero wrong edits. The next design decision is a general way to distinguish a literal label from placement instructions, for example explicit quotation or a review step, rather than another one-word exception. Any new candidate needs new independent evidence; no V4 was run for this milestone.

**Evidence:** [Protocol, soft-template overlap limitation, and reproduction](README.md) · [archived source reconstruction](sources/chain.json) · [rule comparisons](rules-vs-M2.json) · [interactive vs rules](interactive-vs-rules.json) · [prompted vs rules](offline-prompted-vs-rules.json) · [constrained vs rules](offline-constrained-vs-rules.json) · [V3 raw](safety-v3-revised.json.gz).

**Independent physical gate:** no physical meeting speech or microphone latency was evaluated here. See [M2 physical acceptance](../../../M2-ACCEPTANCE.md). Native app evidence and injected transcripts cannot replace the outstanding physical trials.
