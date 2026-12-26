# M2 | Meeting beta acceptance record

**Starting point:** `3bf13de` (M1, matched local and origin/main). The informal M1 physical pilot passed. Its two timed, ten-command physical runs are not measured. M2 tests do not retroactively close that gate.

## Frozen rehearsal cases and independent oracles

Declared on 26 December before the integrated run. Use fictitious labels, one window per exercise. Exercise A at 1280×720 and B at 800×450. Use both graph structure and the presented frame; submission is not successful presentation. An incorrect result, e.g. an additional edge, fails even if all expected labels appear.

| Case | Exercise | Required end state / invariant |
|---|---|---|
| A: request path | API → Router → Database. Seed a misnamed data store; correct it with Rename, with no lost edge. Deliberately add a misplaced Cache, undo then redo, drag Router. Zoom at the pointer, pan, and fit. Open presentation mode. | Exact three path nodes plus Cache, directed endpoint IDs unchanged through rename/move; exact pre/post history on Undo/Redo; view operations do not mutate graph. No clipped label at fit. Mic state still visible in presentation. |
| B: worker fan-out | Connect Ingress to a three-instance Workers stack. Add a second Ingress; resolve which one by number. Cancel a destructive edit and send a late confirmation. Start/mute capture; submit partial, duplicate, stale and background-like events; simulate an input route change. | No duplicate edits or destructive mutation; only intended numbered target connected. Delayed or expired events and background speech do not mutate while stopped. No automatic mic restart. Typing works afterwards. |
| C: durable handoff | Save the corrected diagram; reopen from a new app process. Compare stable node/edge IDs, endpoints, labels, instance counts, colors, positions and draw order. Export before/after and compare canonical SVG. Attempt opening an invalid document. | 100% fidelity; failed open keeps previous board; session state, audio, raw transcript and private context are not saved. Reopen muted. |
| Seeded corrections | A: one rename, one undo; B: one numbered response; C: restore a mistaken edit using one undo. | Count each command, key chord, drag gesture, or deliberate click once. No seeded mistake takes more than two actions after noticing it. Do not hide failures by discarding a run. |

## What may count

1. **Software:** unit tests, simulated route events and synthetic final transcripts prove control semantics only. An accelerated synthetic scenario is not a 20-minute rehearsal. Native in-process graphics tests cover real drawing and frame acknowledgements, not actual speech or headphones. Memory growth is resident bytes at the first and last board in the same process, not the peak or whole-machine usage. Sample peak separately; do not infer a leak from a single delta. There is no specified numerical memory gate.
2. **Physical M1:** use [the existing score sheet](../tests/fixtures/M1-PHYSICAL-TRIAL.md). No unattended microphone testing.
3. **Meeting beta:** perform **three 20-minute wall-clock rehearsals**, with consent. Include normal speaker audio, an input/output route change, a full app restart, and an Escape during capture. Require **zero lost accepted edits, unintended destructive edits and duplicates**, **≤2 corrective actions** per mistake, **100% fidelity** at every save/reopen, and **no active capture after Stop**. Measure spoken-end-to-visible drawing (median ≤1,500 ms; nearest-rank p95 ≤3,000 ms) and actual capture stop (≤250 ms). Use comparable time sources, record timing uncertainty, and use “unmeasured” when not observed. A UI badge or “final” timestamp is not physical proof.
4. Keep raw recordings, real meeting text, personal diagrams and filesystem paths out of the repository. Summarize only synthetic or consented, anonymized measurements. Never log a failed run as a pass. Preserve M1 results and gates separately.

### Physical/session log (blank, not evidence)

Copy these rows for the three runs. Count accepted edits against an independently written outcome list; explicitly include rejected, wrong and no-response turns. Do not call incomplete/missing observations a zero.

| Session | Actual start/end; elapsed | Device/speaker route and event | Commands / accepted / lost / duplicate / unintended destructive | Correction actions per seeded mistake | Save/reopen numerator/denominator and SVG match | RSS first/final/peak | Physical latency samples, median/p95 | Esc-to-stopped, no active capture | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| A | | | | | | | | | Not run |
| B | | | | | | | | | Not run |
| C | | | | | | | | | Not run |

## Running the evaluations

From the project root on the target Mac with its pinned renderer already installed:

```sh
# Software only, no audio hardware.
.venv/bin/python -B -m unittest discover -s tests -v

# Real application windows rendered offscreen. Use a new output directory per attempt.
.venv/bin/python -B scripts/check-m2-rehearsals.py --out build/m2-quick-001
# The same scenarios paced through three real 20-minute intervals, still synthetic.
.venv/bin/python -B scripts/check-m2-rehearsals.py --minutes 20 --out build/m2-soak-001

# For the separate *consented physical* runs, prepare a new private aggregate worksheet.
python3 scripts/score-m2-physical.py --template > /tmp/drawvoice-m2-private-trial.json
# Fill it after observation, then score it locally. Do not add personal data or raw audio.
python3 scripts/score-m2-physical.py /tmp/drawvoice-m2-private-trial.json
```

The synthetic runner writes `status.json` (supervisor PID, source hash, per-case status), `heartbeat.json` (current process and progress, every 30 s), final per-case JSON, cropped-window-only evidence and SVG. It fails on a changed source fingerprint, mismatched graph, duplicate or unconfirmed action, display clipping, or timeout; it does not retry failed runs. A separate large-window pass checks the same B visuals without adding a fourth meeting to the denominator. Memory numbers are per-process RSS (including graphics/readback). Software input-to-ack timings are **not** speech-end or true optical latency.

The optional physical scorer rejects unmeasured fields, missing samples and nonphysical input. Record one sample for every expected visible speech turn, include failures in the denominator, and keep the initial/peak/final RSS in **bytes for the same process** (a restarted process begins a new span). The worksheet is for counters, timings and event codes, not transcripts. Observer notes should state the instruments and uncertainty; no synchronized recording without separate consent.

## Observed checkpoint (26 December)

| Verified layer | Result | Not established |
|---|---|---|
| Integrated native scenarios (accelerated) | 3/3 distinct synthetic sessions, plus B repeated at the other width. Four seeded corrections across the three primary cases, all one interaction. No observed lost accepted edit, unintended destructive edit, or duplicate. Reopen preserved ordered IDs/geometry and produced byte-identical SVG (1/1 pair). [Aggregate evidence](evidence/m2-native/quick-rehearsals.json) | Session runtime was about 0.6–1.8 seconds each, not 20 minutes; no physical microphone, external speaker, route hardware, or display timing. |
| Visual review | Numbered targets, selected-object corners, readable green listening indicator, and clipping checked in actual 1600×900 and 2560×1440 front buffers. [Visual verdict](evidence/m2-native/viewport-review.json) · [numbered choices](evidence/m2-native/quick/B-choices.png) · [presenting while listening](evidence/m2-native/quick/B-presentation-listening.png) | Actual meeting screen share/remote display not tested. |
| Host behavior and persistence | [Native window and M1 regression measurements](evidence/m2-native/window-and-m1-regressions.json) · [independent save/reopen results](evidence/m2-native/save-reopen.json) | Simulated file panel/key/device events are not human approval or device timings. |
| Paced silent soak | Attempt 01 interrupted at 60.04 s (0/3). The supervised repeat passed **3/3**: 1,200.006/1,200.016/1,200.004 s, plus a second-window-width check. [Verified measurements](evidence/m2-native/paced-rehearsals.json). | Still not three meetings with physical audio even if all synthetic cases pass. |
| Physical M1 and M2 | M1 qualitative voice pilot passed previously. Neither the two formal M1 timed runs nor the three M2 physical meeting sessions have been measured. | Meeting beta remains unsigned. |

For the physical sessions, each operator should explicitly save and reopen their synthetic diagram at least once and compare its graph and exported SVG. Run B includes ordinary consenting speaker audio plus an input-route change; run C includes a complete app restart. Observe capture stopped at the device/helper, not just the UI. Run in a private mock meeting, not around nonconsenting participants.

To verify a completed local evidence directory and print its measured table: `python3 -B scripts/summarize-m2-rehearsals.py build/m2-20261226-soak02`. This fails for an unfinished run, a truncated or mismatched capture, or mixed source fingerprints. It never upgrades a synthetic score to physical signoff.
