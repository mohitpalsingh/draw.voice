# draw.voice

A local whiteboard for explaining systems on a Mac. Say “Draw a box labeled RAM,” then “Draw an upward arrow to a box labeled CPU.” The drawing stays on one canvas. You can keep speaking, type a command, undo a mistake, or export the board as SVG.

**M1 is direct drawing, not an AI tutor.** It uses a bounded command language, not a model, by default. No lesson catalog, architecture advice or inference download is needed. The public command suite and synthetic transcript checks do not establish how well a real microphone recognizes your voice. The personal M1 voice pilot passed. Formal physical latency still needs two consecutive ten-turn speech trials; the M2 meeting beta also has a separate three-session release gate. See the [build log](docs/BUILD-LOG.md) for measured results, including historical failures.

## Try it

From this checkout on an Apple silicon Mac:

```sh
# If the pinned renderer environment and Swift helper are not already installed:
./scripts/setup.sh

# Normal launch; muted until you choose to listen.
.venv/bin/python -m drawvoice.app
```

The setup script installs renderer dependencies and builds the local speech helper. It expects `uv`, Python 3.13 and the Xcode command-line tools. The initial target is macOS 27 or newer; a fresh installation on another machine has not been certified. If you have configured experimental model environment variables and want rules explicitly, add `--baseline`.

1. Type **Draw a box labeled RAM.** and press Return. Or click **Mic** or press **Control‑V**, grant Microphone and Speech Recognition access if prompted, and speak the command. Listening starts only when you enable it.
2. Say **Draw an upward arrow to a box labeled CPU.** Wait for the new object and connection. The session stays enabled for the next turn. Live partial text does not change the drawing.
3. Say **Draw a stack of three boxes labeled Workers.** Then **Connect CPU to Workers with a double-headed arrow labeled Jobs.**
4. Say **Undo that.** to remove just the Jobs connection. To end capture, say **Stop listening**, press Escape, or use the Stop button. A loss of window focus also ends capture. To resume, enable the mic again.

Command‑V **pastes text**; Control‑V **toggles the mic**. Command‑Z undoes a drawing command. Command‑E or “export” opens SVG export. Optional `--reveal` adds a short visual cue and respects Reduce Motion. Use `--review-voice` to edit each finalized transcript before Return. After an ambiguity, type a correction or say “resume listening” and repeat. If on-device US English recognition or permission is unavailable, use typing; there is no cloud fallback. The app does not record raw audio or keep a transcript history.

## Trying the M2 meeting board

Use Apple’s Terminal and keep the mic off unless you want speech. To enable the **optional hold-to-talk key** without starting capture:

```sh
.venv/bin/python -m drawvoice.app --baseline --ptt
```

- **Correct a diagram:** click a box or connector to select it. Say or type `Color the selected box green`. For a repeated name, choose its on-canvas number instead of rephrasing the original command. Drag a box to reposition it. Attached connectors keep their endpoints. Command-Z undoes one edit; Command-Shift-Z redoes it. Delete and Clear ask for confirmation before changing the board.
- **Present:** scroll to zoom at the pointer, right-drag (or Option-drag) to pan, and press Command-0 to fit. Command-Shift-P toggles presentation view and hides the transcript; the microphone indicator and Stop stay visible.
- **Save and resume:** Command-S writes a local `.drawvoice.json` document. Command-O reopens it for editing. Command-E exports a portable SVG; SVG is for sharing, not for reopening as an editable graph. A saved board contains the graph, not voice or session history. An invalid document does not replace the current board.
- **Speak deliberately:** with `--ptt`, hold F8, wait for the live mic indicator, speak one command, then release. Depending on keyboard settings, use Fn-F8. Escape stops capture and cancels unshown input; it is not Undo. A route loss or window deactivation stops listening. Click the mic, use Control-V, or begin another push-to-talk turn only when you choose. No automatic restart.
- **What “tested” means:** see the [M2 acceptance record](docs/M2-ACCEPTANCE.md). Automated native checks use synthetic input and no audio hardware. They are not evidence of actual microphone stop latency, acoustic recognition or three real meetings.

## Command reference and evidence

- [Direct commands and examples](docs/COMMANDS.md): shapes, relative positions, stacks, connectors, names, edits and safe ambiguity.
- [M1 acceptance script](docs/MILESTONES.md#m14--acceptance-script-and-exit-gate) and [blank physical trial score sheet](tests/fixtures/M1-PHYSICAL-TRIAL.md).
- [M2 changelog](docs/M2-CHANGELOG.md) and [M2 acceptance record](docs/M2-ACCEPTANCE.md): meeting controls, regression results and remaining physical checks.
- [Build log](docs/BUILD-LOG.md): measured gates, boundaries and evidence. [Research roadmap](docs/ROADMAP.md): later model experiments, separate from the rules pilot.

Both typing and finalized local speech feed the same command interpreter. Python resolves names and checks a whole transaction before publishing it. The acknowledged board changes only after successful presentation. A duplicate name asks for clarification; a failed compound creates no partial object or undo entry. ManimGL draws the native board, while SVG export uses the same layout. These are two presentation paths, not interchangeable evidence.

## Portable typed check

The rule/SVG CLI does not need a model, microphone or graphics window. From the repository root:

```sh
python3 -B -m unittest discover -s tests -v
printf '%s\n' \
  'Draw a box labeled RAM.' \
  'Draw an upward arrow to a box labeled CPU.' \
  'Rename CPU to Processor.' \
  | python3 scripts/draw-cli.py --output /tmp/draw-voice-example.svg
```

`--baseline` remains a supported spelling. For synthetic debugging, `python3 scripts/draw-cli.py --trace-synthetic` prints the built-in sample commands, resolved IDs, outcome and revision. It does not read your transcript. An [earlier sample SVG](docs/example.svg) is kept for comparison; it is not evidence of speech recognition.

## Experimental model mode

Rules do not silently replace a failed model. To try the separate local E2B experiment after explicitly installing its model and runtime:

```sh
./scripts/setup-npu.sh
.venv/bin/python -m drawvoice.app \
  --model "$HOME/Library/Caches/draw.voice/models/gemma-4-E2B-it_coreai_4k_32k.litertlm" \
  --npu-python "$HOME/Library/Caches/draw.voice/npu-venv/bin/python"
```

Model setup downloads weights separately and verifies their SHA-256. Model accuracy and NPU availability are not M1 acceptance claims.

License: MIT for project-authored code. Third-party dependencies and optional model weights retain their respective terms.
