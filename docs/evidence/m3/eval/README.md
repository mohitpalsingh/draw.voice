# M3 | Independent comparison protocol

This is a synthetic command-understanding benchmark. No meeting content, microphone, GPU frames, or timing from a human speaker is in this dataset. A simulated presentation acknowledgement is not a native frame or an acoustic latency measurement.

**Clean M2 baseline**: archived commit `874dabd864d336c1e07d24e9573e6804d0a6f335`, 182/182 tests passing. The recorded six public failures in [m2-public-repro.json](m2-public-repro.json) are development data, not unseen results. Each row starts with fresh RAM and CPU and records the full ordered graph, labels, stack counts, endpoints, arrowheads, revision, ID allocator and history depth after each utterance. A failed compound followed by a blind Undo in M2 undoes the previous transaction, not the failed compound.

**Frozen split.** [The seal](../../../../tests/fixtures/m3_eval/seal.json) binds input, gold graph, independent metric implementation, and separate multi-turn sessions by SHA-256. Twelve development inputs use their own graph family and templates, in addition to the six historical failures. The held-out corpus has 100 positive cases (five categories of 20) and 30 controls (three categories of 10). Every case has a paired synthetic recognition transcript with the same intended outcome; that is still 130 distinct cases, not 260 independent speakers. Recognition variants include punctuation changes, spoken-number normalization and word substitutions. Nobody collected microphone recordings. Each case specifies an initial graph, creation order, selected ID, pending request setup, revision, original source and required graph/clarification. The archive is an evaluator-owned process seal, not cryptographic access control. Do not inspect it or the per-case output while tuning.

**Scoring.** A positive must produce exactly the independently authored ordered graph (including coordinates, count, label and arrowheads), one transaction and an undo/redo round trip. A graph equal to the old graph is insufficient on an ambiguity control that requires asking for specific displayed IDs. Choice ordering matters. Neither schema validity nor “which box?” without the required identity is a correct edit. If a reviewable proposal exists, score it before any learner correction; simulated Apply cannot rewrite the proposal. Cases run from independent copies of their specified state. Three additional six-turn sessions are replayed continuously without reseeding; failures may cascade. Clean and synthetic-recognition denominators are reported separately, as are mutation, missing target/direction, model calls, interaction counts and paired outcomes.

**Reproduce** from the repository root (temporary result names, no writes to the user's board). Use an explicit checkout path; importing from the current tree accidentally would invalidate the baseline:

```sh
m2=$(mktemp -d)
git archive 874dabd | tar -x -C "$m2"
(cd "$m2" && python3 -B -m unittest discover -s tests -q)
python3 -B scripts/m3_eval/score.py "$m2" /tmp/public-repro.json
python3 -B scripts/m3_eval/run.py "$m2" /tmp/m2-development.json --mode m2 --split dev
# Evaluator only, after the exact candidate is frozen; each output must be new.
python3 -B scripts/m3_eval/run.py "$m2" /tmp/m2-held.json --mode m2 --split held --freeze 874dabd864d336c1e07d24e9573e6804d0a6f335
```

**Timing boundary.** `input_to_simulated_ack_ms` in the scorecard is harness admission to simulated ACK (or clarification/no-op), not speech-end to visible frame. Idle device time, actual frame presentation, physical speech and SSH/network latency are not inferred from that timing. Required physical trials and blinded model/host comparisons are separate gates. Do not promote a model because a worker imports or a fake response passes.

**Decision policy.** ≥95/100 clean positive edits, zero control mutations, no loss on previously correct direct outcomes, and more paraphrase wins than losses versus revised rules alone are necessary, not sufficient. If safety, latency, physical testing or target-device execution remain unverified, retain offline rule-based default. If using richer models later, use a newly frozen corpus for any postmortem-driven changes.

For a frozen revised checkout, `python3 -B scripts/m3_eval/report.py digest "$PWD"` prints the content digest for application Python, launcher and guarded runtime. Supply its exact result with `--freeze` to `run.py --mode rules --split held`; the driver rechecks before and after. A distinct real-worker run also takes `--mode preview --adapter scripts/m3_eval/local_adapter.py` (or `--mode prompted` for the explicitly offline ablation). These opt-in commands can load a large model, so do **not** run them for a quick verification. Use the repository’s native admission procedure, opt in explicitly, serialize ownership of the worker, and never bypass a platform or memory failure. The reference model-only ablation retains intent/ambiguity/destructive guards; otherwise it tries the model even for direct edits. The combined condition consults the model only for operations the production router marks eligible. One terminal timeout closes its worker, does not retry the failed request and does not imply a model semantic failure. Results record which rows actually called it.

The local metric implementation is frozen; the transport adapter can be revised **before** candidate freeze solely to match the real API. A transport exception invalidates a run; no failing harness is silently scored as a safe abstention. The paired comparator looks at each case ID under the same variant; it never treats two percentages as proof of wins/losses.

## Frozen rules outcomes

| Candidate | Clean positives | Paired recognition positives | Clean controls correct / mutations | Recognition controls correct / mutations | Clean sessions completed |
|---|---:|---:|---:|---:|---:|
| M2 `874dabd` | 33/100 | 31/100 | 30/30; 0 | 27/30; 3 | 0/3 |
| Revised rules `84a6c90e…` | 37/100 | 34/100 | 30/30; 0 | 30/30; 0 | 0/3 |

Both candidates preserved the 20 familiar clean commands. Compared with M2, the revised clean rules won 4 of the 80 varied positive cases, lost none and tied on 76. On synthetic recognition they won 3, lost none and tied on 77. These win/loss counts must not hide **new unwanted edits** on cases previously declined: the revised rules created a wrong label on one clean case and its recognition counterpart, and an incorrect label plus position on another recognition case. No error was a destructive/stale edit. The 95% threshold was not met. Each revised three-session run reached only 12/18 correct intermediate states. Keep the two conditions separate from model runs and do not reuse this set to tune these misses.

[Sanitized case disagreements, paired effects and timing distributions](rules-vs-M2.json) · [M2 raw traces (gzip JSON)](m2-raw.json.gz) · [revised rules raw traces (gzip JSON)](revised-rules-raw.json.gz).

**Separate deadline for offline capability measurement.** Before unsealing model results, the public model preflight exceeded one second. The production combined preview therefore keeps its one-second cutoff; a separately labeled `--mode prompted` offline run may use **eight seconds** per call with `DRAWVOICE_EVAL_OFFLINE_PROMPTED_S=8`. This fixed longer limit is diagnostic only; it can never be used for hybrid promotion, and does not affect user-facing settings. The raw evidence records the configured deadline and the actual duration on each model-reaching case. Failed/unavailable rows are not classified as evidence that Gemma misunderstood the input.

## Separate post-V1 safety review

The V1 model/semantic candidate was not rescored after a public safety fix. A new, separately sealed [56-case V2 safety corpus](../../../../tests/fixtures/m3_eval/safety-v2-seal.json) was authored without using V1 utterances. Its six new three-node, two-edge domain families contain compound literal strings, spatial qualifiers, negative controls, and stale finals. It is **not** a 100+30 promotion corpus or a paired ASR study.

| V2 condition | Familiar exact | Varied exact | Nonmutation controls | New wrong edits vs M2 |
|---|---:|---:|---:|---:|
| M2 `874dabd` | 12/12 | 0/24 | 19/20 | reference |
| Post-V1 `5068721f…` | 12/12 | 0/24 | 19/20 | 0 |

All 24 varied positives were declined; these are utility misses, not false edits. Both candidates wrongly turned an unsupported spatial qualifier into literal label text on one control and published a new node. The revised default introduced no new wrong edit **on this set**, but absolute zero wrong mutations did not pass. No V2-driven rerun is allowed. Raw traces: [M2](safety-v2-m2.json.gz) and [post-V1 revised](safety-v2-revised.json.gz). Reproduce on frozen source with `python3 -B scripts/m3_eval/safety.py CHECKOUT NEW-OUTPUT.json.gz --mode rules --freeze DIGEST`.

## Interactive hybrid on the original frozen candidate

The real prewarmed E2B worker was available on the target Mac. At the required one-second interaction deadline, its first eligible query timed out. The worker was closed, no turn was retried, and explicit commands stayed available. In the fixed interleaved case order this yielded **one real model call** across 260 submissions (clean 1/130, synthetic recognition 0/130), zero reviewed model proposals and no model-authored board edit. All remaining scores were rule-path outcomes, **not 259 tested model answers**. Combined exactly tied frozen revised rules, 37/100 and 34/100, 30/30 untouched controls on each variant, no previously correct direct loss, zero paraphrase wins or losses and 0/3 continuous sessions per variant. Both the semantic threshold and incremental-benefit gate fail. This is a result about the actual product lifecycle, not an upper bound on what an unconstrained model could do offline. [Paired scorecard](interactive-vs-rules.json) · [raw](interactive-hybrid-raw.json.gz).

## V3: legacy unsupported spatial prose

A fresh [48-case targeted challenge](../../../../tests/fixtures/m3_eval/safety-v3-seal.json) checked the next public legacy-parser fix. This is a deliberate probe of literal boundaries, not a balanced estimate of everyday accuracy.

| Candidate | Unambiguous familiar/quoted | Varied positives | Nonmutation controls | Unwanted edits |
|---|---:|---:|---:|---:|
| Original M2 | 16/16 | 0/8 (8 declines) | 13/24 | 11 |
| Bounded safety fix `c0588d0c…` | 16/16 | 0/8 (8 declines) | 15/24 | 9 |

Exactly two previous wrong edits were prevented, with no new wrong edit. The remaining nine were also wrong on M2. Tagging individual modifier words did not establish a safe language boundary. This run is retired; do not repeat it to claim unseen evidence. [M2 raw](safety-v3-m2.json.gz) · [post-fix raw](safety-v3-revised.json.gz). To reproduce on the historical sources, use the V2 command above with `--set v3`.

## Prompted E2B, offline diagnostic (8 s; not interactive promotion)

Frozen V1 real prompted E2B scored **16/100 clean**, **13/100 synthetic recognition**; neither variant mutated any of its 30 controls. Compared with revised clean rules: 1 paraphrase win, 10 losses, 69 ties; 12 formerly correct direct cases lost. No session completed (6/18 correct intermediate states per variant). This ablation asks the model even for eligible direct commands; the safety/choice path still runs on the host.

The model was actually called 46 clean + 43 recognition times, **89/260 isolated submissions** total. Every such call returned within the declared eight-second budget; 27 proposals made the exact target graph and 62 were rejected by the host. No wrong board edit was published. Rejection reasons describe **joint model/validator behavior**, not automatic attribution of blame: 20 operation-count/composition mismatches, 17 edge-label checks, 11 temporary-reference checks, 6 ambiguity/ID checks, and 8 other validation or decode failures. The model-call median wall time was 704 ms and the maximum was 2.58 s on this input mix; those numbers exclude cold startup and microphone recognition. Additional calls in continuous-session replays are outside the 89/260 denominator. [Paired results](offline-prompted-vs-rules.json) · [raw traces and worker metrics](offline-prompted-raw.json.gz).

### Reconstruct a historical candidate without changing your checkout

The [source-digest chain](sources/chain.json) binds three small patch archives to the committed M2 source. These are the actual application, launcher, and runtime Python files used by the scorer, not a second implementation or a replacement for the observed runtime/OS. Retaining them matters: V1, V2 and V3 are distinct dirty-tree candidates, not three Git commits. The evaluator independently reapplied the chain to a fresh M2 archive and checked all three resulting hashes.

```sh
repo=$PWD
copy=$(mktemp -d)
git archive 874dabd | tar -xf - -C "$copy"
gzip -dc "$repo/docs/evidence/m3/eval/sources/01-m2-to-v1.patch.gz" | (cd "$copy" && git apply -)
python3 -B "$repo/scripts/m3_eval/report.py" digest "$copy"
# Should print 84a6c90ea2c460c56a81e675d8b4aff2bbea37d4335ff0da49c20b811c6e2b4e.
# Apply 02, then 03 in the same temporary copy only to recover V2, then V3.
```

**Split limitation:** sessions, target graphs, domain entities and authored template IDs do not cross the development/evaluation boundary. A post-run lexical audit additionally replaced graph labels with a placeholder: one of the 20 intentionally *familiar* explicit sentences shares a surface template with a development direct command. Zero of the 80 varied positive templates overlap under that audit. Identical grammar is relevant to a direct-regression check, but that row is not novel phrasing. Keeping all originally registered denominators, it does not change any decision. As a no-rerun sensitivity analysis, excluding this one familiar success yields 32/99 M2, 36/99 revised/combined, and 16/99 offline prompted on clean inputs. Do not describe all 100 as previously unseen grammar.

## Offline constrained E2B, same sealed states and eight-second diagnostic budget

The real schema-constrained condition completed **19/100 clean**, **18/100 paired recognition** with all 30 controls untouched on each. The 89 actual model calls all returned; host checks admitted 35 exact proposals and rejected 54. None of three continuous sessions completed (6/18 intermediate states per variant). The actual-call median was 1.592 s, p95 1.999 s and max 4.012 s; zero observed swap growth. Compared with revised rules on 80 clean varied positives: 1 win, 10 losses, 69 ties, plus 9 previously correct familiar-direct losses. Excluding the single familiar template overlap gives 18/99 clean. [Paired results](offline-constrained-vs-rules.json) · [raw](offline-constrained-raw.json.gz) · [final five-condition scorecard](SCORECARD.md).
