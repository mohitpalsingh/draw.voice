# Drawing commands

## Gemma interprets drawing requests

Open draw.voice using the [launch steps](../README.md#try-it). The app starts muted. Wait for local Gemma to be ready, then type a command or click **Mic** to use on-device US English speech recognition. You can leave the microphone on between commands. You do not have to hold a key or say “resume listening” after a missed command.

The whole finalized instruction goes to Gemma as typed or transcribed. Gemma returns one small drawing command. The app checks it against the current drawing before applying it. The examples below explain what the app is meant to do, not a word order you have to memorize.

### M5 sequential edits

Start with the [five-step example](../README.md#draw-a-connected-diagram). **Commands** can automatically add one supported technical box at a time. **Commands** also stages a fixed three-card stack when you ask for a stacked box. **Describe** shows the connection Gemma proposed. Read the sender and receiver before clicking **Approve**. Starting another request, stopping capture or changing modes invalidates the previous proposal. Switching modes ends the current microphone session. If a link cannot fit, the app may show a preview of moving only automatically placed boxes; manually placed boxes never move, the board is retained until you release **Approve**, and one Undo restores everything.

Use exact visible names. If the request is unclear, repeat it as a single statement. A partial transcript cannot add a box or an arrow. Use Command-Z to undo the last accepted change, Command-S to save, Command-O to reopen and Command-E to export SVG.

The native app is the only interface. There is no drawing CLI: earlier experimental command-line drafts are archived, not shipped. Automatic batches, arbitrary labels, captions and general meeting speech remain unverified.

### Historical M4 development contract

The following examples and normalization steps describe the earlier experiment. They are not instructions for the M5 app.

These examples target the locally developed ordered transaction candidate. They have not passed independent live-model acceptance yet. The published M3 checkpoint retains its earlier command contract.

- **Draw a box.** Box, then Box 1, Box 2 when unnamed.
- **Create a CPU labeled box.** One box named CPU.
- **Draw an arrow from Box to CPU.** The host assigns Arrow, then Arrow 1 on subsequent unnamed connections.
- **Rename Arrow to memory bus.** Keeps the same edge ID, endpoints and direction. Arrow labels and node labels share one namespace.
- **Draw a stacked box named Workers.** One logical stack of three cards.
- **Draw two boxes named Gateway and Redis, then connect Gateway to Redis.** One complete ordered transaction if Gemma can represent and validate it within the current limits.

A requested duplicate or ambiguous label must be clarified. Use the current visible label for a reference. Legacy saved boards open without changing labels or overwriting files. To normalize unnamed arrows or duplicates, type `normalize labels`, review the reported change count and sample, then type `confirm normalize labels` within 30 seconds. Undo restores the prior graph; numbering remains monotonic. Save explicitly to persist the new document format.

Use Undo or Redo to correct an acknowledged transaction. Stop and the mic controls remain host actions. Delete, Clear, unsupported geometry and unverified conversational interpretation are outside the new model transaction contract. A model-authored destructive operation cannot run.

**Earlier scope** one or more supported plain boxes, three-card stacks, directed connections and renames, with automatic default labels. The eight-statement structural cap is subject to context, output and time limits. Structurally valid plans can still be semantically wrong; this candidate is not release-approved. Physical microphone and meeting acceptance remain open.
