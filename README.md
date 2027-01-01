# draw.voice

A local voice whiteboard for explaining systems on a Mac. Build a diagram one statement at a time, then review each proposed connection before adding it.

## Try it

From the repository in Apple Terminal:

```sh
# Only if the pinned renderer and Swift helper have not been installed:
./scripts/setup.sh

.venv/bin/python -m drawvoice.app
```

The app starts muted. It uses your installed local Gemma 4 E2B worker. If the worker or weights are missing or unavailable, the board stays unchanged; the app does not download a model or fall back to parsing your speech. For nonstandard installed locations, use `--model`, `--npu-python` and `--cache` to configure the same launch.

Type a drawing instruction and press Return, or click **Mic** (Control-V) and grant the macOS microphone and speech permissions. The app listens until you stop it, even if a command is unclear. Partial transcripts do not edit the board. Press Escape or click **Stop** to stop capture; changing window focus also stops it. Command-V pastes text. Use `--review-voice` to confirm the recognized text yourself or `--ptt` to hold F8 if you prefer. Recognition is on-device US English; audio stays local, with no cloud fallback.

## Draw a connected diagram

In **Commands**, say or type each request separately. Wait for each box to appear.

1. “Draw a box labeled DNS Resolver.”
2. “Draw a box labeled Event Bus.”
3. “Draw a box labeled Object Storage.”

Click **Describe**. Turn the mic back on if using speech. Say “DNS Resolver sends requests to Event Bus.” Check the direction and click **Approve**. Then say “Event Bus forwards requests to Object Storage.” Approve the second arrow.

To correct a proposal, start a fresh request before approving. To remove the last accepted arrow, use **Undo**. See [Commands](docs/COMMANDS.md) for limits.

<a id="trying-the-m2-meeting-board"></a>

## Editing and sharing the board

These controls work on the same board. Drag boxes to reposition them; arrows stay attached. Scroll to zoom, Command-0 to fit, and Command-Shift-P to toggle presentation mode. Command-Z undoes an edit; Command-Shift-Z redoes it. Command-S saves a local editable board, Command-O reopens it, and Command-E exports SVG.

## Evidence and current status

The M3 checkpoint (`e647d3c`) ships one Gemma-first drawing path. At that checkpoint, **264 software tests** passed, and the [public native smoke check](docs/evidence/m3/runtime/single-launch-native-public.json) passed **16/16** with real Gemma. The [earlier sealed native evaluation](docs/evidence/m3/runtime/experiment-d-semantic-matrix-native-v3.json) still stands at **16/20** with no wrong edits; the public smoke did not rerun or replace it. Both runs used typed input and injected finalized English transcripts, not the physical microphone. The earlier microphone pilot was qualitative; [formal acoustic and meeting acceptance](docs/M2-ACCEPTANCE.md) remains separate.

The local [M5 candidate](docs/MILESTONES.md#m5--draw-and-revise-a-system-from-connected-speech) builds on the [M4 technical box checkpoint](docs/M4-CHANGELOG.md). Native acceptance remains open. See the [build log](docs/BUILD-LOG.md) for results and limitations.
