# draw.voice

Draw system diagrams with your voice.

A small, local-first drawing-command interpreter for Apple silicon. Say what you want on a blank canvas: create a RAM box, place CPU above it, connect them with a double-headed arrow, label it Memory bus, rename a node or undo. The goal is fast, accurate spoken diagram editing without cloud inference.

**Status: v0.1 development prototype (26 December 2026).** The deterministic command engine, SVG export and on-device speech helper build have passed software checks. The native canvas and local Gemma NPU path are implemented but end-to-end execution is unverified: the first NPU attempt failed during Core AI initialization, and the hidden ManimGL window aborted in the current execution environment. See [development log](docs/BUILD-LOG.md) for exact evidence.

![Drawing generated from the explicit deterministic baseline](docs/example.svg)

The diagram above is a generated SVG export from five typed drawing commands. It is not a recording of working model inference or a voice demonstration.

## Scope

- Create boxes, circles and text, with labels and relative positions.
- Connect named existing objects using single-headed arrows, double-headed arrows or lines.
- Rename, recolor, move, delete, clear and undo.
- Resolve stable object identities against the current board. Reject ambiguous or invalid commands atomically.
- Local English speech recognition with optional transcript review and an explicit typed fallback.
- Native ManimGL presentation experiment; portable SVG export.

No autonomous tutorials, generated Python, desktop automation, cloud planner or lesson templates.

## How it works

```mermaid
flowchart TD
    A["Speech or typed command"] --> B["On-device transcript"]
    B --> C["Small local model"]
    C --> D["Checked JSON operations"]
    D --> E["Board state and layout"]
    E --> F["ManimGL or SVG export"]
    E --> C
```

The model proposes compact operations. Python owns layout, validation, references, transactional state and rendering. A clearly selectable rule baseline allows apples-to-apples comparison with a learned model; the model path never silently falls back to rules. The first target is Gemma 4 E2B with LiteRT-LM and Apple Core AI. Gemma 4 E4B is a future evaluated candidate, not the NPU artifact tested here.

## Try the portable baseline now

From this repository with Python 3.10+ (no model, network or graphics dependencies):

```sh
python3 -B -m unittest discover -s tests -v
printf '%s\n' \
  'Create a box titled RAM' \
  'Create a box titled CPU above RAM' \
  'Connect RAM to CPU with a double-headed arrow labeled Memory bus' \
  | python3 scripts/draw-cli.py --baseline --output diagram.svg
```

Open diagram.svg in a browser. The rule interpreter deliberately handles a narrow grammar. It provides a measurable baseline for model experiments.

## Native Mac prototype

Prerequisites: Apple silicon, macOS 27+, Python 3.13 through uv, the installed Xcode command-line tools, required ManimGL system libraries and an available local graphics session. These setup instructions were prepared from a previously pinned runtime. Fresh-machine reproduction is pending.

```sh
./scripts/setup.sh
.venv/bin/python -m drawvoice.app --baseline
```

- Type a command or press Control-V to start local speech. Grant macOS microphone and speech permissions if you choose to use voice.
- The recognizer requires installed on-device US English recognition. No network fallback. A final transcript submits one command automatically. Use --review-voice to inspect it before applying with Return. There is no listening at startup.
- Command-Z undoes the previous drawing command; Escape invalidates a pending command and retains the board.

For the experimental local model route:

```sh
./scripts/setup-npu.sh
DRAWVOICE_MODEL="$HOME/Library/Caches/draw.voice/models/gemma-4-E2B-it_coreai_4k_32k.litertlm" \
DRAWVOICE_NPU_PYTHON="$HOME/Library/Caches/draw.voice/npu-venv/bin/python" \
.venv/bin/python -m drawvoice.app
```

Setup downloads the pinned model and runtime only when run explicitly. The model is verified by SHA-256. No model weights, audio, personal transcript history or generated caches are shipped. Core AI may need to specialize graphs on the first run. The project has a conservative memory-admission estimate and no claim of measured ANE memory use yet.

## Engineering roadmap

See [research roadmap](docs/ROADMAP.md) for planned datasets, baseline comparisons, fine-tuning, ANE export and reproducibility. See [development log](docs/BUILD-LOG.md) for failures and measured results. This is a build-in-public project. Future updates will keep tests and failure cases visible.

License: MIT for project-authored source. Dependencies and model weights have their own terms. The model is downloaded from its upstream distribution separately.
