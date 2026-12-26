# M1 physical trial score sheet

**Blank template, not a measured result.** Run only with the participant's explicit consent. Keep the mic off during setup. The typed and injected trials establish a software baseline but do not count as physical runs. Use synthetic commands only; keep private meetings, recordings and transcripts out of this sheet.

**Build:** ______ **macOS / target hardware:** ______ **window size:** ______\
**Quiet-room conditions:** ______ **input device:** ______ **Date/time/zone:** ______\
**Consent:** ______ **Observer:** ______ **Timing instrument/uncertainty:** ______

1. Complete the ordered typed and injected-final runs first. Confirm the app is in rule mode and the board is blank. Use an uninterrupted window per run. Start the local mic explicitly once, not once per turn. Speak the commands exactly as printed in the [M1.4 script](../../docs/MILESTONES.md#m14--acceptance-script-and-exit-gate). Do not type or silently fix recognition. Stop after each command until you see the edit or clarification.
2. For each turn write outcome `pass`, `wrong edit`, `duplicate`, `misrecognition`, `no response`, or `blocked` (with failed prerequisite). Record misrecognitions separately even when corrected. Mark a retry as a **new run**, retaining failed rows. Do not select the fastest or best 20 turns.
3. For an observable latency, use an external synchronized observation of acoustic end and first visibly correct result, e.g. an observer with a timer and stated resolution. For an instrumented quiet-room test, synchronized recordings require separate participant consent. Do not treat a final-transcript timestamp, frame submission, or timestamps derived from separate clocks as physical latency. If unmeasured, enter **unavailable**, not zero. Keep personally identifying material out of evidence.
4. Stop capture before resetting. For Run B, start a fresh blank board and explicitly enable listening again. Run the exact ten turns. Attach actual native frame examples at 1280×720 and 800×450 with matching SVGs only when those artifacts exist. Inspect node/edge label readability and separate connector directions. A screenshot of an SVG is not a native framebuffer.
5. With consent, test Escape mid-utterance and stopped capture, key release, and explicit restart. Measure Escape-to-capture-stopped separately, not time to the repaint of a “Stopped” badge. Verify late speech from an old session cannot edit the new board.

| Turn | Expected visible result | A outcome | A latency ms | B outcome | B latency ms |
|---|---|---|---:|---|---:|
| 1 | RAM centered, one box | | | | |
| 2 | CPU above RAM; RAM → CPU | | | | |
| 3 | Three Workers in one stack, right of CPU | | | | |
| 4 | CPU ↔ Workers, readable Jobs | | | | |
| 5 | Cache below Workers, clear of RAM | | | | |
| 6 | Workers → Cache only, readable Read | | | | |
| 7 | Rename Cache to Redis; same incoming edge | | | | |
| 8 | New distinct RAM; two RAM boxes | | | | |
| 9 | Ask which RAM; no board change | | | | |
| 10 | Undo second RAM only, earlier board restored | | | | |

**Summary (use complete runs; never impute blocked rows).** Outcomes correct ___/20; wrong ___; duplicates ___; misrecognitions ___; blocked ___; latencies observed ___/20. Median ___ ms; p95 ___ ms (nearest-rank; 19th of 20 sorted). Target median ≤1,500 ms, p95 ≤3,000 ms. Escape-to-stopped ___ ms (target ≤250 ms). Separate quality gate: 2 consecutive 10/10 physical runs with no wrong edits and no duplicates. If observations are missing, report the missing measurements. A model-free software pass does not certify them.

**Visual and interaction signoff:** uninterrupted window ___; shared-size and narrow-size labels legible and unambiguous ___; Undo ___; stop/restart ___; matching portable output ___; animations if enabled ___; native/SVG evidence references ___; participant's own verdict ___; unresolved issues ___.

A frozen trial file must retain its failed outcomes. Copy this template before filling it in.
