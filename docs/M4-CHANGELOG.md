# M4 | Technical box drawing

**Local release decision, 28 December 2026.** Mohit accepted the current app for single-box drawing with technical labels. “Draw a box labeled CPU,” “Create a box labeled API Gateway,” and “Draw a box called Magnetic Field” were actual inputs. Each should leave one box with the requested label, and one Undo should restore the empty board.

The app and Gemma prompt were unchanged at `2bd5ea6f157e4486a024349f9c061fa3ce4f9013`. The release decision narrows the earlier M4 scope; it does not change the historical test outcomes or claim that the broader release gate passed.

## What ran

The real ManimGL window and one real local Gemma E2B worker were ready before scoring began. The 67 distinct requests covered 45 systems/computing labels, 11 mathematics labels and 11 physics labels. Each started on an empty board and ran through both input routes at both sizes.

| Native window | Typed, exact + Undo | Finalized speech transcript injected into the app, exact + Undo |
|---|---:|---:|
| 800 × 450 | 67/67 | 67/67 |
| 1280 × 720 | 67/67 | 67/67 |

**268/268 presentations passed, none failed or unrun.** Each had one staged edit, one frame acknowledgment and a successful Undo. This counts four presentations of each of 67 requests, not 268 distinct prompts. The [evidence record](evidence/m4/domain-boxes-v1.json) identifies the tested source, prompt, fixture matrix and source run report by hash.

The test runner used a 45 GB ceiling on its sampled whole-Mac non-file memory measure. That measure peaked at 34.10 GB; swap did not grow, and the test-owned processes exited normally. The app/renderer process reached 5.12 GB peak resident memory; the sampled Gemma worker peaked at 4.36 GB. These are separate observations, not an additive physical footprint or a measurement of Neural Engine placement.

## Boundaries of this release

- Simulated speech finals exercised the app downstream of transcription. A physical microphone and acoustic ASR accuracy were not tested and were not required for this local decision.
- This positive-only run did not test the independent held-out set, free-form conversation, arrows, stacks, rename, or compound changes. Test-window sizes and exact frame acknowledgments are not a visual-legibility study.
- Broader known defects remain recorded: an arrow caption can occupy the object-name space, and some long captions cannot find a clear route. A single-box pass is not evidence that either is fixed. No detached fix is part of the accepted product revision.

## Handoff

**M5: connected system descriptions.** Use the 67 box requests as the baseline, not a general voice-authority claim. Start with a scratch system-design session: repeat an entity by name, propose exactly one directed link, review it, accept it, then Undo once. Specify the expected graph and the “nothing committed before review” assertion before implementation. Before depending on captioned arrows, establish that an arrow's assigned handle and caption are distinct, and that labels and directions survive rename and Undo. Keep connected speech opt-in.

**M6: reproducible local installation.** Use this scoped single-box workflow as the first offline smoke from a clean install. It must be possible to start muted and exercise typed input without microphone permission. Keep any broader M5 workflow and independent-machine evidence separate. This local decision is not a public distribution or packaging signoff.

## Renderer memory fix included in M4

The stock renderer kept removed objects in a strong-reference registry. The Canvas now holds a weak index and drains discarded graphics resources on its owned, current native context. In the matched diagnostic, post-warm-up app-footprint growth over 60 edits fell from **948 MB to 13 MB**. In the separate full 268-case box suite, app-process peak RSS fell from **5.12 GB to 0.63 GB** and all cases still passed with Undo. Gemma ran in a separate process. See the [measured memory follow-up](evidence/m4/render-memory.md) for the workload, exact results, and limits.

This release does not include M5 or change the technical-box acceptance scope above.
