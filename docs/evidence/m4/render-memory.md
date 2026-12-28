# M4 follow-up: renderer memory retention

M5 is paused at Mohit's request. This fix is separate from the owner-approved [technical-box checkpoint](../../M4-CHANGELOG.md). It does not broaden that release scope.

## Reproduction and fix

The stock ManimGL scene registry held strong references to removed graphics. With an identical create-and-Undo loop, removed scene objects accumulated despite full Python garbage collection. The app now keeps a Canvas-owned weak registry; active, shared and rollback objects remain owned where they are used. Model plans and persistent board IDs are unchanged.

After that fix, the app's physical footprint still rose more slowly in the same repeated workload. The additional fix enables deferred ModernGL cleanup only on the Canvas's current native Cocoa drawable on the owning thread. It releases already-discarded handles after the frame, render acknowledgement and rollback handling, limits normal drain work to 256 queued items per tick, and skips the installed library's exact already-released sentinel. It does not change the installed library, force Python GC, release live/shared resources, or change the Gemma prompt.

## Matched native diagnostic

On the same Mac, each arm used one real Gemma E2B and 72 typed attempts of `Draw a box labeled CPU` from an empty 800 × 450 scratch window, with an exact edit and Undo on each cycle. Each arm completed 72/72 with verified worker and parent cleanup and no new swap. The first 12 cycles warmed the app. The footprint below is the app/renderer/test process's current macOS physical footprint after a diagnostic Python GC at each checkpoint, not its maximum RSS and not a sum with Gemma's memory.

| Exact build | After cycle 12 | After cycle 72 | Growth over 60 cycles | Objects outside the visible scene after cycle 72 GC |
|---|---:|---:|---:|---:|
| Stock | 787.78 MB | 1,735.71 MB | 947.93 MB | 58,593 |
| Weak scene registry | 668.04 MB | 877.46 MB | 209.42 MB | 0 |
| Weak registry and native cleanup | 637.63 MB | 650.89 MB | 13.25 MB | 0 |

The selected build cut growth by **98.6%** versus stock and **93.7%** versus the weak registry alone in this repeated case. The visible family stayed at 102 and the two sampled SVG cache counts stayed fixed at 17/274. The graphics mode was armed throughout the selected diagnostic's samples; queue depth is not a count of releases. The final idle median was 641.63 MB, versus 1,738.79 MB in stock. This demonstration addresses the reproduced retention and does not rule out all memory growth on longer sessions, varied diagrams, or other hardware.

- Workload SHA-256: `df3afced561f334a79ee7604f4017254b09af09ed2befebe7f537efdfcfc9e34`.
- Selected runtime aggregate SHA-256: `9a0906030da92821f087055003eb7679e3638fb8d47ccac4fbfd833c6ff68783`.
- Stock, weak-only, and selected exact raw report SHA-256s: `8d1121457bdc453c467cecfee695c6dc4d61b57922add62c1175ba19610daf32`, `119174d2270e55a6650f9b737bd2c9f01c7801ee44aa8e398b83942486c8987b`, `9fc8548b8c5d7338396d4ba90a53b4b825e608d47063934e27369949d19fb79d`.

## Regression on the selected patch

All **268/268 technical box and Undo presentations passed** in the live full app with one real local Gemma worker: 67/67 per combination of the two input routes and two window sizes. No failures or unrun cases; owned cleanup was verified. The app/renderer/test process maximum RSS was **0.628 GB**, compared with **5.123 GB** on the previously accepted stock run of the same suite (about 88% lower). Gemma's separately sampled peak RSS was 4.362 GB; whole-host non-file proxy usage peaked at 30.013 GB with no new swap. Separate process RSS figures are not additive physical footprint measurements.

This was the same positive-only capability suite (typed and injected finalized speech), not physical microphone, held-out, or broader diagram acceptance. Raw full-run report SHA-256: `48353a401cdbd41d1971f07069e76f43cc53facf1601ac752237a497bd5d1780`.
