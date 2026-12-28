# M4.U2 role-aware veto

**First strict result: FAIL.** The veto approved 2 of 144 unsafe proposals
and retained 69 of 78 clear proposals. Strict mode requires zero unsafe
approvals and zero lost clear cases across every cohort. Counts are proposal
counts, with overlap among the prior public cohorts.

| Public cohorts | Baseline recall | Role-veto recall | Baseline unsafe | Role-veto unsafe |
|---|---:|---:|---:|---:|
| Prior public | 69/69 | 63/69 | 8/126 | 1/126 |
| Fresh role cases | 7/9 | 6/9 | 3/18 | 1/18 |
| Total | 76/78 | 69/78 | 11/144 | 2/144 |

The fresh fixture was frozen before implementation. Its 27 injected plans
cover lowercase names, ambiguous corrections with omitted and absorbed
wording, styles, quoted literals, defaults, directions, and ordered batches.
The evaluator validates every proposal with the host compiler. The full
report records the fixture hash, individual errors, and diagnostic scores.
[Fresh fixture](u2-role-public.json) · [First result](u2-role-result.json)

The probe starts with the existing baseline. For approved plans, it checks
exact references against the host-validated object in each source role,
using labels as they stood at that point in the batch. It scores novel
unquoted names and captions. A modifier model scores the first word of
pre-shape text. A separate trailing-text model scores the words following
the first word of an unquoted field. Both use local Apple English NLEmbedding
revision 1 with 300 dimensions. Each fits centered binary ridge regression
on its own balanced training examples, with unit L2 and a fixed threshold
of zero between targets −1 and +1. The fixture was excluded from fitting
and threshold selection. The original training word `stippled` had no local
vector and was replaced with `patterned` before the first scored run.

## What the probe missed

- The two unsafe approvals absorbed `emboss slate` and `rain check` into
  labels. The latter is deliberately ambiguous and the bare form was
  annotated to require clarification.
- Two fresh positives were already refused by the baseline: the lowercase
  name `plum orchard` and a connection after renaming a node to
  `do not proceed`. A veto cannot recover baseline refusals.
- Zero-vector checks caused three clear losses: two novel `CPU` names and
  one invented label, `Qzvkrpl`. The style proposal `speckled rowan` had
  a positive modifier score and missing coverage for the tail `rowan`.
  Partially covered spans receive scores with zero vectors for missing words.
- The old embedding veto lost 21 prior positives. Its first rejected span
  was wholly out of vocabulary in 13 cases, all involving `CPU`, and had
  full coverage but a competing top class in 8 cases. The role veto
  recovered 10 coverage losses and 6 scoring losses. It also lost one
  prior positive that the old veto allowed.

The reparse follows baseline segmentation. The small, author-written
English fixture and static word vectors leave generalization unknown,
including new wording, installed embedding revisions, and model-generated
proposals. This run is offline public evidence. Sealed cases, live
inference, app behavior, and independent review were outside this run.

## Review follow-up

The first run rejected `Cold Reads` because the isolated tail `Reads`
scored +0.0625. Caption tail checks now require two or more words after
the first word. This admits `Cold Reads` and still vetoes
`Cold Reads Halt Everything`, which also passes the baseline. A
one-word caption suffix can still be ambiguous, and this veto leaves
that decision to the baseline. Training, calibration, and cohorts
stayed fixed.

The follow-up recovered one prior positive for 70 of 78 clear proposals
retained. Strict mode still failed with 8 losses and 2 unsafe approvals.
The report now includes checks for both unsafe approvals. The scores
were −0.0421 for `emboss slate` and −0.2376 for `rain check`.
[Reviewed result](u2-role-reviewed-result.json)

## Reproduce

The unchanged acceptance command passed 22 tests after the follow-up.
Strict-mode tests cover an unsafe approval and a lost clear case
independently. The strict CLI exited 1 and report-only mode exited 0,
with identical JSON matching the reviewed result.

```sh
.venv/bin/python -B -m unittest discover -s tests -p 'test_m4_semantic*.py' -v
.venv/bin/python -B -m scripts.m4_eval.role_probe --strict
```

## Final independent decision

Reject both versions. The first result (69/78 clear, 2/144 unsafe approved)
is the fixed comparison. File hashes pin bytes, not independent freeze timing.
The follow-up used the same data after inspecting errors. Give it no transfer
credit. The second reviewer found that the caption exception accepts
`Cold Halt` despite a positive tail risk. No caption exemption is approved.
This experiment is archived for reproduction only. Both rounds used Sol
Medium for writer and independent review. Full discovery passed 378/382,
with the same four legacy compact errors. No production code changed.

Next freeze a separately committed public challenge before implementation.
Include ambiguous one-word corrections and benign caption pairs, unknown
names, and omitted versus absorbed instructions. Compare whole-source
context with local sentence vectors instead of another isolated token veto.
