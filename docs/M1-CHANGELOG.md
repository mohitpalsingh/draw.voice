# M1 changelog: direct voice drawing

26 December 2026 · **Implemented; automated checks passed; personal microphone pilot confirmed.** The formal physical benchmark remains open. See the [build log](BUILD-LOG.md) for the chronological record of decisions, failed checks, fixes and measurements, and the [milestone plan](MILESTONES.md) for the acceptance criteria.

## What changed

- **Draw from speech or text.** Explicit commands create and connect boxes, circles, text and stacks; set direction and arrowheads; and rename, move, recolor or delete objects. Voice and typing use the same [command language](COMMANDS.md). No model download or inference is needed for M1.
- **Correct mistakes without losing the board.** Compound commands apply as one edit and undo together. Duplicate labels ask which object to use and show its ID. Conflicting, invalid or unpresentable edits leave the prior board intact. Spoken Clear asks for confirmation.
- **Keep listening between commands.** The window starts muted. Once enabled, local recognition shows partial text without drawing and sends finalized commands in order. Escape, Stop, or loss of focus ends capture. A delayed result after Stop or restart cannot act on the board.
- **Keep the native drawing and SVG aligned.** ManimGL and SVG share layout, labels, stack outlines and arrow routing. Font, baseline and stack-count fixes were verified in rendered frames at normal and narrow sizes.

## Decisions and evidence

| Decision | Why |
|---|---|
| Use deterministic rules for direct commands; keep model experiments separate. | Users supply the diagram. A bounded grammar gives a reliable baseline without a model or cloud service. See the [milestone plan](MILESTONES.md) and [research roadmap](ROADMAP.md). |
| Commit edits only after a successful frame. | A failed render must not introduce an object the user cannot see or an undo step for an edit that never appeared. See the [build log](BUILD-LOG.md). |
| Compare actual native pixels with portable exports; distinguish injected transcripts from speech. | Graph checks alone missed lettering and stack defects. The [native results](evidence/m1-native/results.json) and [visual check](evidence/m1-native/visual-check.json) preserve the measured evidence. |

**Verified:** 127 software tests and 46 typed or injected-transcript turns in ManimGL passed. The visual checks found no mismatches across 46 frames, 232 label observations, 120 arrowhead observations and 32 stack observations. The user separately confirmed a successful real-microphone walkthrough; no raw speech or transcript is recorded here.

**Still open:** Two consecutive, scored ten-command microphone trials, physical speech-end-to-visible median and p95, and Escape-to-capture-stop timing. The [physical score sheet](../tests/fixtures/M1-PHYSICAL-TRIAL.md) defines those checks. The personal pilot is not a meeting-readiness claim. M2 and model work are outside this changelog.

## Launch

From the repository root on the target Mac, run `./scripts/setup.sh` if the local environment is not set up, then:

```sh
.venv/bin/python -m drawvoice.app
```

Type a command and press Return, or click **Mic** to opt in to speech. See the [README](../README.md) for setup, shortcuts and the typed fallback.
