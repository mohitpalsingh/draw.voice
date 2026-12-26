# Drawing commands

## Gemma interprets drawing requests

Open draw.voice using the [launch steps](../README.md#try-it). The app starts muted. Wait for local Gemma to be ready, then type a command or click **Mic** to use on-device US English speech recognition. You can leave the microphone on between commands. You do not have to hold a key or say “resume listening” after a missed command.

The whole finalized instruction goes to Gemma as typed or transcribed. Gemma returns one small drawing command. The app checks it against the current drawing before applying it. The examples below explain what the app is meant to do, not a word order you have to memorize.

On a blank board, try each instruction separately and wait for it to finish:

1. **Create a CPU labeled box.** One ordinary box named CPU.
2. **Draw a labeled box RAM.** One ordinary box named RAM.
3. **Draw an arrow labeled memory bus from CPU to RAM.** One arrow pointing toward RAM, with the caption memory bus. Say **Make a connection from CPU to RAM** instead if you want it unlabeled.
4. **Label the arrow from CPU to RAM as data bus.** Changes the existing arrow's text without replacing it or changing its direction. You can also add a caption to an unlabeled arrow this way.
5. **Draw a stacked box named DB.** One logical group with three cards. This size is fixed for new stacks; opening a previously saved diagram keeps its existing stack sizes.

Name both endpoints and the direction. If two arrows go from CPU to RAM, the caption command is ambiguous; use an unambiguous arrow rather than hoping it selects the right one. The old caption alone does not identify an arrow. Keep captions short enough to fit without overlap.

If you want to compare two phrasings for a CPU box, undo the first one before saying the second. Otherwise you will have two boxes with the same name and later commands that say only “CPU” are ambiguous.

## Listening, editing and saving

- **Mic and input:** Click **Mic** or press **Control-V** to toggle listening. **Command-V** pastes text into the input instead. Type one instruction at a time; Return submits it. If speech permission or recognition is unavailable, use the same typed input.
- **Stop:** Say **Stop listening**, press Escape, or click **Stop**. Losing window focus also ends capture. A missed or unclear utterance does not require restarting listening. Deliberately stopped sessions need you to turn the mic on again.
- **Correct or undo:** Drag a box to move it; the attached arrows follow their endpoints. **Command-Z** or **Undo that** undoes one acknowledged edit. **Command-Shift-Z** redoes it. Clear and Delete still require their own explicit confirmation; starting a different instruction or stopping invalidates it.
- **Files:** Open, save, and export from the app. Opening a saved diagram should retain its labels, arrow direction and stack sizes. **Command-E** opens SVG export.

If Gemma is unavailable or times out, no different drawing interpreter will take over. Let the current request settle. If the worker failed, check the [local model setup](../README.md#try-it) and reopen the same app. You can still open your saved diagrams and use the local controls without sending a drawing instruction.

**Current scope:** plain labeled boxes, fixed-three stacks, directed arrows with optional captions, and caption changes on a unique directed arrow. It is not meant to turn ordinary conversation into a board, compose several edits at once, position nodes by speech, change styles, rename nodes, reverse arrows or create two-headed arrows. The [M3 evaluation](M3-CHANGELOG.md) has not cleared the release gate. It separates checks with real Gemma and injected English transcripts from physical microphone and meeting acceptance.
