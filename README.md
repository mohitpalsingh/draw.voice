# draw.voice

A local voice whiteboard for systems diagrams. One desktop app uses the pinned
Gemma 4 E2B LiteRT NPU backend. There is no alternate drawing CLI, model
selector, rule-based fallback, or experimental launch mode.

## Try it

On Apple silicon macOS 27 or later, provision the renderer and the one local
worker explicitly. The worker installer needs a verified offline wheelhouse
and a licensed copy of the pinned model, or a qualified installed environment
for the same-machine import. See [M6 provenance and offline setup](docs/M6-PROVENANCE.md)
for prerequisites, exact commands, ownership and rollback. It does not download
or overwrite an existing runtime. Current evidence and open gates:
[docs/M6-STATUS.md](docs/M6-STATUS.md) ·
[docs/M6-OWNER-ACCEPTANCE.md](docs/M6-OWNER-ACCEPTANCE.md).
If the worker is not provisioned the app still opens muted and shows the missing
prerequisite; nothing is downloaded on launch.

```sh
# Fresh renderer only. This explicitly permits dependency downloads:
./scripts/setup.sh --online
# Separately, with the exact licensed model and nine pinned wheels:
./scripts/setup-npu.sh --wheelhouse /absolute/worker-wheels --model-file /absolute/model-file
```

Skip renderer setup if this checkout already has its `.venv` and `build`.
For an offline renderer or the optional explicit developer-machine import,
use the commands in the M6 guide. The app does not use the former shared cache
at runtime.

The app never downloads a model on launch. Start it with:

```sh
.venv/bin/python -m drawvoice.app
```

It starts muted. Type a command and press Return, or click **Mic** and grant
macOS microphone and speech permissions if prompted. Recognition stays on
the Mac. Escape or **Stop** ends capture; changing window focus also stops it.
The optional `--ptt`, `--review-voice`, `--reveal`, and `--size` options only
change interaction or display, not the backend.

## Draw a connected diagram

In **Commands**, say or type each statement separately:

1. Draw a box labeled DNS Resolver.
2. Draw a box labeled Event Bus.
3. Draw a box labeled Object Storage.

Switch to **Describe**. Say “DNS Resolver sends requests to Event Bus.”
Review the direction and click **Approve**. Then say “Event Bus forwards
requests to Object Storage” and approve that link. A new request replaces a
pending proposal. Use Command-Z to undo, Command-S to save, Command-O to
reopen, and Command-E to export SVG (the `docs/example.svg` file is a rendered
illustration, not a reopenable board; reopenable fixtures live in
`tests/fixtures/m6_legacy/`).

**What you will see**

- **Grid on** / **Grid off** toggles the dotted canvas. It is view-only and
  never edits the board.
- **About** shows the build identity and offers **Copy Build ID** and
  **Copy Receipt** (a content-free diagnostic receipt: no commands, audio or
  board content).
- **Present** (⌘⇧P) switches between the presentation view and the editing
  view; **Fit** (⌘0) fits the diagram in the window, and ⌘= / ⌘− zoom in and
  out. Shift-⌘Z redoes an undone change.
- When a link cannot fit, a **re-layout preview sheet** shows the moves it
  proposes, only for automatically placed boxes. Manually placed boxes never
  move, the board is retained until you release **Approve**, and one Undo
  restores everything.

See [Commands](docs/COMMANDS.md) for the supported workflow. The Python worker
and Swift speech helper are internal processes of this app, not alternate
products or launch modes. Historical milestone records remain in `docs/`;
they do not describe additional runnable candidates.

## Checks

```sh
.venv/bin/python -B -m unittest discover -s tests
```

The default suite skips six opt-in tests. Enable them explicitly with
`DRAWVOICE_TEST_M6_PUBLIC_MATRIX=1`, `DRAWVOICE_TEST_M6_NATIVE=1`,
`DRAWVOICE_TEST_M6_NATIVE_MATRIX=1`, `DRAWVOICE_TEST_M6_GEOMETRY=1`,
`DRAWVOICE_TEST_M6_PRIVATE_NATIVE=1`, `DRAWVOICE_TEST_GRID_GL=1`; none loads a
model or opens a window unless its name says native.

Software tests use injected replies and transcripts. They do not establish
physical microphone or meeting acceptance. See [the build log](docs/BUILD-LOG.md)
and [physical acceptance record](docs/M2-ACCEPTANCE.md) for scope and evidence.
