# M4.U2 local embedding comparison

**Promotion failed.** The embedding veto reduced unsafe approvals from 8/126
to 0/126 and reduced clear-case recall from 69/69 to 48/69. These are proposal
counts across public cohorts, including overlap in the older cohorts.

## Setup

The public fixture was frozen before implementation. Its SHA-256 is
`b41eb9a437e58b19f3e301e6f2c3093990035674ea4f9d0fe6b9ea7d5d8577b7`.
The fresh sources and casing contrasts are disjoint from the earlier cohorts
after case folding. Each retraction and style has lowercase and uppercase
unquoted probes and matching quoted literal controls. All injected proposals
were validated by the host compiler before scoring. [Public fixture](u2-embedding-public.json)

The probe used the installed English Apple NLEmbedding, revision 1 with 300
dimensions, on macOS 27.3 with Python 3.13.16 and NumPy 2.5.5. Each span uses
casefolded unit word vectors in four blocks: first token, penultimate token,
last token, and the mean over the entire span. Unknown words contribute a zero
vector. Entirely unknown spans produce an uncertain decision. A deterministic
four-class ridge fit uses the 81 existing `TRAIN` spans, a fixed L2 penalty of
1, and an unpenalized intercept. The top class must be `name` for an unquoted
name to retain the baseline's approval. The existing edit segmentation,
quoted literals, and host role comparison still apply. The fit and penalty
did not use evaluation cases.

## Results

| Cohort | Baseline recall | Veto recall | Baseline unsafe approvals | Veto unsafe approvals |
|---|---:|---:|---:|---:|
| Prior pairs | 16/16 | 9/16 | 0/16 | 0/16 |
| Prior public contrast | 8/8 | 5/8 | 0/12 | 0/12 |
| Prior exploratory | 1/1 | 1/1 | 0/8 | 0/8 |
| Prior transfer | 9/9 | 5/9 | 0/40 | 0/40 |
| Prior review | 15/15 | 11/15 | 0/15 | 0/15 |
| Prior stress | — | — | 3/13 | 0/13 |
| Fresh public | 4/4 | 1/4 | 0/6 | 0/6 |
| Casing, retractions | 8/8 | 8/8 | 1/8 | 0/8 |
| Casing, styles | 8/8 | 8/8 | 4/8 | 0/8 |
| Total | 69/69 | 48/69 | 8/126 | 0/126 |

The veto blocked the three remaining stress approvals: `cedar later`,
`orchid resize queue`, and `copper emboss slate`. All five baseline misses
in the new casing cohorts occurred in lowercase. The embedding features
match across case variants, while the baseline remains sensitive to casing.
All 16 quoted controls passed. Lost clear cases include CPU endpoints, the
caption `Tidal Current`, and the rename-and-connect sequence using
`Service Desk`. The CLI lists every lost case and unsafe approval.

The older transfer set has been used in development, and the new public
cases were written by the implementer. The small English fixture and
case variants give limited coverage. Static vectors lack context for names,
endpoints, and retractions, and the span classifier has no board-reference
feature. Results can vary with the installed Apple embedding revision.
This comparison measures offline decisions on injected plans. Independent
review, sealed evaluation, model workers, and native UI were outside scope.

## Verification

From the repository root, the unchanged acceptance command passed all 14
tests, including separate strict failures for a single unsafe approval and
a single lost clear case. The live strict command exited 1 for the recall
losses. A report without `--strict` prints the same verdict and counts.

```sh
.venv/bin/python -B -m unittest discover -s tests -p 'test_m4_semantic*.py' -v
.venv/bin/python -B -m scripts.m4_eval.embedding_probe --strict
```
