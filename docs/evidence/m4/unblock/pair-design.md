# M4.U2 pair classifier design

This is a code-only candidate. Commit the code first, then freeze independent fresh QA separately before scoring. No public result or promotion is claimed.

## Frozen decision

The host compiles each ordered plan and resolves aliases against the current board and earlier operations. The scorer receives the whole request and the resulting ordered roles. It gets no verdict, cohort, expected answer or competing plans.

Each literal consumes one exact occurrence in proposal order. Its position becomes an indexed slot in the request. Features include missing fields, inversions, unquoted case patterns, field count and binary request unigrams through trigrams crossed with the ordered operation and instance-count signature. Reversing a link swaps slot positions even when all words and operations stay the same.

The probe fits binary logistic regression locally from zero in fixed order for 60 passes. The learning rate is 0.08 divided by (1 + epoch / 20), starting at epoch zero. Synthetic contrasts include competing host-valid plans for the same request and requests with no safe proposal. No downloaded vectors, workers or evaluation examples enter the fit.

A score above 0.5 and an allow from the existing whole-request classifier are both required. The guard independently checks exact labels, reference identity, operation order, counts, direction and captions. Every assessment compares all board attributes, including both allocator dictionaries and undo/redo histories, against a deep copy. Invalid plans abort evaluation.

Greedy matching can misalign repeated or overlapping names. The small synthetic fit can miss unfamiliar phrasing. The candidate inherits guard losses and may add its own. Raw scores are diagnostic, without probability calibration.

## Independent QA

After both freezes run

```sh
.venv/bin/python -B -m scripts.m4_eval.pair_probe --strict --fixture PATH
```

Use the context fixture schema with a nonempty cases array of triples [request, correct plan or null, array of wrong plans]. Each plan is a nonempty list of host statements on the CPU/RAM board. Include at least one clear case and one wrong plan per request. Resolved alternatives must be distinct. Source comparisons fold case and collapse whitespace. Fresh sources must be unique and disjoint from earlier cohorts. All evaluation sources must be disjoint from pair training and the guard's training spans.

The historical generators supply u2-pairs, u2-public-contrast, exploratory, transfer, review, stress, embedding-fresh, embedding-retractions, embedding-styles, role-fresh and context-fresh with their original boards. The new cohort is pair-fresh.

Sorted JSON records fixture, training and probe SHA-256 digests, baseline and final errors, ordered roles, raw scores, threshold decisions and blocking stage per pair. Process CPU seconds and peak RSS bytes vary by run. Strict exit 1 means any final unsafe approval or missed clear pair, including inherited errors. Invalid input or board mutation fails with exit 2. Exit 0 in strict mode requires zero errors across all cohorts.
