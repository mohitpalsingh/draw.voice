# M5 priority 1 | Editorial frontend refresh

Use the approved M4 memory benchmark graphic as the visual reference. Bring its warm paper, legible typography and restrained graphics to the existing native ManimGL canvas. This is a visual workstream only. It does not replace or redefine the separate connected-speech M5 milestones.

## Visual system

| Role | Rule |
| --- | --- |
| Canvas and surfaces | Warm paper `#F8F6F0`, thin dividers, generous whitespace. The canvas is primary; avoid decorative cards, glossy effects and gradients. |
| Text and geometry | Near-black ink `#20241F`. Georgia-style serif headings; Arial-style sans for commands, node labels and controls; Menlo-style mono for status and technical details. Use deterministic fallbacks when a face is unavailable. |
| Accent | Rust `#A13D2D` for warnings/attention, slate blue `#315C82` for focus and selected items, forest green `#246047` for confirmed/success states. Do not rely on color alone. |
| Graph | Simple lines, readable directed arrowheads, quiet fills, clear labels. Match the chart's visual grammar without putting chart axes or decoration on the whiteboard. |

## Boundary

Do not change the model, prompts, controller, transcript or command routing, approval/Undo semantics, persistence, meaning of graph IDs or geometry, window ownership or frame ACK, or the M4 memory-reclamation behavior. Preserve controls and hit targets, save/reopen compatibility and earlier visual evidence. Keep the current subtly rounded controls that Mohit checked in the visible run; no separate button redesign. Keep presentation changes separable from the Commands/Describe experiments; they may continue independently but are not part of this visual patch.

## Acceptance

- Compare native foreground frames at 800 × 450 and 1280 × 720. Include a blank board, a small labeled diagram, selected and focused controls, muted status, and a failed/disabled state; check actual legibility, text fit and contrast.
- Confirm existing controls remain keyboard-accessible and hit targets and directions are unchanged. Verify one supported box edit and Undo on the actual app; any later M5 review UI gets visual checks only once integrated on its own contract.
- Preserve the memory regression guard. Distinguish real native frames from image mockups and do not imply live speech or general M5 acceptance from styling checks.

See [native design consistency audit](M5-DESIGN-AUDIT.md) for layout tokens, native evidence, and typography/icon recommendations.
