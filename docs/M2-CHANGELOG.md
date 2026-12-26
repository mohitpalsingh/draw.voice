# M2 | A whiteboard you can correct during a meeting

**Scope:** changes since the personal-GitHub M1 checkpoint `3bf13de`. M2 keeps M1’s deterministic interpreter, native ManimGL drawing and local speech. It does not introduce a model or upload diagrams, voice or transcripts. See [README](../README.md#trying-the-m2-meeting-board) for the launch command and shortcuts.

| Milestone | User-visible change | Design decision or regression |
|---|---|---|
| M2.0 | Clear and Delete require a fresh confirmation for the specific operation. Wrong-mode, expired or stale confirmation makes no edit. | A clarification, a model reply and a repeated final are not authority to delete. Atomic publish still waits for a drawn frame. |
| M2.1 | Click a node/edge, use a contextual correction, or choose among numbered candidates by number or pointer. | Ambiguity is resolved against the displayed board, not by silently picking the first duplicate label. |
| M2.2 | Drag to reposition with fractional world coordinates. Undo and redo restore the transaction, including incident links and positions. | Selection and drag preview are not published graph edits. A failed frame must not create an invisible undo entry. |
| M2.3 | Pan, zoom at a point, or fit. Picking follows the current camera. | Camera changes do not change the document. Stroke leakage into the toolbar after zoom was caught in actual Mac frame captures and fixed. |
| M2.4 | Explicit Save/Open for versioned local diagrams; Export shares an SVG. Unsaved work is protected on replacement or close. | Save uses an atomic replacement; validate input before switching. Preserve ordered IDs, geometry and exported bytes after restart. No audio, transcript or session state is serialized. |
| M2.5 | Optional hold-F8 push-to-talk and separate live, closing and off indicators. Partial or late results cannot become new commands after cancellation. | Stop, route error and deactivation must not secretly rearm capture; typing remains a fallback. Physical device latency is a separate gate. |
| M2.6 | Presentation mode hides the transcript but retains the microphone indicator and Stop. Selection, ambiguity and capture state have distinct visual treatments. | Native 800×450 and 1280×720 frames were checked; SVG alone cannot establish share-window legibility. |
| M2.7 | Three scripted native scenarios, a fresh-process save/reopen proof, a repeatable paced soak and a private physical trial worksheet. | A correct synthetic transcript, a silent wall-clock soak and a real spoken meeting are three different claims. |

**Verified so far:** 182 software cases; three distinct accelerated integrated scenarios plus a second-width check; fresh-process SVG/graph fidelity; native duplicate/cancel/presentation/correction controls at both widths. See the [acceptance record](M2-ACCEPTANCE.md), [work timeline](BUILD-LOG.md) and linked raw measurements. Three separate 20-minute synthetic ManimGL sessions also passed on the same build, without opening the mic or speaking through the Mac. See the [measured soak](evidence/m2-native/paced-rehearsals.json).

**Release boundary:** the physical M1 timed runs and M2 meeting rehearsals have not been recorded. No assertion about real acoustic speech-end-to-display timing, actual microphone shutdown, physical route switching or meeting beta acceptance is based on the synthetic tests.
