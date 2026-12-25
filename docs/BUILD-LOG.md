# Build log

A chronological record of actual work, including unsuccessful experiments. Public measurements distinguish application behavior, model inference, native rendering, and physical voice interaction.

## Before draw.voice — 24 December 2026

I started with an ambitious idea: an entirely local AI that teaches any technical subject on a whiteboard with diagrams, mathematical animations and spoken explanations. ManimGL could render validated scenes. The difficult part was generating correct new scenes and maintaining their state.

| Experiment | Observed result |
|---|---|
| Gemma 4 E4B, initial general drawing planner | 1/4 strict actual calls; numeric starts failed geometry, only the missing-data clarification passed. Teaching inference 17.57–17.89 s. |
| Qwen3.5 9B, first revised evaluation | 1/5 strict. The model improved some numbers but failed layout and follow-up checks. |
| Qwen3.5 9B, later varied cohort | 2/5 strict. Teaching inference 19.86–33.74 s. |
| Native Qwen shelf illustration | Initial presentation 30.517 s (26.756 s inference); model-free replay 96.592 ms. Follow-up failed focus visibility. |
| Specialized numerical lesson | Three public Kafka queue questions completed in a persistent native window. 492 software checks passed in the final revision. Strict blinded transfer remained unsuccessful; unrelated RabbitMQ was refused by the app's constrained schema. |

These are different model/planner revisions and sometimes different cohorts. They are not a controlled model ranking. The models were not asked purely to draw; they had to decide what to teach, calculate data, generate geometry and narration, and maintain a changing scene. The host also had failure modes: stale fitted coordinates, coarse completeness checks and restrictive domain/intent validation. Small model capacity was one suspected bottleneck, not the only established cause. Bigger weights alone would not solve the contract or layout issues.

The initial goal exceeded what I had demonstrated. I reduced the project to a testable primitive: convert the user's spoken requests into reliable edits on an existing canvas. The broader lesson prototype remains archived privately and is not shipped in this repository. This is a new, independent product, not a claim that the old project succeeded.

## 26 December 2026 — pivot and first prototype

- New drawing-only command state with bounded stable IDs, relative positions, transactional edits, directional and double-headed connections, deletion and undo.
- Shared deterministic geometry, orthogonal gutter routing, native ManimGL adapter and SVG export.
- Reused the on-device Apple speech recognition and VAD foundation. No lesson generation, TTS or autonomous desktop use.
- Created an explicit deterministic grammar baseline and a separate compact Gemma JSON action prompt. The same command validator is used for both.
- Prepared a LiteRT/Core AI NPU worker targeting the existing Gemma 4 **E2B** model bundle. The older E4B tutor ran through llama.cpp/Metal. E4B on ANE has not been demonstrated.

### Evidence, on M4 Pro 48 GB / macOS 27.3

| Check | Result |
|---|---|
| Python software tests | 13/13 passed, including atomic rejection, stale revision, rename, relative placement, undo, directional constraints, routing, baseline command chain and SVG escaping. |
| Public baseline demo | Five typed English commands executed; generated an SVG showing RAM, CPU, SSD and labeled arrows. No model inference or physical voice. |
| Native speech helper | Swift build and ad-hoc signing succeeded; synthetic VAD self-test passed. Deprecated AVAudioEngine tap API warning on macOS 27. No physical microphone or spoken accuracy run. |
| Actual local E2B NPU probe | Failed in 2.188 s before a ready response, Core AI reported missingMetalDevice and cache eviction permission failure. Zero completed model commands. The restricted execution environment is implicated; model instruction-following remains unmeasured. No CPU/cloud fallback. |
| Hidden native ManimGL fixture | Process aborted with exit 134 before a frame was saved. This is an unverified native path, not a visual pass. |
| Fresh-machine setup | Scripts provided, installation not yet independently reproduced. |
| Public launch | Local repository prepared; managed Git hook could not fetch its config in the restricted network environment. No commit/push claimed from this session. |

The sample SVG is real output of the deterministic baseline. It deliberately does not stand in for a model-generated or voice-powered demo.

Next experiment: run the exact pinned NPU probe and native fixture in ordinary local Terminal, with consented microphone trial only after the native canvas opens. Freeze a drawing-command workload before prompt tuning or fine-tuning. Publish the observed results, including failures.

## Future entry template

- Date and code revision.
- Hypothesis and change.
- Workload and version of model/runtime.
- Passing, incorrect and rejected commands; no silent fallback.
- Startup, inference and end-to-end latency; memory and swap where available.
- What failed and why, with evidence or clearly labeled hypothesis.
- Smallest next experiment.
