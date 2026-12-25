# draw.voice research and product roadmap

The project is a focused pilot for learning LLM engineering and inference engineering through a usable product. Its output is a drawing that the user explicitly requests. It should be competitive on local command accuracy, latency, privacy and usability.

## P0 — establish the real baseline

1. Verify native ManimGL window and local voice in ordinary Terminal; record exact device/runtime, no private audio saved.
2. Reproduce the E2B NPU initialization with the existing pinned runtime. If the 4K context signature selection is unsupported, record actual active signature and test the previously verified 8K profile separately. Do not claim ANE acceleration from a successful software mock.
3. Measure text-to-edit quality and latency on 100 independently written commands across create, label, reference, arrow directions, double heads, move, delete, compound edits and ambiguity. Include identical labels and previous/current references.
4. Run from a blank board and through multi-turn sessions. Preserve failed rows. Score semantic operations and board state, not merely valid JSON. Record baseline and model results separately.
5. Add a visual smoke capture in a normal window and physical mic trial, with explicit consent. Capture end-of-speech to final transcript, transcript to validated edit, and edit to visible update. Track p50/p95 and memory.

## P1 — narrow command specialization

Use a versioned action vocabulary and supervised examples of:

```text
transcript + compact board state -> validated operation(s) or clarification
```

Generate candidate training examples across paraphrases, different object graphs, homophones and speech-recognition errors, then validate them with the real board engine. Include genuine ambiguity, invalid references, stale state, multi-step atomicity and explicit rejection. Never train on the final held-out evaluation. Split by graph/command family and conversation rather than by near-duplicate text. Add only consented real transcripts; omit personal content. Document synthetic versus human origin.

The comparison to a computer-use model is the small action vocabulary and deterministic host state. [Skyfall](https://github.com/PycKamil/skyfall) is relevant inspiration. No third-party fine-tuned weights or code are included here.

Before training, compare prompting and constrained/validated outputs using E2B and an explicitly selected E4B candidate, if the backend and weights are available. Test classifier-style actions when the board exposes a finite set of targets. Measure error categories before choosing training data.

Then investigate LoRA/SFT for the verified checkpoint and supported export format. Track training/validation losses, held-out exact semantic action accuracy, false actions, clarification and actual end-to-end performance. Check the model's license and exporter support; fine-tuning a GPU checkpoint does not guarantee a compatible Apple Neural Engine artifact. Export/conversion, quantization and device validation are separate milestones.

## P2 — responsiveness and UX

- Make one small command complete reliably before speculative dispatch.
- Keep model warm within measured memory limits; cache immutable system context where supported.
- Evaluate typed versus spoken commands, speech errors, entity reference selection and corrections.
- Add selection, drag adjustment, multi-edge routing, richer labels, save/load and export formats based on measured usage.
- Experiment with speculative intent preparation only if it cannot apply an unconfirmed command or discard corrected speech.
- Publish real p50/p95 latency on the same workload and machine; avoid claiming subsecond voice performance until physically measured.

## Build in public

Update the build log at each meaningful checkpoint and draft a short post roughly every other day. Include one concrete result or a failure, why it happened or what is still unknown, and what the next experiment tests. Keep public claims aligned with Git history and evidence. Dates are actual delivery dates, not reconstructed or backdated commits. If a day has no measurable result, report that honestly or skip the post.

Proposed next three updates: initial pivot; actual ANE startup and command evaluation; first dataset and baseline comparison. Only publish after the stated milestone is accurately described.
