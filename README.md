# draw.voice

A local voice whiteboard for explaining systems on a Mac. Say “Draw a box labeled RAM,” then “Create a CPU labeled box,” then “Draw an arrow labeled memory bus from CPU to RAM.” Each drawing appears on the same canvas.

## Try it

From the repository in Apple Terminal:

```sh
# Only if the pinned renderer and Swift helper have not been installed:
./scripts/setup.sh

.venv/bin/python -m drawvoice.app
```

The app starts muted. It uses your installed local Gemma 4 E2B worker. If the worker or weights are missing or unavailable, the board stays unchanged; the app does not download a model or fall back to parsing your speech. For nonstandard installed locations, use `--model`, `--npu-python` and `--cache` to configure the same launch.

Type a drawing instruction and press Return, or click **Mic** (Control-V) and grant the macOS microphone and speech permissions. The app listens until you stop it, even if a command is unclear. Partial transcripts do not edit the board. Press Escape or click **Stop** to stop capture; changing window focus also stops it. Command-V pastes text. Use `--review-voice` to confirm the recognized text yourself or `--ptt` to hold F8 if you prefer. Recognition is on-device US English; audio stays local, with no cloud fallback.

## What it draws

Gemma translates each complete drawing request into a predictable command. The app checks and draws one named box, a named stack of three, a directed arrow between unique named nodes, or a new label on an existing uniquely matched arrow. For example:

- “Could you make a reverse proxy box?”
- “Draw a stack labeled Workers.”
- “Label the arrow from CPU to RAM as data bus.”

Unclear requests leave the board unchanged. The glossary gives Gemma technical vocabulary but does not rewrite names or invent extra objects. For other supported actions and limitations, see [Commands](docs/COMMANDS.md).

<a id="trying-the-m2-meeting-board"></a>

## Editing and sharing the board

These controls work on the same board. Drag boxes to reposition them; arrows stay attached. Scroll to zoom, Command-0 to fit, and Command-Shift-P to toggle presentation mode. Command-Z undoes an edit; Command-Shift-Z redoes it. Delete and Clear require confirmation. Command-S saves a local editable board, Command-O reopens it, and Command-E exports SVG.

## Evidence and current status

The M3 checkpoint (`e647d3c`) ships one Gemma-first drawing path. At that checkpoint, **264 software tests** passed, and the [public native smoke check](docs/evidence/m3/runtime/single-launch-native-public.json) passed **16/16** with real Gemma. The [earlier sealed native evaluation](docs/evidence/m3/runtime/experiment-d-semantic-matrix-native-v3.json) still stands at **16/20** with no wrong edits; the public smoke did not rerun or replace it. Both runs used typed input and injected finalized English transcripts, not the physical microphone. The earlier microphone pilot was qualitative; [formal acoustic and meeting acceptance](docs/M2-ACCEPTANCE.md) remains separate.

[M4](docs/MILESTONES.md#m4--make-explicit-model-first-edits-reliable) focuses on reliably interpreting the existing drawing actions, before [M5](docs/MILESTONES.md#m5--draw-and-revise-a-system-from-connected-speech) expands to connected speech and [M6](docs/MILESTONES.md#m6--reproducible-local-release) validates a reproducible offline install. These are planned gates, not claims of completion. See the [delivery roadmap](docs/MILESTONES.md#delivery-order), [build log](docs/BUILD-LOG.md), [decision log](docs/DECISION-LOG.md) and [M3 changelog](docs/M3-CHANGELOG.md).

MIT for project-authored code; third-party dependencies and model weights retain their own terms.
