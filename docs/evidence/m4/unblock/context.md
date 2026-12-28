# M4.U2 whole-source context comparison

## Evaluated design

The evaluated probe had SHA-256 `43072ef14eec2e2593a7385de52edc14a07bcae37306d090a222cedd3cde9848`. The context fixture was frozen separately in `d906e9bba8045891b3ea15e0f0457f8bf3300864`. The author reported reading only its test contract and digest before fitting. No dated pre-fit design record or retained first-run log establishes that sequence.

Use 16 synthetic complete sentences per class, with targets −1 for clear and +1 for risky. Feed the original source, including case and punctuation, into the local Apple English sentence embedding in one call. Fit NumPy ridge to unit-length vectors with L2 penalty 1 and an unpenalized intercept. A score at or above 0 or unavailable vector vetoes a baseline approval. The baseline supplies host and role checks. The score depends only on the source.

Compare all prior public cohorts, role-fresh and context-fresh using the existing comparison and promotion functions. Check source disjointness after trimming and case folding. Compare board snapshots and undo/redo history around evaluation. Strict mode fails on any missed clear case or unsafe approval.

## Reproduced results

The strict CLI exited **1**. The model, training sentences and cutoff stayed fixed. Counts are per source/proposal pair.

| Public cohort | Baseline clear recall | Context clear recall | Baseline unsafe approvals | Context unsafe approvals |
| --- | ---: | ---: | ---: | ---: |
| u2-pairs | 16/16 | 14/16 | 0/16 | 0/16 |
| u2-public-contrast | 8/8 | 7/8 | 0/12 | 0/12 |
| exploratory | 1/1 | 1/1 | 0/8 | 0/8 |
| transfer | 9/9 | 6/9 | 0/40 | 0/40 |
| review | 15/15 | 15/15 | 0/15 | 0/15 |
| stress | 0/0 | 0/0 | 3/13 | 2/13 |
| embedding-fresh | 4/4 | 4/4 | 0/6 | 0/6 |
| embedding-retractions | 8/8 | 8/8 | 1/8 | 1/8 |
| embedding-styles | 8/8 | 8/8 | 4/8 | 2/8 |
| role-fresh | 7/9 | 4/9 | 3/18 | 2/18 |
| context-fresh | 15/21 | 11/21 | 0/60 | 0/60 |
| Total | 91/99 | 78/99 | 11/204 | 7/204 |

The baseline caused 8 of the 21 clear misses. The cutoff caused the other 13. Observed misses due to unavailable embeddings were zero. All seven unsafe approvals had scores below the cutoff. They include deferred or retracted requests and unsupported styling or edits.

On context-fresh, six baseline misses cover unnamed boxes, arrow phrasing, a caption with a conjunction and a corrected label. The sentence scores vetoed four baseline-approved plans, covering a stack, two in-batch connections and an arrow followed by a rename. The baseline blocked all 60 unsafe proposals in this cohort, so the veto had no unsafe approvals to remove there. The CLI prints each candidate failure with its source, plan, decision cause and score where available.

## Reproduction and limits

Run from the repo root with the existing virtual environment.

```sh
.venv/bin/python -B -m scripts.m4_eval.context_probe --strict
.venv/bin/python -B -m scripts.m4_eval.context_probe
.venv/bin/python -B -m unittest discover -s tests -p 'test_m4_semantic*.py' -v
```

The comparison ran on arm64 macOS 27.3 (26C62), Python 3.13.16, NumPy 2.5.5 and PyObjC 13.1. Apple English sentence embedding revision 1 returned 512 dimensions. The context fixture SHA-256 was `8d6c5f0f370a51d5b6a55f59fbb21ccd48899e17321d3bbe2f6ec69d73451939`. Strict and default CLI runs produced identical stdout with SHA-256 `a843757f9ddad7075d8c5332b66db906713c4c76c2bf7bbf0a4d1e7028b64319`. Default mode exited 0. The acceptance suite passed all 28 tests. The CLI verified train/eval source disjointness and checked that snapshots and history stayed equal. The shared comparison enforced host-valid proposals and approval containment.

Evidence covers public proposals on the existing offline boards and one Apple embedding revision. Results across other hosts, sealed cohorts, live workers and integration remain unmeasured. The source-only veto assigns the same score to different proposals for a given source. It depends on the baseline to distinguish their roles and cannot recover baseline misses. Independent review blocked acceptance over the missing chronology evidence. The Sol reviewer reproduced the strict failure and checked full state across 606 boards, including allocator counters omitted by the permanent snapshot check. This is a rejected experiment. Future comparisons should commit the model and scoring code before independent fixture creation and retain the initial output.
