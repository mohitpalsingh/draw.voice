# draw.voice M5 | Native design consistency audit

**Scope:** default native edit and presentation chrome, command and literal-label entry, state feedback, diagram surface/selection, optional states and system-owned dialogs. The approved editorial source and real foreground receipts were the baseline, not an illustrative mockup. The patch is intentionally limited to the two native paint files; the existing fonts, icons, button shapes, interaction geometry, graph layout and behavior stay intact. The separate connected-speech workstream is not changed or declared passed.

## What changed

- **Give the page a common left edge.** Titles, footer prompts, status, literal-field border and dividers share the same rail. Each divider ends at its own last action's outer edge. The action stays put; the divider moves.
- **Give the empty footer one job.** It used to show both “Type a command, or turn on the mic” and “Ready. Type a command or enable the microphone.” The ordinary untouched initial state now shows the instruction and a short “Ready.” confirmation. Starting/listening/finishing cues, typed or spoken content, error/recovery, choice prompts and controller status are not rewritten.
- **Name the visual rules.** Separate divider, button-outline and active-field stroke roles retain their reviewed widths and colors. Button label padding and literal-field padding have independent tokens; they are not interchangeable. A grid is not a reason to flatten an intentional hierarchy.

| Measurement, design pixels at 1280 × 720 | Before → after |
| --- | --- |
| Left edge of both dividers | 28 → 37, flush with text at 37 |
| Right divider end, header | 1252 → 1260.1, flush with Mic |
| Right divider end, footer | 1252 → 1249.3, flush with Stop |
| Literal-field left edge | 37.9 → 37, flush with its heading/instructions |
| Literal-field internal padding | 12.6 per side → unchanged |
| Control label allowed width | 7.2 inset per side → unchanged |
| Divider / button / active-field stroke | 1.15 / 1.35 / 1.50 Manim stroke units → unchanged |
| Gaps: Present→Mic / Fit→Undo / Undo→Stop | 36 / 20.7 / 40.5 → unchanged |
| Graph-safe rect | (26,80) through (1254,590) → unchanged |

These are scene-derived design pixels: multiply by 0.625 for target positions at 800 × 450; they are not physical Retina pixels, font ink extents, or new target sizes. At 800 the 9-pixel original rail offset was 5.625 logical pixels. The existing .52-unit control height is 46.8/29.25 logical pixels at the two sizes, respectively. No target moved or shrank.

## Surface findings

| Surface | Finding and disposition |
| --- | --- |
| Header: wordmark, runtime, Present/Edit, MIC | Existing title/status grouping reads distinctly. Mode and mic each retain explicit text. At compact size the prior evidence crop cut the outer Mic border and top divider, **not evidence of an app clip**. The new capture covers those boundaries. |
| Empty board and command/status strip | Existing blank canvas remains primary. Entry and feedback share an anchor, not an instruction repeated twice. Real draft/partial content takes priority; non-default statuses stay visible. |
| Footer: Fit/Undo/Stop, optional Type label / Commands | Keep Fit/Undo near each other; the wider gap before Stop distinguishes a disruptive action. Keep the approved buttons, visible labels and pointer bounds. |
| Literal-entry, choice and stale-field notice | Heading/border/help now align; text can use the original max width with symmetric padding. Numbered choices and instructions remain textual. These branches were exercised in software only, not in the prior five-state optical series. |
| Muted, starting, listening, held, finishing, error | Existing mic state words and on/off fill are intentionally redundant *across sensory cues*, unlike the duplicate resting instruction. Error retains recovery instructions in text as well as rust. The generic idle entry cue can compete with an unavailable-state message; do not hide the user's transcript or imply all host actions are disabled. Recommend a separate recovery-priority review rather than silently changing behavior. |
| Diagram: geometric outlines, labels, connections and selection | Directed arrow tip, caption and CPU selection brackets distinguish direction/selection without color alone in the inspected examples. Unchanged masks keep the canvas separate. The current selection notice reads “Selected n1.” even for the visible CPU box. Recommend using the visible object label in future display copy; do not change the internal identity. |
| Pan/zoom/Fit, frame edges, selection badges and reveal | Keep frame inset and toolbar masks, fitted bounds, click boundaries and numbered badges. Muted selection blue differs from the graph; selection also has shape. The optional post-ACK reveal uses a hard-coded legacy teal rather than the theme's success token. It is off by default; compare a post-ACK frame before changing its paint; preserve Reduce Motion and timing. |
| Present mode and native dialogs | Present/Edit text changes, action locations stay fixed and hidden Undo leaves the remaining controls stationary. OS Open/Save/export and discard dialogs retain platform conventions; not independently opened or optically tested here. No new shortcut, icon, accessibility integration or backend action is promised. |
| Upcoming connected-speech review | Not silently treated as an existing surface in this reviewed build. Apply the rails and plain action labels when integrated, and audit its approval, cancellation and stale states independently. |

## Decision on type and icons

**Recommendation: keep Georgia, Arial, Menlo and the text button labels.** The title already has hierarchy; Fit, Undo, and Stop identify their actions without a legend. Do not make Stop an unexplained symbol. If actual long-entry frames at 800 show illegible shrink-to-fit text, first compare wrapping or scrolling with the current control before proposing a change to type scale or icon vocabulary. Any system-level font, size hierarchy or icon change goes to Mohit first; none was made.

Principles: clear action cues and feedback ([Don Norman](https://jnd.org/preface-design-of-everyday-things-revised-edition/)), obvious actions and scannable grouping ([Steve Krug](https://www.stevekrug.com/dont-make-me-think/)), not imitation of another product. A low-contrast noninteractive divider is not a control outline; keep those distinct rather than printing all borders at one strength.

## Evidence and remaining verification

- Approved editorial delta `ba1225e2`; inspected actual fixtures at 800 × 450 and 1280 × 720, five states: blank, graph, selection, presentation, muted failure. Contrast tests on flat fills do not prove assistive-technology access or reading by every user.
- Candidate `audit/ui-files.sha256`, digest `21bbab22a25477d55e7c0ac7e018fdbfbbe5c106f67a6c63c96ccb926ce87808`. Relative to that approved source only the native strip paint method, theme token definitions and a new test file differ. The previously approved graph renderer is byte-identical.
- Five new headless paint tests and 69 existing tests passed. Additionally, the older 12-state mock at both sizes was replayed with an adapter update allowing the new constants: 24/24 retained control bounds, status, mic label, role/contrast, font and text; only literal-field text moved 0.01 scene units. This older mock used “Ready.” as its fixture baseline; the five new tests use the real initial controller string.
- Two independent reviewers passed all five foreground fixture states at both sizes. They verified all 60 crop hashes; the 10 paired graph crops were pixel-identical. Both full Mic outlines were visible. Changes outside the blank footer copy were confined to divider strips.
- Independent software review: 57 tests passed, with 3 matching renderer-dependent skips. Of 32 text-placement comparisons, 28 matched exactly; the four intentional literal-entry changes moved the field and text 0.01 scene units to the left. No control moved or shrank.
- Scope: this verifies shell visuals and software behavior on the inspected fixtures, not native literal-field readability, physical microphone, live Gemma, long-session memory, assistive-technology focus order, real dialogs, export appearance or full M5 acceptance.
