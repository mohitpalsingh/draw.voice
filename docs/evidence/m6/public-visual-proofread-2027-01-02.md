# M6 public visual proofreading — 2027-01-02

Read-only review of existing public evidence for source
`78565eac1b6db5e6e9fa59dbf0955b41936640c53493c0f66c0e8b7aaff4994b`.
No new model/native execution or private input was used.

## Evidence binding

The qualification archives are retained under
`~/Library/Application Support/draw.voice/m6-qualification/`.

- `strict-public-incomplete-tpveihgk-k1vaiaxs/`: verified all 223
  manifest entries. Manifest SHA-256:
  `6e2f300a53d93bdf1eabdfe26de435c56a613c6f2211d33c90e80f9708d43f21`.
  See [strict qualifier receipt](strict-public-qualifier-incomplete.json).
- `78565eac-public-rgb/`: verified all 2,393 raw files and 39 visual
  review-material files against their respective inventories. Raw inventory:
  `35d5e685fc6f4f75cc9e95e6f3e59637c1250ae3f4ab1ec2cab389fb2cb80a88`;
  matrix:
  `6822f72d2a5786ad373c7e7696a7f41f0242f26dcef04948714a22c53de8adec`;
  visual material manifest:
  `d98c4832797e6ad7329c7afcec0adee591e3fa3eb32cdda2412b23c3c424f2a5`.
  See [native public receipt](native-public-78565eac.json) and
  [prior independent visual reviews](native-visual-review-78565eac.md).
- Verified all 12 pinned [public fact files](../../../tests/m6_support/public/SHA256SUMS)
  (six JSON fixtures and six DOT references).
  Fixture manifest SHA-256:
  `69f5f7cdb36be1ede29feb0971267f3c67eba4fbdc70a98dbcad090c4de9be41`.

## Findings

Compared all 48 archived saved boards directly against fixture labels,
multiplicities, exact directed endpoint pairs, captions, and arrowhead
orientation. All matched. The frozen designs contain:

| Design | Nodes | Directed relationships |
|---|---:|---:|
| YouTube-style upload/playback | 9 | 12 |
| Uber-style matching | 8 | 11 |
| vLLM | 8 | 12 |
| Ray Serve | 8 | 12 |
| Netflix Open Connect | 8 | 11 |
| Stripe Checkout | 10 | 15 |
| Total (six distinct designs) | 51 | 73 |

Visually examined the actual final acknowledged captures for all six designs
(forward typed 800×450 and alternate injected-final 1280×720, 12 frames).
No missing or reversed arrow, wrong label/count, or visible clipping was
found in that sample. The denser diagrams require following crossing gaps
and caption leaders; the small preview thumbnail remains a readability
caveat noted in the prior reviews.

The newer strict public qualifier is Stripe forward, typed at 800×450.
Reviewed the initial frame and all 43 accepted-action captures, including
full-size re-layout previews and final recovery frames:

- Action 37 lists 10 proposed moves; action 39 lists nine. Each displays
  old/new coordinates and the proposed graph before approval. Committed
  board state changes only on the associated approval.
- Action 40 displays all 10 nodes and 15 captioned directed relationships.
- Action 41 (Undo) restores the exact action-38 board with 14 relationships.
  Action 42 (Redo) restores the action-40 board; action 43 (Stop) preserves
  it. The visual captures and board hashes agree.
- Action 44 (Save) was not completed: native dialog selection was not
  witnessed, no saved artifact exists, and the run was cancelled. The
  remaining five actions were not run.

**Non-blocking wording suggestion:** Actions 37 and 39 presently display
“PREVIEW ONLY · NO CLEAR ROUTE FOUND IN THE AVAILABLE BUDGET” over a
valid proposed re-layout and an available Approve button. The message can
sound like the proposed route itself failed, even though the current layout
needs a change and the preview shows an alternative. Consider
“PREVIEW ONLY · THIS LINK NEEDS A LAYOUT CHANGE” followed by
“Review the 10 proposed moves” (or nine, as appropriate).
Keep the existing approval and retained-board behavior unchanged; no
geometry or approval failure was found in these screenshots.

## Coverage and credit

All 48 archived saved boards contain exclusively auto-placed nodes; these
particular public journeys therefore do not demonstrate manual-anchor
protection. This is a supplementary visual proofread, not a claim of
manual inspection of every archived intermediate frame. The prior matrix
records 48/48 observed structural/pixel-evidence cells, but the stricter
Save handoff remains incomplete. No physical microphone, private holdout,
full strict-qualification, or release credit is conferred by this note.
