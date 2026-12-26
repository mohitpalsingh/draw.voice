# Direct drawing commands (M1)

The rule interpreter edits what you ask it to draw. It does not turn ordinary meeting conversation into a diagram. Start on a blank board and try this:

1. **Draw a box labeled RAM.**
2. **Draw an upward arrow to a box labeled CPU.** CPU should appear above RAM, with the tip pointing to CPU.
3. **Draw a stack of three boxes labeled Workers.** This represents three instances of one logical group, not three unrelated nodes.
4. **Connect CPU to Workers with a double-headed arrow labeled Jobs.**
5. **Undo that.** Only the Jobs connection should disappear.

| What you want | Example |
|---|---|
| A shape or free text | `Create a circle called Scheduler.` · `Draw text labeled Cold Path.` |
| A relative position | `Add a box labeled Cache below Workers.` · `Move Cache to the right of Workers.` |
| A one-way arrow or plain line | `Connect Workers to Cache with a one-way arrow labeled Read.` · `Connect RAM to CPU with a line.` |
| A group of identical instances | `Create a stack of 12 boxes called Replicas.` Use one through twelve. Edges connect to the group. |
| A new connected target | `Draw a box labeled API, then a forward arrow to another box labeled Gateway.` Forward means right. |
| A return connection | `Connect this box to the previous box with a one-way arrow.` After the preceding example, this is Gateway → API. |
| A new label, without disconnecting anything | `Rename Cache to Redis.` · `Rename Memory bus to Data bus.` A named edge must be unique. |
| A correction | `Color RAM green.` · `Delete CPU.` Node deletion also deletes incident edges. Undo restores them together. |
| Literal label words and punctuation | `Draw a box labeled "Stage, then Commit".` · `Draw text called "Read and Write".` |

**How references work.** “This box” and “previous box” mean the two most recently created boxes that still exist. A new edge, circle or text label does not become the previous box. Quoting a name makes it literal. Match names ignoring case and extra whitespace; the board keeps the case you typed or the recognizer supplied. If two objects have the same name, don't expect the app to guess. Read its clarification; if it offers “ID n1” and “ID n2,” say or type `Rename ID n1 to Memory.` This selects the first ID even if another box is literally labeled `n1`. The parser also understands the transcript `node ID N one`; microphone recognition of this wording is not yet measured. To target that literal label, use `Rename "n1" to Memory.` Undo also removes an accidental duplicate.

**What changes the board.** Use “then”, “and then” or a semicolon between commands. Quote a long label (over six words) or one containing command words, conjunctions or punctuation. A compound command is atomic. If “then connect it to Missing” fails, its first clause must not appear either. A successful compound gets one undo entry. A partial transcript, failed edit or clarification gets none. A spoken clear needs an immediate “confirm clear.” Use explicit instructions rather than “maybe we should add Redis” or pasted paragraphs. A failed command should leave the previous diagram visible. Draw one operation at a time if space is tight.

**Microphone controls.** The app starts muted. Control‑V (not Command‑V) or the mic control starts local speech only when you choose. Command‑V pastes text. In review mode, read the transcript and press Return to apply it. Escape stops capture and cancels unshown work; “stop listening” also stops the session. Undo is available by Command‑Z or “undo that.” After a clarification or a full input queue, type a correction or say “resume listening” and repeat the command. “Undo that” and “stop listening” still work. The typed command field works independently of microphone permission. Paste one command at a time; multiline paste is refused.

**Evidence.** The [public transcript corpus](../tests/fixtures/m1-transcripts.json) lists 44 accepted examples, 24 negative controls and the ordered ten-turn pilot. Use [the score sheet](../tests/fixtures/M1-PHYSICAL-TRIAL.md) for actual speech. These are not measurements of recognition accuracy. See the [build log](BUILD-LOG.md) for what has actually passed.
