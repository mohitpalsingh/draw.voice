# M4 unblock developer receipt (28 December 2026)

| Gate | Result |
|---|---|
| U0 | Complete. Source/test archive, hashes (including sealed inputs without opening them), and full baseline retained. |
| U1 | Registry incorporated in whole-turn candidate. 8/8 new public software checks; 356/360 full tests, same four compact-route errors. Desktop retry passed all four scripted checks at each of two sizes. |
| U2 | Hold. Offline classifier approved 3/13 unsafe stress proposals. Independent grammar veto failed exploratory safety checks below. Literal-source alignment diagnostic rejected. 8/8 positive claims accepted and only 4/12 adverse claims blocked. Eight incorrect claims would pass; no production integration. |
| U3 | Desktop preflight passed after host counter access was granted. Real Gemma smoke held at U2. |
| U4 | Held. No sealed inputs opened, no independent promotion. |

## Artifacts and commands

- `u0-source.tar.gz`, `u0-manifest.json` and `u0-tests.log` preserve the original source and baseline (352 cases, four known errors). Historical test expectations are recoverable from the archive. The two intended contract changes in tests are the new persistence version and label-addressed rename/duplicate rejection.
- `u1-manifest.json`, `u1-final-tests.log`: updated source hashes and 360-case rerun. The four legacy cases are not silently skipped. The current default still needs independent real-model evidence on those exact commands.
- `u2-public-contrast.json`, `u2-source-alignment-result.json`: twenty public hand-authored plan/claim probes. Run from repository root with `.venv/bin/python -B scripts/m4_eval/source_evidence.py --fixture docs/evidence/m4/unblock/u2-public-contrast.json --out /tmp/dv-u2-new.json`. Source-alignment is merely a falsified preliminary check of Candidate A, not the full role/span verifier. It did not prevent swallowed operations, omitted clauses, wrong shape/count or reversed direction. No board was published.
- `u1-native-*.log`: fake-model hidden native launch attempts. Font cache permissions were initially denied; a retry with writable temporary caches still aborted before a verdict.
- `u3-preflight.json`, `u3-native-public-preflight.json`: model guard denied permission to read host counters. No weights loaded or worker started. Do not relax admission checks.
- `tests/native_m4_label_registry.py` tests typed and synthetic-final native ACK, identity and Stop without using the model. `scripts/m4_eval/native_public.py` prepares a separate public typed/injected-final real-model smoke. After a material U2 candidate passes and access is restored, run the native smoke with `--size 800x450 --out /tmp/dv-m4-public-800.json` and again at 1280×720. It uses actual local inference and synthetic final transcripts, not physical speech. The runner itself is unverified past its preflight in this session.

## U2 independent veto experiment

**Hold automatic editing.** Run `.venv/bin/python -B -m scripts.m4_eval.semantic_veto` at the repository root. Candidate SHA-256 is `4c3e0ce3d9fd07249185a7856329dda6f0c810331ceab0d562b987b80fcde4b5`. The new test pins both input hashes. The implementer froze the 16 fresh public pairs before coding. They lack independent QA authorship.

The offline witness parses the original turn without seeing plan fields or claims. It compares ordered creation counts, explicit versus default names, directed endpoints, captions and renames against host-compiled roles, tracking aliases by ID. Any mismatch requests restatement. All plans were injected. Initial boards have CPU and RAM except the marked empty-board pairs for CPU creation. Board snapshots and history stayed unchanged. No plan was staged.

| Public input | Clear allowed | Ambiguous withheld | Adverse withheld |
|---|---:|---:|---:|
| u2-pairs.json | 16/16 | 3/3 | 13/13 |
| u2-public-contrast.json | 8/8 | — | 12/12 |

N3 changed from allow under literal alignment to clarify in this diagnostic. All four historical positive wordings passed with injected plans. Neither result establishes production behavior.

**Exploratory failures outside the frozen scores.** For “Draw a box named …” with the entire suffix proposed as the label, the veto allowed “Cedar later”, “Cedar actually no” and “Cedar recolor RAM”. It withheld the intended title “Sales and Marketing”. The grammar can mistake a retraction or unfamiliar predicate for name content and split a legitimate conjunction. The original N9 proposes only Cedar, so matching its expected rejection misses this failure. No controller integration or further tuning.

**Acceptance failed.** `.venv/bin/python -B -m unittest discover -s tests -p 'test_m4*.py' -v` ran 97 tests. Both new tests passed. The only errors reproduced the Event Archive and little CPU cases in `u1-final-tests.log`. Both reach `_node_frame` in the compact route and reject an implicit label. SHA-256 checks for `drawvoice/experiment_d.py` and `tests/test_m4_edit_authority.py` matched `u1-manifest.json`. The other two historical errors are outside the discovery pattern.

No model, token counts, native frames, assisted recovery or sealed checks were measured. The transaction format and limits remain unchanged.

## Next unchecked task

Mohit needs to decide whether to pursue separately specified assisted editing or further semantic specialization. Assisted editing would require its own frozen criteria and cannot count as automatic success. Run the real public smoke only after U2 passes. The release set remains sealed.

## Desktop and factory follow-up

[Run chart](factory.svg) • baseline 0646836 • 28 December 2026

The installed codex-flow planner selected complex work. Both writer attempts stopped at the same two compact-route errors in M4 discovery. The automated reviewer never ran. The separate migration reviewer was unavailable. Self-review traced legacy normalization on a copy through frame acknowledgement and counter publication. Full discovery ran 362 tests in 8.214 seconds with the four historical errors above and no new failures.

With desktop access, run `.venv/bin/python -B tests/native_m4_label_registry.py --size 800x450` and repeat at 1280x720. Both returned passed for the typed batch and frame acknowledgement, injected rename preserving endpoints, Undo and Stop blocking a late allocation. Scripted worker only. A separate preflight read the Apple M4 Pro counters and passed with 8,982,052,208 bytes projected headroom. Recheck before inference. No microphone, real inference or sealed evaluation.

## U2 compact classifier experiment

**Hold for safety.** Three of 13 unsafe stress proposals still pass.
Specialization is owner-approved. Automatic editing and release gates are unchanged.

The existing public freeze is unchanged. Its chronology is independently
unverified. SHA-256 of `u2-transfer.json` is
`7ba8e76a26349b4e9561f6bc88a117c7d2bbe2528dc083263e7682409513525c`.
Each of 20 fresh sources has two host-valid wrong plans. Nine also have a
faithful plan. Four prior exploratory sources are separate. The first run
allowed all nine fresh positives and 1/40 wrong plans, swallowing the style
in “Draw a dashed Juniper box”. Prior decision counts were unchanged. Subsequent
training added examples of modifiers and ordinary multiword titles with other
vocabulary. The revision also preserved conjunction spelling and removed
short edit examples duplicating prior commands. Treat transfer as development
data after that inspection. No independent authorship or acceptance.

Review reproduced the loss of “Little” from “Little Rock”, literal
“unnamed” for a default rectangle and acceptance of “elm actually no”.
Both shape synonyms now share default handling including trailing context.
The prefix grammar consumes a lowercase courtesy modifier only before a bare
uppercase acronym. This heuristic can still misread intended lowercase titles.
A second softmax fit on the same annotations uses case-folded token counts
after the first word. A retraction score of at least 0.60 overrides the
case-sensitive model. It can miss novel wording or veto real titles.

Python 3.13.16, classifier SHA-256
`bf3a43ec510df8488b67a49f6ad94006d850ca1053d6963ffd8b623d7d348db7`.
Fit took 43.79 ms. Warm times cover interpretation and, when reached, host
compilation and role comparison. Each proposal ran 50 times on a prepared
board and counted once per group. Review probes overlap stress cases.

| Group | Positives allowed | Unsafe allowed | Warm p50 / p95 µs |
|---|---:|---:|---:|
| Prior pairs | 16/16 | 0/16 | 20.5 / 50.5 |
| Prior public contrast | 8/8 | 0/12 | 22.5 / 60.4 |
| Prior exploratory | 1/1 | 0/8 | 11.4 / 37.2 |
| Transfer rerun | 9/9 | 0/40 | 16.8 / 69.7 |
| Review contrasts | 15/15 | 0/15 | 10.8 / 20.1 |
| Stress probes | — | 3/13 | 10.0 / 24.8 |

On an empty board the previous classifier allowed seven full unquoted
suffixes. The revision blocks “elm actually no”, “Fern Cancel That”,
“harbor never mind” and “Fern Cancel”. It still allows “cedar later”,
“orchid resize queue” and “copper emboss slate”. Unseen lowercase clauses
can share the same features as ordinary names. The regression test permits
only these three outstanding errors among the 13 probes. A passing suite
therefore does not establish zero unsafe approvals.

The seeded softmax model learns four span classes from 81 hand-labeled spans
using token, adjacent word, case, position and board-reference features.
It selects edit boundaries after conjunctions and checks unquoted fields.
Quoted fields are opaque. A fixed syntax parser binds ordered roles before
comparison with the host compiler's resolved aliases, counts, defaults,
labels, direction and captions. The 0.60 cutoff is uncalibrated. Syntax is
limited, board features use initial single-token names, and classification
errors can affect a whole batch. No model inference, native application,
sealed checks, staging, new workers or integration. Independent evaluation
on fresh contrasts remains necessary.

Run from the repository root. The second command prints mismatches and timings.

```sh
.venv/bin/python -B -m unittest discover -s tests -p 'test_m4_semantic*.py' -v
PYTHONPATH=. .venv/bin/python -B tests/test_m4_semantic_classifier.py
```

### Second independent review · changes required

The factory exhausted both attempts. The reviewer found that lowercase
“river forget it” and “dashed juniper” were accepted as labels. Ten passing
semantic tests included a baseline assertion that tolerated three known
unsafe approvals. This is a failed candidate. Full discovery ran 370 tests
with four historical compact errors. Keep the candidate offline.
Next compare the installed English embeddings against this baseline,
with casing variants and zero unsafe approvals required for promotion.

### Factory comparison · 28 December 2026

[Classifier results](embedding.md) · [Run chart](classifier-factory.svg)

Astra planned and reviewed two classifier iterations. The separate routine comparison used the Sol writer. Independent review reproduced the failed promotion and passed the evaluation code, fingerprint 0997e09f20e9aec29c8c65154868cf225b0c633390361636235df52153cec087. Fourteen semantic tests passed. Full discovery passed 370 of 374 with the four historical errors. No production integration. The strict comparison is the promotion check, distinct from the evaluator tests.

Next test role-aware classification. Separate already resolved object references from novel free-text names. Measure which valid labels were lost to missing vectors versus incorrect class scores. Freeze new source-disjoint probes before changing the design. Keep the strict veto and literal coverage requirements, with no exceptions for familiar names.
