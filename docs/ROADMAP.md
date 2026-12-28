# draw.voice research notes

The [milestone plan](MILESTONES.md#delivery-order) is the delivery roadmap. This page records research options for a local voice whiteboard with an Excalidraw-inspired appearance. These options are not prerequisites for building or releasing the product.

## What the M3 checkpoint established

- [M3 `e647d3c`](MILESTONES.md#where-to-start) has one drawing path. Gemma 4 E2B sees the whole finalized English request before the host validates a compact drawing action. The host owns the board, history, file operations and microphone controls.
- The [native public smoke](evidence/m3/runtime/single-launch-native-public.json) passed 16/16 with real Gemma: eight typed and eight injected speech finals. The earlier [sealed native matrix](evidence/m3/runtime/experiment-d-semantic-matrix-native-v3.json) was 16/20 across both channels, with zero wrong edits. The host withheld two correctly proposed edits. These results do not establish real-microphone accuracy, acoustic latency or general meeting readiness.
- The [runtime notes](evidence/m3/runtime/README.md) distinguish requested backend from measured behavior. Do not infer which processor performed every operation from a successful CoreAI run or mock.

## Research after the explicit-edit gate

[M4](MILESTONES.md#m4--make-explicit-model-first-edits-reliable) is the next engineering gate: test exact board edits, attribute the misses, then fix the layer that failed. For model work, keep finalized English speech, typed text and physical microphone trials distinct. Include duplicate labels, quoted and tentative requests, stale state, interference between clauses, unsupported actions and undo/reopen. Keep disjoint fixtures for independent holdouts; preserve failed rows and report exact label, target, direction and board-change outcomes, not just schema compliance.

The [M4 authority amendment](MILESTONES.md#m4-authority-amendment--one-gemma-first-path-three-possible-outcomes) defines positive evidence for applying a complete, explicit single edit without confirmation. Ask a short question only when an independently authorized plain box or fixed-three stack lacks its name. An explicit, grounded reply or optional exact text field may recover that one missing value. It is not an alternate interpreter and its success is not an exact automatic result.

**Research hold.** The [M4 checkpoint](MILESTONES.md#m4-checkpoint--recovery-verified-with-fixtures-automatic-gate-held) records 7/7 native recovery fixture checks at each size and nine issues in the 314-test software rerun. No sealed run or M4 completion. General quote-only input failed natural-language compatibility. The [independent offline dependency witness](evidence/m4/PUBLIC-DIAGNOSTIC.md#independent-offline-dependency-witness) missed its frozen public gate and produced a wrong edit; don't add that dependency or a hosted parser. Additional synonym or rejection patterns do not resolve the missing evidence. A materially different reviewed design must restore ordinary supported names and captions while rejecting unsupported instructions under the unchanged automatic and safety criteria. M3 remains the shipped path; M5 and M6 remain gated.

Only consider model specialization when repeated mistakes on unambiguous inputs reach the model and survive a correct host boundary. The training contract would be:

```text
finalized request + compact acknowledged board -> bounded action or no edit
```

A small action vocabulary and deterministic host state are useful ideas from projects such as [Skyfall](https://github.com/PycKamil/skyfall). No third-party fine-tuned weights or code are included. Before any supervised adapter experiment, compare the pinned E2B with revised prompting or constrained output on a matched set. If the evidence justifies testing a larger model, verify artifact, license, runtime compatibility and resource admission separately. A successful GPU training run does not establish Apple-device deployment. Do not train on held-out fixtures or save private meeting transcripts by default.

## Interaction and performance

- [M5](MILESTONES.md#m5--draw-and-revise-a-system-from-connected-speech) would add opt-in connected speech, not uncontrolled edits from background conversation. The multi-edit contract is distinct from a single M4 clarification. Keep speculative proposals off the committed board until reviewed. Preserve names, edge direction, atomicity and undo; distinguish request direction from returned data.
- Prefer changes that improve measured latency without increasing unintended edits. Measure startup, model time, validation, and frame acknowledgement independently. Keep one warm local worker within the existing host limits. No speculative edit authority from partial text.
- [M6](MILESTONES.md#m6--reproducible-local-release) verifies normal offline usage from independently installed prerequisites. Native/real-model tests and physical speech/meeting tests answer different questions, and one cannot close the other.

Keep decision rationales in the [decision log](DECISION-LOG.md) and measured outcomes and open defects in the [build log](BUILD-LOG.md). Public updates should describe only verified changes and retain the evaluation caveats. None of the planned later milestones is established by the M3 evidence.
